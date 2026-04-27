-- ADS Layer Tables
-- Schema: ads

-- ============================================
-- ads_traffic_index
-- ============================================
DROP TABLE IF EXISTS ads.traffic_index CASCADE;

CREATE TABLE ads.traffic_index (
    index_id BIGSERIAL PRIMARY KEY,
    data_date DATE NOT NULL,
    hour_no INT NOT NULL,
    grid_id INT,

    congestion_index DECIMAL(4,2),
    congestion_level VARCHAR(20),
    avg_speed DECIMAL(6,2),
    free_flow_ratio DECIMAL(4,3),

    trip_count INT DEFAULT 0,
    vehicle_count INT DEFAULT 0,

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(data_date, hour_no, grid_id)
);

DROP INDEX IF EXISTS idx_ads_traffic_date;
CREATE INDEX idx_ads_traffic_date ON ads.traffic_index(data_date);

-- ============================================
-- ads_travel_time_stats
-- ============================================
DROP TABLE IF EXISTS ads.travel_time_stats CASCADE;

CREATE TABLE ads.travel_time_stats (
    stats_id BIGSERIAL PRIMARY KEY,
    data_date DATE NOT NULL,
    hour_no INT NOT NULL,
    road_id INT NOT NULL,

    avg_travel_time DECIMAL(10,2),
    min_travel_time DECIMAL(10,2),
    max_travel_time DECIMAL(10,2),
    std_travel_time DECIMAL(10,2),

    sample_count INT DEFAULT 0,

    predicted_time DECIMAL(10,2),
    prediction_error DECIMAL(10,2),

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(data_date, hour_no, road_id)
);

DROP INDEX IF EXISTS idx_ads_tt_stats_road;
CREATE INDEX idx_ads_tt_stats_road ON ads.travel_time_stats(road_id, data_date);

-- ============================================
-- ads_hotspot_analysis
-- ============================================
DROP TABLE IF EXISTS ads.hotspot_analysis CASCADE;

CREATE TABLE ads.hotspot_analysis (
    hotspot_id BIGSERIAL PRIMARY KEY,
    grid_id INT NOT NULL,
    data_date DATE NOT NULL,

    pickup_count INT DEFAULT 0,
    dropoff_count INT DEFAULT 0,
    total_visits INT DEFAULT 0,
    unique_vehicles INT DEFAULT 0,

    morning_pickup INT DEFAULT 0,
    evening_pickup INT DEFAULT 0,
    night_pickup INT DEFAULT 0,

    pickup_rank INT,
    dropoff_rank INT,

    hotspot_type VARCHAR(30),

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(grid_id, data_date)
);

DROP INDEX IF EXISTS idx_ads_hotspot_grid;
CREATE INDEX idx_ads_hotspot_grid ON ads.hotspot_analysis(grid_id);

-- ============================================
-- ads_daily_report
-- ============================================
DROP TABLE IF EXISTS ads.daily_report CASCADE;

CREATE TABLE ads.daily_report (
    report_id BIGSERIAL PRIMARY KEY,
    data_date DATE NOT NULL UNIQUE,

    total_trips INT,
    total_vehicles INT,
    total_distance DECIMAL(16,2),
    total_duration BIGINT,

    avg_trips_per_vehicle DECIMAL(6,2),
    avg_distance_per_trip DECIMAL(10,2),
    avg_duration_per_trip INT,
    avg_speed DECIMAL(6,2),

    morning_peak_trips INT,
    evening_peak_trips INT,
    night_trips INT,

    active_grids INT,
    valid_trip_ratio DECIMAL(4,3),
    avg_quality_score DECIMAL(3,2),

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================
-- ads_vehicle_ranking
-- ============================================
DROP TABLE IF EXISTS ads.vehicle_ranking CASCADE;

CREATE TABLE ads.vehicle_ranking (
    rank_id BIGSERIAL PRIMARY KEY,
    data_date DATE NOT NULL,
    devid BIGINT NOT NULL,

    trip_count INT DEFAULT 0,
    total_distance DECIMAL(12,2),
    total_duration INT DEFAULT 0,

    trip_rank INT,
    distance_rank INT,
    overall_rank INT,

    etl_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(data_date, devid)
);

DROP INDEX IF EXISTS idx_ads_ranking_date;
CREATE INDEX idx_ads_ranking_date ON ads.vehicle_ranking(data_date);
