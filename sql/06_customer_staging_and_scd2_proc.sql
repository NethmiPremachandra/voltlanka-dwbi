-- Staging table + stored procedure that applies SCD Type 2 history to DimCustomer
USE VoltLanka_DW;
GO
DROP TABLE IF EXISTS stg.Customer;
CREATE TABLE stg.Customer (
    RowID            INT IDENTITY(1,1) PRIMARY KEY,
    CustomerID       VARCHAR(10)  NOT NULL,
    FullName         VARCHAR(100) NOT NULL,
    Email            VARCHAR(120) NULL,
    Phone            VARCHAR(20)  NULL,
    NICNumber        VARCHAR(15)  NULL,
    City             VARCHAR(40)  NOT NULL,
    District         VARCHAR(40)  NOT NULL,
    Province         VARCHAR(40)  NOT NULL,
    RegistrationDate DATE         NULL,
    MembershipTier   VARCHAR(10)  NOT NULL,
    CustomerStatus   VARCHAR(12)  NOT NULL,
    LastUpdatedDate  DATE         NOT NULL
);
CREATE INDEX IX_stg_Customer_ID ON stg.Customer (CustomerID);
GO
CREATE OR ALTER PROCEDURE dbo.usp_Load_DimCustomer
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @started DATETIME2(0) = SYSDATETIME(), @read INT, @inferred INT = 0, @new INT = 0, @versions INT = 0, @type1 INT = 0;
    DECLARE @FromAlways DATE = '1900-01-01', @OpenEnd DATE = '9999-12-31';

    -- 1. Remove duplicate rows (same customer and date), keeping the properly capitalised name
    ;WITH d AS (
        SELECT ROW_NUMBER() OVER (PARTITION BY CustomerID, LastUpdatedDate
               ORDER BY CASE WHEN ASCII(LEFT(FullName, 1)) BETWEEN 65 AND 90 THEN 0 ELSE 1 END, RowID) AS rn
        FROM stg.Customer)
    DELETE FROM d WHERE rn > 1;
    SELECT @read = COUNT(*) FROM stg.Customer;

    -- 2. First row of customers that are brand new, or only exist as a placeholder (inferred member)
    SELECT s.RowID INTO #initial
    FROM stg.Customer s
    WHERE s.RowID = (SELECT TOP 1 x.RowID FROM stg.Customer x WHERE x.CustomerID = s.CustomerID ORDER BY x.LastUpdatedDate, x.RowID)
      AND NOT EXISTS (SELECT 1 FROM dbo.DimCustomer d WHERE d.CustomerID = s.CustomerID AND d.IsInferred = 0);

    -- 2a. Fill in placeholders created for late-arriving customers
    UPDATE c SET FullName = s.FullName, Email = ISNULL(s.Email, 'Unknown'), Phone = ISNULL(s.Phone, 'Unknown'),
           NICNumber = ISNULL(s.NICNumber, 'Unknown'), City = s.City, District = s.District, Province = s.Province,
           RegistrationDate = s.RegistrationDate, MembershipTier = s.MembershipTier, CustomerStatus = s.CustomerStatus, IsInferred = 0
    FROM dbo.DimCustomer c JOIN stg.Customer s ON s.CustomerID = c.CustomerID JOIN #initial i ON i.RowID = s.RowID
    WHERE c.IsInferred = 1;
    SET @inferred = @@ROWCOUNT;

    -- 2b. Insert brand new customers (valid "from always", so older sessions can find them)
    INSERT INTO dbo.DimCustomer (CustomerID, FullName, Email, Phone, NICNumber, City, District, Province, RegistrationDate,
                                 MembershipTier, CustomerStatus, EffectiveFrom, EffectiveTo, IsCurrent, IsInferred)
    SELECT s.CustomerID, s.FullName, ISNULL(s.Email, 'Unknown'), ISNULL(s.Phone, 'Unknown'), ISNULL(s.NICNumber, 'Unknown'),
           s.City, s.District, s.Province, s.RegistrationDate, s.MembershipTier, s.CustomerStatus, @FromAlways, @OpenEnd, 1, 0
    FROM stg.Customer s JOIN #initial i ON i.RowID = s.RowID
    WHERE NOT EXISTS (SELECT 1 FROM dbo.DimCustomer d WHERE d.CustomerID = s.CustomerID);
    SET @new = @@ROWCOUNT;
    DELETE s FROM stg.Customer s JOIN #initial i ON i.RowID = s.RowID;

    -- 3. Remaining rows are changes to existing customers: process oldest first
    DECLARE @id VARCHAR(10), @name VARCHAR(100), @email VARCHAR(120), @phone VARCHAR(20), @nic VARCHAR(15),
            @city VARCHAR(40), @dist VARCHAR(40), @prov VARCHAR(40), @reg DATE, @tier VARCHAR(10), @status VARCHAR(12), @upd DATE;
    DECLARE @key INT, @isCur BIT, @oTier VARCHAR(10), @oCity VARCHAR(40), @oDist VARCHAR(40), @oProv VARCHAR(40);
    DECLARE cur CURSOR LOCAL FAST_FORWARD FOR
        SELECT CustomerID, FullName, ISNULL(Email, 'Unknown'), ISNULL(Phone, 'Unknown'), ISNULL(NICNumber, 'Unknown'),
               City, District, Province, RegistrationDate, MembershipTier, CustomerStatus, LastUpdatedDate
        FROM stg.Customer ORDER BY LastUpdatedDate, RowID;
    OPEN cur;
    FETCH NEXT FROM cur INTO @id, @name, @email, @phone, @nic, @city, @dist, @prov, @reg, @tier, @status, @upd;
    WHILE @@FETCH_STATUS = 0
    BEGIN
        SET @key = NULL;
        SELECT TOP 1 @key = CustomerKey, @isCur = IsCurrent, @oTier = MembershipTier, @oCity = City, @oDist = District, @oProv = Province
        FROM dbo.DimCustomer
        WHERE CustomerID = @id AND @upd BETWEEN EffectiveFrom AND EffectiveTo
        ORDER BY EffectiveFrom DESC;

        -- Type 2: tier or location changed on the version that is current -> close it, add a new version
        IF @key IS NOT NULL AND @isCur = 1 AND (@oTier <> @tier OR @oCity <> @city OR @oDist <> @dist OR @oProv <> @prov)
        BEGIN
            UPDATE dbo.DimCustomer SET EffectiveTo = DATEADD(DAY, -1, @upd), IsCurrent = 0 WHERE CustomerKey = @key;
            INSERT INTO dbo.DimCustomer (CustomerID, FullName, Email, Phone, NICNumber, City, District, Province, RegistrationDate,
                                         MembershipTier, CustomerStatus, EffectiveFrom, EffectiveTo, IsCurrent, IsInferred)
            VALUES (@id, @name, @email, @phone, @nic, @city, @dist, @prov, @reg, @tier, @status, @upd, @OpenEnd, 1, 0);
            SET @versions += 1;
        END
        ELSE SET @type1 += 1;

        -- Type 1: name, contact details and status are simply overwritten on every version
        UPDATE dbo.DimCustomer SET FullName = @name, Email = @email, Phone = @phone, NICNumber = @nic, CustomerStatus = @status
        WHERE CustomerID = @id;

        FETCH NEXT FROM cur INTO @id, @name, @email, @phone, @nic, @city, @dist, @prov, @reg, @tier, @status, @upd;
    END
    CLOSE cur; DEALLOCATE cur;

    INSERT INTO dbo.ETL_AuditLog (PackageName, TargetTable, StartTime, EndTime, RowsRead, RowsInserted, RowsUpdated, RowsRejected, Status, Message)
    VALUES ('Load_DimCustomer', 'DimCustomer', @started, SYSDATETIME(), @read, @new + @versions, @inferred + @type1, 0, 'Success',
            CONCAT('new=', @new, ' new_versions=', @versions, ' placeholders_filled=', @inferred));
    SELECT @read AS rows_staged, @new AS new_customers, @versions AS new_versions, @inferred AS placeholders_filled;
END
GO
