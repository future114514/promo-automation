# -*- coding: utf-8 -*-
"""指纹伪装 + 人类行为注入

三层：
  1. UA 轮换（每个会话随机选一个真实手机 UA）
  2. 人类浏览（登录后随机看几个页面，带随机停留）
  3. 非均匀延迟（对数正态，偶发长停顿）
"""
import random
import time
import json
from endpoints import ep

# 真实手机 UA 池（iOS / Android 主流机型，2024-2026 常见版本）
UAS = [
    # iOS Safari
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_3 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.3 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1',
    # iOS 微信内置（MicroMessenger）
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.49(0x18003128) NetType/WIFI Language/zh_CN',
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.54(0x18003628) NetType/4G Language/zh_CN',
    # Android Chrome
    'Mozilla/5.0 (Linux; Android 14; SM-S9280) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
    'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36',
    'Mozilla/5.0 (Linux; Android 14; V2309A) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Mobile Safari/537.36',
    'Mozilla/5.0 (Linux; Android 12; Redmi Note 11) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Mobile Safari/537.36',
    'Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Mobile Safari/537.36',
    # Android 微信内置
    'Mozilla/5.0 (Linux; Android 14; SM-S9280 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.49.2600(0x28003133) Process/appbrand0 WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64',
    'Mozilla/5.0 (Linux; Android 13; V2309A Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/129.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) Process/appbrand0 WeChat/arm64 Weixin NetType/4G Language/zh_CN',
    # 小米 / 华为浏览器
    'Mozilla/5.0 (Linux; U; Android 14; zh-cn; 23127PN0CC Build/UKQ1.230804.001) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/121.0.6167.178 Mobile Safari/537.36 XiaoMi/MiuiBrowser/18.4',
    'Mozilla/5.0 (Linux; Android 12; HarmonyOS; ALN-AL80; HMSCore 6.13.0.302) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36',
]

ACCEPT_LANGS = [
    'zh-CN,zh;q=0.9',
    'zh-CN,zh;q=0.9,en;q=0.8',
    'zh-CN,zh-Hans;q=0.9',
    'zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7',
]


def pick_ua():
    return random.choice(UAS)


def base_headers(ua=None):
    return {
        'User-Agent': ua or pick_ua(),
        'Accept-Language': random.choice(ACCEPT_LANGS),
        'Accept-Encoding': 'gzip, deflate, br',
    }


def human_delay(mean=1.5):
    """对数正态：多数 0.5-4s，偶发 10-30s 长停顿（像人在犹豫/找按钮）"""
    if random.random() < 0.08:
        return random.uniform(8, 28)
    v = random.lognormvariate(0, 0.7) * mean
    return max(0.25, min(v, 6.0))


# 真实用户打开商城会看的页面（GET，不需复杂参数）
BROWSE_PATHS = [
    ep('path.browse_home_customer'),
    ep('path.browse_welfare'),
    ep('path.browse_clearance'),
    ep('path.browse_brand'),
    ep('path.browse_category'),
    ep('path.browse_search_switch'),
]


def human_browse(request_fn, n=None, quiet=True):
    """随机浏览 n 个页面，每页停留 human_delay。
    request_fn(path) → 任意返回值（失败无所谓，真实用户也会遇到 404）
    """
    if n is None:
        n = random.choices([0, 1, 2, 3, 4], weights=[30, 30, 22, 13, 5])[0]
    done = 0
    for _ in range(n):
        p = random.choice(BROWSE_PATHS)
        try:
            request_fn(p)
            done += 1
        except Exception:
            pass
        time.sleep(human_delay(2.0))
    return done
