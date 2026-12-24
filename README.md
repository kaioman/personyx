# Personyx

Personyxは、ペルソナを切り替えながらAIと会話できるDiscord Botと、生成画像を閲覧するWebギャラリーを組み合わせたアプリケーションです。会話にはGeminiを使用し、画像生成にはComfyUIを使用します。ユーザー、ペルソナ、Botプロファイル、会話ログ、生成画像の情報はPostgreSQLで管理します。

このREADMEは、`personyx/bot`、`personyx/shared`、`personyx/web`の実装から確認できる、開発・運用に必要な概要と起動手順をまとめたものです。詳細な設計や仕様は別ドキュメントで管理します。

## 主な機能

- Discordのメッセージを受信し、ペルソナ設定を反映したGeminiの応答を返す
- チャンネルとユーザーごとに会話セッションを保持する
- Discordスラッシュコマンド`/dressup`で、レーティングを選択して画像を生成する
- ComfyUIのワークフローを実行し、生成画像とメタデータを保存する
- Discord OAuth2でWebサイトにログインする
- ログインユーザー自身の生成画像をギャラリーで閲覧・絞り込み・拡大・ダウンロードする
- ペルソナ、Botプロファイル、ワークフローをDBからユーザー単位で解決する

## システム構成

```text
Discordユーザー
	 |
	 v
Discord Bot ---- Gemini API
	 |
	 +----------- ComfyUI API ---- 生成画像
	 |
	 +----------- PostgreSQL
							  ^
							  |
Browser -- Nginx --> Flask Web -- Discord OAuth2
```

Docker Composeでは次のサービスを起動します。

| サービス | 役割 | デフォルト公開ポート |
| --- | --- | --- |
| `personyx_db` | PostgreSQL 12。アプリデータを保存 | `5211`（コンテナ内`5432`） |
| `personyx_bot` | Discord Bot、AI対話、画像生成要求 | なし |
| `personyx_web` | Flask Web、認証、ギャラリー | `5000` |
| `nginx` | HTTPS終端とWebへのリバースプロキシ | `80`、`443` |

BotとWebは同じPostgreSQLを利用します。Webコンテナの起動時には`alembic upgrade head`が実行されてからFlaskアプリが起動します。

## ディレクトリ

```text
personyx/
├─ bot/       Discord Bot、AI対話、画像生成、ペルソナ設定
├─ shared/    BotとWebで共有するアプリ初期化・設定
└─ web/       Flaskアプリ、DBモデル、認証、ギャラリー

personyx-service/
├─ docker-compose.yml          開発・運用用サービス定義
├─ docker-compose.override.yml 開発時の追加設定
├─ Dockerfile.bot
├─ Dockerfile.web
├─ postgres-init/              DB・スキーマの初期化SQL
└─ nginx/                      リバースプロキシ設定
```

### Bot

- `bot/main.py`が起動エントリポイントです。
- `MessageCog`が通常メッセージを受信し、ペルソナからシステム指示を構築してGeminiへ送信します。
- `PersonaService`は、ユーザーに割り当てられたDB上のペルソナを優先し、見つからない場合はJSONファイルへフォールバックします。
- `/dressup`はレーティング選択メニューを表示し、`ComfyUIService`でワークフローを実行します。
- `/start_comfyui`は`APP_ENV=dev`の場合のみ、既存の`runpod-comfyui-standard-cu130`を起動します。コンテナ名の指定や他のDocker操作には対応しません。
- 生成画像は`bot/gen_images`に保存され、画像メタデータはDBに登録されます。
- `/dressup_debug`はワークフローファイルを直接指定するデバッグ用コマンドです。

### Web

- `web/app.py`のFlaskアプリファクトリでDB、Blueprint、リバースプロキシ対応を初期化します。
- `/`はトップページ、`/images`は画像ギャラリーです。
- `/login`、`/callback`、`/logout`でDiscord OAuth2ログインを処理します。
- `/gen_images/<filename>`で生成画像を配信します。
- 未ログイン時は画像一覧を表示せず、ログインユーザーの画像だけを最大200件取得します。レーティングと`scene_id`で絞り込めます。

### Shared

`shared/configs/initialize_app.py`が、プロジェクトルートの解決、`personyx-service/.env`の読み込み、暗号化設定を含むアプリ設定の初期化を担当します。BotとWebはこの共有初期化処理を経由して設定を取得します。

Docker制御サービスだけがDockerソケットへアクセスします。Botからは内部ネットワーク上の固定操作APIのみを利用します。Dockerソケットはホストに対する強い権限を持つため、このサービスのコードとアクセスネットワークを限定して管理してください。

## 前提条件

- Docker DesktopおよびDocker Compose
- DiscordアプリケーションとBotトークン
- Discord OAuth2のクライアント設定（Webログインを使う場合）
- Geminiを利用するためのGoogle Cloud / Vertex AI設定
- 画像生成に使うComfyUIサーバーとAPI接続設定
- 暗号化設定の復号に必要な鍵・認証情報

Pythonをホストで直接実行する場合は、BotとWebそれぞれの`requirements.txt`をインストールしてください。ただし、依存サービス・環境変数・パス設定が必要なため、通常はComposeでの起動を推奨します。

## 起動手順

1. `personyx-service/.env`と、必要に応じて`personyx-service/.env.dev`または`.env.prod`を用意します。値はリポジトリ内のCompose定義で参照される環境変数に合わせて設定してください。
2. Google Cloudの認証情報、秘密鍵、Discord設定、Gemini設定、ComfyUI設定を環境に配置します。秘密情報はコミットしないでください。
3. 開発環境では、`personyx-service`ディレクトリで次を実行します。

	```powershell
	docker-compose --env-file .\.env --env-file .\.env.dev up -d
	```

4. Webを確認します。

	- Composeへ直接アクセスする場合: `http://localhost:5000/`
	- Nginxを使用する場合: `http://local.personyx/`または設定済みのHTTPS URL

5. DiscordサーバーへBotを追加し、Botがオンラインになったことを確認します。メッセージ応答にはDiscord Developer PortalでMessage Content Intentを有効にする必要があります。

停止する場合は、同じディレクトリで次を実行します。

```powershell
docker-compose --env-file .\.env --env-file .\.env.dev down
```

### WindowsブラウザーからWSL2上のNginxへHTTPS接続する場合

Windowsブラウザーで`https://local.personyx`へ接続する場合は、Windows側でmkcertを使って証明書を発行します。ChocolateyまたはScoopでmkcertをインストールします。

Chocolateyを使う場合:

```powershell
choco install mkcert
```

Scoopを使う場合:

```powershell
scoop bucket add extras
scoop install mkcert
```

インストール後、ブラウザーを使用するWindowsユーザーとしてPowerShellでローカルCAを信頼させます。

```powershell
mkcert -install
```

続けて、PowerShellで証明書と秘密鍵をユーザーディレクトリに作成します。

```powershell
$work = Join-Path $env:USERPROFILE 'personyx-certs'
New-Item -ItemType Directory -Force $work | Out-Null

mkcert `
  -cert-file (Join-Path $work 'fullchain.pem') `
  -key-file (Join-Path $work 'privkey.pem') `
  local.personyx
```

生成した`fullchain.pem`と`privkey.pem`を、WSL2側の`personyx-service/certs/`へ上書きコピーします。WSL2のファイルには、Windowsのエクスプローラーから`\\wsl.localhost\<ディストリビューション名>\home\<Linuxユーザー名>\dev\036 personyx\personyx\personyx-service\certs\`でアクセスできます。ディストリビューション名は`wsl --list --quiet`で確認できます。

コピー後、WSL2のターミナルでNginxを再作成し、新しい証明書を読み込ませます。

```bash
cd "/home/<Linuxユーザー名>/dev/036 personyx/personyx/personyx-service"
chmod 600 certs/privkey.pem
docker compose --env-file .env --env-file .env.dev up -d --force-recreate nginx
```

`privkey.pem`は秘密鍵として扱い、共有やコミットをしないでください。mkcertのCA秘密鍵`rootCA-key.pem`はWSL2側へコピーしないでください。

### イメージのビルド・再作成

Dockerfileや`requirements.txt`を変更した場合は、依存パッケージを含めてイメージを再ビルドし、コンテナを再作成してください。依存パッケージを確実に再解決するには、`personyx-service`ディレクトリで`--no-cache`を指定します。

開発環境でBotイメージを再ビルドして再作成する例です。

```powershell
docker-compose --env-file .\.env --env-file .\.env.dev build --no-cache personyx_bot
docker-compose --env-file .\.env --env-file .\.env.dev up -d --force-recreate personyx_bot
```

Webも変更した場合は、対象サービス名に`personyx_web`を指定して同様に実行します。本番環境では`.env.dev`を`.env.prod`に置き換えてください。

## バージョンとリリース

アプリケーションのバージョンは、リポジトリルートの`tbump.toml`で管理します。
バージョン更新とGitタグの作成手順は[運用手順](docs/reference/operations.md)を参照してください。

## Discordでの利用

### AI対話

Botが参加しているチャンネルにメッセージを送ると、ペルソナ設定を反映したAI応答がDiscord Embedで返ります。Bot自身のメッセージは処理されません。会話セッションはチャンネルとアプリ内ユーザーの組み合わせで管理され、起動中は履歴を保持します。

### 画像生成

1. `/dressup`を実行します。
2. 表示されたメニューからレーティングを選択します。
3. ペルソナの設定とComfyUIワークフローに基づいて画像が生成されます。
4. 生成画像はDiscordへ送信され、DBと`bot/gen_images`に保存されます。

画像を保存するには、対象DiscordアカウントがWebサイトで一度ログインして、アプリ内ユーザーとして登録されている必要があります。未登録ユーザーの場合、生成画像のDB保存は失敗します。

### ComfyUIの状態確認

開発環境では`/status_comfyui`を実行すると、固定対象コンテナのDocker状態とComfyUI APIの応答状態をEmbedで確認できます。応答は実行者だけに限られます。

## 設定

Composeで主に利用する設定項目は次のとおりです。実際の値や秘密情報は環境に合わせて設定してください。

| 設定 | 用途 |
| --- | --- |
| `DATABASE_URL` | PostgreSQL接続先。未指定時のコンテナ内既定値は`personyx_pg12` |
| `DISCORD_REDIRECT_URI` | Discord OAuth2コールバックURL |
| `DISCORD_AUTH_BASE`、`DISCORD_TOKEN_URL`、`DISCORD_USER_API` | Discord OAuth2のエンドポイント |
| `DISCORD_SCOPE` | OAuth2で要求するスコープ |
| `PERSONA_NAME` | 起動時の既定ペルソナ名。既定値は`Aoi` |
| `PERSONA_CONF_DIR` | ペルソナ設定ディレクトリ |
| `PERSONA_CHAT_DIR` | Botが実際に参照するチャット用ペルソナディレクトリ。コード上の綴りに合わせた名前 |
| `INSTRUCTION_PATH` | システム指示JSONのパス |
| `GEN_IMAGES_DIR` | Webから配信する生成画像ディレクトリ |
| `ITEMS_PER_PAGE` | ギャラリーの1ページ表示件数。既定値は`24` |
| `TEMPERATURE` | Geminiチャットの温度。既定値は`0.9` |
| `VIEW_TIMEOUT` | 画像生成メニューのタイムアウト秒数。既定値は`60` |
| `GCP_*`、`GOOGLE_APPLICATION_CREDENTIALS` | Google Cloud / Vertex AI認証・プロジェクト設定 |

Botのペルソナ設定は、主に`bot/configs/personas/<名前>/`に配置します。ここには`persona.json`、`character_spec.json`、プロンプト素材、ComfyUIワークフローが含まれます。DBに有効なユーザー割り当てがある場合は、DBのペルソナ・ワークフロー設定が優先されます。

## データベースとマイグレーション

初回起動時に`postgres-init/`のSQLで、`personyx_pg12`データベース、`personyx`スキーマ、`pgcrypto`拡張を作成します。テーブル構造の変更は`personyx/web/alembic/versions/`で管理します。

モデルを変更した場合は、まずAlembicのリビジョンファイルを生成します。`personyx/web/alembic/env.py`で対象モデルがimportされ、`BaseModel.metadata`に登録されている必要があります。

```powershell
docker-compose --env-file .\.env --env-file .\.env.dev run --rm --no-deps personyx_web alembic revision --autogenerate -m "変更内容"
```

生成された`personyx/web/alembic/versions/`内のファイルを確認してから、マイグレーションを適用します。
 
```powershell
docker-compose --env-file .\.env --env-file .\.env.dev run --rm --no-deps personyx_web alembic upgrade head
```

主なモデルは、ユーザー、外部認証アカウント、Botプロファイルグループ、Botプロファイル、ユーザーへのプロファイル割り当て、ペルソナ、ワークフロー、生成画像、会話ログです。

## ログとトラブルシューティング

コンテナの状態とログは次で確認できます。

```powershell
docker-compose ps
docker-compose logs -f personyx_web
docker-compose logs -f personyx_bot
```

コンテナが再起動ループに入る場合、以下のコマンドでエントリーポイントを上書きしてコンテナを起動可能です。

```powershell
docker-compose --env-file .env --env-file .env.dev run --rm --no-deps --entrypoint sh personyx_bot
docker-compose --env-file .env --env-file .env.dev run --rm --no-deps --entrypoint sh personyx_web
```

確認ポイント:

- Webに接続できない場合は、`personyx_web`の起動状態、`DATABASE_URL`、マイグレーション結果を確認する
- Discordログインが失敗する場合は、リダイレクトURLとOAuth2エンドポイント、Webのセッションキーを確認する
- Botが応答しない場合は、Botトークン、Message Content Intent、Gemini認証、`PYTHONPATH`を確認する
- 画像生成に失敗する場合は、ComfyUIの接続先、ワークフローJSON、ペルソナの設定パス、`gen_images`の書き込み権限を確認する
- ギャラリーに画像が出ない場合は、Webログイン済みのユーザーとDiscordアカウントの紐付け、およびDBの画像レコードを確認する

サーバーのVPN監視・再接続とcron登録については、[運用手順](docs/reference/operations.md)を参照してください。

## ライセンス

ライセンス情報は[LICENSE](LICENSE)を参照してください。
