"""
ETL主入口
执行完整的数据提纯加工流程
"""
import sys
import os
import argparse
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run_ods():
    """运行ODS层ETL"""
    from ods.ods_loader import setup_ods_layer
    print("\n" + "=" * 60)
    print("Phase 2: ODS层构建")
    print("=" * 60)
    return setup_ods_layer()


def run_dw():
    """运行DW层ETL"""
    from dw.dwd_loader import load_dw_layer, verify_dw_layer
    print("\n" + "=" * 60)
    print("Phase 3: DW层构建")
    print("=" * 60)
    if load_dw_layer():
        verify_dw_layer()
        return True
    return False


def run_tdm():
    """运行TDM层ETL"""
    from tdm.vehicle_tag import build_vehicle_profile, create_tdm_tables
    from tdm.trip_tag import build_trip_label
    from tdm.grid_feature import build_grid_feature, build_grid_flow

    print("\n" + "=" * 60)
    print("Phase 4: TDM层构建")
    print("=" * 60)

    # 创建TDM层表结构
    create_tdm_tables()

    # 车辆画像
    if not build_vehicle_profile():
        return False

    # 行程标签
    if not build_trip_label():
        return False

    # 网格特征
    if not build_grid_feature():
        return False

    # 网格流量
    if not build_grid_flow():
        return False

    return True


def run_ads():
    """运行ADS层ETL"""
    from ads.traffic_index import build_traffic_index, create_ads_tables, build_travel_time_stats
    from ads.hotspot_analysis import build_hotspot_analysis
    from ads.daily_report import build_daily_report, build_vehicle_ranking

    print("\n" + "=" * 60)
    print("Phase 5: ADS层构建")
    print("=" * 60)

    # 创建ADS层表结构
    create_ads_tables()

    # 交通拥堵指数
    if not build_traffic_index():
        return False

    # 出行时间统计
    if not build_travel_time_stats():
        return False

    # 热点分析
    if not build_hotspot_analysis():
        return False

    # 日报表
    if not build_daily_report():
        return False

    # 车辆排行榜
    if not build_vehicle_ranking():
        return False

    return True


def run_all():
    """运行完整ETL流程"""
    start_time = datetime.now()

    print("=" * 60)
    print("出租车轨迹数据提纯加工流程")
    print(f"开始时间: {start_time}")
    print("=" * 60)

    # Phase 2: ODS层
    if not run_ods():
        print("ODS层构建失败")
        return False

    # Phase 3: DW层
    if not run_dw():
        print("DW层构建失败")
        return False

    # Phase 4: TDM层
    if not run_tdm():
        print("TDM层构建失败")
        return False

    # Phase 5: ADS层
    if not run_ads():
        print("ADS层构建失败")
        return False

    end_time = datetime.now()
    duration = end_time - start_time

    print("\n" + "=" * 60)
    print("全部ETL流程完成!")
    print(f"开始时间: {start_time}")
    print(f"结束时间: {end_time}")
    print(f"总耗时: {duration}")
    print("=" * 60)

    return True


def main():
    parser = argparse.ArgumentParser(description='出租车轨迹数据ETL')
    parser.add_argument('--phase', '-p',
                        choices=['ods', 'dw', 'tdm', 'ads', 'all'],
                        default='all',
                        help='执行的阶段 (default: all)')
    parser.add_argument('--verify', '-v',
                        action='store_true',
                        help='仅验证，不执行ETL')

    args = parser.parse_args()

    if args.verify:
        # 仅验证模式
        from utils.db import get_table_count, get_schema
        print("\n数据量统计:")
        tables = [
            ('ods', 'trips_raw'),
            ('dw', 'trip_detail'),
            ('dw', 'trip_point'),
            ('tdm', 'vehicle_profile'),
            ('tdm', 'trip_label'),
            ('tdm', 'grid_feature'),
            ('ads', 'traffic_index'),
            ('ads', 'hotspot_analysis'),
            ('ads', 'daily_report'),
        ]
        for schema, table in tables:
            full_table = f"{schema}.{table}"
            try:
                count = get_table_count(full_table)
                print(f"  {full_table}: {count:,}")
            except:
                print(f"  {full_table}: 不存在")
        return

    # 执行ETL
    if args.phase == 'all':
        run_all()
    elif args.phase == 'ods':
        run_ods()
    elif args.phase == 'dw':
        run_dw()
    elif args.phase == 'tdm':
        run_tdm()
    elif args.phase == 'ads':
        run_ads()


if __name__ == "__main__":
    main()
