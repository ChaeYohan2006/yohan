#!/usr/bin/env bash
# tooktak nginx 패치: '/' 정적 webroot → 백엔드(:8000) 프록시로 교체.
# 백엔드(FastAPI)가 빌드된 프론트(dist)를 직접 서빙하므로, 이후 배포는 빌드+백엔드재시작만으로 반영됨.
# 사용: sudo bash /workspace/tooktak/www/patch-nginx-tooktak.sh
set -euo pipefail

CONF=/workspace/etc/nginx/nginx.conf

python3 - "$CONF" <<'PY'
import sys
conf = sys.argv[1]
s = open(conf, encoding="utf-8").read()

old = (
    "        # SPA — 정적 파일, 없으면 index.html\n"
    "        location / {\n"
    "            root /workspace/var/www/tooktak;\n"
    "            try_files $uri /index.html;\n"
    "        }\n"
)
new = (
    "        # SPA — 백엔드(FastAPI)가 dist 직접 서빙 → '/' 를 백엔드로 프록시\n"
    "        location / {\n"
    "            proxy_pass http://127.0.0.1:8000;\n"
    "            proxy_set_header Host $host;\n"
    "            proxy_set_header X-Real-IP $remote_addr;\n"
    "            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n"
    "            proxy_set_header X-Forwarded-Proto $scheme;\n"
    "            proxy_read_timeout 600s;\n"
    "            proxy_send_timeout 600s;\n"
    "        }\n"
)

if new.strip() in s:
    print("이미 패치됨 — 변경 없음.")
    sys.exit(0)
n = s.count(old)
if n != 1:
    print(f"중단: 교체 대상 블록을 정확히 1개 못 찾음(발견 {n}개). 수동 확인 필요.")
    sys.exit(2)

import shutil, time
bak = conf + ".bak." + time.strftime("%Y%m%d_%H%M%S")
shutil.copy2(conf, bak)
open(conf, "w", encoding="utf-8").write(s.replace(old, new))
print("패치 완료. 백업:", bak)
PY

echo "== nginx -t =="
nginx -t -c "$CONF"
echo "== reload =="
nginx -s reload -c "$CONF"
echo "== 완료: tooktak '/' → 백엔드 프록시 활성화 =="
