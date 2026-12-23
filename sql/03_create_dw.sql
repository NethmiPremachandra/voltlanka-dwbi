/* =====================================================================
   VoltLanka_DW  -  Data warehouse (star schema) for the EV charging network
   Run once in SSMS (F5). Safe to re-run: it drops and recreates everything.

   FACTS       FactChargingSession       one row per charging session (also the accumulating fact)
               FactChargerDailySnapshot  one row per charger per day (periodic snapshot)
   DIMENSIONS  DimDate, DimTime, DimCustomer (SCD Type 2), DimVehicle, DimStation,
               DimCharger (SCD Type 3 columns), DimTariff, DimPromotion,
               DimPaymentMethod (junk dimension)
   ETL SUPPORT ETL_AuditLog, ETL_ErrorRows, schema stg (for staging tables)
   Every dimension has an "Unknown" member with key -1.
   ===================================================================== */
IF DB_ID('VoltLanka_DW') IS NULL CREATE DATABASE VoltLanka_DW;
GO
USE VoltLanka_DW;
GO
IF SCHEMA_ID('stg') IS NULL EXEC('CREATE SCHEMA stg');
GO
-- drop facts first (they hold the foreign keys), then dimensions
DROP TABLE IF EXISTS dbo.FactChargerDailySnapshot;
DROP TABLE IF EXISTS dbo.FactChargingSession;
DROP TABLE IF EXISTS dbo.DimPaymentMethod;
DROP TABLE IF EXISTS dbo.DimPromotion;
DROP TABLE IF EXISTS dbo.DimTariff;
DROP TABLE IF EXISTS dbo.DimCharger;
DROP TABLE IF EXISTS dbo.DimStation;
DROP TABLE IF EXISTS dbo.DimVehicle;
DROP TABLE IF EXISTS dbo.DimCustomer;
DROP TABLE IF EXISTS dbo.DimTime;
DROP TABLE IF EXISTS dbo.DimDate;
DROP TABLE IF EXISTS dbo.ETL_ErrorRows;
DROP TABLE IF EXISTS dbo.ETL_AuditLog;
GO

/* ---------------------------------------------------------------- DimDate */
CREATE TABLE dbo.DimDate (
    DateKey       INT         NOT NULL CONSTRAINT PK_DimDate PRIMARY KEY,   -- yyyymmdd
    FullDate      DATE        NOT NULL,
    DayOfMonth    TINYINT     NOT NULL,
    DayName       VARCHAR(10) NOT NULL,
    DayOfWeekNo   TINYINT     NOT NULL,          -- Monday = 1
    IsWeekend     BIT         NOT NULL,
    WeekOfYear    TINYINT     NOT NULL,
    MonthNo       TINYINT     NOT NULL,
    MonthName     VARCHAR(10) NOT NULL,
    QuarterNo     TINYINT     NOT NULL,
    QuarterName   CHAR(2)     NOT NULL,
    CalendarYear  SMALLINT    NOT NULL,
    YearMonth     CHAR(7)     NOT NULL,          -- 2025-03
    IsHoliday     BIT         NOT NULL DEFAULT 0,
    HolidayName   VARCHAR(40) NULL
);
GO
SET DATEFIRST 1;
WITH d AS (
    SELECT CAST('2024-01-01' AS DATE) AS dte
    UNION ALL
    SELECT DATEADD(DAY, 1, dte) FROM d WHERE dte < '2027-12-31'
)
INSERT INTO dbo.DimDate (DateKey, FullDate, DayOfMonth, DayName, DayOfWeekNo, IsWeekend, WeekOfYear, MonthNo, MonthName,
                         QuarterNo, QuarterName, CalendarYear, YearMonth, IsHoliday)
SELECT YEAR(dte) * 10000 + MONTH(dte) * 100 + DAY(dte), dte, DAY(dte), DATENAME(WEEKDAY, dte), DATEPART(WEEKDAY, dte),
       CASE WHEN DATEPART(WEEKDAY, dte) IN (6, 7) THEN 1 ELSE 0 END, DATEPART(ISO_WEEK, dte), MONTH(dte), DATENAME(MONTH, dte),
       DATEPART(QUARTER, dte), 'Q' + CAST(DATEPART(QUARTER, dte) AS CHAR(1)), YEAR(dte),
       LEFT(CONVERT(CHAR(10), dte, 23), 7), 0
FROM d
OPTION (MAXRECURSION 0);

UPDATE dd SET IsHoliday = 1, HolidayName = h.nm
FROM dbo.DimDate dd
JOIN (VALUES ('2025-01-14', 'Thai Pongal'), ('2025-02-04', 'Independence Day'), ('2025-04-13', 'Sinhala and Tamil New Year Eve'),
             ('2025-04-14', 'Sinhala and Tamil New Year'), ('2025-05-12', 'Vesak'), ('2025-06-10', 'Poson'),
             ('2025-12-25', 'Christmas'), ('2026-01-14', 'Thai Pongal'), ('2026-02-04', 'Independence Day')) h(dt, nm)
  ON dd.FullDate = CONVERT(DATE, h.dt);

-- Unknown member (used when a date is not known, e.g. a session that was never paid)
INSERT INTO dbo.DimDate VALUES (-1, '1900-01-01', 1, 'Unknown', 0, 0, 0, 0, 'Unknown', 0, 'NA', 1900, 'Unknown', 0, NULL);
GO

/* ---------------------------------------------------------------- DimTime (minute grain) */
CREATE TABLE dbo.DimTime (
    TimeKey      INT         NOT NULL CONSTRAINT PK_DimTime PRIMARY KEY,    -- hhmm, e.g. 1830
    HourOfDay    TINYINT     NOT NULL,
    MinuteOfHour TINYINT     NOT NULL,
    TimeLabel    CHAR(5)     NOT NULL,
    DayPart      VARCHAR(10) NOT NULL,            -- Morning / Afternoon / Evening / Night
    PeakFlag     VARCHAR(8)  NOT NULL             -- Peak = 06-09 and 18-22
);
GO
WITH n AS (
    SELECT 0 AS m UNION ALL SELECT m + 1 FROM n WHERE m < 1439
)
INSERT INTO dbo.DimTime (TimeKey, HourOfDay, MinuteOfHour, TimeLabel, DayPart, PeakFlag)
SELECT (m / 60) * 100 + (m % 60), m / 60, m % 60,
       RIGHT('0' + CAST(m / 60 AS VARCHAR(2)), 2) + ':' + RIGHT('0' + CAST(m % 60 AS VARCHAR(2)), 2),
       CASE WHEN m / 60 BETWEEN 5 AND 11 THEN 'Morning' WHEN m / 60 BETWEEN 12 AND 16 THEN 'Afternoon'
            WHEN m / 60 BETWEEN 17 AND 21 THEN 'Evening' ELSE 'Night' END,
       CASE WHEN m / 60 IN (6, 7, 8, 18, 19, 20, 21) THEN 'Peak' ELSE 'Off-Peak' END
FROM n
OPTION (MAXRECURSION 0);
GO

/* ---------------------------------------------------------------- DimCustomer  (SCD Type 2) */
CREATE TABLE dbo.DimCustomer (
    CustomerKey      INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_DimCustomer PRIMARY KEY,
    CustomerID       VARCHAR(10)  NOT NULL,                    -- business key from CRM
    FullName         VARCHAR(100) NOT NULL,
    Email            VARCHAR(120) NOT NULL DEFAULT 'Unknown',
    Phone            VARCHAR(20)  NOT NULL DEFAULT 'Unknown',
    NICNumber        VARCHAR(15)  NOT NULL DEFAULT 'Unknown',
    City             VARCHAR(40)  NOT NULL,
    District         VARCHAR(40)  NOT NULL,
    Province         VARCHAR(40)  NOT NULL,
    RegistrationDate DATE         NULL,
    MembershipTier   VARCHAR(10)  NOT NULL,                    -- tracked with history (Type 2)
    CustomerStatus   VARCHAR(12)  NOT NULL,
    EffectiveFrom    DATE         NOT NULL,                    -- Type 2 columns
    EffectiveTo      DATE         NOT NULL DEFAULT '9999-12-31',
    IsCurrent        BIT          NOT NULL DEFAULT 1,
    IsInferred       BIT          NOT NULL DEFAULT 0           -- 1 = placeholder for a late-arriving customer
);
CREATE INDEX IX_DimCustomer_BK ON dbo.DimCustomer (CustomerID, EffectiveFrom);
SET IDENTITY_INSERT dbo.DimCustomer ON;
INSERT INTO dbo.DimCustomer (CustomerKey, CustomerID, FullName, City, District, Province, MembershipTier, CustomerStatus, EffectiveFrom, IsCurrent)
VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown', 'Unknown', 'Unknown', 'Unknown', 'Unknown', '1900-01-01', 1);
SET IDENTITY_INSERT dbo.DimCustomer OFF;
GO

/* ---------------------------------------------------------------- DimVehicle  (Type 1) */
CREATE TABLE dbo.DimVehicle (
    VehicleKey         INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_DimVehicle PRIMARY KEY,
    VehicleID          VARCHAR(10)  NOT NULL,
    PlateNumber        VARCHAR(12)  NOT NULL DEFAULT 'Unknown',
    Make               VARCHAR(30)  NOT NULL,                  -- hierarchy: Make > Model
    Model              VARCHAR(40)  NOT NULL,
    VehicleType        VARCHAR(20)  NOT NULL,                  -- Car / SUV / Three-wheeler / Bus
    ModelYear          SMALLINT     NULL,
    BatteryCapacityKWh DECIMAL(6,1) NULL,
    ConnectorType      VARCHAR(10)  NOT NULL,
    IsInferred         BIT          NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX UX_DimVehicle_BK ON dbo.DimVehicle (VehicleID);
SET IDENTITY_INSERT dbo.DimVehicle ON;
INSERT INTO dbo.DimVehicle (VehicleKey, VehicleID, Make, Model, VehicleType, ConnectorType) VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown', 'Unknown', 'Unknown');
SET IDENTITY_INSERT dbo.DimVehicle OFF;
GO

/* ---------------------------------------------------------------- DimStation  (Type 1) */
CREATE TABLE dbo.DimStation (
    StationKey   INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_DimStation PRIMARY KEY,
    StationID    VARCHAR(10)  NOT NULL,
    StationName  VARCHAR(60)  NOT NULL,
    StationType  VARCHAR(10)  NOT NULL,                        -- Highway / City / Mall / Hotel
    City         VARCHAR(40)  NOT NULL,                        -- hierarchy: Province > District > City > Station
    District     VARCHAR(40)  NOT NULL,
    Province     VARCHAR(40)  NOT NULL,
    Latitude     DECIMAL(8,5) NULL,
    Longitude    DECIMAL(8,5) NULL,
    OpeningDate  DATE         NULL,
    OperatorName VARCHAR(40)  NOT NULL
);
CREATE UNIQUE INDEX UX_DimStation_BK ON dbo.DimStation (StationID);
SET IDENTITY_INSERT dbo.DimStation ON;
INSERT INTO dbo.DimStation (StationKey, StationID, StationName, StationType, City, District, Province, OperatorName)
VALUES (-1, 'UNKNOWN', 'Unknown', 'Unknown', 'Unknown', 'Unknown', 'Unknown', 'Unknown');
SET IDENTITY_INSERT dbo.DimStation OFF;
GO

/* ---------------------------------------------------------------- DimCharger  (Type 3 columns for firmware) */
CREATE TABLE dbo.DimCharger (
    ChargerKey                INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_DimCharger PRIMARY KEY,
    ChargerID                 VARCHAR(10)  NOT NULL,
    ChargerType               VARCHAR(15)  NOT NULL,           -- AC Slow / DC Fast / DC Ultra Fast
    PowerKW                   DECIMAL(6,1) NOT NULL,
    ConnectorType             VARCHAR(10)  NOT NULL,
    InstallDate               DATE         NULL,
    FirmwareVersion           VARCHAR(10)  NOT NULL DEFAULT 'Unknown',   -- current value
    PreviousFirmwareVersion   VARCHAR(10)  NULL,                         -- Type 3: one previous value
    FirmwareUpgradeDate       DATE         NULL,
    ChargerStatus             VARCHAR(12)  NOT NULL,
    DecommissionDate          DATE         NULL
);
CREATE UNIQUE INDEX UX_DimCharger_BK ON dbo.DimCharger (ChargerID);
SET IDENTITY_INSERT dbo.DimCharger ON;
INSERT INTO dbo.DimCharger (ChargerKey, ChargerID, ChargerType, PowerKW, ConnectorType, ChargerStatus) VALUES (-1, 'UNKNOWN', 'Unknown', 0, 'Unknown', 'Unknown');
SET IDENTITY_INSERT dbo.DimCharger OFF;
GO

/* ---------------------------------------------------------------- DimTariff */
CREATE TABLE dbo.DimTariff (
    TariffKey          INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_DimTariff PRIMARY KEY,
    TariffID           VARCHAR(5)   NOT NULL,
    TariffName         VARCHAR(50)  NOT NULL,
    ChargerType        VARCHAR(15)  NOT NULL,
    PeakRatePerKWh     DECIMAL(8,2) NOT NULL,
    OffPeakRatePerKWh  DECIMAL(8,2) NOT NULL,
    IdleFeePerMinute   DECIMAL(6,2) NOT NULL,
    ValidFrom          DATE         NOT NULL,
    ValidTo            DATE         NOT NULL
);
CREATE UNIQUE INDEX UX_DimTariff_BK ON dbo.DimTariff (TariffID);
SET IDENTITY_INSERT dbo.DimTariff ON;
INSERT INTO dbo.DimTariff (TariffKey, TariffID, TariffName, ChargerType, PeakRatePerKWh, OffPeakRatePerKWh, IdleFeePerMinute, ValidFrom, ValidTo)
VALUES (-1, 'UNK', 'Unknown', 'Unknown', 0, 0, 0, '1900-01-01', '9999-12-31');
SET IDENTITY_INSERT dbo.DimTariff OFF;
GO

/* ---------------------------------------------------------------- DimPromotion */
CREATE TABLE dbo.DimPromotion (
    PromotionKey  INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_DimPromotion PRIMARY KEY,
    PromoID       VARCHAR(5)   NOT NULL,
    PromoName     VARCHAR(50)  NOT NULL,
    DiscountType  VARCHAR(12)  NOT NULL,                       -- Percentage / Fixed
    DiscountValue DECIMAL(8,2) NOT NULL,
    StartDate     DATE         NULL,
    EndDate       DATE         NULL,
    EligibleTier  VARCHAR(10)  NOT NULL
);
CREATE UNIQUE INDEX UX_DimPromotion_BK ON dbo.DimPromotion (PromoID);
SET IDENTITY_INSERT dbo.DimPromotion ON;
INSERT INTO dbo.DimPromotion (PromotionKey, PromoID, PromoName, DiscountType, DiscountValue, EligibleTier)
VALUES (-1, 'NONE', 'No Promotion', 'None', 0, 'All');             -- sessions without a promotion point here
SET IDENTITY_INSERT dbo.DimPromotion OFF;
GO

/* ---------------------------------------------------------------- DimPaymentMethod  (junk dimension) */
CREATE TABLE dbo.DimPaymentMethod (
    PaymentMethodKey INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_DimPaymentMethod PRIMARY KEY,
    PaymentMethod    VARCHAR(20) NOT NULL,
    CardNetwork      VARCHAR(12) NOT NULL,
    PaymentChannel   VARCHAR(12) NOT NULL,
    PaymentStatus    VARCHAR(10) NOT NULL
);
SET IDENTITY_INSERT dbo.DimPaymentMethod ON;
INSERT INTO dbo.DimPaymentMethod (PaymentMethodKey, PaymentMethod, CardNetwork, PaymentChannel, PaymentStatus)
VALUES (-1, 'No Payment', 'None', 'None', 'None');                  -- sessions that were never billed
SET IDENTITY_INSERT dbo.DimPaymentMethod OFF;
-- every valid combination (26 rows)
INSERT INTO dbo.DimPaymentMethod (PaymentMethod, CardNetwork, PaymentChannel, PaymentStatus)
SELECT m.pm, m.cn, c.ch, s.st
FROM (VALUES ('Card', 'Visa'), ('Card', 'Mastercard'), ('Mobile Wallet', 'None'), ('App Credit', 'None')) m(pm, cn)
CROSS JOIN (VALUES ('App'), ('RFID Card'), ('Walk-in')) c(ch)
CROSS JOIN (VALUES ('Paid'), ('Refunded')) s(st)
UNION ALL
SELECT 'Cash at Station', 'None', 'Walk-in', s.st FROM (VALUES ('Paid'), ('Refunded')) s(st);
GO

/* ---------------------------------------------------------------- FactChargingSession */
CREATE TABLE dbo.FactChargingSession (
    SessionKey        BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_FactChargingSession PRIMARY KEY,
    SessionID         INT NOT NULL CONSTRAINT UQ_FactChargingSession_SessionID UNIQUE,    -- natural key = txn_id
    -- dimension keys (DimDate is used three times: role-playing)
    DateKeyStart      INT NOT NULL CONSTRAINT FK_FCS_DateStart REFERENCES dbo.DimDate(DateKey),
    DateKeyEnd        INT NOT NULL CONSTRAINT FK_FCS_DateEnd   REFERENCES dbo.DimDate(DateKey),
    DateKeyPaid       INT NOT NULL CONSTRAINT FK_FCS_DatePaid  REFERENCES dbo.DimDate(DateKey),
    TimeKeyStart      INT NOT NULL CONSTRAINT FK_FCS_Time      REFERENCES dbo.DimTime(TimeKey),
    CustomerKey       INT NOT NULL CONSTRAINT FK_FCS_Customer  REFERENCES dbo.DimCustomer(CustomerKey),
    VehicleKey        INT NOT NULL CONSTRAINT FK_FCS_Vehicle   REFERENCES dbo.DimVehicle(VehicleKey),
    StationKey        INT NOT NULL CONSTRAINT FK_FCS_Station   REFERENCES dbo.DimStation(StationKey),
    ChargerKey        INT NOT NULL CONSTRAINT FK_FCS_Charger   REFERENCES dbo.DimCharger(ChargerKey),
    TariffKey         INT NOT NULL CONSTRAINT FK_FCS_Tariff    REFERENCES dbo.DimTariff(TariffKey),
    PromotionKey      INT NOT NULL CONSTRAINT FK_FCS_Promo     REFERENCES dbo.DimPromotion(PromotionKey),
    PaymentMethodKey  INT NOT NULL CONSTRAINT FK_FCS_Payment   REFERENCES dbo.DimPaymentMethod(PaymentMethodKey),
    SessionStatus     VARCHAR(15) NOT NULL,                      -- degenerate dimension
    -- measures
    EnergyKWh         DECIMAL(9,2)  NOT NULL,
    DurationMinutes   INT           NOT NULL,
    IdleMinutes       SMALLINT      NOT NULL,
    StartSocPct       TINYINT       NOT NULL,
    EndSocPct         TINYINT       NOT NULL,
    EnergyCharge      DECIMAL(12,2) NOT NULL DEFAULT 0,
    IdleFee           DECIMAL(12,2) NOT NULL DEFAULT 0,
    DiscountAmount    DECIMAL(12,2) NOT NULL DEFAULT 0,
    VatAmount         DECIMAL(12,2) NOT NULL DEFAULT 0,
    TotalAmount       DECIMAL(12,2) NOT NULL DEFAULT 0,
    SessionCount      TINYINT       NOT NULL DEFAULT 1,
    -- accumulating fact columns (Step 6)
    accm_txn_create_time    DATETIME2(0)  NOT NULL,              -- = load time (system date)
    accm_txn_complete_time  DATETIME2(0)  NULL,                  -- filled in later by the update package
    txn_process_time_hours  DECIMAL(10,2) NULL                   -- complete - create, in hours
);
CREATE INDEX IX_FCS_DateStart ON dbo.FactChargingSession (DateKeyStart);
CREATE INDEX IX_FCS_Customer  ON dbo.FactChargingSession (CustomerKey);
CREATE INDEX IX_FCS_Station   ON dbo.FactChargingSession (StationKey);
CREATE INDEX IX_FCS_Charger   ON dbo.FactChargingSession (ChargerKey);
GO

/* ---------------------------------------------------------------- FactChargerDailySnapshot */
CREATE TABLE dbo.FactChargerDailySnapshot (
    DateKey           INT NOT NULL CONSTRAINT FK_FCDS_Date    REFERENCES dbo.DimDate(DateKey),
    ChargerKey        INT NOT NULL CONSTRAINT FK_FCDS_Charger REFERENCES dbo.DimCharger(ChargerKey),
    StationKey        INT NOT NULL CONSTRAINT FK_FCDS_Station REFERENCES dbo.DimStation(StationKey),
    UptimeSeconds     INT           NOT NULL,                    -- from telemetry heartbeats
    UptimePct         DECIMAL(5,2)  NOT NULL,
    HeartbeatCount    SMALLINT      NOT NULL,
    FaultCount        TINYINT       NOT NULL,
    EnergyReadingKWh  DECIMAL(12,2) NOT NULL,
    CONSTRAINT PK_FactChargerDailySnapshot PRIMARY KEY (DateKey, ChargerKey)
);
GO

/* ---------------------------------------------------------------- ETL support tables */
CREATE TABLE dbo.ETL_AuditLog (
    AuditID      INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_ETL_AuditLog PRIMARY KEY,
    PackageName  VARCHAR(100) NOT NULL,
    TargetTable  VARCHAR(100) NOT NULL,
    StartTime    DATETIME2(0) NOT NULL DEFAULT SYSDATETIME(),
    EndTime      DATETIME2(0) NULL,
    RowsRead     INT NOT NULL DEFAULT 0,
    RowsInserted INT NOT NULL DEFAULT 0,
    RowsUpdated  INT NOT NULL DEFAULT 0,
    RowsRejected INT NOT NULL DEFAULT 0,
    Status       VARCHAR(20)  NOT NULL DEFAULT 'Running',
    Message      NVARCHAR(500) NULL
);
CREATE TABLE dbo.ETL_ErrorRows (
    ErrorID          INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_ETL_ErrorRows PRIMARY KEY,
    SourceName       VARCHAR(100) NOT NULL,
    ErrorTime        DATETIME2(0) NOT NULL DEFAULT SYSDATETIME(),
    ErrorCode        INT NULL,
    ErrorColumn      INT NULL,
    ErrorDescription NVARCHAR(500) NULL,
    RawRecord        NVARCHAR(MAX) NULL
);
GO

/* ---------------------------------------------------------------- check */
SELECT t.name AS table_name, SUM(p.rows) AS row_count
FROM sys.tables t JOIN sys.partitions p ON p.object_id = t.object_id AND p.index_id IN (0, 1)
GROUP BY t.name ORDER BY t.name;
GO
