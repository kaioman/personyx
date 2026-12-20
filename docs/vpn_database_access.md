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

Docker公開ポートはUFWの通常の受信ルールだけでは制御できない場合があります。Dockerの`DOCKER-USER`チェーンを使い、DB公開ポートへの接続を許可するVPNクライアントCIDRだけに限定します。

### リポジトリのファイルをオンプレミスサーバーへ転送する

1. SFTPで、リポジトリの`personyx-service/scripts/vpn/`にある[personyx-db-firewall](../personyx-service/scripts/vpn/personyx-db-firewall)と[personyx-db-firewall.service](../personyx-service/scripts/vpn/personyx-db-firewall.service)をオンプレミスサーバーへ転送します。ファイル名を変えないでください。初回にサンプルから設定ファイルを作る場合は、[personyx-db-firewall.env.sample](../personyx-service/scripts/vpn/personyx-db-firewall.env.sample)も転送します。
2. 実環境の値を記入した`personyx-db-firewall.env`はGit管理対象外です。SFTPの対象に含める場合は、信頼できるオンプレミスサーバーだけに転送されることを確認してください。公開リポジトリへ追加しないでください。
3. [personyx-db-firewall.env.sample](../personyx-service/scripts/vpn/personyx-db-firewall.env.sample)は公開可能な例です。値はサンプルなので、そのまま本番設定に使用しないでください。

### 初回導入: オンプレミスサーバーへインストールする

以下はオンプレミスサーバー上で実行します。`REPOSITORY_DIR`を、SFTPで転送したリポジトリのルートディレクトリに合わせてください。

```bash
REPOSITORY_DIR="$HOME/path/to/repository"
VPN_FILES_DIR="$REPOSITORY_DIR/personyx-service/scripts/vpn"

sudo install -o root -g root -m 755 \
  "$VPN_FILES_DIR/personyx-db-firewall" \
  /usr/local/sbin/personyx-db-firewall
sudo install -o root -g root -m 644 \
  "$VPN_FILES_DIR/personyx-db-firewall.service" \
  /etc/systemd/system/personyx-db-firewall.service
```

`personyx-db-firewall.env`には、スクリプトが必要とする`ALLOWED_SOURCE_CIDR`と`DB_PUBLISHED_PORT`を設定します。ファイルの書式は`KEY=value`です。所有者は`root:root`、権限は`600`とし、通常のSFTP同期で不用意に上書きしないでください。

実設定ファイルをSFTPで転送する場合は、次のように`/etc`へ配置します。

```bash
sudo install -o root -g root -m 600 \
  "$VPN_FILES_DIR/personyx-db-firewall.env" \
  /etc/personyx-db-firewall.env
```

実設定ファイルをSFTPで転送しない場合は、初回のみサンプルをコピーし、オンプレミスサーバー上で実値を設定します。

```bash
sudo install -o root -g root -m 600 \
  "$VPN_FILES_DIR/personyx-db-firewall.env.sample" \
  /etc/personyx-db-firewall.env
sudoedit /etc/personyx-db-firewall.env
```

スクリプトはsystemdの`EnvironmentFile`から設定値を受け取ります。必須の値が未設定の場合は起動に失敗します。ルールの順序は、確立済み通信の許可、指定クライアントの許可、その他のDBポート通信の拒否、関連しない通信の返却とします。

### systemdサービスを有効化する

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now personyx-db-firewall.service
sudo systemctl status --no-pager personyx-db-firewall.service
sudo systemctl is-enabled personyx-db-firewall.service
sudo iptables -S DOCKER-USER
```

ユニットはDockerサービスの起動後にルールを適用し、Dockerサービスの再起動に追従する構成にします。

### 更新: スクリプト、ユニット、設定値を反映する

変更したファイルをSFTPで転送した後、該当するファイルだけを配置し直します。`VPN_FILES_DIR`は前項と同じ値を使用します。

**スクリプトを変更した場合**

```bash
sudo install -o root -g root -m 755 \
  "$VPN_FILES_DIR/personyx-db-firewall" \
  /usr/local/sbin/personyx-db-firewall
```

**systemdユニットを変更した場合**

```bash
sudo install -o root -g root -m 644 \
  "$VPN_FILES_DIR/personyx-db-firewall.service" \
  /etc/systemd/system/personyx-db-firewall.service
sudo systemctl daemon-reload
```

**環境設定値を変更した場合**

```bash
sudo install -o root -g root -m 600 \
  "$VPN_FILES_DIR/personyx-db-firewall.env" \
  /etc/personyx-db-firewall.env
```

実設定ファイルを更新する場合は、サンプルではなくGit管理対象外の`personyx-db-firewall.env`を使います。サンプルで実設定を上書きしないでください。

いずれかのファイルを配置した後、サービスを再起動して内容を反映し、状態とルールを確認します。`daemon-reload`が必要なのはユニットファイルを変更した場合です。

```bash
sudo systemctl restart personyx-db-firewall.service
sudo systemctl status --no-pager personyx-db-firewall.service
sudo iptables -S DOCKER-USER
```

## 7. 接続を検証する

- 許可したVPNクライアントから、オンプレミスサーバーのVPNアドレスとDBホスト公開ポートへ新規TCP接続できることを確認します。
- 許可していない送信元から新規接続できないことを、別の端末から確認します。
- `sudo iptables -vnL DOCKER-USER --line-numbers`でルールとパケットカウンターを確認します。
- Dockerサービスの再起動後もルールが再適用されることを、停止影響を許容できる時間帯に確認します。Docker再起動は稼働中コンテナに影響します。

確立済み通信を許可するルールがある場合、ルール設定前から存在するセッションは終了するまで継続する可能性があります。拒否確認には新しい接続を使用してください。許可元からの接続成功だけでは、他の送信元が拒否されている証明にはなりません。

## 公開時の注意

この文書では実環境のIPアドレス、ホスト名、VPN接続名、証明書Subject、ユーザー名、公開ポートを省略しています。実設定ファイルはGit管理対象外とし、公開リポジトリにはサンプルだけを置いてください。公開前に、他の設定ファイルにも環境固有値や認証情報が含まれていないことを確認してください。特に秘密鍵、PSK、パスワード、証明書ファイルは公開リポジトリへ追加しないでください。
