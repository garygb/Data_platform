"""
DW Layer Loader
Process ODS data and load into DW layer
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.db import get_connection, execute_sql, execute_many, execute_script, get_table_count
from utils.parser import parse_julia_array
from config.settings import TRIP_THRESHOLDS, BATCH_SIZE
from datetime import datetime
from tqdm import tqdm
import numpy as np
import psycopg2
from psycopg2.extensions import adapt
from pathlib import Path


def create_dw_tables():
    """Create DW layer tables"""
    sql_path = Path(__file__).parent.parent.parent / 'sql' / 'create_dw_tables.sql'

    with open(sql_path, 'r', encoding='utf-8') as f:
        sql_script = f.read()

    print("Creating DW layer tables...")
    execute_script(sql_script)
    print("DW layer tables created")


def calculate_distance(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Calculate distance between two points in meters"""
    dx = (lon2 - lon1) * 78000
    dy = (lat2 - lat1) * 111000
    return np.sqrt(dx**2 + dy**2)


def calculate_trip_distance(lons: list, lats: list) -> float:
    """Calculate total trip distance in meters"""
    if len(lons) < 2:
        return 0.0
    total = 0.0
    for i in range(1, len(lons)):
        total += calculate_distance(lons[i-1], lats[i-1], lons[i], lats[i])
    return total


def is_valid_trip(duration: int, distance: float, point_count: int) -> tuple:
    """Check if trip is valid and return (is_valid, quality_score)"""
    if duration < TRIP_THRESHOLDS['min_duration']:
        return False, 0.0
    if duration > TRIP_THRESHOLDS['max_duration']:
        return False, 0.0
    if point_count < TRIP_THRESHOLDS['min_points']:
        return False, 0.0
    if distance <= 0 or distance > TRIP_THRESHOLDS['max_distance']:
        return False, 0.0

    avg_speed = distance / duration if duration > 0 else 0
    if avg_speed > TRIP_THRESHOLDS['max_speed']:
        return False, 0.0

    quality_score = 1.0
    expected_points = duration / 60
    if point_count > 0 and expected_points > 0:
        density_score = min(point_count / expected_points, 1.0)
        quality_score *= 0.5 + 0.5 * density_score

    return True, float(round(quality_score, 2))


def process_trip_batch(trips_data: list) -> tuple:
    """Process a batch of trip data"""
    trip_details = []
    trip_points = []

    for row in trips_data:
        ods_id, lon_str, lat_str, tms_str, devid_str, roads_str, time_str, frac_str, route_str, heading_str, data_date = row

        lons = parse_julia_array(lon_str)
        lats = parse_julia_array(lat_str)
        tms = parse_julia_array(tms_str)
        roads = parse_julia_array(roads_str)
        fracs = parse_julia_array(frac_str)
        headings = parse_julia_array(heading_str)

        if not lons or not lats or not tms:
            continue

        try:
            devid = int(float(devid_str))
        except:
            devid = 0

        point_count = len(lons)
        start_time = datetime.fromtimestamp(tms[0])
        end_time = datetime.fromtimestamp(tms[-1])
        duration = int(tms[-1] - tms[0])
        distance = calculate_trip_distance(lons, lats)
        is_valid, quality_score = is_valid_trip(duration, distance, point_count)

        road_ids_str = '{' + ','.join(str(int(r)) for r in roads) + '}' if roads else None

        trip_detail = (
            ods_id, devid, data_date, start_time, end_time,
            duration, float(round(distance, 2)), point_count,
            float(lons[0]), float(lats[0]), float(lons[-1]), float(lats[-1]),
            len(roads) if roads else 0, road_ids_str,
            is_valid, quality_score
        )
        trip_details.append(trip_detail)

        for i in range(point_count):
            record_time = datetime.fromtimestamp(tms[i])
            road_id = roads[i] if roads and i < len(roads) else None
            frac = fracs[i] if fracs and i < len(fracs) else None
            heading = headings[i] if headings and i < len(headings) else None

            trip_points.append((
                ods_id, i + 1, float(lons[i]), float(lats[i]),
                record_time, road_id,
                round(float(frac), 5) if frac else None, heading
            ))

    return trip_details, trip_points


def load_dwd_trip_detail():
    """Load trip detail table"""
    print("\nLoading dw.trip_detail...")

    total = get_table_count('ods.trips_raw')
    print(f"  Total records to process: {total:,}")

    offset = 0
    processed = 0
    batch_count = 0

    insert_sql = """
        INSERT INTO dw.trip_detail (
            ods_id, devid, data_date, trip_start_time, trip_end_time,
            trip_duration, trip_distance, point_count,
            start_lon, start_lat, end_lon, end_lat,
            road_count, road_ids, is_valid, quality_score
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::INTEGER[], %s, %s)
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            while offset < total:
                fetch_sql = f"""
                    SELECT id, lon, lat, tms, devid, roads, time, frac, route, route_heading, data_date
                    FROM ods.trips_raw
                    ORDER BY id
                    LIMIT {BATCH_SIZE} OFFSET {offset}
                """
                cur.execute(fetch_sql)
                batch_data = cur.fetchall()

                if not batch_data:
                    break

                trip_details, _ = process_trip_batch(batch_data)

                if trip_details:
                    from psycopg2.extras import execute_batch
                    execute_batch(cur, insert_sql, trip_details, page_size=1000)

                conn.commit()
                processed += len(batch_data)
                batch_count += 1
                offset += BATCH_SIZE

                if batch_count % 10 == 0:
                    print(f"  Processed: {processed:,} / {total:,} ({processed*100//total}%)")

    print(f"  dw.trip_detail loaded: {processed:,} records")


def load_dwd_trip_point():
    """Load trip point table"""
    print("\nLoading dw.trip_point...")

    execute_sql("TRUNCATE TABLE dw.trip_point RESTART IDENTITY", fetch=False)

    total = get_table_count('ods.trips_raw')
    print(f"  Total records to process: {total:,}")

    offset = 0
    processed = 0
    point_count = 0

    point_insert_sql = """
        INSERT INTO dw.trip_point (trip_id, seq_no, lon, lat, record_time, road_id, frac, heading)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """

    trip_map_sql = "SELECT trip_id, ods_id FROM dw.trip_detail WHERE is_valid = TRUE"
    trip_map = {row[1]: row[0] for row in execute_sql(trip_map_sql)}
    print(f"  Valid trips: {len(trip_map):,}")

    with get_connection() as conn:
        with conn.cursor() as cur:
            while offset < total:
                fetch_sql = f"""
                    SELECT id, lon, lat, tms, roads, frac, route_heading
                    FROM ods.trips_raw
                    ORDER BY id
                    LIMIT {BATCH_SIZE} OFFSET {offset}
                """
                cur.execute(fetch_sql)
                batch_data = cur.fetchall()

                if not batch_data:
                    break

                points_batch = []

                for row in batch_data:
                    ods_id = row[0]
                    if ods_id not in trip_map:
                        continue

                    trip_id = trip_map[ods_id]
                    lons = parse_julia_array(row[1])
                    lats = parse_julia_array(row[2])
                    tms = parse_julia_array(row[3])
                    roads = parse_julia_array(row[4])
                    fracs = parse_julia_array(row[5])
                    headings = parse_julia_array(row[6])

                    if not lons:
                        continue

                    for i in range(len(lons)):
                        record_time = datetime.fromtimestamp(tms[i])
                        road_id = int(roads[i]) if roads and i < len(roads) else None
                        frac = round(float(fracs[i]), 5) if fracs and i < len(fracs) else None
                        heading = headings[i] if headings and i < len(headings) else None

                        points_batch.append((
                            trip_id, i + 1, float(lons[i]), float(lats[i]),
                            record_time, road_id, frac, heading
                        ))

                if points_batch:
                    from psycopg2.extras import execute_batch
                    execute_batch(cur, point_insert_sql, points_batch, page_size=1000)
                    point_count += len(points_batch)

                conn.commit()
                processed += len(batch_data)
                offset += BATCH_SIZE

                if processed % 50000 == 0:
                    print(f"  Processed: {processed:,} trips, {point_count:,} points")

    print(f"  dw.trip_point loaded: {point_count:,} records")


def load_dwd_road_flow_hourly():
    """Load road flow hourly summary"""
    print("\nLoading dw.road_flow_hourly...")

    execute_sql("TRUNCATE TABLE dw.road_flow_hourly RESTART IDENTITY", fetch=False)

    insert_sql = """
        INSERT INTO dw.road_flow_hourly (road_id, data_date, hour_no, trip_count, vehicle_count, avg_speed, avg_duration, total_distance)
        SELECT
            dp.road_id,
            dt.data_date,
            EXTRACT(HOUR FROM dp.record_time)::int as hour_no,
            COUNT(DISTINCT dt.trip_id) as trip_count,
            COUNT(DISTINCT dt.devid) as vehicle_count,
            CASE
                WHEN SUM(dt.trip_duration) > 0
                THEN SUM(dt.trip_distance) / SUM(dt.trip_duration)
                ELSE 0
            END as avg_speed,
            AVG(dt.trip_duration) as avg_duration,
            SUM(dt.trip_distance) as total_distance
        FROM dw.trip_point dp
        JOIN dw.trip_detail dt ON dp.trip_id = dt.trip_id
        WHERE dt.is_valid = TRUE AND dp.road_id IS NOT NULL
        GROUP BY dp.road_id, dt.data_date, EXTRACT(HOUR FROM dp.record_time)
    """

    execute_sql(insert_sql, fetch=False)

    count = get_table_count('dw.road_flow_hourly')
    print(f"  dw.road_flow_hourly loaded: {count:,} records")


def load_dwd_vehicle_daily():
    """Load vehicle daily summary"""
    print("\nLoading dw.vehicle_daily...")

    execute_sql("TRUNCATE TABLE dw.vehicle_daily RESTART IDENTITY", fetch=False)

    insert_sql = """
        INSERT INTO dw.vehicle_daily (
            devid, data_date, trip_count, total_distance, total_duration, active_hours,
            morning_peak_trips, evening_peak_trips, night_trips
        )
        SELECT
            devid,
            data_date,
            COUNT(*) as trip_count,
            SUM(trip_distance) as total_distance,
            SUM(trip_duration) as total_duration,
            COUNT(DISTINCT EXTRACT(HOUR FROM trip_start_time)) as active_hours,
            SUM(CASE WHEN EXTRACT(HOUR FROM trip_start_time) BETWEEN 7 AND 8 THEN 1 ELSE 0 END) as morning_peak_trips,
            SUM(CASE WHEN EXTRACT(HOUR FROM trip_start_time) BETWEEN 17 AND 18 THEN 1 ELSE 0 END) as evening_peak_trips,
            SUM(CASE WHEN EXTRACT(HOUR FROM trip_start_time) >= 22 OR EXTRACT(HOUR FROM trip_start_time) < 6 THEN 1 ELSE 0 END) as night_trips
        FROM dw.trip_detail
        WHERE is_valid = TRUE
        GROUP BY devid, data_date
    """

    execute_sql(insert_sql, fetch=False)

    count = get_table_count('dw.vehicle_daily')
    print(f"  dw.vehicle_daily loaded: {count:,} records")


def load_dw_layer():
    """Load all DW layer data"""
    print("=" * 60)
    print("Loading DW Layer...")
    print("=" * 60)

    try:
        create_dw_tables()
        load_dwd_trip_detail()
        load_dwd_trip_point()
        load_dwd_road_flow_hourly()
        load_dwd_vehicle_daily()

        print("\nDW Layer loaded successfully!")
        return True

    except Exception as e:
        print(f"DW Layer loading failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def verify_dw_layer():
    """Verify DW layer data"""
    print("\nVerifying DW layer...")

    tables = [
        ('dw', 'trip_detail'),
        ('dw', 'trip_point'),
        ('dw', 'road_flow_hourly'),
        ('dw', 'vehicle_daily')
    ]

    for schema, table in tables:
        count = get_table_count(f'{schema}.{table}')
        print(f"  {schema}.{table}: {count:,} records")

    sql = """
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN is_valid THEN 1 ELSE 0 END) as valid,
            ROUND(AVG(quality_score)::numeric, 3) as avg_quality
        FROM dw.trip_detail
    """
    result = execute_sql(sql)[0]
    print(f"\n  Trip data quality:")
    print(f"    Total: {result[0]:,}")
    print(f"    Valid: {result[1]:,} ({result[1]*100//result[0]}%)")
    print(f"    Avg quality score: {result[2]}")

    return True


def repair_trip_point(start_trip_id: int = 740000):
    """Repair trip_point by loading points for trips with trip_id > start_trip_id"""
    print(f"\nRepairing dw.trip_point (trip_id > {start_trip_id:,})...")

    trip_map_sql = f"SELECT trip_id, ods_id FROM dw.trip_detail WHERE is_valid = TRUE AND trip_id > {start_trip_id}"
    trip_map = {row[1]: row[0] for row in execute_sql(trip_map_sql)}
    print(f"  Trips to repair: {len(trip_map):,}")

    if not trip_map:
        print("  No missing trips found, nothing to repair.")
        return

    point_insert_sql = """
        INSERT INTO dw.trip_point (trip_id, seq_no, lon, lat, record_time, road_id, frac, heading)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """

    total = get_table_count('ods.trips_raw')
    offset = 0
    processed = 0
    point_count = 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            while offset < total:
                fetch_sql = f"""
                    SELECT id, lon, lat, tms, roads, frac, route_heading
                    FROM ods.trips_raw
                    ORDER BY id
                    LIMIT {BATCH_SIZE} OFFSET {offset}
                """
                cur.execute(fetch_sql)
                batch_data = cur.fetchall()

                if not batch_data:
                    break

                points_batch = []

                for row in batch_data:
                    ods_id = row[0]
                    if ods_id not in trip_map:
                        continue

                    trip_id = trip_map[ods_id]
                    lons = parse_julia_array(row[1])
                    lats = parse_julia_array(row[2])
                    tms = parse_julia_array(row[3])
                    roads = parse_julia_array(row[4])
                    fracs = parse_julia_array(row[5])
                    headings = parse_julia_array(row[6])

                    if not lons:
                        continue

                    for i in range(len(lons)):
                        record_time = datetime.fromtimestamp(tms[i])
                        road_id = int(roads[i]) if roads and i < len(roads) else None
                        frac = round(float(fracs[i]), 5) if fracs and i < len(fracs) else None
                        heading = headings[i] if headings and i < len(headings) else None

                        points_batch.append((
                            trip_id, i + 1, float(lons[i]), float(lats[i]),
                            record_time, road_id, frac, heading
                        ))

                if points_batch:
                    from psycopg2.extras import execute_batch
                    execute_batch(cur, point_insert_sql, points_batch, page_size=1000)
                    point_count += len(points_batch)

                conn.commit()
                processed += len(batch_data)
                offset += BATCH_SIZE

                if processed % 50000 == 0:
                    print(f"  Processed: {processed:,} trips, {point_count:,} points inserted")

    print(f"  Repair complete: {point_count:,} points inserted for {len(trip_map):,} trips")

    missing = execute_sql("""
        SELECT COUNT(*) FROM dw.trip_detail dt
        LEFT JOIN (SELECT trip_id, COUNT(*) AS cnt FROM dw.trip_point GROUP BY trip_id) tp ON dt.trip_id = tp.trip_id
        WHERE dt.is_valid = TRUE AND (tp.cnt IS NULL OR tp.cnt < dt.point_count)
    """)[0][0]
    print(f"  Remaining missing trips: {missing:,}")


if __name__ == "__main__":
    repair_trip_point(740000)
