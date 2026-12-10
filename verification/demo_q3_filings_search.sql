-- Demo Q3: "What did American Airlines' latest 10-K say about air traffic control and delays?"
-- Claude answers with Atlas Search ($search on filings_text, carrier AA, fiscal_year 2025).
-- Check 1: every passage _id Claude cites exists, belongs to AA FY2025, and contains the words it quotes.
--          Put the cited _ids in the list below before running.
-- Check 2: a plain keyword scan of the same JSONL that the search index was built from, so we can
--          see the search did not miss an obviously relevant passage.
-- Source: data/serving/filings.jsonl (written by mongo/fetch_filings.py, loaded by load_serving.py).
CREATE OR REPLACE VIEW filings AS
SELECT * FROM read_json_auto('data/serving/filings.jsonl', format = 'newline_delimited');

SELECT _id, carrier, fiscal_year, section_title,
       text ILIKE '%air traffic control%' AS mentions_atc,
       text ILIKE '%delay%'               AS mentions_delay,
       left(text, 200)                    AS opening
FROM filings
WHERE _id IN ('AA-2025-1A-062', 'AA-2025-1A-065', 'AA-2025-1A-089')   -- the _ids Claude cited (Dec 10 run)
ORDER BY _id;

SELECT carrier, fiscal_year, count(*) AS passages_mentioning_atc_and_delay
FROM filings
WHERE fiscal_year = 2025 AND text ILIKE '%air traffic control%' AND text ILIKE '%delay%'
GROUP BY carrier, fiscal_year
ORDER BY passages_mentioning_atc_and_delay DESC;
