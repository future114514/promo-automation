# -*- coding: utf-8 -*-
"""活动接口封装（纯协议）"""
from endpoints import ep, fd
from mask import mask_prize
import json, os, urllib.request, urllib.error, urllib.parse

from config import ACTIVITY_BASE as ACT, MALL_MOBILE_BASE as MALL

UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 '
      '(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1')


def refresh_ua(ua=None):
    global UA
    if ua:
        UA = ua


def _req(op, method, url, body=None, referer=None, token=None):
    h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*',
         'Referer': referer or (MALL + '/')}
    data = None
    if body is not None:
        h['Content-Type'] = 'application/json'
        data = json.dumps(body).encode()
    if token:
        h['X-LC-AccessToken'] = token
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        raw = op.open(req, timeout=25).read().decode()
    except urllib.error.HTTPError as e:
        try:
            raw = e.read().decode()
        except Exception:
            return {'http': e.code}
    except Exception as e:
        return {'err': type(e).__name__}
    try:
        return json.loads(raw)
    except Exception:
        return {'raw': raw[:200]}


def mall_login(op):
    """建立商城会话，返回 {customerCode, token, publicKey}"""
    j = _req(op, 'GET', ACT + ep('path.mall_auto_login'))
    r = j.get('result') or {}
    return {'customerCode': r.get('customerCode'), 'token': r.get('token'),
            'publicKey': r.get('publicKey')}


def home(op):
    """首页：uuid / 剩余次数 / 任务列表"""
    j = _req(op, 'GET', ACT + ep('path.home'))
    d = j.get('result') or {}
    task = next((t for t in (d.get(fd('field.task_list')) or [])
                 if t.get('jumpLinkFlagType') == 'invite'), None)
    lv = d.get(fd('field.lottery_vo')) or {}
    return {
        'ok': bool(d),
        'uuid': d.get('uuid'),
        'isLogin': d.get('isLogin'),
        'qualified': d.get('activityQualification'),
        'draws': lv.get('quantitySurplus') or 0,
        'participated': lv.get('quantityParticipate') or 0,
        'inviteDone': (task or {}).get('actualValue'),
        'inviteNeed': (task or {}).get('targetValue'),
        'inviteComplete': (task or {}).get('isComplete'),
        'activityName': d.get('activityName'),
    }


def make_link(op, uuid):
    j = _req(op, 'GET', ACT + ep('path.invite_link') + '?uuid=' + urllib.parse.quote(str(uuid)))
    r = j.get('result') or {}
    return {'linkId': r.get('inviteLinkId'), 'url': r.get('shareUrl'),
            'inviteCode': r.get('inviteCustomerCode')}


def participate(op, link_id):
    j = _req(op, 'GET', ACT + ep('path.invite_participate') + '?inviteLinkId=' + urllib.parse.quote(str(link_id)))
    return {'code': j.get('code'), 'msg': j.get('msg'), 'ok': j.get('ok')}


def draw(op, uuid):
    j = _req(op, 'GET', ACT + ep('path.draw') + '?uuid=' + urllib.parse.quote(str(uuid)))
    r = j.get('result') or {}
    return {'code': j.get('code'), 'ok': j.get('ok'),
            'prize': mask_prize(r.get('prizeName')), 'type': mask_prize(r.get('prizeType')),
            'uuid': r.get('uuid'), 'winCount': r.get('winCount')}


def my_prizes(op, token, page=1, size=20):
    j = _req(op, 'GET',
             ACT + ep('path.my_prizes') + f'?currentPage={page}&pageSize={size}&queryType=win',
             token=token)
    r = j.get('result') or {}
    return [{'name': mask_prize(x.get('prizeName')), 'status': x.get('prizeStatus'),
             'type': mask_prize(x.get('prizeType')), 'uuid': x.get('uuid')}
            for x in (r.get('dataList') or [])]
