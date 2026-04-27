-- TDM Layer Tables
-- Schema: tdm

-- ============================================
-- tdm_vehicle_profile
-- ============================================
DROP TABLE IF EXISTS tdm.vehicle_profile CASCADE;

CREATE TABLE tdm.vehicle_profile (
    profile_id BIGSERIAL PRIMARY KEY,
    devid BIGINT NOT NULL UNIQUE,
    data_date DATE NOT NULL,

    total_trips INT DEFAULT 0,
    total_distance DECIMAL(14,2),
    total_duration INT DEFAULT 0,
    avg_trip_distance DECIMAL(10,2),
    avg_trip_duration INT DEFAULT 0,
    active_days INT DEFAULT 0,

    morning_peak_ratio DECIMAL(4,3),
    evening_peak_ratio DECIMAL(4,3),
    night_ratio DECIMAL(4,3),

    main_grid_id INT,
    hotspot_count INT DEFAULT 0,
    coverage_grids INT DEFAULT 0,

    service_score DECIMAL(3,2),
    activity_level VARCHAR(20),
    reliability_score DECIMAL(3,2),

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP INDEX IF EXISTS idx_tdm_vehicle_devid;
CREATE INDEX idx_tdm_vehicle_devid ON tdm.vehicle_profile(devid);

-- ============================================
-- tdm_trip_label
-- ============================================
DROP TABLE IF EXISTS tdm.trip_label CASCADE;

CREATE TABLE tdm.trip_label (
    label_id BIGSERIAL PRIMARY KEY,
    trip_id BIGINT NOT NULL,

    trip_type VARCHAR(30),
    time_period VARCHAR(20),
    distance_level VARCHAR(20),

    start_grid_id INT,
    end_grid_id INT,
    start_region VARCHAR(50),
    end_region VARCHAR(50),
    cross_region BOOLEAN DEFAULT FALSE,

    road_count INT DEFAULT 0,
    complexity_level VARCHAR(20),

    is_round_trip BOOLEAN DEFAULT FALSE,
    speed_pattern VARCHAR(20),

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP INDEX IF EXISTS idx_tdm_trip_trip_id;
CREATE INDEX idx_tdm_trip_trip_id ON tdm.trip_label(trip_id);

-- ============================================
-- tdm_grid_feature
-- ============================================
DROP TABLE IF EXISTS tdm.grid_feature CASCADE;

CREATE TABLE tdm.grid_feature (
    grid_id SERIAL PRIMARY KEY,
    grid_lon INT NOT NULL,
    grid_lat INT NOT NULL,
    center_lon DECIMAL(10,6) NOT NULL,
    center_lat DECIMAL(10,6) NOT NULL,
    min_lon DECIMAL(10,6) NOT NULL,
    max_lon DECIMAL(10,6) NOT NULL,
    min_lat DECIMAL(10,6) NOT NULL,
    max_lat DECIMAL(10,6) NOT NULL,
    geom GEOMETRY(Polygon, 4326),

    grid_type VARCHAR(30),
    popularity_score DECIMAL(4,3),
    avg_pickup_count INT DEFAULT 0,
    avg_dropoff_count INT DEFAULT 0,

    UNIQUE(grid_lon, grid_lat)
);

DROP INDEX IF EXISTS idx_tdm_grid_geom;
CREATE INDEX idx_tdm_grid_geom ON tdm.grid_feature USING GIST(geom);

-- ============================================
-- tdm_grid_flow
-- ============================================
DROP TABLE IF EXISTS tdm.grid_flow CASCADE;

CREATE TABLE tdm.grid_flow (
    flow_id BIGSERIAL PRIMARY KEY,
    grid_id INT NOT NULL,
    data_date DATE NOT NULL,
    hour_no INT NOT NULL,

    pickup_count INT DEFAULT 0,
    dropoff_count INT DEFAULT 0,
    pass_count INT DEFAULT 0,
    unique_vehicles INT DEFAULT 0,

    time_period VARCHAR(20),

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(grid_id, data_date, hour_no)
);

DROP INDEX IF EXISTS idx_tdm_grid_flow_grid;
CREATE INDEX idx_tdm_grid_flow_grid ON tdm.grid_flow(grid_id);
