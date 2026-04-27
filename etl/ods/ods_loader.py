"""
ODS层加载器
从public.trips读取数据，写入到ods schema
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.db import (
    execute_sql, execute_script, get_table_count,
    create_schema, get_schema
)
from config.settings import BATCH_SIZE
from pathlib import Path


def setup_ods_schema():
    """创建ODS表结构（schema已存在）"""
    sql_path = Path(__file__).parent.parent.parent / 'sql' / 'create_ods_tables.sql'

    with open(sql_path, 'r', encoding='utf-8') as f:
        sql_script = f.read()

    print("=" * 60)
    print("创建ODS层表结构...")
    print("=" * 60)

    try:
        # 执行建表脚本（schema已由管理员创建）
        execute_script(sql_script)
        print("ODS层表创建完成")
        return True
    except Exception as e:
        print(f"ODS层表创建失败: {e}")
        return False


def load_data_to_ods():
    """
    从public.trips读取数据，写入ods.trips_raw
    """
    print("\n从public.trips读取数据...")

    # 获取源数据总量
    source_count = get_table_count('trips')
    print(f"  public.trips表记录数: {source_count:,}")

    if source_count == 0:
        print("  源表无数据")
        return False

    # 使用INSERT...SELECT方式直接在数据库内迁移（更快）
    print("\n开始数据迁移...")

    migrate_sql = """
        INSERT INTO ods.trips_raw (file_name, lon, lat, tms, devid, roads, time, frac, route, route_heading, route_geom, data_date)
        SELECT
            file_name,
            lon, lat, tms, devid,
            roads, time, frac, route, route_heading, route_geom,
            CASE
                WHEN file_name = 'trips_150103.jld2' THEN '2015-01-03'::DATE
                WHEN file_name = 'trips_150104.jld2' THEN '2015-01-04'::DATE
                WHEN file_name = 'trips_150105.jld2' THEN '2015-01-05'::DATE
                WHEN file_name = 'trips_150106.jld2' THEN '2015-01-06'::DATE
                WHEN file_name = 'trips_150107.jld2' THEN '2015-01-07'::DATE
                ELSE NULL
            END as data_date
        FROM trips
    """

    try:
        execute_sql(migrate_sql, fetch=False)
        print(f"数据迁移完成")
        return True
    except Exception as e:
        print(f"数据迁移失败: {e}")
        return False


def verify_ods_layer():
    """验证ODS层数据"""
    print("\n验证ODS层数据...")

    # 检查记录数
    total = get_table_count('ods.trips_raw')
    print(f"  总记录数: {total:,}")

    if total == 0:
        print("  警告: ODS层无数据")
        return False

    # 检查日期分布
    sql = """
        SELECT data_date, COUNT(*) as cnt
        FROM ods.trips_raw
        GROUP BY data_date
        ORDER BY data_date
    """
    result = execute_sql(sql)
    print("\n  日期分布:")
    for row in result:
        print(f"    {row[0]}: {row[1]:,} 条")

    # 检查设备数
    sql = "SELECT COUNT(DISTINCT devid) FROM ods.trips_raw"
    result = execute_sql(sql)
    print(f"\n  设备数: {result[0][0]:,}")

    # 检查文件分布
    sql = """
        SELECT file_name, COUNT(*) as cnt
        FROM ods.trips_raw
        GROUP BY file_name
        ORDER BY file_name
    """
    result = execute_sql(sql)
    print("\n  文件分布:")
    for row in result:
        print(f"    {row[0]}: {row[1]:,} 条")

    return True


def setup_ods_layer():
    """
    设置ODS层完整流程：
    1. 创建schema和表结构
    2. 从public.trips读取数据写入ods.trips_raw
    3. 验证数据
    """
    print("=" * 60)
    print("ODS层数据加载流程")
    print("=" * 60)
    print(f"数据库: 124.222.116.142:5432/traffic_db")
    print(f"Schema: ods")
    print("=" * 60)

    # 1. 创建schema和表结构
    if not setup_ods_schema():
        return False

    # 2. 清空并加载数据
    print("\n清空ods.trips_raw表...")
    execute_sql("TRUNCATE TABLE ods.trips_raw RESTART IDENTITY", fetch=False)

    if not load_data_to_ods():
        return False

    # 3. 验证数据
    if not verify_ods_layer():
        return False

    print("\n" + "=" * 60)
    print("ODS层数据加载完成!")
    print("=" * 60)
    return True


if __name__ == "__main__":
    setup_ods_layer()
