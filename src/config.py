# -*- coding: utf-8 -*-
"""终结点配置 —— 全部从环境变量读取，代码内不含任何真实域名"""
import os

# 认证
PASSPORT_BASE = os.getenv('PASSPORT_BASE', 'https://passport.example.com').rstrip('/')
PORTAL_ORIGIN = os.getenv('PORTAL_ORIGIN', 'https://portal.example.com').rstrip('/')

# 商城
MALL_BASE = os.getenv('MALL_BASE', 'https://mall.example.com').rstrip('/')
MALL_MOBILE_BASE = os.getenv('MALL_MOBILE_BASE', 'https://m.example.com').rstrip('/')
ACTIVITY_BASE = os.getenv('ACTIVITY_BASE', 'https://activity.example.com').rstrip('/')
MEMBER_BASE = os.getenv('MEMBER_BASE', 'https://member.example.com').rstrip('/')

# Cookie 域
COOKIE_DOMAIN_MAIN = os.getenv('COOKIE_DOMAIN_MAIN', '.example.com')
COOKIE_DOMAIN_SHOP = os.getenv('COOKIE_DOMAIN_SHOP', '.example.com')

# appId
PORTAL_APP_ID = os.getenv('PORTAL_APP_ID', 'DEFAULT_PORTAL')
MALL_APP_ID = os.getenv('MALL_APP_ID', 'DEFAULT_MALL')

# 静态公钥
DEFAULT_PUBLIC_KEY = os.getenv('DEFAULT_PUBLIC_KEY', '')

# secretkey 兜底（服务端可能给固定值）
DEFAULT_SECRET_KEY = os.getenv('DEFAULT_SECRET_KEY', '')
