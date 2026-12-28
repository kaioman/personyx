# VPN経由でオンプレミスDBへ接続する手順

## 目的と構成

この文書は、開発端末からクラウド上のVPNゲートウェイを経由し、オンプレミス環境のPostgreSQLへ接続する構成例です。IPアドレス、ホスト名、VPN接続名、証明書の識別名、公開ポートは環境ごとに異なるため、以下では実値を記載しません。

```text
開発用端末
    │
    │ IKEv2 / IPsec (クライアント証明書)
    ▼
クラウドVPNゲートウェイ
    ▲
    │ IKEv2 / IPsec (NetworkManager / StrongSwan)
    │
オンプレミスサーバー
    │ Dockerのポート公開
    ▼
PostgreSQLコンテナ
```

DB通信の経路: 開発用端末 → クラウドVPNゲートウェイ → オンプレミスサーバー → PostgreSQLコンテナ

## 1. クライアント証明書を発行・登録する

### CSRの作成

リポジトリ内の[dev-personyx-vpn.inf](../personyx-service/scripts/vpn/dev-personyx-vpn.inf)は設定例です。使用前にSubjectなどを環境に合わせて変更し、秘密鍵を含むファイルをリポジトリへ追加しないでください。

サンプルINFを作業ディレクトリへ`client.inf`としてコピーし、管理者PowerShellでCSRを作成します。

```powershell
$VpnWorkDir = Join-Path $env:USERPROFILE 'vpn-client'
New-Item -ItemType Directory -Force $VpnWorkDir | Out-Null

certreq.exe -machine -new `
  (Join-Path $VpnWorkDir 'client.inf') `
  (Join-Path $VpnWorkDir 'client.csr')
```

リポジトリの実設定名を使用する場合は、管理者PowerShellから
`dev-personyx-vpn.inf`を`C:\Users\<ユーザー名>\personyx-vpn`へ事前にコピーします。
INFの内容を変更した場合は、CSR作成前に再度コピーしてください。

```powershell
$VpnWorkDir = Join-Path $env:USERPROFILE 'personyx-vpn'

certreq.exe -machine -new `
  (Join-Path $VpnWorkDir 'dev-personyx-vpn.inf') `
  (Join-Path $VpnWorkDir 'dev-personyx-vpn.csr')
```

INFの`MachineKeySet=true`はコンピューターキー保管領域に鍵を作成し、`Exportable=false`は秘密鍵のエクスポートを禁止します。CAへ転送するのはCSR (`.csr`) のみです。秘密鍵や秘密鍵を含むPFXは転送しません。

### CA署名とWindowsへの登録

1. CSRを承認済みの安全な経路でCAへ転送します。CA秘密鍵は転送しません。
2. CAでCSRを検証し、IKEv2クライアント認証に必要なEKUを付けて署名します。例: Client Authentication (`1.3.6.1.5.5.7.3.2`) および環境に応じたIPsec IKE EKU。
3. CA証明書をローカルコンピューターの信頼されたルート証明機関ストアへ登録し、署名済みクライアント証明書をCSR作成時の秘密鍵に関連付けて登録します。

ファイル名は配布ファイルに合わせて変更してください。

```powershell
certutil.exe -addstore -f Root `
  (Join-Path $VpnWorkDir 'ca-certificate.pem')
certreq.exe -accept -machine `
  (Join-Path $VpnWorkDir 'client-certificate.pem')
```

登録後、クライアント証明書が秘密鍵と関連付いていること、および必要なEKUを持つことを確認します。

## 2. クラウドVPNゲートウェイを設定する

既存のVPN接続を置き換えず、クライアント証明書認証用のIKEv2接続を追加します。

- クライアント認証は公開鍵証明書 (`pubkey`) を使用します。
- 接続のリモートIDは、発行したクライアント証明書のSubjectと一致させます。
- ゲートウェイが信頼するCAに、クライアント証明書の発行元CAを登録します。
- Child SAのTraffic Selectorには、接続元・接続先双方の必要なVPNアドレスまたはサブネットを含めます。
- 暗号提案はWindowsプロファイルとゲートウェイで一致させます。

設定を再読み込みした後、対象のVPN接続を再確立します。StrongSwanの具体的な設定名やアドレスは、各環境の既存設定に合わせてください。

## 3. Windows VPNプロファイルを設定する

IKEv2プロファイルを作成し、登録したコンピューター証明書をクライアント認証に使用します。接続名を実環境に合わせて設定し、管理者PowerShellでIPsec提案を構成します。

```powershell
$VpnConnectionName = 'REPLACE_WITH_VPN_PROFILE_NAME'

Set-VpnConnectionIPsecConfiguration `
  -ConnectionName $VpnConnectionName `
  -AuthenticationTransformConstants SHA256128 `
  -CipherTransformConstants AES256 `
  -DHGroup Group14 `
  -EncryptionMethod AES256 `
  -IntegrityCheckMethod SHA256 `
  -PfsGroup None `
  -Force
```

暗号設定は一例です。接続先ゲートウェイが対応する提案と一致させてください。接続に失敗した場合は、証明書と秘密鍵の関連付け、CAの信頼、証明書Subjectと接続ID、IKE認証方式を確認します。

## 4. オンプレミスサーバーのVPN接続を設定する

オンプレミスサーバー側では、NetworkManagerなど既存のVPN管理方式を使い、クラウドVPNゲートウェイへのIKEv2接続を構成します。

両方のChild SAのTraffic Selectorに、相互に到達させるクライアントVPNアドレスとオンプレミスサーバーのVPNアドレスを含めます。NetworkManager管理のStrongSwan接続は、StrongSwan starter管理の接続一覧に表示されない場合があります。接続管理には、その接続を作成した管理ツールを使用してください。

## 5. DBポートをIPv4で公開する

PostgreSQLコンテナのホスト側ポートをIPv4に明示して公開します。

```yaml
ports:
  - "0.0.0.0:<HOST_DB_PORT>:5432"
```

`<HOST_DB_PORT>`は環境で選んだホスト側ポートに置き換えます。`0.0.0.0`はIPv4の全インターフェースを意味し、接続元を限定する設定ではありません。IPv4の送信元制限は次のファイアウォール設定で行います。

Compose設定を検証し、DBサービスを再作成します。

```bash
DB_SERVICE_NAME="REPLACE_WITH_COMPOSE_DB_SERVICE_NAME"
docker compose config --quiet
docker compose up -d "$DB_SERVICE_NAME"
```

DBサービスの再作成中はDB接続が一時停止します。永続データを保持するため、`docker compose down -v`は実行しないでください。公開後はIPv4で待ち受け、不要なIPv6公開がないことを確認します。

## 6. Dockerの接続元制限を設定・永続化する

Docker公開ポートはUFWの通常の受信ルールだけでは制御できない場合があります。Dockerの`DOCKER-USER`チェーンを使い、DBポートとWebポートをそれぞれ許可した接続元に限定します。

- DBポート: VPN経由でDBへ接続する端末のCIDRだけを許可します。
- Webポート: 本番リバースプロキシからの接続元だけを許可します。VPNやNATを経由する場合は、Webサーバー側で実際に観測される送信元アドレスを設定します。単一アドレスの場合は`/32`を指定します。

Webポートはリバースプロキシから接続できるようDockerでホストへ公開したままにし、`DOCKER-USER`チェーンで接続元を制限します。一般ユーザー向けサイトへの公開経路はリバースプロキシ側で維持してください。

### リポジトリのファイルをオンプレミスサーバーへ転送する

1. SFTPで、リポジトリの`personyx-service/scripts/vpn/`にある[personyx-docker-firewall](../personyx-service/scripts/vpn/personyx-docker-firewall)、[personyx-docker-firewall.service](../personyx-service/scripts/vpn/personyx-docker-firewall.service)、[personyx-docker-firewall.env.sample](../personyx-service/scripts/vpn/personyx-docker-firewall.env.sample)をオンプレミスサーバーへ転送します。
2. 実環境の値を記入した`personyx-docker-firewall.env`はGit管理・SFTP同期の対象にしません。サーバー上で作成・編集してください。
3. `personyx-docker-firewall.env.sample`は公開可能な例です。例示値をそのまま本番設定に使用しないでください。

### 初回導入: オンプレミスサーバーへインストールする

以下はオンプレミスサーバー上で実行します。`REPOSITORY_DIR`を、SFTPで転送したリポジトリのルートディレクトリに合わせてください。

```bash
REPOSITORY_DIR="$HOME/path/to/repository"
VPN_FILES_DIR="$REPOSITORY_DIR/personyx-service/scripts/vpn"

sudo install -o root -g root -m 755 \
  "$VPN_FILES_DIR/personyx-docker-firewall" \
  /usr/local/sbin/personyx-docker-firewall
sudo install -o root -g root -m 644 \
  "$VPN_FILES_DIR/personyx-docker-firewall.service" \
  /etc/systemd/system/personyx-docker-firewall.service
```

`/etc/personyx-docker-firewall.env`をサーバー上で作成します。必要な設定はDB用とWeb用の4項目です。

```bash
sudo install -o root -g root -m 600 \
  "$VPN_FILES_DIR/personyx-docker-firewall.env.sample" \
  /etc/personyx-docker-firewall.env
sudoedit /etc/personyx-docker-firewall.env
```

`sudoedit`でサンプル値を実環境に合わせて変更します。`DB_ALLOWED_SOURCE_CIDR`にはDB接続を許可するVPNクライアントCIDR、`DB_PUBLISHED_PORT`にはDBのホスト公開ポートを設定します。`WEB_ALLOWED_SOURCE_CIDR`にはWebサーバーで観測した本番プロキシの送信元CIDR、`WEB_PUBLISHED_PORT`にはWebのホスト公開ポートを設定します。単一のプロキシ送信元アドレスを許可する場合は、そのアドレスに`/32`を付けます。実値を公開リポジトリのサンプルへ記載しないでください。

設定ファイルの書式は`KEY=value`です。所有者は`root:root`、権限は`600`にし、SFTP同期で上書きされないようにしてください。

### systemdサービスを有効化する

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now personyx-docker-firewall.service
sudo systemctl status --no-pager personyx-docker-firewall.service
sudo systemctl is-enabled personyx-docker-firewall.service
sudo iptables -S DOCKER-USER
```

ユニットはDockerサービスの起動後にルールを適用し、Dockerサービスの再起動に追従します。ルールの順序は、確立済み通信の許可、DBの許可・拒否、Webの許可・拒否、対象外通信の`RETURN`です。

### 既存のDB専用サービスから切り替える

すでに`personyx-db-firewall.service`を運用している場合は、DBルールを維持したまま新しいサービスへ切り替えます。切り替えが完了するまで、旧ユニットと旧設定ファイルを削除しないでください。

```bash
sudo cp -a /etc/personyx-db-firewall.env /etc/personyx-docker-firewall.env
sudoedit /etc/personyx-docker-firewall.env
```

コピーした新設定ファイルを`/etc/personyx-docker-firewall.env`として編集し、旧変数`ALLOWED_SOURCE_CIDR`を`DB_ALLOWED_SOURCE_CIDR`に変更します。既存のDB許可CIDRと公開ポートの値は維持し、Web用の`WEB_ALLOWED_SOURCE_CIDR`と`WEB_PUBLISHED_PORT`を追加します。編集後、所有者が`root:root`、権限が`600`であることを確認してください。

新しいスクリプトとユニットを配置してsystemdを再読み込みし、新サービスを有効化します。

```bash
sudo install -o root -g root -m 755 \
  "$VPN_FILES_DIR/personyx-docker-firewall" \
  /usr/local/sbin/personyx-docker-firewall
sudo install -o root -g root -m 644 \
  "$VPN_FILES_DIR/personyx-docker-firewall.service" \
  /etc/systemd/system/personyx-docker-firewall.service
sudo systemctl daemon-reload
sudo systemctl enable --now personyx-docker-firewall.service
sudo systemctl status --no-pager personyx-docker-firewall.service
sudo iptables -S DOCKER-USER
```

新サービスの状態とルールを確認し、DB接続が維持されていること、許可したプロキシ経由でWebに接続できることを検証します。検証が成功した後に旧サービスを無効化します。

```bash
sudo systemctl disable --now personyx-db-firewall.service
```

旧ユニットと旧設定ファイルは、新サービスのDocker再起動・サーバー再起動後の動作確認が完了するまで保持します。

### 更新: スクリプト、ユニット、設定値を反映する

変更したファイルだけをSFTPで転送し、該当するものを配置し直します。実環境用の`personyx-docker-firewall.env`はSFTPせず、サーバー上で編集します。

```bash
# スクリプトを変更した場合
sudo install -o root -g root -m 755 \
  "$VPN_FILES_DIR/personyx-docker-firewall" \
  /usr/local/sbin/personyx-docker-firewall

# systemdユニットを変更した場合
sudo install -o root -g root -m 644 \
  "$VPN_FILES_DIR/personyx-docker-firewall.service" \
  /etc/systemd/system/personyx-docker-firewall.service
sudo systemctl daemon-reload

# 実環境の設定値を変更した場合
sudoedit /etc/personyx-docker-firewall.env
```

変更したファイルを配置した後、サービスを再起動して内容を反映し、状態とルールを確認します。`daemon-reload`が必要なのはユニットファイルを変更した場合です。

```bash
sudo systemctl restart personyx-docker-firewall.service
sudo systemctl status --no-pager personyx-docker-firewall.service
sudo iptables -S DOCKER-USER
```

## 7. 接続を検証する

- 許可したVPNクライアントから、オンプレミスサーバーのVPNアドレスとDBホスト公開ポートへ新規TCP接続できることを確認します。
- 本番プロキシ経由でWebへ接続できることを確認します。
- 許可されていない送信元からDBポートとWebポートへ新規接続できないことを確認します。Webポートはプロキシを経由しない直接接続も拒否されることを確認します。
- 拒否確認の前後で`DOCKER-USER`チェーンのDROPルールのパケットカウンターを比較します。
- Dockerサービスの再起動後もルールが再適用されることを、停止影響を許容できる時間帯に確認します。Docker再起動は稼働中コンテナに影響します。

### DROPルールのカウンターで拒否を確認する

1. 許可CIDRに含まれない別端末から確認します。WebとDBで許可範囲が異なる場合は、それぞれの許可対象外の端末を使います。
2. Dockerホストで、接続試験の直前にルールとカウンターを表示します。

   ```bash
   sudo iptables -vnxL DOCKER-USER --line-numbers
   ```

   `-v`は詳細表示、`-n`はアドレスやポートの名前解決を抑止、`-x`はカウンターを正確な値で表示します。出力中の`ctorigdstport <公開ポート>`と`DROP`が一致する行を見つけ、`pkts`と`bytes`の値を記録します。ルール番号は環境で変わるため、番号だけで対象を判断しないでください。

3. 許可対象外の端末から、対象ポートへ新しいTCP接続を1回試します。Webは本番プロキシを通さず、サーバーの公開ポートへ直接接続してください。DBも同様に、許可対象外の接続元からDB公開ポートへ接続します。
4. Dockerホストで同じコマンドをもう一度実行し、対象DROP行のカウンターを比較します。

対象行の`pkts`が試験前より増えていれば、試験通信がそのDROPルールに一致したことを確認できます。`pkts`が増えない場合は、通信がホストまで届いていない、接続元が許可CIDRに含まれている、公開ポートが異なる、または先行するルールで処理されている可能性があります。別端末からの接続失敗だけでは、DockerのDROPルールが拒否したとは断定できません。

カウンターは累積値です。確認のためにカウンターをゼロへリセットせず、試験直前と直後の差を比較してください。試験時に他の通信も同じDROPルールへ到達した場合、増加分がすべて試験通信とは限らない点にも注意します。

確立済み通信を許可するルールがある場合、既存セッションは終了するまで継続する可能性があります。拒否確認には必ず新しいTCP接続を使用してください。許可元からの接続成功だけでは、他の送信元が拒否されている証明にはなりません。

## 公開時の注意

この文書では実環境のIPアドレス、ホスト名、VPN接続名、証明書Subject、ユーザー名、公開ポートを省略しています。実設定ファイルはGit管理対象外とし、公開リポジトリにはサンプルだけを置いてください。公開前に、他の設定ファイルにも環境固有値や認証情報が含まれていないことを確認してください。特に秘密鍵、PSK、パスワード、証明書ファイルは公開リポジトリへ追加しないでください。
