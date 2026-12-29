# -*- coding: utf-8 -*-
"""
纯发包登录（认证子系统）
协议:
  baseURL = PASSPORT_BASE + ep("path.cas")
  公钥    = GET <public_key>  (静态, 也可硬编码)
  加密    = SM2(C1C3C2) 作用于 base64(utf8(明文)), 输出 '04'+hex
  风控    = POST <risk> {username:enc} -> 102280 时做滑块
  登录    = POST <login> {username:enc, password:enc, captchaTicket?}
"""
import json, base64, io, sys
from collections import Counter
import numpy as np
from PIL import Image
import urllib.request, urllib.error, http.cookiejar

from endpoints import ep
from sm2 import encrypt_field, DEFAULT_PUB

from config import PASSPORT_BASE as BASE, PORTAL_APP_ID as APP_ID
API = BASE + ep("path.cas")
SCENE = "pass_word_login"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
def refresh_ua(ua=None):
    global UA
    if ua:
        UA = ua
    if UA:
        H['User-Agent'] = UA


H = {
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
    "Origin": BASE,
    "Referer": BASE + "/login",
    "User-Agent": UA,
}
# 服务端当前对所有会话都返回同一个 keyId（"defaultKeyId" 的 hex），但按前端逻辑
# 每个 Session 都应该先 POST <secret_update> 取一次，再在请求头带 secretkey。
from config import DEFAULT_SECRET_KEY as DEFAULT_SECRETKEY


class Session:
    def __init__(self):
        self.cj = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))
        self.secretkey = None

    def refresh_secretkey(self):
        """每个会话各自取一次 <secret_update> 的 keyId（当前服务端返回同一个值）。"""
        j = self.call(ep("path.secret_update"), retries=1)
        key = ((j.get("data") or {}).get("keyId")) if isinstance(j, dict) else None
        if key:
            self.secretkey = key
        return self.secretkey

    def call(self, path, body=None, retries=3):
        url = API + path
        for i in range(retries):
            headers = dict(H)
            if path == ep("path.secret_update"):
                # 浏览器是 POST + 空 body + Content-Type: application/json
                data = b""
                method = "POST"
            else:
                if not self.secretkey:
                    self.refresh_secretkey()
                if self.secretkey:
                    headers["secretkey"] = self.secretkey
                data = json.dumps(body).encode() if body is not None else None
                method = "POST" if data is not None else "GET"
            r = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                j = json.loads(self.op.open(r, timeout=25).read().decode())
            except urllib.error.HTTPError as e:
                try:
                    j = json.loads(e.read().decode())
                except Exception:
                    if i == retries - 1:
                        return {"status": e.code}
                    continue
            except Exception:
                if i == retries - 1:
                    raise
                continue

            if path == ep("path.secret_update") and isinstance(j, dict):
                key = ((j.get("data") or {}).get("keyId"))
                if key:
                    self.secretkey = key
            # 前端拦截器：29001/29003 时刷新 keyPair 后重发
            if (isinstance(j, dict) and j.get("code") in (29001, 29003)
                    and path != ep("path.secret_update") and i < retries - 1):
                self.secretkey = None
                self.refresh_secretkey()
                continue
            return j
        return {}

    def cookies(self):
        return {c.name: c.value for c in self.cj}


def solve_gap(bg, piece):
    a = np.array(bg.convert("RGB")).astype(int)
    p = np.array(piece.convert("RGBA"))
    mask = p[:, :, 3] > 128
    ys, xs = np.nonzero(mask)
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    pm = mask[y0:y1 + 1, x0:x1 + 1]
    ph, pw = pm.shape
    Hh, Ww, _ = a.shape

    flat = a.reshape(-1, 3) // 4 * 4
    keys = (flat[:, 0] * 65536 + flat[:, 1] * 256 + flat[:, 2]).tolist()
    cnt = Counter(keys)
    best = (-1, 0)
    for k, _ in cnt.most_common(12):
        col = np.array([(k >> 16) & 255, (k >> 8) & 255, k & 255])
        bd = (np.abs(a - col).sum(axis=2) < 18)[y0:y0 + ph]
        for x in range(0, Ww - pw):
            sc = int((bd[:, x:x + pw] & pm).sum())
            if sc > best[0]:
                best = (sc, x)
    return best[1]


def get_captcha_ticket(s):
    for attempt in range(6):
        r = s.call(ep("path.captcha_img_q") + f"?sceneType={SCENE}")
        d = r.get("data") or {}
        if not d:
            print("  captcha fetch fail:", r)
            continue
        bg = Image.open(io.BytesIO(base64.b64decode(d["oriCopyImage"].split(",", 1)[1])))
        pc = Image.open(io.BytesIO(base64.b64decode(d["newImage"].split(",", 1)[1])))
        gx = solve_gap(bg, pc)
        off = max(0, min(gx, bg.size[0] - pc.size[0]))
        res = s.call(ep("path.captcha_check"),
                     {"ticketCode": d["ticketCode"], "sceneType": SCENE, "offsetPontX": off})
        data = res.get("data") or {}
        if res.get("code") == 200 and data.get("checkSuccess"):
            print(f"  captcha ok, offset={off}, ticket={data['captchaTicket']}")
            return data["captchaTicket"]
        print(f"  captcha retry, offset={off}, resp={res}")
    return None


def login(username, password, verbose=True):
    s = Session()
    # 建立会话 cookie (device_id / lsId / JSESSIONID) - 缺此步登录会报 10220
    s.call(ep("path.captcha_switch"))
    init = s.call(ep("path.init_session"), {"appId": APP_ID})
    if verbose:
        print(f"[0] init-session -> {init}")
    s.call(ep("path.config"), {})

    pub = (s.call(ep("path.public_key")) or {}).get("data") or DEFAULT_PUB
    u_enc = encrypt_field(username, pub)
    p_enc = encrypt_field(password, pub)
    if verbose:
        print(f"[1] publicKey={pub[:16]}...")
        print(f"[2] username enc len={len(u_enc)}  password enc len={len(p_enc)}")

    risk = s.call(ep("path.risk"), {"username": u_enc})
    if verbose:
        print(f"[3] check-login-risk -> code={risk.get('code')} msg={risk.get('message')}")

    payload = {"username": u_enc, "password": p_enc, "isAutoLogin": False}
    if risk.get("code") == 102280:
        t = get_captcha_ticket(s)
        if not t:
            print("[!] captcha 未通过")
            return None
        payload["captchaTicket"] = t

    res = s.call(ep("path.login"), payload)
    if verbose:
        print(f"[4] with-password -> {json.dumps(res, ensure_ascii=False)[:800]}")
    return res, s.cookies()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: python protocol_login.py <account> <password>")
        raise SystemExit(2)
    out = login(sys.argv[1], sys.argv[2])
    if isinstance(out, tuple):
        res, ck = out
        print("code:", (res or {}).get("code"), "| cookies:", len(ck))
