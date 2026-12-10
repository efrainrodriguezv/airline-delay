-- Demo Q1: "Which carrier's hubs amplify delay most in 2024?"
-- Recomputes from curated/rotation what hub_amplification holds in Mongo, then ranks carriers
-- the same way the MQL in DEMO.md does.
-- Pass-through (same definition as EDA eda_12 and the cost mapper): among aircraft that arrived
-- 15+ min late and turned at this airport on a continuous chain, outbound delay min / inbound delay min.
-- >100% = the hub amplifies (departure leaves later than the aircraft arrived).
-- Carrier-hubs with < 200 late inbound turns get no rating (cost mapper MIN_TURNS); carriers need >= 10 rated hubs.
WITH hub AS (
    SELECT Reporting_Airline                AS carrier,
           Origin                           AS hub,
           count(*)                         AS late_inbound_turns,
           100.0 * sum(greatest(DepDelay, 0)) / sum(prev_arr_delay) AS pass_through_pct
    FROM rotation
    WHERE Year = 2024 AND prev_dest = Origin AND prev_arr_delay >= 15 AND DepDelay IS NOT NULL
    GROUP BY carrier, hub
    HAVING count(*) >= 200
)
SELECT carrier,
       count(*)                                                     AS hubs_rated,
       count(*) FILTER (pass_through_pct > 100)                     AS amplifying_hubs,
       round(sum(pass_through_pct * late_inbound_turns) / sum(late_inbound_turns), 1) AS weighted_pass_through_pct,
       arg_max(hub, pass_through_pct)                               AS worst_hub,
       round(max(pass_through_pct), 1)                              AS worst_hub_pct
FROM hub
GROUP BY carrier
HAVING count(*) >= 10
ORDER BY weighted_pass_through_pct DESC
LIMIT 10;
