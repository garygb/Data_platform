-- DW Layer Tables
-- Schema: dw

-- Ensure PostGIS extension
CREATE EXTENSION IF NOT EXISTS postgis;

-- ============================================
-- dwd_trip_detail
-- ============================================
DROP TABLE IF EXISTS dw.trip_detail CASCADE;

CREATE TABLE dw.trip_detail (
    trip_id BIGSERIAL PRIMARY KEY,
    ods_id BIGINT NOT NULL,
    devid BIGINT NOT NULL,
    data_date DATE NOT NULL,

    trip_start_time TIMESTAMP NOT NULL,
    trip_end_time TIMESTAMP NOT NULL,
    trip_duration INT NOT NULL,
    trip_distance DECIMAL(10,2),
    point_count INT NOT NULL,

    start_lon DECIMAL(10,6),
    start_lat DECIMAL(10,6),
    end_lon DECIMAL(10,6),
    end_lat DECIMAL(10,6),

    road_count INT,
    road_ids INTEGER[],

    is_valid BOOLEAN DEFAULT TRUE,
    quality_score DECIMAL(3,2),

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP INDEX IF EXISTS idx_dw_trip_ods_id;
CREATE INDEX idx_dw_trip_ods_id ON dw.trip_detail(ods_id);

DROP INDEX IF EXISTS idx_dw_trip_devid;
CREATE INDEX idx_dw_trip_devid ON dw.trip_detail(devid);

DROP INDEX IF EXISTS idx_dw_trip_date;
CREATE INDEX idx_dw_trip_date ON dw.trip_detail(data_date);

DROP INDEX IF EXISTS idx_dw_trip_start_time;
CREATE INDEX idx_dw_trip_start_time ON dw.trip_detail(trip_start_time);

-- ============================================
-- dwd_trip_point
-- ============================================
DROP TABLE IF EXISTS dw.trip_point CASCADE;

CREATE TABLE dw.trip_point (
    point_id BIGSERIAL PRIMARY KEY,
    trip_id BIGINT NOT NULL,
    seq_no INT NOT NULL,

    lon DECIMAL(10,6) NOT NULL,
    lat DECIMAL(10,6) NOT NULL,
    geom GEOMETRY(Point, 4326),

    record_time TIMESTAMP NOT NULL,

    road_id INT,
    frac DECIMAL(8,5),
    heading VARCHAR(20),

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP INDEX IF EXISTS idx_dw_point_trip_id;
CREATE INDEX idx_dw_point_trip_id ON dw.trip_point(trip_id);

DROP INDEX IF EXISTS idx_dw_point_road_id;
CREATE INDEX idx_dw_point_road_id ON dw.trip_point(road_id);

DROP INDEX IF EXISTS idx_dw_point_geom;
CREATE INDEX idx_dw_point_geom ON dw.trip_point USING GIST(geom);

-- ============================================
-- dwd_road_flow_hourly
-- ============================================
DROP TABLE IF EXISTS dw.road_flow_hourly CASCADE;

CREATE TABLE dw.road_flow_hourly (
    flow_id BIGSERIAL PRIMARY KEY,
    road_id INT NOT NULL,
    data_date DATE NOT NULL,
    hour_no INT NOT NULL,

    trip_count INT DEFAULT 0,
    vehicle_count INT DEFAULT 0,
    avg_speed DECIMAL(6,2),
    avg_duration DECIMAL(10,2),
    total_distance DECIMAL(14,2),

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(road_id, data_date, hour_no)
);

DROP INDEX IF EXISTS idx_dw_flow_road;
CREATE INDEX idx_dw_flow_road ON dw.road_flow_hourly(road_id, data_date);

-- ============================================
-- dwd_vehicle_daily
-- ============================================
DROP TABLE IF EXISTS dw.vehicle_daily CASCADE;

CREATE TABLE dw.vehicle_daily (
    record_id BIGSERIAL PRIMARY KEY,
    devid BIGINT NOT NULL,
    data_date DATE NOT NULL,

    trip_count INT DEFAULT 0,
    total_distance DECIMAL(12,2),
    total_duration INT DEFAULT 0,
    active_hours DECIMAL(6,2),

    morning_peak_trips INT DEFAULT 0,
    evening_peak_trips INT DEFAULT 0,
    night_trips INT DEFAULT 0,

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(devid, data_date)
);

DROP INDEX IF EXISTS idx_dw_vehicle_devid;
CREATE INDEX idx_dw_vehicle_devid ON dw.vehicle_daily(devid);
