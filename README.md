# promo-automation

活动批量自动化工具。纯协议实现，不依赖浏览器，可在 CI 或本地运行。

## 结构

```
src/config.py       终结点与应用标识（全部来自环境变量）
src/login.py        账号登录（SM2 加密 + 图形验证码识别）
src/sm2.py          纯 Python SM2/SM3
src/sso.py          单点登录换票
src/lottery.py      活动接口封装
src/fingerprint.py  请求指纹伪装
src/mask.py         日志脱敏
src/run_batch.py    批量编排入口
```

## 环境变量

所有终结点与应用标识均由环境变量提供，代码内不含任何真实域名。

| 变量 | 说明 |
|---|---|
| `PASSPORT_BASE` | 认证子系统根地址 |
| `PORTAL_ORIGIN` | 主站根地址 |
| `MALL_BASE` / `MALL_MOBILE_BASE` | 商城主站 / 移动端根地址 |
| `ACTIVITY_BASE` | 活动域名根地址 |
| `MEMBER_BASE` | 会员子系统根地址 |
| `COOKIE_DOMAIN_MAIN` / `COOKIE_DOMAIN_SHOP` | Cookie 域 |
| `PORTAL_APP_ID` / `MALL_APP_ID` | 应用标识 |
| `DEFAULT_PUBLIC_KEY` | 静态加密公钥 |
| `DEFAULT_SECRET_KEY` | 会话密钥兜底值 |

账号池通过 `<POOL_NAME>` 形式的 secret 提供，格式为每行 `账号,密码`。

## 运行

本地：

```bash
pip install -r requirements.txt
export ACCOUNT_POOLS=MYPOOL MYPOOL="账号,密码
账号2,密码2"
export PASSPORT_BASE=https://... PORTAL_ORIGIN=https://... # 等
export MAX_ACCOUNTS=10 DRY_RUN=1
python src/run_batch.py
```

CI：见 `.github/workflows/promo.yml`。

## 编排参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `max_accounts` | 100 | 本次处理账号数 |
| `pools` | — | 账号池 secret 名，逗号分隔 |
| `pool_offset` | 0 | 跳过池中前 N 个 |
| `shards` | 1 | 并行分片数（上限 40） |
| `dry_run` | false | 仅登录，不写不抽 |
| `login_passes` | 2 | 登录轮数（含冷却重试） |
| `login_cooldown` | 480 | 重试前冷却秒数 |
| `delay_min` / `delay_max` | 2 / 4 | 每号间隔 |

## 脱敏

日志经 `src/mask.py` 统一处理：

- 账号 → `123***a1b2`（前 3 位 + 哈希后缀，唯一且不可逆）
- 结果名与类型 → `PRIZE_XXXXXX`（同结果恒同代号，不可反推）
- 金额 → `<AMT>`
- 链接中的 id / uuid / 单号截断
- 密码、令牌、Cookie 永不输出

## 已知限制

- 每个分片至少 4 个账号（环状分配在 3 个以内会自指）
- 部分奖项需要客户端授权才能提取，纯协议无法完成
- 大规模并发会触发平台风控，出口 IP 共享时特征明显
