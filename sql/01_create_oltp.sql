-- VoltLanka billing OLTP database (SQL Server)
IF DB_ID('VoltLanka_OLTP') IS NULL CREATE DATABASE VoltLanka_OLTP;
GO
USE VoltLanka_OLTP;
GO
DROP TABLE IF EXISTS dbo.Payment;
DROP TABLE IF EXISTS dbo.Invoice;
DROP TABLE IF EXISTS dbo.ChargingSession;
GO
-- customer_id, vehicle_id, charger_id, tariff_id and promo_id point to other source systems
-- (CRM CSV, Excel asset register, XML/JSON pricing), so they carry no foreign keys here.
CREATE TABLE dbo.ChargingSession (
    session_id     INT           NOT NULL CONSTRAINT PK_ChargingSession PRIMARY KEY,
    customer_id    VARCHAR(10)   NOT NULL,
    vehicle_id     VARCHAR(10)   NOT NULL,
    charger_id     VARCHAR(10)   NOT NULL,
    tariff_id      VARCHAR(5)    NOT NULL,
    promo_id       VARCHAR(5)    NULL,
    start_time     DATETIME2(0)  NOT NULL,
    end_time       DATETIME2(0)  NOT NULL,
    energy_kwh     DECIMAL(9,2)  NOT NULL,
    start_soc_pct  TINYINT       NOT NULL,
    end_soc_pct    TINYINT       NOT NULL,
    idle_minutes   SMALLINT      NOT NULL,
    session_status VARCHAR(15)   NOT NULL
);
CREATE INDEX IX_ChargingSession_start ON dbo.ChargingSession(start_time);
CREATE TABLE dbo.Invoice (
    invoice_id      INT           NOT NULL CONSTRAINT PK_Invoice PRIMARY KEY,
    session_id      INT           NOT NULL CONSTRAINT UQ_Invoice_session UNIQUE
                                  CONSTRAINT FK_Invoice_Session REFERENCES dbo.ChargingSession(session_id),
    energy_charge   DECIMAL(12,2) NOT NULL,
    idle_fee        DECIMAL(12,2) NOT NULL,
    discount_amount DECIMAL(12,2) NOT NULL,
    vat_amount      DECIMAL(12,2) NOT NULL,
    total_amount    DECIMAL(12,2) NOT NULL,
    issued_time     DATETIME2(0)  NOT NULL
);
CREATE TABLE dbo.Payment (
    payment_id      INT           NOT NULL CONSTRAINT PK_Payment PRIMARY KEY,
    session_id      INT           NOT NULL CONSTRAINT FK_Payment_Session REFERENCES dbo.ChargingSession(session_id),
    payment_method  VARCHAR(20)   NOT NULL,
    card_network    VARCHAR(12)   NULL,
    payment_channel VARCHAR(12)   NOT NULL,
    amount_lkr      DECIMAL(12,2) NOT NULL,
    payment_status  VARCHAR(10)   NOT NULL,
    paid_time       DATETIME2(0)  NOT NULL
);
GO
