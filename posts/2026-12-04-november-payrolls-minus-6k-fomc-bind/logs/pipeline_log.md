# Pipeline log

The household survey has no October 2025 observation in CLF16OV, CE16OV, UNRATE, and the related household series. `scripts/02_clean_data.py` leaves changes across that month blank. It does not interpolate them. The chart axis keeps the calendar month so the hole stays a hole. PCE price indexes end in October 2026, so the earnings comparison stops there.

`data/raw/bls_empsit_nov2026.txt` holds verbatim excerpts from the November 2026 Employment Situation release, including the lines on major industries, the participation rate, and the annual household-survey revisions. `scripts/01_fetch_data.py` checks that file's SHA-256 in `data/raw/sources.json`.
