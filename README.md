# The Weakest Link — Third-Party Risk in U.S. Healthcare Breaches

An interactive Streamlit dashboard comparing healthcare data breaches that involved an outside vendor ("business associate") with breaches that stayed in-house, using every HHS-reported breach of 500+ people submitted from 2020 through 2025.

**Research question (Team 4):** How do reported healthcare breaches involving business associates differ from those without reported business associate involvement?

Team: Rami Smadi, Leith Smadi, Nauman Sadaqat · CYBR/FIN/RMIS 4354 Cybersecurity Risk Management, UT Dallas, Fall 2026

## Key findings (2020–2025, 4,392 reports)
1. **Concentration:** vendors were involved in 35% of breaches but 66% of people affected (55% excluding Change Healthcare).
2. **Rare but catastrophic:** the median vendor breach is no bigger than an in-house one, but 60 of the 106 breaches over 1M people involved a vendor.
3. **Server hacks, not phishing:** 84% of vendor breaches were hacking (vs 76%) and 72% hit network servers (vs 53%); email was 14% (vs 32%).

## Dashboard features
- Year-range slider, "exclude Change Healthcare" switch, breach-type filter, metric toggle (people / breaches / vendor share %), adjustable "large breach" threshold, entity-type and state slicer, organization search, CSV download
- Charts: concentration gap, year-by-year trend (including vendor share by year), breach-size ladder, where the data was stored, which organizations drive the vendor totals, where vendors show up most
- Median-size comparison with a 95% bootstrap interval (the typical vendor breach is not clearly bigger than an in-house one)

## Data
- Source: [HHS Office for Civil Rights Breach Portal](https://ocrportal.hhs.gov/ocr/breach/breach_report.jsf), current and archived HIPAA breach reports, exported Dec 1, 2026.
- Raw exports (unchanged): `HHS_raw_archive_export.csv` (7,433 reports) and `HHS_raw_under_investigation_export.csv` (683 reports). `data_snapshot.txt` records when they were downloaded.
- `scripts/fetch_hhs.py` downloads both lists and rebuilds `hhs_breaches.csv`. It runs on GitHub (Actions tab → *Refresh HHS breach data* → *Run workflow*), so no laptop is needed.
- Cleaning: kept submissions Jan 1, 2020 – Dec 31, 2025 (4,123 archive + 271 under investigation); no report appears in both lists; removed 2 exact duplicates; dropped the free-text description column. Result: `hhs_breaches.csv`, 4,392 reports.
- "Vendor involved" = HHS field *Business Associate Present* is Yes.

## Limitations
Only breaches of 500+ people; counts are not probabilities; people affected is summed across reports (double counting); self-reported early estimates; the vendor field is yes/no only; patterns, not causes.

## Run it
Deployed on Streamlit Community Cloud. A scheduled workflow (`.github/workflows/keepalive.yml`, every 8 hours) opens the app in a browser so it does not sleep; it can also be run by hand from the Actions tab. Locally: `pip install -r requirements.txt` then `streamlit run app.py`.
