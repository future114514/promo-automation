# -*- coding: utf-8 -*-
"""把大账号池切成 N 份，方便分批跑 Actions"""
import os, sys

src = sys.argv[1] if len(sys.argv) > 1 else '/tmp/pool.txt'
n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
outdir = sys.argv[3] if len(sys.argv) > 3 else './.pools'

lines = [l.strip() for l in open(src, encoding='utf-8') if ',' in l and l.strip()]
os.makedirs(outdir, exist_ok=True)
total = 0
for i in range(0, len(lines), n):
    chunk = lines[i:i + n]
    path = os.path.join(outdir, f'pool_{i//n + 1:02d}.txt')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(chunk))
    print(f'{path}: {len(chunk)} 个')
    total += len(chunk)
print(f'合计 {total} 个 -> {outdir}')
