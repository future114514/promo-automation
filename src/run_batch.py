# -*- coding: utf-8 -*-
"""
批量任务编排 —— GitHub Actions 入口
纯协议，无浏览器。所有日志脱敏。
"""
import json, os, sys, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mask import safe_print as log, mask_code
from config import MALL_MOBILE_BASE as MALL
import fingerprint as fp
from login import login as passport_login
from sso import mall_session
import lottery as bb

MAX_ACCOUNTS = int(os.getenv('MAX_ACCOUNTS', '100'))
DELAY_MIN = float(os.getenv('DELAY_MIN', '2.5'))
DELAY_MAX = float(os.getenv('DELAY_MAX', '5.0'))
POOL_NAMES = [x.strip() for x in os.getenv('ACCOUNT_POOLS', 'POOL_01').split(',') if x.strip()]
DRY_RUN = os.getenv('DRY_RUN', '').lower() in ('1', 'true', 'yes')
SHARD_INDEX = int(os.getenv('SHARD_INDEX', '0'))
SHARD_TOTAL = max(1, int(os.getenv('SHARD_TOTAL', '1')))
POOL_OFFSET = max(0, int(os.getenv('POOL_OFFSET', '0')))
LOGIN_PASSES = max(1, int(os.getenv('LOGIN_PASSES', '2')))
LOGIN_COOLDOWN = max(0, int(os.getenv('LOGIN_COOLDOWN', '480')))


def out_path():
    """输出文件路径，分片时带 _s<idx> 后缀"""
    o = os.getenv('OUT_FILE', 'promo_result.json')
    if SHARD_TOTAL > 1 and not o.startswith('/tmp'):
        o = o.replace('.json', f'_s{SHARD_INDEX}.json')
    return o


def load_pool():
    """从环境变量读账号池，格式 'acc,pwd' 多行"""
    raw = []
    for name in POOL_NAMES:
        v = os.getenv(name, '')
        if v:
            raw.append(v)
    if not raw:
        return []
    from mask import mask_account_list
    accts = []
    for chunk in raw:
        accts.extend(mask_account_list(chunk))
    # 去重
    seen, out = set(), []
    for a, p in accts:
        if a not in seen:
            seen.add(a)
            out.append((a, p))
    return out


def fp_refresh():
    """一次选一个 UA，三个模块共用（同会话必须一致）"""
    ua = fp.pick_ua()
    mods = []
    for modname in ('login', 'sso', 'bb'):
        mod = globals().get(modname)
        if mod is None:
            try:
                mod = __import__(modname)
            except Exception:
                continue
        mods.append(mod)
    for mod in mods:
        fn = getattr(mod, 'refresh_ua', None)
        if fn:
            try:
                fn(ua)
            except Exception:
                pass


RETRYABLE = {500, None, 29001, 29003, -1}   # 可重试：IP/会话异常
TERMINAL = {10208}                            # 终态：密码确实不匹配


def build_session(acc, pwd, verbose=False):
    """passport 登录 -> 商城会话，返回 (opener, info, code)"""
    # 每个号开始前换一个真实 UA，三个模块统一
    fp_refresh()
    try:
        r = passport_login(acc, pwd, verbose=False)
    except Exception as e:
        return None, f'login_exc:{type(e).__name__}', -1
    if not isinstance(r, tuple):
        return None, 'login_none', -1
    res, cookies = r
    code = (res or {}).get('code')
    if code != 2017:
        return None, f'passport_{code}', code
    try:
        op, cj, got = mall_session(cookies)
    except Exception as e:
        return None, f'sso_exc:{type(e).__name__}', -1
    if not got:
        return None, 'sso_no_session', -1
    info = bb.mall_login(op)
    if not info.get('token'):
        return None, 'mall_no_token', -1
    return op, info, 2017


def build_all_sessions_multi(pool, total):
    """多轮登录：第一轮全试，可重试错误冷却后重试"""
    nodes, pending = [], []
    for i, (acc, pwd) in enumerate(pool[:total], 1):
        op, info, code = build_session(acc, pwd)
        if op:
            h = bb.home(op)
            nodes.append({'idx': i, 'acc': info.get('customerCode') or acc, 'op': op,
                          'uuid': h.get('uuid'), 'draws': int(h.get('draws') or 0),
                          'ok': h.get('ok'), 'qualified': h.get('qualified'),
                          'wins': [], 'helped': 0,
                          'inviteDone': h.get('inviteDone'), 'inviteNeed': h.get('inviteNeed'),
                          'inviteComplete': h.get('inviteComplete')})
            log(f'[{i}/{total}] {mask_code(acc)} 登录OK draws={h.get("draws")} 邀请={h.get("inviteDone")}/{h.get("inviteNeed")}')
            # 人类行为：随机看 0-4 个页面，带随机停留
            try:
                nb = fp.human_browse(lambda p: bb._req(op, 'GET', MALL + p))
                if nb:
                    log(f'[{i}/{total}] {mask_code(acc)} 浏览 {nb} 个页面')
            except Exception:
                pass
        else:
            log(f'[{i}/{total}] {mask_code(acc)} 登录失败 {info}')
            if code not in TERMINAL:
                pending.append((i, acc, pwd, info))
        time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))

    # 后续轮次：只重试可恢复错误
    for rnd in range(2, LOGIN_PASSES + 1):
        if not pending:
            break
        log(f'')
        log(f'── 第 {rnd} 轮重试：{len(pending)} 个可恢复错误，冷却 {LOGIN_COOLDOWN}s ──')
        time.sleep(LOGIN_COOLDOWN)
        still = []
        for i, acc, pwd, _ in pending:
            op, info, code = build_session(acc, pwd)
            if op:
                h = bb.home(op)
                nodes.append({'idx': i, 'acc': info.get('customerCode') or acc, 'op': op,
                              'uuid': h.get('uuid'), 'draws': int(h.get('draws') or 0),
                              'ok': h.get('ok'), 'qualified': h.get('qualified'),
                              'wins': [], 'helped': 0,
                              'inviteDone': h.get('inviteDone'), 'inviteNeed': h.get('inviteNeed'),
                              'inviteComplete': h.get('inviteComplete')})
                log(f'  重试 [{i}] {mask_code(acc)} ✅ 登录OK')
            else:
                log(f'  重试 [{i}] {mask_code(acc)} ❌ {info}')
                if code not in TERMINAL:
                    still.append((i, acc, pwd, info))
            time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))
        pending = still

    if pending:
        log(f'')
        log(f'最终仍失败 {len(pending)} 个：')
        from collections import Counter
        for reason, cnt in Counter(x[3] for x in pending).most_common():
            log(f'  {reason} × {cnt}')
    return nodes


def process_account(idx, total, acc, pwd, pool):
    tag = f'[{idx}/{total}] {mask_code(acc)}'
    op, info = build_session(acc, pwd)
    if not op:
        log(f'{tag} 登录失败: {info}')
        return {'acc': acc, 'stage': 'login', 'err': info}
    who = info.get('customerCode')
    h = bb.home(op)
    if not h.get('ok'):
        log(f'{tag} 首页异常')
        return {'acc': who, 'stage': 'home', 'err': 'no_data'}
    log(f'{tag} 登录OK draws={h["draws"]} 邀请={h["inviteDone"]}/{h["inviteNeed"]}')
    if not h.get('qualified'):
        log(f'{tag} 无活动资格，跳过')
        return {'acc': who, 'stage': 'qual', 'err': 'not_qualified'}

    if DRY_RUN:
        log(f'{tag} [DRY] 可执行 {h["draws"]} 次，不助力不执行')
        return {'acc': who, 'stage': 'dry', 'draws': h['draws'], 'wins': []}

    # 需要助力才去拉人
    if h['draws'] < 2 and not h.get('inviteComplete'):
        lk = bb.make_link(op, h['uuid'])
        if not lk.get('linkId'):
            log(f'{tag} 生成链接失败')
            return {'acc': who, 'stage': 'link', 'err': 'no_link'}
        log(f'{tag} 链接 {lk["linkId"][:4]}***')
        helped = 0
        for hacc, hpwd in pool:
            if hacc == acc or helped >= 6:
                continue
            if random.random() < 0.3:
                time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))
            hop, _hi = build_session(hacc, hpwd)
            if not hop:
                continue
            r = bb.participate(hop, lk['linkId'])
            if r.get('code') == 200:
                helped += 1
                log(f'{tag}   助力 {mask_code(hacc)} OK ({helped})')
            elif r.get('code') == 402:
                log(f'{tag}   助力 {mask_code(hacc)} 已达上限')
            time.sleep(fp.human_delay(1.5))
        if helped:
            time.sleep(2)
            h = bb.home(op)

    wins = []
    n = int(h.get('draws') or 0)
    for i in range(n):
        d = bb.draw(op, h['uuid'])
        if d.get('prize'):
            wins.append(d['prize'])
            log(f'{tag} 第{i+1}抽 → {d["prize"]} ({d.get("type")})')
        else:
            log(f'{tag} 第{i+1}抽 → code={d.get("code")} 未中')
        time.sleep(random.uniform(1.2, 2.2))
    return {'acc': who, 'stage': 'done', 'draws': n, 'wins': wins}


def build_all_sessions(pool, total):
    """一次性登录所有号，缓存会话。返回 [{acc, op, uuid, draws, ...}]"""
    nodes = []
    for i, (acc, pwd) in enumerate(pool[:total], 1):
        try:
            op, info = build_session(acc, pwd)
        except Exception as e:
            log(f'[{i}/{total}] {mask_code(acc)} 异常 {type(e).__name__}')
            continue
        if not op:
            log(f'[{i}/{total}] {mask_code(acc)} 登录失败 {info}')
            continue
        h = bb.home(op)
        who = info.get('customerCode') or acc
        node = {'idx': i, 'acc': who, 'op': op, 'uuid': h.get('uuid'),
                'draws': int(h.get('draws') or 0), 'ok': h.get('ok'),
                'qualified': h.get('qualified'), 'wins': [], 'helped': 0,
                'inviteDone': h.get('inviteDone'), 'inviteNeed': h.get('inviteNeed'),
                'inviteComplete': h.get('inviteComplete')}
        log(f'[{i}/{total}] {mask_code(who)} 登录OK draws={node["draws"]} 邀请={node["inviteDone"]}/{node["inviteNeed"]}')
        nodes.append(node)
        time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))
    return nodes


def plan_helpers(nodes, k=3):
    """3-正则环状分配：主号 i 的助力者 = (i+1, i+2, i+3) mod N
    保证：每个号恰好帮 3 个主号（配额内），每个主号恰好有 3 个助力者"""
    n = len(nodes)
    plan = {}
    for i in range(n):
        plan[i] = [(i + j) % n for j in range(1, k + 1)]
    return plan


def main():
    pool = load_pool()
    if not pool:
        log('❌ 没有账号池（检查 ACCOUNT_POOLS 环境变量）')
        return 1

    if POOL_OFFSET:
        skipped = pool[:POOL_OFFSET]
        pool = pool[POOL_OFFSET:]
        log(f'跳过前 {len(skipped)} 个（POOL_OFFSET={POOL_OFFSET}），剩余 {len(pool)} 个')
        if not pool:
            log('跳过之后没有账号了')
            return 1

    # 分片：每个 shard 拿连续的一段，段内自包含（助力只在段内环状）
    if SHARD_TOTAL > 1:
        n_all = min(len(pool), MAX_ACCOUNTS)
        # 均衡分配：余数摊给前面的片，避免出现 3 个或更少的片
        size, rem = divmod(n_all, SHARD_TOTAL)
        lo = SHARD_INDEX * size + min(SHARD_INDEX, rem)
        hi = lo + size + (1 if SHARD_INDEX < rem else 0)
        pool = pool[lo:hi]
        log(f'分片 {SHARD_INDEX + 1}/{SHARD_TOTAL}：池 {n_all} 个 → 本片 [{lo}:{hi}] = {len(pool)} 个')
        if len(pool) < 4:
            # 少于 4 个时环状分配会绕回自己，硬性拒绝
            log(f'⚠️ 本片仅 {len(pool)} 个（<4），3-正则环会自助力，跳过本片')
            log('   修复：减少 shards 数，或增大 max_accounts')
            return 0
    total = min(len(pool), MAX_ACCOUNTS)
    log(f'账号池 {len(pool)} 个，本次处理 {total} 个（上限 {MAX_ACCOUNTS}）')
    log(f'池来源: {",".join(POOL_NAMES)} | DRY_RUN={DRY_RUN}')
    t0 = time.time()

    nodes = build_all_sessions_multi(pool, total)
    if not nodes:
        log('❌ 无有效会话')
        return 1

    if DRY_RUN:
        log('')
        log('════════ DRY 汇总 ════════')
        log(f'登录成功 {len(nodes)} | 可抽总数 {sum(x["draws"] for x in nodes)}')
        log('（DRY_RUN 不助力、不执行、不消耗任何配额）')
        out = out_path()
        with open(out, 'w', encoding='utf-8') as f:
            json.dump({'accounts': len(nodes), 'helped': 0, 'draws': 0, 'wins': {},
                       'detail': [{'acc': mask_code(x['acc']), 'draws': x['draws'], 'wins': []} for x in nodes]},
                      f, ensure_ascii=False, indent=1)
        log(f'结果写入 {out}（已脱敏）')
        return 0

    n = len(nodes)
    plan = plan_helpers(nodes, k=3)
    log('')
    log(f'助力规划：{n} 个号，环状 3-正则（每号帮 3 个、每主号收 3 个）')

    # 阶段 1：互助
    # 基底用环形分配：n 个号时，主号 i 的助力者是 (i+1)%n, (i+2)%n, (i+3)%n。
    # 数学上每个助力号恰好被 3 个主号使用 → 干净池必然 100% 匹配。
    # 若某助力号 402（月额度满），标记 exhausted，用贪心从剩余容量最多的号里补位。
    helped_ok = 0
    plan = plan_helpers(nodes, k=3)
    for i, node in enumerate(nodes):
        if node.get('draws', 0) >= 2 or node.get('inviteComplete'):
            continue
        lk = bb.make_link(node['op'], node['uuid'])
        if not lk.get('linkId'):
            log(f'  {mask_code(node["acc"])} 生成链接失败')
            continue
        got, short = 0, []
        # 先按环形计划走
        for j in plan[i]:
            helper = nodes[j]
            if helper is node:
                continue
            if helper.get('exhausted') or helper['helped'] >= 3:
                short.append(j)
                continue
            r = bb.participate(helper['op'], lk['linkId'])
            if r.get('code') == 200:
                helper['helped'] += 1
                helped_ok += 1
                got += 1
                log(f'  {mask_code(helper["acc"])} → {mask_code(node["acc"])} OK ({got}/3)')
                time.sleep(fp.human_delay(1.2))
            elif r.get('code') == 402:
                helper['exhausted'] = True
                log(f'  {mask_code(helper["acc"])} 额度已满，标记跳过')
                short.append(j)
                time.sleep(random.uniform(0.4, 0.9))
        # 有缺口 → 贪心补位（取剩余容量最多、且还没帮过这个主号的）
        if got < 3:
            cands = [h for h in nodes
                     if h is not node and not h.get('exhausted') and h['helped'] < 3
                     and h['acc'] not in {nodes[k]['acc'] for k in plan[i]}]
            random.shuffle(cands)
            cands.sort(key=lambda h: h['helped'])
            for helper in cands:
                if got >= 3:
                    break
                r = bb.participate(helper['op'], lk['linkId'])
                if r.get('code') == 200:
                    helper['helped'] += 1
                    helped_ok += 1
                    got += 1
                    log(f'  {mask_code(helper["acc"])} → {mask_code(node["acc"])} OK补位 ({got}/3)')
                    time.sleep(fp.human_delay(1.2))
                elif r.get('code') == 402:
                    helper['exhausted'] = True
                    time.sleep(random.uniform(0.4, 0.9))
        node['_got'] = got
        if got < 3:
            log(f'  {mask_code(node["acc"])} 只凑到 {got}/3')
        time.sleep(fp.human_delay(1.5))

    miss = sum(1 for x in nodes if 0 < x.get('_got', 0) < 3)
    n_exhausted = sum(1 for x in nodes if x.get('exhausted'))
    log(f'互助完成 {helped_ok} 次 | 额度已满的号 {n_exhausted} 个 | 未满 3 的主号 {miss} 个')

    # 阶段 2：刷新并执行
    all_wins = []
    for i, node in enumerate(nodes):
        h = bb.home(node['op'])
        node['draws'] = int(h.get('draws') or 0)
        if node['draws'] <= 0:
            continue
        for k in range(node['draws']):
            d = bb.draw(node['op'], node['uuid'])
            if d.get('prize'):
                node['wins'].append(d['prize'])
                all_wins.append(d['prize'])
                log(f'  {mask_code(node["acc"])} 第{k+1}抽 → {d["prize"]} ({d.get("type")})')
            else:
                log(f'  {mask_code(node["acc"])} 第{k+1}抽 → code={d.get("code")}')
            time.sleep(random.uniform(1.2, 2.2))

    from collections import Counter
    log('')
    log('════════ 汇总 ════════')
    log(f'登录 {len(nodes)} | 助力 {helped_ok} | 总抽次 {len(all_wins)}')
    for name, c in Counter(all_wins).most_common():
        log(f'  {name} × {c}')
    log(f'耗时 {int(time.time()-t0)}s')

    out = out_path()
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({'accounts': len(nodes), 'helped': helped_ok,
                   'draws': len(all_wins), 'wins': dict(Counter(all_wins)),
                   'detail': [{'acc': mask_code(x['acc']), 'draws': x['draws'],
                               'wins': x['wins']} for x in nodes]},
                  f, ensure_ascii=False, indent=1)
    log(f'结果写入 {out}（已脱敏）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
