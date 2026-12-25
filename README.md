# VoltLanka: End-to-End Data Warehouse and BI Solution

A data warehousing and business intelligence project for **VoltLanka**, a fictional nationwide EV charging network in Sri Lanka. Operational data lives in five different systems and formats; this project cleans and integrates it into a star-schema data warehouse (SQL Server), and builds reporting on top (SSAS cube, Excel, Power BI).

Built for IT3021 Data Warehousing and Business Intelligence, SLIIT.

## The business problem
Charging sessions, customers, stations, tariffs and charger telemetry are stored separately, with inconsistent spellings, duplicates, missing values and mixed date formats. Questions like "which province earns the most?" or "which chargers fail most?" need hours of manual work. The warehouse answers them directly.

## Architecture

```mermaid
flowchart LR
    A[Billing DB<br/>SQL Server] --> E
    B[CRM<br/>CSV] --> E
    C[Asset register<br/>Excel] --> E
    D[Tariffs XML<br/>Promotions JSON<br/>Telemetry logs] --> E
    E[SSIS ETL<br/>clean, convert, look up] --> F[(VoltLanka_DW<br/>star schema)]
    F --> G[SSAS cube]
    G --> H[Excel pivot tables]
    F --> I[Power BI reports]
```

## Data
Seeded Python generator (`data-generator/generate_voltlanka_data.py`) creates 15 months of data (1 Jan 2025 to 31 Mar 2026): 60 stations, 180 chargers, 5,000 customers, 6,500 vehicles, 120,000 charging sessions, 118,644 invoices, 121,119 payments and about 317,000 telemetry lines, across five source types. The data is deliberately messy (duplicates, inconsistent province spelling, mixed date formats, missing values, zero or negative energy readings, customers who charge before they appear in the CRM). Small samples are in `data-generator/sample/`.

| Source | Format |
|---|---|
| Billing (sessions, invoices, payments) | SQL Server |
| Customers and vehicles | CSV |
| Stations and chargers | Excel |
| Tariffs / promotions | XML / JSON |
| Charger telemetry | Daily text logs |

## Warehouse design (`sql/03_create_dw.sql`)
- **Facts:** `FactChargingSession` (also an accumulating fact), `FactChargerDailySnapshot`
- **Dimensions:** Date (role-playing: start, end, paid), Time, Customer, Vehicle, Station, Charger, Tariff, Promotion, PaymentMethod (junk dimension)
- **SCD Type 2:** `DimCustomer` keeps history of tier and location changes
- **SCD Type 3:** `DimCharger` keeps current and previous firmware version
- Surrogate keys and an "Unknown" member (key -1) in every dimension
- ETL audit and error tables

## ETL (SSIS)
- Excel to `DimStation`, `DimCharger`; XML to `DimTariff`; JSON to `DimPromotion` (via `OPENJSON`); CSV to `DimVehicle`, `DimCustomer`
- Transformations: Derived Column, Data Conversion, Conditional Split, Union All, Lookup (reference-table cleansing and "already loaded?" checks)
- Re-runnable loads (running a package twice adds no duplicates)
- Mixed date format parsing, phone and text standardisation, duplicate removal
- SCD Type 2 handled with a staging table and a stored procedure (`sql/06_...`)

## Project status
- [x] Data set and generator
- [x] Billing OLTP database
- [x] Data warehouse schema
- [x] ETL: DimStation, DimCharger, DimTariff, DimPromotion, DimVehicle
- [x] ETL: DimCustomer (SCD Type 2)
- [ ] ETL: FactChargingSession, FactChargerDailySnapshot, accumulating fact update
- [ ] SSAS cube and Excel OLAP demo
- [ ] Power BI reports (matrix, cascading slicers, drill-down, drill-through)

## How to run
1. Run `data-generator/generate_voltlanka_data.py` (Python 3, `openpyxl`) to create the source files.
2. In SSMS run `sql/01_create_oltp.sql`, then `02_load_oltp.sql` (edit the folder path).
3. Run `sql/03_create_dw.sql` to `06_...sql` to create the warehouse and reference tables.
4. Open `ssis/VoltLanka_ETL` in Visual Studio (SSIS extension), update the connection and file paths, and run the packages in order.

## Tech
SQL Server, T-SQL, SSIS, SSAS, Power BI, Excel, Python

## Screenshots
Add images to `docs/images/` (star schema, SSIS data flow, cube, dashboards) and link them here.

## Author
Nethmi Premachandra, BSc (Hons) IT (Data Science), SLIIT
