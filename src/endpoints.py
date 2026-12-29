# -*- coding: utf-8 -*-
"""路径与字段名映射

真实值放在环境变量 EP_MAP（JSON）里，代码内只有占位符。
未注入时回退到 /x、f_x 这类无意义占位，运行必然失败但不会泄漏。
"""
import os
import json

_DEFAULT = {}


def _load():
    raw = os.getenv('EP_MAP', '').strip()
    if not raw:
        return {}
    try:
        d = json.loads(raw)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


_MAP = _load()


def ep(key: str) -> str:
    """取路径。缺省返回 /x（无效占位）"""
    v = _MAP.get(key)
    return v if isinstance(v, str) and v else '/x'


def fd(key: str) -> str:
    """取字段名。缺省返回 f_x（无效占位）"""
    v = _MAP.get(key)
    return v if isinstance(v, str) and v else 'f_x'
