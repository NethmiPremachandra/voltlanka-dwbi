# VoltLanka source data (IT3021 Assignment 1, Steps 1-2 and 6)

Period: 1 Jan 2025 to 31 Mar 2026. Seeded generator: `python3 generate_voltlanka_data.py`.

| Folder | Source type | Files |
|---|---|---|
| 01_billing_oltp | SQL Server OLTP | `01_create_oltp.sql`, `02_load_oltp.sql`, ChargingSession / Invoice / Payment CSV load files |
| 02_crm | CSV | `customers.csv`, `vehicles.csv` (initial load); `customers_delta.csv`, `vehicles_delta.csv` (second run) |
| 03_asset_register | Excel | `VoltLanka_Asset_Register.xlsx` (sheets Station, Charger) |
| 04_pricing | XML + JSON | `tariffs.xml`, `promotions.json` |
| 05_telemetry | Text logs | `telemetry_YYYYMMDD.log` (455 files) |
| 06_accumulating_fact | CSV | `txn_completion_batch1.csv`, `txn_completion_batch2.csv` (Step 6) |

## Loading the OLTP database
1. Run `01_create_oltp.sql`.
2. Edit the folder path in `02_load_oltp.sql` and run it. Expected counts: 120,000 sessions, 118,644 invoices, 121,119 payments.

## Telemetry log format (pipe-delimited, no header)
`event_time|charger_id|event_type|kwh_reading|fault_code|uptime_seconds`
Event types: HEARTBEAT (every 8 hours; uptime_seconds = seconds online in the previous 8 hours), ENERGY_READING, FAULT, RECOVERY.

## Delta files (second ETL run)
`customers_delta.csv` has `change_type` UPDATE (tier, city or phone changes, for SCD Type 2) and NEW (customers who charged before they were in the CRM, 595 sessions, for late-arriving dimension handling). `vehicles_delta.csv` holds their vehicles.

## Deliberate data quality issues
Duplicate customer rows (75), mixed registration date formats, province/district case and spacing variants, missing emails/phones/battery capacity, phone format variants, make and connector spelling variants, two text-typed dates in the Station sheet, mixed timestamp formats and a few truncated lines in the logs, zero or negative energy readings (974 sessions), sessions for customers not yet in the CRM.

## Step 6 files
`txn_id` = `session_id`. Batch 1 covers sessions started in 2025; batch 2 covers 2026 sessions completed by 31 Mar 2026 (later ones are still open).
