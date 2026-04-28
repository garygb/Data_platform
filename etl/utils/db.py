"""
数据库工具模块
"""
import psycopg2
from psycopg2.extras import execute_batch
from contextlib import contextmanager
from typing import List, Tuple, Optional, Any
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.settings import DB_CONFIG, SCHEMA_CONFIG


@contextmanager
def get_connection():
    """获取数据库连接的上下文管理器"""
    config = {**DB_CONFIG, 'connect_timeout': 30}
    conn = psycopg2.connect(**config)
    conn.autocommit = False
    try:
        yield conn
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


def get_schema(layer: str) -> str:
    """获取指定层的schema名称"""
    return SCHEMA_CONFIG.get(layer, 'public')


def create_schema(schema_name: str) -> None:
    """创建schema（如果不存在）"""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f"CREATE SCHEMA IF NOT EXISTS {schema_name}")
        conn.commit()


def create_all_schemas() -> None:
    """创建所有层的schema"""
    for layer, schema_name in SCHEMA_CONFIG.items():
        create_schema(schema_name)
    print(f"Created schemas: {list(SCHEMA_CONFIG.values())}")


def execute_sql(sql: str, params: Optional[Tuple] = None, fetch: bool = True) -> Optional[List[Tuple]]:
    """
    执行单条SQL语句

    Args:
        sql: SQL语句
        params: 参数元组
        fetch: 是否返回结果

    Returns:
        查询结果列表或None
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            if fetch:
                return cur.fetchall()
            conn.commit()
            return None


def execute_many(sql: str, params_list: List[Tuple], batch_size: int = 1000) -> int:
    """
    批量执行SQL语句

    Args:
        sql: SQL语句
        params_list: 参数列表
        batch_size: 批次大小

    Returns:
        影响的行数
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            execute_batch(cur, sql, params_list, page_size=batch_size)
            conn.commit()
            return cur.rowcount


def execute_script(sql_script: str) -> None:
    """
    执行SQL脚本（多条语句）

    Args:
        sql_script: SQL脚本内容
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql_script)
        conn.commit()


def query_dataframe(sql: str, params: Optional[Tuple] = None) -> 'pd.DataFrame':
    """
    查询结果返回为DataFrame

    Args:
        sql: SQL语句
        params: 参数元组

    Returns:
        pandas DataFrame
    """
    import pandas as pd
    with get_connection() as conn:
        return pd.read_sql_query(sql, conn, params=params)


def get_table_count(table_name: str, where_clause: str = "") -> int:
    """
    获取表记录数

    Args:
        table_name: 表名（可包含schema，如 ods.trips_raw）
        where_clause: WHERE条件

    Returns:
        记录数
    """
    sql = f"SELECT COUNT(*) FROM {table_name}"
    if where_clause:
        sql += f" WHERE {where_clause}"
    result = execute_sql(sql)
    return result[0][0] if result else 0


def table_exists(table_name: str, schema: str = 'public') -> bool:
    """
    检查表是否存在

    Args:
        table_name: 表名
        schema: schema名称

    Returns:
        是否存在
    """
    sql = """
        SELECT EXISTS (
            SELECT FROM information_schema.tables
            WHERE table_schema = %s AND table_name = %s
        )
    """
    result = execute_sql(sql, (schema, table_name))
    return result[0][0] if result else False


def truncate_table(table_name: str) -> None:
    """
    清空表数据

    Args:
        table_name: 表名（可包含schema）
    """
    execute_sql(f"TRUNCATE TABLE {table_name} RESTART IDENTITY", fetch=False)


def get_column_names(table_name: str, schema: str = 'public') -> List[str]:
    """
    获取表的列名列表

    Args:
        table_name: 表名
        schema: schema名称

    Returns:
        列名列表
    """
    sql = """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s
        ORDER BY ordinal_position
    """
    result = execute_sql(sql, (schema, table_name))
    return [row[0] for row in result] if result else []
