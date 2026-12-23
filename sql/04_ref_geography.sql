-- Reference table used by SSIS Lookups to repair messy district/province spellings
USE VoltLanka_DW;
GO
DROP TABLE IF EXISTS dbo.RefGeography;
CREATE TABLE dbo.RefGeography (
    DistrictUpper NVARCHAR(40) NOT NULL PRIMARY KEY,   -- used for matching
    District      VARCHAR(40)  NOT NULL,
    Province      VARCHAR(40)  NOT NULL
);
INSERT INTO dbo.RefGeography (DistrictUpper, District, Province)
SELECT UPPER(d), d, p FROM (VALUES
 ('Colombo','Western'),('Gampaha','Western'),('Kalutara','Western'),
 ('Kandy','Central'),('Matale','Central'),('Nuwara Eliya','Central'),
 ('Galle','Southern'),('Matara','Southern'),('Hambantota','Southern'),
 ('Jaffna','Northern'),('Vavuniya','Northern'),
 ('Trincomalee','Eastern'),('Batticaloa','Eastern'),('Ampara','Eastern'),
 ('Kurunegala','North Western'),('Puttalam','North Western'),
 ('Anuradhapura','North Central'),('Polonnaruwa','North Central'),
 ('Badulla','Uva'),('Monaragala','Uva'),
 ('Ratnapura','Sabaragamuwa'),('Kegalle','Sabaragamuwa')) v(d, p);
SELECT COUNT(*) AS districts FROM dbo.RefGeography;   -- expect 22
