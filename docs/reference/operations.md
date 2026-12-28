# 運用手順

## バージョン更新とGitタグ作成

本番リリースのバージョンは、Semantic Versioningの`MAJOR.MINOR.PATCH`形式で管理します。
バージョンの正本はリポジトリルートの`tbump.toml`です。

### 準備

1. `pipx install tbump`でtbumpをインストールします。
2. `release`ブランチへ切り替え、リモートの最新状態に更新します。
3. 最新の`main`ブランチを`release`へマージします。競合があれば解消します。
4. 作業ツリーに未コミットの変更がないことを確認し、リリース対象の動作確認を行います。
5. `tbump current-version`で現在のバージョンを確認します。

### バージョン更新

更新後のバージョンを指定して実行します。たとえば、現在が`0.1.0`で次のバージョンが`0.1.1`の場合:

```bash
tbump 0.1.1
```

確認画面でバージョン差分を確認してください。承認すると、tbumpはバージョン更新コミットを作成し、`v0.1.1`の注釈付きGitタグを作成して、現在のブランチとタグをリモートへpushします。対象ブランチ、差分、push先を確認してから承認してください。

実行後は、次のコマンドでタグと作業ツリーを確認します。

```bash
git show --no-patch --decorate v0.1.1
git status --short
```

### 本番デプロイ（手動・SFTP）

GitHub Actionsによる自動デプロイは行いません。tbumpによるバージョン更新とタグ作成が完了した後、次の手順で本番環境へ反映します。

1. `release`ブランチ上で、今回のリリースタグが意図したコミットを指していることを確認します。作業ツリーに未コミットの変更がないことも確認します。
2. DBスキーマ変更を含むリリースでは、ファイル同期前に本番DBをバックアップします。
3. VS CodeでSFTPの接続先が本番環境であることを確認します。転送対象と除外設定を確認し、本番固有の環境設定、認証情報、DBファイル、ログなどを誤って上書き・転送しないようにします。`.gitignore`がSFTP拡張機能の除外設定として使われるとは限らないため、別途確認してください。
4. PCまたはWSLを再起動した後、最初のSFTP接続を行う前に、SFTP接続に使う秘密鍵をSSH agentへ登録してください。
5. `Ctrl + Shift + P`を押し、`SFTP: Sync Local -> Remote`を選択してファイルを同期します。転送内容を事前確認できる場合は、差分を確認してから実行してください。
6. 同期後、`personyx-service`ディレクトリで起動スクリプトを実行します。初回は実行権限を付与してから実行してください。Dockerfileや依存パッケージを変更した場合は、対象イメージの再ビルドも必要です。
   `chmod 755 ./scripts/up.sh`
   `./scripts/up.sh`
7. Webの起動ログでAlembicマイグレーションとアプリケーションの起動結果を確認し、WebへのアクセスとBotのオンライン状態・応答を確認します。
8. 問題が発生した場合は、直前のリリースへ戻します。DBマイグレーションを含む場合、コードだけ戻してもDBは元に戻らないため、事前に決めたDB復旧手順に従います。

注:
- 初回導入時は、仮の`0.1.0`と例示コマンドのバージョンを、採用する初期バージョンに合わせてください。
- tbumpは通常、承認後にブランチとタグをpushします。ローカルでタグだけ作るツールではないため、実行前にリモート設定と権限も確認してください。
- tbumpのGitHubプロジェクトはCodebergへの移行を案内しています。導入時には[現在の公式情報](https://codeberg.org/your-tools/tbump)とPyPIの配布状況を確認してください。

SSH agentへ秘密鍵を登録するコマンド:
```bash
ssh-add ~/.ssh/pyhub_key/id_ed25519
```
- コマンド実行後、パスフレーズを聞かれるので入力する（パスフレーズを設定している場合）
- 鍵の保存場所に応じてパスを読み替える

#### WSLの`.bashrc`設定例

以下は、WSLユーザーの`~/.bashrc`に追加する個人用設定例です。

```bash
# pyenvのインストール先と初期化
export PYENV_ROOT="$HOME/.pyenv"
[[ -d $PYENV_ROOT/bin ]] && export PATH="$PYENV_ROOT/bin:$PATH"
eval "$(pyenv init - bash)"

# docker-composeをDocker Compose V2のエイリアスとして登録
alias docker-compose="docker compose"

# 固定パスで ssh-agent のソケットを管理
export SSH_AUTH_SOCK="$HOME/.ssh/agent.sock"

ssh-add -l >/dev/null 2>&1
agent_status=$?
if [ "$agent_status" -eq 2 ]; then
  rm -f "$SSH_AUTH_SOCK"
  eval "$(ssh-agent -a "$SSH_AUTH_SOCK" -s)" >/dev/null
fi
```

設定内容:

- `PYENV_ROOT`と`PATH`を設定し、`pyenv init - bash`でBashにpyenvを初期化します。これにより、pyenvで選択したPythonバージョンをシェルで利用できます。
- `docker-compose`を`docker compose`のエイリアスとして登録します。Docker Compose V2を使いながら、従来の`docker-compose`コマンド表記を利用できます。
- SSH agentを`~/.ssh/agent.sock`で起動します。登録した鍵はWSLの停止・再起動までagent上で利用できます。

この設定例では、`keychain --eval`を併用しないでください。`SSH_AUTH_SOCK`が別のソケットパスに変更され、SFTP設定と一致しなくなる場合があります。WSLを再起動した後は、新しいターミナルで上記の`ssh-add`コマンドを実行してください。

## Docker Contextを使った本番サーバーの操作

ローカルPCからSSH経由でDocker Contextを作成し、pyhub上のDockerコンテナを操作します。

### SSH接続設定

`~/.ssh/config`に接続先を登録します。

```ssh-config
Host pyhub-remote-dev
  HostName 192.168.3.25
  User uw0318
  Port 52318
  IdentityFile ~/.ssh/pyhub_key/id_ed25519
```

秘密鍵はローカルに保管し、リポジトリには登録しないでください。

### Contextの作成と接続確認

リモートサーバー用のDocker Contextを作成します。ここではremote-serverという名称で作成します。

```bash
docker context create remote-server --docker "host=ssh://pyhub-remote-dev"
```

作成したContextと接続先を確認し、本番サーバー上のコンテナ一覧を取得できることを確認します。

```bash
docker context ls
docker context inspect remote-server
docker --context remote-server ps
```

### Contextの切り替えと操作

`docker context use remote-server`を実行すると、以後のContextを指定しないDockerコマンドは本番サーバーを対象にします。`docker ps`などを実行する前に、`docker context show`または`docker context ls`で選択中のContextを確認してください。

```bash
docker context use remote-server
docker context show
docker ps
```

誤操作を避けるため、Contextを切り替えずに操作する場合は、コマンドごとに`--context remote-server`を指定します。

```bash
docker --context remote-server ps -a
docker --context remote-server logs --tail 100 <コンテナ名>
docker --context remote-server restart <コンテナ名>
```

ローカルのDocker Contextに戻す場合は、次を実行します。

```bash
docker context use default
```

### ローカル用のDocker Contextを作成する

defaultのDocker Contextとは別にローカル用のDocker Contextを作成します。ここではlocalという名称で作成します。

```bash
docker context create local --docker "host=unix:///var/run/docker.sock"
```

### BashプロンプトにContextを表示

Bashの`~/.bashrc`に設定を追加すると、プロンプトに現在のDocker Context名を表示できます。Context名に小文字の`remote`を含む場合は赤色、それ以外は緑色で表示します。

`~/.bashrc`を開きます。

```bash
nano ~/.bashrc
```

既存の設定を残したまま、末尾に次の内容を追加します。

```bash
__update_docker_context_prompt() {
  local context
  if ! context=$(docker context show); then
    DOCKER_CONTEXT_LABEL='context-error'
    DOCKER_CONTEXT_COLOR=$'\e[31m'
    return 1
  fi

  DOCKER_CONTEXT_LABEL=$context
  if [[ $context == *remote* ]]; then
    DOCKER_CONTEXT_COLOR=$'\e[31m'
  else
    DOCKER_CONTEXT_COLOR=$'\e[32m'
  fi
}

PROMPT_COMMAND=__update_docker_context_prompt
PS1='\[${DOCKER_CONTEXT_COLOR}\][${DOCKER_CONTEXT_LABEL}]\[\e[0m\] \u@\h:\w\$ '
```

既に`PROMPT_COMMAND`を設定している場合は、上記の代入で既存の設定を上書きしないよう、既存の処理から`__update_docker_context_prompt`も呼び出してください。`PS1`の設定例は現在のプロンプト表示を置き換えます。

設定を反映します。

```bash
source ~/.bashrc
docker context show
```

Context名がプロンプトに表示され、`remote`を含む名前が赤色になっていることを確認してください。`remote`の判定は大文字と小文字を区別します。

注意: SSH接続先の別名`pyhub-remote-dev`は`~/.ssh/config`内の`Host`名であり、実際の接続先は本番サーバーです。別名だけでは本番・開発環境を判別できないため、必ずDocker Context名も確認してください。

## 暗号化設定からPostgreSQL用ファイルを生成して起動する

秘密情報は環境に対応する暗号化設定ファイルに設定します。

- `personyx_db.postgres_password`: PostgreSQL管理ユーザーのパスワード
- `personyx_db.app_db_password`: アプリ用DBユーザーのパスワード
- `personyx_db.database_url`: Bot、Web、Alembicが使うDB接続URL
- `personyx_web.flask_secret_key`: Flaskセッション署名鍵

`database_url`に含まれるアプリ用DBパスワードは、`app_db_password`と一致させてください。

`.env`には秘密値を残しません。`POSTGRES_DB`、`POSTGRES_USER`、`PERSONYX_SECRET_HOST_DIR`、`PERSONYX_POSTGRES_GID`などの非機密設定を残します。
`PERSONYX_SECRET_HOST_DIR`はリポジトリ外のディレクトリを指定してください。
`PERSONYX_POSTGRES_GID`はPostgreSQLコンテナ内の`postgres`グループIDに合わせます。

起動スクリプトは常に`.env`を読み込みます。環境別の追加設定が必要な場合は、
`--env-file`で指定します。追加ファイルの値は`.env`の値を上書きします。
指定するファイルのパスは`personyx-service`ディレクトリからの相対パスです。

例: 開発環境では`./scripts/up.sh --env-file .env.dev`、
本番環境では`./scripts/up.sh --env-file .env.prod`を実行します。
追加ファイルが不要な場合は`./scripts/up.sh`を実行します。

起動時は`./scripts/up.sh`を使います。このスクリプトは既存のBotイメージを
一時実行し、暗号化設定から`POSTGRES_PASSWORD`と`APP_DB_PASSWORD`を読み込みます。
値は`PERSONYX_SECRET_HOST_DIR`にファイルとして書き出され、その後Composeが起動します。
PostgreSQLコンテナはこのディレクトリを読み取り専用でマウントします。

スクリプト実行後、`docker compose ps`でPostgreSQLがhealthyであることを確認します。
秘密値を確認するためにファイルの内容を表示したり、ログへ出力したりしないでください。

PostgreSQLの初期化スクリプトは、データディレクトリが空の場合にのみ実行されます。
暗号化設定のパスワードを更新しても、既存DBのユーザーパスワードは自動では変更されません。
既存DBの認証情報を変更する場合は、別途DB側のパスワード更新が必要です。

## PostgreSQLヘルスチェック

`personyx_db`のヘルスチェックでは、
`personyx-service/scripts/postgres-healthcheck.sh`をコンテナ内の
`/usr/local/bin/postgres-healthcheck.sh`へ読み取り専用でマウントして実行します。

バインドマウントではホスト側のファイル権限が引き継がれるため、本番環境への配置後、
Composeを起動する前に実行権限を付与してください。

```bash
cd personyx-service
sudo chmod 755 ./scripts/postgres-healthcheck.sh
```

権限を確認する場合は、次のコマンドを実行します。

```bash
stat -c '%a %n' ./scripts/postgres-healthcheck.sh
```

出力された権限が`755`であることを確認してから、`personyx_db`を起動してください。

## VPN監視・再接続

Ubuntuサーバー上で、NetworkManagerが管理するVPN接続を1分間隔で監視します。
VPNが切断されている、またはVPNがアクティブで疎通確認が5回失敗した場合は再接続スクリプトを実行します。

対象VPN接続:

- 接続名: `badcompany2-IKEv2-tls`
- 管理方式: NetworkManager
- 再接続方法: `nmcli connection up`
- 疎通確認先: `https://10.0.0.63/`

### スクリプトの配置

以下のスクリプトをUbuntuサーバーへ配置します。

- `/usr/local/sbin/check-vpn.sh`
- `/usr/local/sbin/reconnect-vpn.sh`

実行権限を付与します。

```bash
sudo chmod 755 /usr/local/sbin/check-vpn.sh
sudo chmod 755 /usr/local/sbin/reconnect-vpn.sh
```

### スクリプトを更新した場合

この環境では、リポジトリを`~/docker/personyx`に配置しています。
スクリプトを修正した後、次のコマンドで`/usr/local/sbin/`の実行ファイルを更新してください。
`install`により、所有者は`root:root`、権限は`755`に設定されます。

```bash
sudo install -o root -g root -m 755 ~/docker/personyx/personyx-service/scripts/check-vpn.sh /usr/local/sbin/check-vpn.sh
sudo install -o root -g root -m 755 ~/docker/personyx/personyx-service/scripts/reconnect-vpn.sh /usr/local/sbin/reconnect-vpn.sh
```

### 監視スクリプト

`check-vpn.sh` は、対象VPNがNetworkManager上でアクティブか確認します。

- VPNが非アクティブの場合は、`reconnect-vpn.sh`を実行します。
- VPNがアクティブの場合は、`https://10.0.0.63/`へHTTPSリクエストを行います。プロキシは使用せず、証明書検証は行いません。
- 疎通確認は最大5回行います。各リクエストの接続タイムアウトは3秒、全体のタイムアウトは4秒です。失敗時の待機時間は2秒、4秒、8秒、16秒と延長します。1回でも成功すれば監視を終了し、5回すべて失敗した場合は再接続スクリプトを実行します。
- `curl --fail`によりHTTP 400以上は失敗として扱います。証明書検証を無効にする`--insecure`を使用しているため、TLS証明書の有効性は確認しません。

5回すべて失敗した場合の疎通確認処理は最大約50秒 (curlのタイムアウト合計20秒と待機時間合計30秒) です。

### 再接続後のクールダウン

再接続スクリプトの終了後、監視スクリプトは再接続時刻を`/run/vpn-monitor.last-reconnect`に記録します。記録から300秒間は監視処理をスキップし、再接続を繰り返さないようにします。再接続スクリプトが失敗した場合もクールダウンの対象です。

`/run`は再起動時に初期化されるため、サーバー再起動後はクールダウン状態がリセットされます。

### 再接続スクリプト

`reconnect-vpn.sh` は、VPNがアクティブな場合、まず`nmcli connection down`で切断してから`nmcli connection up`で再接続します。
VPNがすでに非アクティブの場合は、切断処理を行わず接続を開始します。
切断に失敗した場合、その試行では接続処理へ進まず、失敗として再試行します。
接続または切断に失敗した場合は最大4回試行し、再試行までの待ち時間を5秒、10秒、20秒と延長します。
`nmcli`の各操作のタイムアウトは30秒です。
`nmcli connection down`のタイムアウトは15秒、`nmcli connection up`のタイムアウトは30秒です。
端末から実行する場合、接続コマンドには`--ask`を付け、必要な情報を対話入力できます。
cronなどの非対話実行では`--ask`を付けないため、必要な認証情報はNetworkManagerから対話なしで利用できる状態にしてください。

VPN接続に成功すると、`nm-xfrm-*` に一致するインターフェースを検出し、
そのインターフェースのMTUを`1370`に設定した後、
`10.0.0.0/24`への経路を設定します。既存の経路がある場合は置き換えます。
インターフェースを検出できない場合、MTU設定と経路設定は行われません。

VPN接続が成功すれば、インターフェースの検出やMTU・経路設定に失敗しても
スクリプトは終了コード`0`を返します。再接続後は、必要に応じて次のコマンドで
MTUと経路を確認してください。

```bash
ip link show <XFRMインターフェース名>
ip route show 10.0.0.0/24
```

### 権限

cronから再接続する場合は、rootのcrontabへ登録します。

```bash
sudo crontab -e
```

rootのcrontabから実行するため、スクリプト内の`nmcli`に`sudo`を付ける必要はありません。
一般ユーザーのcrontabから`sudo`を実行すると、パスワード入力ができず失敗する可能性があります。

### cronへの登録

rootのcrontabへ、次の設定を追加します。

```text
* * * * * /usr/bin/flock -n /run/vpn-monitor.lock /usr/local/sbin/check-vpn.sh
```

`flock`により、前回の監視処理が終了していない場合の重複実行を防止します。

### 手動確認

VPN接続の登録名と現在の接続状態を確認します。

```bash
nmcli connection show
nmcli -g NAME connection show --active
```

監視スクリプトを手動実行します。

```bash
sudo /usr/local/sbin/check-vpn.sh
```

### ログ確認

監視・再接続のログは、`logger`でsystemd journalへ出力されます。

```bash
sudo journalctl -t vpn-monitor -t vpn-reconnect -n 30
```

### 注意事項

- VPN接続名を変更した場合は、両方のスクリプトの`VPN_NAME`を更新する
- VPNプロファイルの秘密情報や認証情報をリポジトリへ登録しない
- 疎通確認先やポートを変更した場合は、`check-vpn.sh`と本手順の両方を更新する
- クールダウン中は疎通確認もスキップされる。監視を手動で再実行する場合は、必要に応じて`/run/vpn-monitor.last-reconnect`を削除してから監視スクリプトを手動実行する

クールダウンファイル削除コマンド:
```bash
sudo rm -f /run/vpn-monitor.last-reconnect
```

## Webギャラリーへの遷移がタイムアウトする場合

### 症状

トップページは表示できるが、`/images`へのアクセスがブラウザーのNetwork
タブで`pending`のままになる場合があります。

今回の事例では、次の状態でした。

- `Images`テーブルは空だったが、DB接続とSELECTは成功した
- Webコンテナ内部から`/images`へアクセスすると`200`で3267バイト取得できた
- OCIサーバー上のApache経由ではHTTPヘッダーだけ受信し、本文が受信できなかった
- バックエンドへの直接アクセスでも、`Content-Length: 3267`に対して本文が0バイトのままタイムアウトした
- バックエンド側のtcpdumpでは、レスポンスの一部が再送され続けていた

### 切り分け手順

1. Webコンテナ内部からFlaskへ直接アクセスし、アプリケーション処理を確認する。

   `curl -v --max-time 10 http://127.0.0.1:5000/images`

2. `Images`テーブルの件数とクエリを確認する。

   `select count(*) from images`

3. OCIサーバーからバックエンドの`5000`番ポートへ直接アクセスする。

   `curl -v --http1.1 --connect-timeout 5 --max-time 15 http://<バックエンドサーバーのVPN内IP>:5000/images`

4. OCIサーバーとバックエンドの両方でTCP通信を確認する。

   `sudo tcpdump -ni any 'host <OCIサーバーのVPN内IP> and port 5000'`

5. バックエンドからOCIへの経路を確認する。

   `ip route get <OCIサーバーのVPN内IP>`

6. 経路情報からXFRMインターフェース名を確認する。
   
   `ip route get <OCIサーバーのVPN内IP>`

   出力例:

   `xx.x.x.xx dev xx-xfrm-9999999 table 220 src 192.168.x.xxx`

   この例では、`dev`の後ろに表示された
   `xx-xfrm-9999999`がXFRMインターフェース名です。    
   
   インターフェースの詳細を確認する場合:

   `ip -d link show xx-xfrm-9999999`

7. XFRMインターフェースのMTUを確認する。

   `ip link show <XFRMインターフェース名>`
   
   出力例:

   18: show xx-xfrm-9999999@NONE: <NOARP,UP,LOWER_UP> mtu 1300 qdisc noqueue state UNKNOWN mode DEFAULT group default qlen 1000 link/none
   
   mtu 1300の表記があるのでmtu=1300であることが確認できる
   
### 暫定復旧

VPN/IPsec経路でレスポンス本文が再送され続ける場合は、バックエンドの
XFRMインターフェースのMTUを一時的に下げて再試行します。

   `sudo ip link set dev <XFRMインターフェース名> mtu 1300`

この設定は一時的なものです。VPNを再接続すると、`reconnect-vpn.sh`により
MTUは`1370`に設定されます。

復旧後にMTUを`1400`へ戻しても通信できる場合がありますが、経路キャッシュや
VPN/XFRMの状態が更新された影響の可能性があるため、`1400`で恒久的に解決した
とは判断しないでください。

### 恒久対策の検討

- VPN接続またはXFRMインターフェースのMTUを実効経路に合わせて固定する
- VPN再接続後にXFRMインターフェースのMTUを`1370`に設定し、
  `10.0.0.0/24`への経路を設定する処理は`reconnect-vpn.sh`に実装済み
- VPN経路でTCP MSSクランプを設定する
- DockerネットワークのMTUとVPN経路の実効MTUを確認する
- VPN再接続、Dockerネットワーク再作成、サーバー再起動後にも`/images`の取得を確認する

MTU変更は通信経路全体に影響するため、恒久設定にする前に、通常のWebアクセス、
DB接続、BotからVPN経由で行う通信を確認してください。
