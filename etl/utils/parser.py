"""
数据解析工具模块
用于解析Julia数组格式的字符串
"""
import re
import json
from typing import List, Union, Optional, Tuple
import numpy as np


def parse_julia_array(text: str) -> Optional[List]:
    """
    将Julia数组字符串转换为Python列表

    支持格式:
    - Float64[1.0, 2.0, 3.0]
    - Int64[1, 2, 3]
    - [1.0, 2.0, 3.0]
    - Any[1, "abc", 2.0]

    Args:
        text: Julia数组字符串

    Returns:
        Python列表或None
    """
    if not text or text.lower() == 'nothing':
        return None

    text = text.strip()

    # 处理空数组
    if text in ('[]', 'Float64[]', 'Int64[]', 'Any[]'):
        return []

    try:
        # 移除Julia类型前缀: Float64[...] -> [...]
        text = re.sub(r'^(Float64|Int64|Any|String)\[', '[', text)

        # 处理Julia科学计数法: 1.42e9 -> 1.42e9 (已兼容)
        # 处理Julia特殊格式: 1.42e+09 -> 1.42e9
        text = re.sub(r'(\d+\.?\d*)e\+0*(\d+)', r'\1e\2', text)

        # 处理Julia负科学计数法: 1.42e-09 -> 1.42e-9
        text = re.sub(r'(\d+\.?\d*)e-0*(\d+)', r'\1e-\2', text)

        # 使用JSON解析
        result = json.loads(text)
        # Convert numpy types to native Python types
        if isinstance(result, list):
            result = _convert_to_native(result)
        return result

    except json.JSONDecodeError as e:
        # 尝试更宽松的解析
        try:
            return _parse_loose(text)
        except:
            print(f"解析失败: {text[:100]}... 错误: {e}")
            return None


def _convert_to_native(lst: List) -> List:
    """Convert numpy types to native Python types"""
    result = []
    for item in lst:
        if isinstance(item, (np.integer, np.int64, np.int32)):
            result.append(int(item))
        elif isinstance(item, (np.floating, np.float64, np.float32)):
            result.append(float(item))
        elif isinstance(item, np.ndarray):
            result.append(item.tolist())
        elif isinstance(item, list):
            result.append(_convert_to_native(item))
        else:
            result.append(item)
    return result


def _parse_loose(text: str) -> List:
    """
    宽松解析模式，处理非标准JSON格式

    Args:
        text: 数组字符串

    Returns:
        解析后的列表
    """
    # 移除类型前缀
    text = re.sub(r'^(Float64|Int64|Any|String)\[', '[', text)

    # 提取方括号内容
    match = re.search(r'\[(.*)\]', text, re.DOTALL)
    if not match:
        return []

    content = match.group(1).strip()
    if not content:
        return []

    # 分割元素
    elements = []
    current = ""
    bracket_depth = 0

    for char in content:
        if char == '[':
            bracket_depth += 1
            current += char
        elif char == ']':
            bracket_depth -= 1
            current += char
        elif char == ',' and bracket_depth == 0:
            elements.append(current.strip())
            current = ""
        else:
            current += char

    if current.strip():
        elements.append(current.strip())

    # 解析每个元素
    result = []
    for elem in elements:
        elem = elem.strip()
        if not elem or elem == 'nothing':
            continue

        # 尝试解析为数字
        try:
            if '.' in elem or 'e' in elem.lower():
                result.append(float(elem))
            else:
                result.append(int(elem))
        except ValueError:
            # 作为字符串处理
            elem = elem.strip('"\'')
            result.append(elem)

    return result


def parse_julia_float_array(text: str) -> Optional[np.ndarray]:
    """
    解析为NumPy浮点数组

    Args:
        text: Julia数组字符串

    Returns:
        NumPy数组或None
    """
    result = parse_julia_array(text)
    if result is None:
        return None
    return np.array(result, dtype=np.float64)


def parse_julia_int_array(text: str) -> Optional[np.ndarray]:
    """
    解析为NumPy整数数组

    Args:
        text: Julia数组字符串

    Returns:
        NumPy数组或None
    """
    result = parse_julia_array(text)
    if result is None:
        return None
    return np.array(result, dtype=np.int64)


def parse_route_geom(geom_text: str) -> Optional[List[Tuple[float, float]]]:
    """
    解析LINESTRING几何格式

    格式: "LINESTRING (lon1 lat1, lon2 lat2, ...)"
    或: ["LINESTRING (...)", "LINESTRING (...)"]

    Args:
        geom_text: 几何字符串或数组

    Returns:
        坐标点列表 [(lon, lat), ...]
    """
    if not geom_text or geom_text.lower() == 'nothing':
        return None

    # 如果是数组格式，取第一个元素
    if geom_text.startswith('['):
        arr = parse_julia_array(geom_text)
        if arr and len(arr) > 0:
            geom_text = arr[0]
        else:
            return None

    # 提取LINESTRING内容
    match = re.search(r'LINESTRING\s*\((.*?)\)', geom_text, re.IGNORECASE)
    if not match:
        return None

    coords_str = match.group(1)
    coords = []

    # 解析坐标对
    for pair in coords_str.split(','):
        parts = pair.strip().split()
        if len(parts) >= 2:
            try:
                lon = float(parts[0])
                lat = float(parts[1])
                coords.append((lon, lat))
            except ValueError:
                continue

    return coords if coords else None


def safe_float(value, default=0.0) -> float:
    """安全转换为浮点数"""
    if value is None:
        return default
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def safe_int(value, default=0) -> int:
    """安全转换为整数"""
    if value is None:
        return default
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return default


# 测试代码
if __name__ == "__main__":
    # 测试解析
    test_cases = [
        "Float64[126.67534, 126.67195, 126.66813]",
        "Int64[13534, 8235, 6150]",
        "[1.420305259e9, 1.420305322e9]",
        "Any[\"forward\", \"backward\"]",
        "[]",
        "nothing"
    ]

    for test in test_cases:
        result = parse_julia_array(test)
        print(f"{test[:50]:50s} -> {result}")
