-- Loads the three CSV files into VoltLanka_OLTP (SQL Server 2017 or later).
-- Edit @p to the folder that holds the CSV files (keep the trailing backslash).
USE VoltLanka_OLTP;
GO
DECLARE @p NVARCHAR(400) = N'C:\VoltLanka_Sources\01_billing_oltp\';
DECLARE @sql NVARCHAR(MAX);
SET @sql = N'BULK INSERT dbo.ChargingSession FROM ''' + @p + N'ChargingSession.csv'' WITH (FORMAT=''CSV'', FIRSTROW=2, KEEPNULLS, TABLOCK);';
EXEC sp_executesql @sql;
SET @sql = N'BULK INSERT dbo.Invoice FROM ''' + @p + N'Invoice.csv'' WITH (FORMAT=''CSV'', FIRSTROW=2, KEEPNULLS, TABLOCK);';
EXEC sp_executesql @sql;
SET @sql = N'BULK INSERT dbo.Payment FROM ''' + @p + N'Payment.csv'' WITH (FORMAT=''CSV'', FIRSTROW=2, KEEPNULLS, TABLOCK);';
EXEC sp_executesql @sql;
GO
SELECT 'ChargingSession' AS tbl, COUNT(*) AS row_count FROM dbo.ChargingSession
UNION ALL SELECT 'Invoice', COUNT(*) FROM dbo.Invoice
UNION ALL SELECT 'Payment', COUNT(*) FROM dbo.Payment;
