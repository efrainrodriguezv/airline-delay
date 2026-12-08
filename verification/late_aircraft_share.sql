SELECT count(*) AS legs,
       round(100.0*avg((Tail_Number IS NULL OR Tail_Number='')::INT),2) AS pct_no_tail,
       round(100.0*avg((Reporting_Airline IN ('OO','YX','9E','MQ','OH','YV','ZW','G7','PT','C5'))::INT),1) AS pct_regional,
       round(100.0*sum(LateAircraftDelay)/sum(CarrierDelay+WeatherDelay+NASDelay+SecurityDelay+LateAircraftDelay),1) AS pct_late_aircraft
FROM read_parquet('/tmp/bts/silver/flights/*/*/*.parquet');
