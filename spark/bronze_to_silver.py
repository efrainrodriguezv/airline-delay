"""BTS on-time CSV (bronze) -> partitioned Parquet (silver) + rotation window.

Usage:
  spark-submit spark/bronze_to_silver.py SRC OUT [SHUFFLE_PARTITIONS]

  SRC  folder of monthly *.csv.gz files (local path or gs://)
  OUT  output root; writes OUT/flights and OUT/rotation, both partitioned by Year/Month
  SHUFFLE_PARTITIONS  default 16 (one or two months on a laptop); use ~400 for the
                      full 2003-2025 history. AQE coalesces small partitions after the shuffle.
"""
import sys
from pyspark.sql import SparkSession, functions as F, Window

src, out = sys.argv[1], sys.argv[2]
shuffle_partitions = sys.argv[3] if len(sys.argv) > 3 else "16"

spark = (SparkSession.builder.appName("bts-bronze-to-silver")
         .config("spark.driver.memory", "4g")              # local runs only; ignored on Dataproc Serverless
         .config("spark.sql.shuffle.partitions", shuffle_partitions)
         .config("spark.sql.adaptive.enabled", "true")
         # Rerunning one month rewrites only that Year/Month partition, not the whole table.
         .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
         .getOrCreate())
spark.sparkContext.setLogLevel("ERROR")

# Explicit types instead of inferSchema: inference costs an extra pass over ~65 GB of CSV,
# and inferred types can differ across 23 years of files. Read every column as a string
# (no inference pass), keep only what we use, then cast.
types = {
    "Year": "int", "Month": "int", "FlightDate": "date",
    "Reporting_Airline": "string", "Tail_Number": "string",
    "Flight_Number_Reporting_Airline": "int", "Origin": "string", "Dest": "string",
    "CRSDepTime": "int", "DepTime": "int", "DepDelay": "double",
    "CRSArrTime": "int", "ArrTime": "int", "ArrDelay": "double",
    "Cancelled": "double", "Diverted": "double",
    "CarrierDelay": "double", "WeatherDelay": "double", "NASDelay": "double",
    "SecurityDelay": "double", "LateAircraftDelay": "double",
}
raw = (spark.read.option("header", True).option("inferSchema", False)
         .csv(f"{src}/*.csv.gz"))
df = raw.select([F.col(c).cast(t).alias(c) for c, t in types.items()])

df.write.mode("overwrite").partitionBy("Year", "Month").parquet(f"{out}/flights")
df = spark.read.parquet(f"{out}/flights")   # reread fast columnar copy

print("\n== 1. rows per month ==")
per_month = df.groupBy("Year", "Month").count().orderBy("Year", "Month")
per_month.show(400, truncate=False)          # 276 months for 2003-2025; default show() stops at 20
print("total legs:", df.count())

print("== 2. delay minutes by cause ==")
causes = ["CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay"]
df.select([F.sum(c).alias(c) for c in causes]).show()

# Order legs within a tail-day by actual departure (scheduled minutes + departure delay),
# not by schedule alone; schedule order interleaved next-day legs (continuity 98.6% -> 99.4%).
w = Window.partitionBy("Tail_Number", "FlightDate").orderBy((F.col("CRSDepTime") / 100).cast("int") * 60 + F.col("CRSDepTime") % 100 + F.col("DepDelay"))
rot = (df.filter((F.col("Cancelled") == 0) & F.col("Tail_Number").isNotNull())
         .withColumn("leg_seq", F.row_number().over(w))
         .withColumn("prev_arr_delay", F.lag("ArrDelay").over(w))
         .withColumn("prev_dest", F.lag("Dest").over(w)))
# A tail-day never crosses a month, so Year/Month partitions are safe here too (and prune well).
rot.write.mode("overwrite").partitionBy("Year", "Month").parquet(f"{out}/rotation")
rot = spark.read.parquet(f"{out}/rotation")

print("== 3. chain continuity (prev leg lands where this one departs) ==")
rot.filter(F.col("leg_seq") > 1).agg(
    F.count("*").alias("legs"),
    F.avg((F.col("prev_dest") == F.col("Origin")).cast("int")).alias("continuity")).show()

print("== 4. worst propagation day, recent data: one tail, one day ==")
worst = (rot.filter(F.col("Year") >= 2024)
           .groupBy("Tail_Number", "FlightDate")
           .agg(F.count("*").alias("legs"), F.sum("LateAircraftDelay").alias("late_ac"))
           .filter(F.col("legs") >= 4).orderBy(F.desc("late_ac")).first())
(rot.filter((F.col("Tail_Number") == worst["Tail_Number"]) &
            (F.col("FlightDate") == worst["FlightDate"]))
    .select("leg_seq", "Reporting_Airline", "Origin", "Dest", "CRSDepTime",
            "DepDelay", "ArrDelay", "LateAircraftDelay")
    .orderBy("leg_seq").show(truncate=False))
