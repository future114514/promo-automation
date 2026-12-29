# -*- coding: utf-8 -*-
"""脱敏工具 —— 所有日志输出必须经过这里

原则：
  1. 客编 -> 前3位 + *** + 4位稳定哈希。唯一、可区分、不可逆。
  2. 密码 / token / cookie 永不打印
  3. URL 里的 inviteLinkId / uuid / mchBillNo 截断
"""
import hashlib
import re

_CODE_RE = re.compile(r'\b\d{6,8}[A-Za-z]\b')
_AMT_RE = re.compile(r"\d+(?:\.\d+)?\s*元")
_PHONE_RE = re.compile(r'\b(1\d{2})\d{4}(\d{4})\b')


def _h(s: str, n: int = 4) -> str:
    return hashlib.sha256(s.encode('utf-8')).hexdigest()[:n]


def mask_code(s) -> str:
    if not s:
        return str(s)
    s = str(s)

    def _m(x):
        full = x.group(0)
        if len(full) >= 7:
            return f"{full[:3]}***{_h(full)}"
        return full[:2] + '***'

    return _CODE_RE.sub(_m, s)


def mask_phone(s) -> str:
    return _PHONE_RE.sub(lambda x: f"{x.group(1)}****{x.group(2)}", str(s))


def mask_url(s) -> str:
    s = str(s)
    s = re.sub(r'(inviteLinkId=)([A-Za-z0-9]{4})[A-Za-z0-9]+', r'\1\2***', s)
    s = re.sub(r'(uuid=)([A-Fa-f0-9]{6})[A-Fa-f0-9]+', r'\1\2***', s)
    s = re.sub(r'(mchBillNo=)(\d{6})\d+', r'\1\2***', s)
    s = re.sub(r'(code=)([A-Za-z0-9-]{6})[A-Za-z0-9-]+', r'\1\2***', s)
    return s


def mask_prize(name) -> str:
    """结果名 → 稳定代号。同一结果恒得同一代号，但不可反推原名。"""
    if not name:
        return str(name)
    n = str(name)
    return 'PRIZE_' + _h(n, 6).upper()


def mask_line(s) -> str:
    if not s:
        return str(s)
    out = mask_url(mask_phone(mask_code(str(s))))
    out = _AMT_RE.sub('<AMT>', out)
    return out


def safe_print(*args, **kwargs):
    print(*[mask_line(a) for a in args], **kwargs)


def mask_account_list(raw: str) -> list:
    """'acc,pwd' 多行 -> [(acc, pwd)]"""
    out = []
    for line in (raw or '').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if ',' in line:
            a, p = line.split(',', 1)
        elif '\t' in line:
            a, p = line.split('\t', 1)
        else:
            continue
        a, p = a.strip(), p.strip()
        if a and p:
            out.append((a, p))
    return out
