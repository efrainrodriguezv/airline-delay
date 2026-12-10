-- Demo Q2: "Which carrier lost the most money to propagated delay in 2025, and which hub cost it most?"
-- Propagated cost = BTS LateAircraftDelay minutes (operating carrier) x $88.65/min
-- (base scenario, A4A 2025 delay-variable cost; same as fact_financial 'base').
-- Expected from the cost mapper run: AA $827,294,388.30, top hub DFW ~$169M (~20%).
WITH carrier_year AS (
    SELECT Reporting_Airline AS carrier, coalesce(sum(LateAircraftDelay), 0) AS late_aircraft_min
    FROM flights WHERE Year = 2025
    GROUP BY carrier
), carrier_hub AS (
    SELECT Reporting_Airline AS carrier, Origin AS hub, coalesce(sum(LateAircraftDelay), 0) AS late_aircraft_min
    FROM flights WHERE Year = 2025 AND Cancelled = 0
    GROUP BY carrier, hub
), top_hub AS (
    SELECT carrier, arg_max(hub, late_aircraft_min) AS top_hub, max(late_aircraft_min) AS top_hub_min
    FROM carrier_hub GROUP BY carrier
)
SELECT c.carrier,
       c.late_aircraft_min,
       round(c.late_aircraft_min * 88.65, 2)                  AS propagated_cost_base_usd,
       t.top_hub,
       round(t.top_hub_min * 88.65, 2)                        AS top_hub_cost_base_usd,
       round(100.0 * t.top_hub_min / c.late_aircraft_min, 1)  AS top_hub_share_pct
FROM carrier_year c JOIN top_hub t USING (carrier)
ORDER BY propagated_cost_base_usd DESC
LIMIT 5;
