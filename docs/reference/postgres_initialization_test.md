# PostgreSQL初期化スクリプトのテスト手順

## 目的

PostgreSQLの初回初期化時に、`docker-entrypoint-initdb.d`へ配置した初期化スクリプトが正常に実行されることを確認します。

この手順は、Composeが使用する既存の`../pg12_data`とは別の、一時的な名前付きDockerボリュームを使います。既存DBのデータや認証情報を変更せず、新規DB作成時の処理を検証できます。

## 注意事項

- テストには本番・開発用のパスワードを使わず、テスト専用の値を使います。
- パスワードをチャット、Git、コマンド引数へ貼り付けないでください。
- 初期化スクリプトは、空のデータディレクトリに対する初回起動時だけ実行されます。既存DBのパスワード変更には使えません。
- `../pg12_data`やそのバックアップをテストに使わないでください。
- `docker compose down -v`、`docker volume prune`は実行しないでください。この手順で作ったテスト用ボリュームだけを個別に削除します。

## 1. 作業ディレクトリへ移動する

リポジトリ内の`personyx-service`へ移動し、初期化ファイルが存在することを確認します。

```bash
cd "/path/to/repository/personyx-service"
pwd
ls -l postgres-init
```

`postgres-init/01-create-db.sh`と`postgres-init/02-init-db.sql`が一覧にあることを確認してください。`/path/to/repository`は実際のリポジトリの場所に置き換えます。

## 2. 設定とスクリプトを検証する

```bash
docker compose config --quiet
bash -n postgres-init/01-create-db.sh
test -x postgres-init/01-create-db.sh
```

- `docker compose config --quiet`はCompose設定と必須変数を検証します。成功時に出力がないのは正常です。展開後の設定を表示する`docker compose config`は秘密値を含む可能性があるため、出力を共有しないでください。
- `bash -n`はシェルスクリプトを実行せずに構文だけを確認します。
- `test -x`は初期化スクリプトに実行権限があることを確認します。失敗した場合は実行権限を設定し、再確認します。

## 3. テスト専用の環境ファイルを作る

`mktemp`で一時ファイルを作成し、他のユーザーが読めない権限にします。

```bash
umask 077
TEST_ENV_FILE="$(mktemp)"
chmod 600 "$TEST_ENV_FILE"
vi "$TEST_ENV_FILE"
```

ファイルには次の環境変数を設定します。値は説明用のプレースホルダーなので、そのまま使わず、テスト専用の異なるランダム値に置き換えてください。

```dotenv
POSTGRES_DB=postgres
POSTGRES_USER=postgres
POSTGRES_PASSWORD=<テスト専用の管理者パスワード>
APP_DB_PASSWORD=<テスト専用のアプリ用パスワード>
```

例えば、Pythonの`secrets`でURLセーフなランダム値を生成できます。コマンドを2回実行し、管理者用とアプリ用に別々の値を使います。

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
```

このテストは`DATABASE_URL`を使わず、各ロールで直接接続確認します。生成したパスワードはテスト用環境ファイルにだけ記入し、画面共有やチャットへ貼らないでください。

## 4. 専用のデータボリュームでテストDBを起動する

初期化ファイルの絶対パスと、このテスト専用のコンテナ名・ボリューム名を作ります。

```bash
INIT_DIR="$(realpath postgres-init)"
TEST_ID="$(date +%s)-$$"
TEST_CONTAINER="personyx-db-init-test-$TEST_ID"
TEST_VOLUME="personyx-db-init-test-$TEST_ID"
```

`realpath`はマウントに使うディレクトリを絶対パスにします。`TEST_ID`を使って固有名を作るため、別のテスト資材と区別できます。

名前付きボリュームを作成します。

```bash
docker volume create "$TEST_VOLUME"
```

このボリュームはテスト用DBのデータ保存先です。Composeで開発・本番DBに使うホスト側の`../pg12_data`とは別物です。

PostgreSQL 12コンテナを起動します。ホスト側ポートは公開せず、テスト用ボリュームと初期化ファイルだけをマウントします。

```bash
docker run -d \
  --name "$TEST_CONTAINER" \
  --env-file "$TEST_ENV_FILE" \
  --mount "type=volume,source=$TEST_VOLUME,target=/var/lib/postgresql/data" \
  --mount "type=bind,source=$INIT_DIR,target=/docker-entrypoint-initdb.d,readonly" \
  postgres:12
```

- `--env-file`はテスト専用の設定値をコンテナへ渡します。
- `/var/lib/postgresql/data`には専用ボリュームを使います。
- `/docker-entrypoint-initdb.d`にはリポジトリの初期化ファイルを読み取り専用でマウントします。
- `-p`オプションを指定していないため、テストDBのポートはホストへ公開されません。

## 5. 初期化の実行結果を確認する

コンテナ内から初期化ファイルが見えることを確認します。

```bash
docker exec "$TEST_CONTAINER" ls -l /docker-entrypoint-initdb.d
```

続いて初期化ログを追跡します。

```bash
docker logs -f "$TEST_CONTAINER"
```

`01-create-db.sh`、`02-init-db.sql`が順に実行され、最終的に`PostgreSQL init process complete`および`database system is ready to accept connections`が表示されることを確認します。ログ追跡は`Ctrl+C`で終了できます。これはログ表示だけを止め、コンテナは停止しません。

正常時は、例えば`CREATE ROLE`、`CREATE DATABASE`、`GRANT`、`CREATE SCHEMA`が出力されます。`ignoring /docker-entrypoint-initdb.d/*`が表示された場合は、初期化ファイルがコンテナにマウントされていません。`ERROR`や`psql:`エラーがあれば、原因を直してから新しいテスト用ボリュームでやり直してください。

## 6. ロール、DB、パスワード認証を確認する

まず管理者ロールでロール一覧とDB一覧を表示します。

```bash
docker exec -it "$TEST_CONTAINER" \
  psql -U postgres -d postgres -c '\du'

docker exec -it "$TEST_CONTAINER" \
  psql -U postgres -d postgres -c '\l'
```

`personyx`ロールが存在し、`personyx_pg12`のOwnerが`personyx`であることを確認します。

アプリ用ロールでTCP接続し、パスワード認証と接続先を確認します。

```bash
docker exec -it "$TEST_CONTAINER" \
  psql -h 127.0.0.1 -U personyx -d personyx_pg12 -W \
  -c 'SELECT current_user, current_database(), current_schema();'
```

`-W`はパスワードを対話的に入力させます。テスト用環境ファイルの`APP_DB_PASSWORD`を入力し、結果が`personyx`、`personyx_pg12`、`personyx`となることを確認します。

管理者ロールもTCPパスワード認証で確認します。

```bash
docker exec -it "$TEST_CONTAINER" \
  psql -h 127.0.0.1 -U postgres -d postgres -W \
  -c 'SELECT current_user;'
```

テスト用環境ファイルの`POSTGRES_PASSWORD`を入力し、`current_user`が`postgres`なら認証確認は成功です。

## 7. テスト資材を片付ける

先にコンテナ名、ボリューム名、一時環境ファイルのパスがテスト用であることを確認します。

```bash
printf 'container: %s\nvolume: %s\nenv file: %s\n' \
  "$TEST_CONTAINER" "$TEST_VOLUME" "$TEST_ENV_FILE"
```

名前がこのテストで作成した`personyx-db-init-test-...`であり、環境ファイルが`mktemp`で作成した一時ファイルであると確認してから、それぞれ個別に削除します。

```bash
docker rm -f "$TEST_CONTAINER"
docker volume rm "$TEST_VOLUME"
rm -- "$TEST_ENV_FILE"
```

`docker volume rm`は指定したテスト用ボリュームだけを削除します。変数が別のシェルで未設定の場合は、推測した名前で削除せず、`docker ps -a`や`docker volume ls`で対象を特定してから個別に削除してください。`docker volume prune`による一括削除は行わないでください。

## 既存DBとの違い

PostgreSQL公式イメージの初期化ファイルは、データディレクトリが空の場合に限り実行されます。既存DBのコンテナを再作成しても、ロール作成や初期化SQLは再実行されず、パスワードも変更されません。

既存DBのパスワード変更は、稼働中DBへ管理者で接続して`\password <ロール名>`を実行し、アプリの`DATABASE_URL`なども合わせて更新します。Compose設定や`.env`の値を変更するだけでは、既存DB内のパスワードは変わりません。
