# environments.json テーブル変更案

## 目的と範囲

ペルソナの `environments.json` をデータベースで管理するためのテーブル構成と読み込み方針です。JSONファイルは引き続き保持し、Pythonの反映スクリプトからDBを更新します。

対象ファイル: [environments.json](../../personyx/bot/configs/personas/Lotta/assets/environments.json)

本書では、環境アセットをペルソナに関連付けます。1ペルソナにつき1つの環境ヘッダを持ち、場所・照明・質感の設定を詳細テーブルに保存します。

環境用モデル、Alembic revision、JSON反映スクリプト、およびBotのDB読み込み処理は実装済みです。DBへの反映も完了しています。JSONファイルは引き続き保持し、同期スクリプトからDBを更新します。

## テーブル構成

スキーマは既存テーブルと同じ `personyx` とします。

### `persona_environment_assets` — 環境アセットヘッダ

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `persona_id` | UUID | 不可 | `personyx.personas.id` への外部キー。`ON DELETE CASCADE`。UNIQUEとし、ペルソナごとにヘッダを1件に制限 |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

`target_model` はこのテーブルに保存しません。アセット一式の対象モデルはキャラクター仕様の `target_model` を正とします。`environments.json` からも `target_model` を削除済みです。

### `persona_environments` — 環境設定詳細

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `environment_asset_id` | UUID | 不可 | `personyx.persona_environment_assets.id` への外部キー。`ON DELETE CASCADE` |
| `environment_type` | VARCHAR(50) | 不可 | JSONのコレクション名。`locations`、`lightings`、`textures` のいずれか |
| `environment_key` | VARCHAR(255) | 不可 | JSON項目の `id`。ヘッダとカテゴリを含めて一意 |
| `tags` | TEXT | 不可 | 生成に使う環境タグ |
| `description` | TEXT | 不可 | 環境設定の説明 |
| `extension_jsonb` | JSONB | 不可 | `not_compatible_outfits` など列に分けない項目 |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

## JSON項目と列の対応

| JSON項目 | 格納先 |
| --- | --- |
| `locations[].id` | `persona_environments.environment_key` (`environment_type="locations"`) |
| `lightings[].id` | `persona_environments.environment_key` (`environment_type="lightings"`) |
| `textures[].id` | `persona_environments.environment_key` (`environment_type="textures"`) |
| 各項目の `tags` | `persona_environments.tags` |
| 各項目の `description` | `persona_environments.description` |
| 各項目の `not_compatible_outfits` などその他の項目 | `persona_environments.extension_jsonb` |

各カテゴリ内での項目識別にはJSONの `id` を使います。DB内部の `id` は主キーであり、JSONのIDとは別です。

## 制約とインデックス

- `persona_environment_assets`: `UNIQUE (persona_id)` とし、1ペルソナにつきヘッダを1件に制限します。
- `persona_environments`: `UNIQUE (environment_asset_id, environment_type, environment_key)` とし、同じカテゴリ内のキーを一意にします。
- `persona_environments.environment_type` は `locations`、`lightings`、`textures` のいずれかに制限します。
- `persona_id`、`environment_asset_id` および `created_at` にはモデル定義に基づくインデックスを設定します。
- ヘッダを削除した場合、そのヘッダに属する詳細も外部キーの `ON DELETE CASCADE` で削除します。

## 読み込みロジック

Botは `PersonaEnvironmentAssets` と `PersonaEnvironments` から従来のJSON形式を再構成し、`PonyPromptGenerator` の `environment_conf` に渡します。

- 詳細行の `environment_type` ごとに `locations`、`lightings`、`textures` 配列を作ります。
- `environment_key` をJSONの `id` に戻し、`tags`、`description` と `extension_jsonb` の値を合わせて各要素を再構成します。
- 環境ヘッダがある場合は専用テーブルの内容を使います。ヘッダがない場合は旧 `persona_assets` のレコードを使わず、生成器が従来の `config_paths` からJSONを読み込みます。この方針はscene、camera、expression、wardrobeにも共通です。
- JSONの配列順を保持する列はありません。順序が必要になった場合は順序列の追加が必要です。順序に依存しない場合も、読み込みクエリではカテゴリとキーによる安定した順序を指定します。

## JSON反映処理

[sync_environment.py](../../personyx/scripts/sync_environment.py) がJSONを読み込み、対象ペルソナの環境ヘッダと詳細行を作成または更新します。既存ヘッダがある場合は詳細行を全件置き換えます。`--dry-run` を指定すると更新を試行した後にロールバックします。

DBスキーマはAlembic revision `53b599a4827b` で作成済みです。dry-runと通常実行のコマンドは、[アセット設定のDB反映コマンド](sync_commands.md)を参照してください。

## 反映処理で検証する事項

- JSONルートがオブジェクトで、`locations`、`lightings`、`textures` が配列であり、未対応のルート項目がないこと。
- 各要素がオブジェクトで、`id`、`tags`、`description` が空でない文字列であること。
- 各要素の `not_compatible_outfits` が文字列配列であること。
- 各カテゴリ内で `id` が重複していないこと。
- JSON反映に失敗した場合、当該環境アセットの更新をトランザクションでロールバックすること。
