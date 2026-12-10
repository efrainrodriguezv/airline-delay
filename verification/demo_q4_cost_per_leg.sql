-- Demo Q4: "Which carrier pays the most propagated-delay cost per flight it actually flew in 2025?"
-- Same inputs as Q2, divided by flown (not cancelled) legs. Mongo field:
-- carrier_profiles.propagated_cost_per_leg_usd. Expected from the cost mapper run: PSA (OH) ~$1,116,
-- Frontier (F9) ~$1,049, American (AA) ~$865; network average ~$564.
SELECT Reporting_Airline                                         AS carrier,
       count(*) FILTER (Cancelled = 0)                           AS flown_legs,
       coalesce(sum(LateAircraftDelay), 0)                       AS late_aircraft_min,
       round(coalesce(sum(LateAircraftDelay), 0) * 88.65
             / count(*) FILTER (Cancelled = 0), 2)               AS propagated_cost_per_leg_usd
FROM flights
WHERE Year = 2025
GROUP BY carrier
ORDER BY propagated_cost_per_leg_usd DESC
LIMIT 5;

-- Network average for the same year
SELECT round(sum(LateAircraftDelay) * 88.65 / count(*) FILTER (Cancelled = 0), 2) AS network_cost_per_leg_usd
FROM flights WHERE Year = 2025;
