-- Reference table of valid vehicle models; one SSIS Lookup fixes make case, battery size and connector spelling
USE VoltLanka_DW;
DROP TABLE IF EXISTS dbo.RefVehicleModel;
CREATE TABLE dbo.RefVehicleModel (
    ModelKey           NVARCHAR(80) NOT NULL PRIMARY KEY,   -- UPPER(make)|UPPER(model), used for matching
    Make               VARCHAR(30)  NOT NULL,
    Model              VARCHAR(40)  NOT NULL,
    VehicleType        VARCHAR(20)  NOT NULL,
    BatteryCapacityKWh DECIMAL(6,1) NOT NULL,
    ConnectorType      VARCHAR(10)  NOT NULL
);
INSERT INTO dbo.RefVehicleModel (ModelKey, Make, Model, VehicleType, BatteryCapacityKWh, ConnectorType)
SELECT UPPER(m) + '|' + UPPER(mo), m, mo, t, b, c FROM (VALUES
 ('Nissan','Leaf','Car',40.0,'CHAdeMO'), ('BYD','Dolphin','Car',44.9,'CCS2'), ('BYD','Seal','Car',82.5,'CCS2'),
 ('Tesla','Model 3','Car',60.0,'CCS2'), ('Renault','Zoe','Car',52.0,'CCS2'), ('BYD','Atto 3','SUV',60.5,'CCS2'),
 ('MG','ZS EV','SUV',51.0,'CCS2'), ('Hyundai','Kona Electric','SUV',64.8,'CCS2'), ('Hyundai','Ioniq 5','SUV',72.6,'CCS2'),
 ('Kia','EV6','SUV',77.4,'CCS2'), ('Mahindra','Treo','Three-wheeler',7.4,'Type 2'),
 ('BYD','K6 Electric Bus','Bus',216.0,'CCS2')) v(m, mo, t, b, c);
SELECT COUNT(*) AS models FROM dbo.RefVehicleModel;   -- expect 12
