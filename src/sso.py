# -*- coding: utf-8 -*-
"""passport 登录态 -> 商城会话（LC_PUB SSO）"""
import json, os, urllib.request, urllib.error, urllib.parse, http.cookiejar

from endpoints import ep
from config import (PASSPORT_BASE as PASSPORT, MALL_APP_ID, COOKIE_DOMAIN_MAIN,
                    COOKIE_DOMAIN_SHOP, PORTAL_ORIGIN, ACTIVITY_BASE, MALL_MOBILE_BASE)

UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 '
      '(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1')


def refresh_ua(ua=None):
    global UA
    if ua:
        UA = ua


def _opener():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj)), cj


def _post_json(op, url, body, origin):
    h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*',
         'Content-Type': 'application/json', 'Origin': origin, 'Referer': origin + '/'}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=h, method='POST')
    try:
        return json.loads(op.open(req, timeout=25).read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {'http': e.code}
    except Exception as e:
        return {'err': type(e).__name__}


def _get(op, url, referer):
    h = {'User-Agent': UA, 'Accept': '*/*', 'Referer': referer}
    req = urllib.request.Request(url, headers=h, method='GET')
    try:
        return op.open(req, timeout=25).read().decode()
    except urllib.error.HTTPError as e:
        try:
            return e.read().decode()
        except Exception:
            return ''
    except Exception:
        return ''


def get_auth_code(cookies: dict, app_id: str = None, origin: str = None) -> str:
    """用 tgc 换指定子系统的 authCode"""
    app_id = app_id or MALL_APP_ID
    origin = origin or PORTAL_ORIGIN
    op, cj = _opener()
    for k, v in cookies.items():
        cj.set_cookie(http.cookiejar.Cookie(0, k, v, None, False, COOKIE_DOMAIN_MAIN,
                                            False, False, '/', True, False, None, False, None, None, {}))
    r = _post_json(op, PASSPORT + ep('path.sso_check'), {'appId': app_id}, origin)
    d = r.get('data') or {}
    return d.get('authCode') or d.get('code') or ''


def mall_session(passport_cookies: dict):
    """返回 (opener, cookiejar, 关键cookie dict)"""
    op, cj = _opener()
    for k, v in passport_cookies.items():
        for dom in (COOKIE_DOMAIN_MAIN, COOKIE_DOMAIN_SHOP):
            cj.set_cookie(http.cookiejar.Cookie(0, k, v, None, False, dom,
                                                False, False, '/', True, False, None, False, None, None, {}))
    code = get_auth_code(passport_cookies)
    if not code:
        return op, cj, {}
    # 触发商城 SSO（这一步服务端会下发 PRO_NEW_SID）
    for url in (
        ACTIVITY_BASE + ep('path.mall_login_by_code') + '?code=' + urllib.parse.quote(code),
        MALL_MOBILE_BASE + '/',
    ):
        _get(op, url, PORTAL_ORIGIN + '/')
    got = {c.name: c.value for c in cj if COOKIE_DOMAIN_SHOP.strip('.') in c.domain or COOKIE_DOMAIN_MAIN.strip('.') in c.domain}
    return op, cj, got
