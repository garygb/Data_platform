-- ODS Layer Tables
-- Schema: ods

DROP TABLE IF EXISTS ods.trips_raw CASCADE;

CREATE TABLE ods.trips_raw (
    id BIGSERIAL PRIMARY KEY,
    file_name TEXT,
    lon TEXT,
    lat TEXT,
    tms TEXT,
    devid TEXT,
    roads TEXT,
    time TEXT,
    frac TEXT,
    route TEXT,
    route_heading TEXT,
    route_geom TEXT,
    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    data_date DATE
);

DROP INDEX IF EXISTS idx_ods_trips_devid;
CREATE INDEX idx_ods_trips_devid ON ods.trips_raw(devid);

DROP INDEX IF EXISTS idx_ods_trips_data_date;
CREATE INDEX idx_ods_trips_data_date ON ods.trips_raw(data_date);

DROP INDEX IF EXISTS idx_ods_trips_file_name;
CREATE INDEX idx_ods_trips_file_name ON ods.trips_raw(file_name);
