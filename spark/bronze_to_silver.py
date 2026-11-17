import sys
from pyspark.sql import SparkSession, functions as F, Window

src, out = sys.argv[1], sys.argv[2]
spark = (SparkSession.builder.appName("bts-bronze-to-silver")
         .config("spark.driver.memory", "4g")
         .config("spark.sql.shuffle.partitions", "16")
         .getOrCreate())
spark.sparkContext.setLogLevel("ERROR")

cols = ["Year","Month","FlightDate","Reporting_Airline","Tail_Number",
        "Flight_Number_Reporting_Airline","Origin","Dest","CRSDepTime","DepTime",
        "DepDelay","CRSArrTime","ArrTime","ArrDelay","Cancelled","Diverted",
        "CarrierDelay","WeatherDelay","NASDelay","SecurityDelay","LateAircraftDelay"]

df = (spark.read.option("header", True).option("inferSchema", True)
        .option("samplingRatio", 0.05).csv(f"{src}/*.csv.gz").select(*cols))
df.write.mode("overwrite").partitionBy("Year","Month").parquet(f"{out}/flights")
df = spark.read.parquet(f"{out}/flights")   # reread fast columnar copy

print("\n== 1. rows per month ==")
df.groupBy("Year","Month").count().orderBy("Year","Month").show()

print("== 2. delay minutes by cause ==")
causes = ["CarrierDelay","WeatherDelay","NASDelay","SecurityDelay","LateAircraftDelay"]
df.select([F.sum(c).alias(c) for c in causes]).show()

w = Window.partitionBy("Tail_Number","FlightDate").orderBy((F.col("CRSDepTime") / 100).cast("int") * 60 + F.col("CRSDepTime") % 100 + F.col("DepDelay"))
rot = (df.filter((F.col("Cancelled") == 0) & F.col("Tail_Number").isNotNull())
         .withColumn("leg_seq", F.row_number().over(w))
         .withColumn("prev_arr_delay", F.lag("ArrDelay").over(w))
         .withColumn("prev_dest", F.lag("Dest").over(w)))
rot.write.mode("overwrite").parquet(f"{out}/rotation")
rot = spark.read.parquet(f"{out}/rotation")

print("== 3. chain continuity (prev leg lands where this one departs) ==")
rot.filter(F.col("leg_seq") > 1).agg(
    F.count("*").alias("legs"),
    F.avg((F.col("prev_dest") == F.col("Origin")).cast("int")).alias("continuity")).show()

print("== 4. worst propagation day, recent data: one tail, one day ==")
worst = (rot.filter(F.col("Year") >= 2024)
           .groupBy("Tail_Number","FlightDate")
           .agg(F.count("*").alias("legs"), F.sum("LateAircraftDelay").alias("late_ac"))
           .filter(F.col("legs") >= 4).orderBy(F.desc("late_ac")).first())
(rot.filter((F.col("Tail_Number") == worst["Tail_Number"]) &
            (F.col("FlightDate") == worst["FlightDate"]))
    .select("leg_seq","Reporting_Airline","Origin","Dest","CRSDepTime",
            "DepDelay","ArrDelay","LateAircraftDelay")
    .orderBy("leg_seq").show(truncate=False))
