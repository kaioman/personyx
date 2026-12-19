#!/usr/bin/env bash

set -eu
cd "$(dirname "$0")"
mkdir -p certs
mkcert -cert-file certs/fullchain.pem -key-file certs/privkey.pem local.personyx

# 参考用（今回のWindowsブラウザー向けHTTPS設定では未使用）。
# Linux/WSL側のmkcertでlocal.personyx用の証明書と秘密鍵を生成する。
# Windowsブラウザーで利用する場合は、発行元となるWSL側のmkcert CAを
# Windowsの信頼ストアへ別途登録する必要がある。