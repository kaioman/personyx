# wardrobe.json テーブル変更案

## 目的と範囲

ペルソナの `wardrobe.json` をデータベースで管理するためのテーブル構成と読み込み方針です。JSONファイルは当面保持し、Pythonの反映スクリプトからDBを更新する方針です。

対象ファイル: [wardrobe.json](../../personyx/bot/configs/personas/Lotta/assets/wardrobe.json)

衣装アセットはペルソナに関連付けます。1ペルソナにつき1つのwardrobeヘッダを持ち、ヘッダにoutfitとinnerwear styleを関連付けます。

wardrobe用モデル、Alembic revision、JSON反映スクリプト、BotのDB読み込み処理は実装済みです。JSONファイルは引き続き保持し、同期スクリプトからDBを更新します。

## テーブル構成

スキーマは既存テーブルと同じ `personyx` とします。

### `persona_wardrobe_assets` — wardrobeヘッダ

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `persona_id` | UUID | 不可 | `personyx.personas.id` への外部キー。`ON DELETE CASCADE`。UNIQUEとし、ペルソナごとにヘッダを1件に制限 |
| `extension_jsonb` | JSONB | 不可 | `colors`、`destructible_base_tags` などルート設定 |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

### `persona_wardrobe_outfits` — outfit詳細

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `wardrobe_asset_id` | UUID | 不可 | `personyx.persona_wardrobe_assets.id` への外部キー。`ON DELETE CASCADE` |
| `outfit_key` | VARCHAR(255) | 不可 | JSONの `id`。`wardrobe_asset_id` と合わせて一意 |
| `name` | VARCHAR(255) | 不可 | 表示名。JSONの `name` |
| `vibe` | VARCHAR(100) | 不可 | 雰囲気・カテゴリ |
| `min_lv` | INTEGER | 不可 | 適用する最小レベル |
| `max_lv` | INTEGER | 不可 | 適用する最大レベル |
| `destructible` | BOOLEAN | 不可 | 衣服破壊の可否 |
| `destructible_tags_key` | VARCHAR(100) | 不可 | ルートの `destructible_base_tags` を参照するキー |
| `extension_jsonb` | JSONB | 不可 | `tags`、`parts`、互換性配列、`outer_tags` など列に分けない設定 |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

`outfit_key` はJSON上の識別子、`id` はDB内部の主キーとして分けます。`name` は `wardrobe.json` に追加した日本語表示名を格納します。

### `persona_wardrobe_innerwear_styles` — innerwear style詳細

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `wardrobe_asset_id` | UUID | 不可 | `personyx.persona_wardrobe_assets.id` への外部キー。`ON DELETE CASCADE` |
| `innerwear_style_key` | VARCHAR(255) | 不可 | JSONの `id`。`wardrobe_asset_id` と合わせて一意 |
| `name` | VARCHAR(255) | 不可 | 表示名。JSONの `name` |
| `vibe` | VARCHAR(100) | 不可 | 雰囲気・カテゴリ |
| `min_lv` | INTEGER | 不可 | 適用する最小レベル |
| `extension_jsonb` | JSONB | 不可 | `tags` など列に分けない設定 |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

## JSON項目と列の対応

| JSON項目 | 格納先 |
| --- | --- |
| `colors` | `persona_wardrobe_assets.extension_jsonb.colors` |
| `destructible_base_tags` | `persona_wardrobe_assets.extension_jsonb.destructible_base_tags` |
| `outfits[].id` | `persona_wardrobe_outfits.outfit_key` |
| `outfits[].name` | `persona_wardrobe_outfits.name` |
| `outfits[].vibe` | `persona_wardrobe_outfits.vibe` |
| `outfits[].min_lv` | `persona_wardrobe_outfits.min_lv` |
| `outfits[].max_lv` | `persona_wardrobe_outfits.max_lv` |
| `outfits[].destructible` | `persona_wardrobe_outfits.destructible` |
| `outfits[].destructible_tags_key` | `persona_wardrobe_outfits.destructible_tags_key` |
| その他の `outfits[]` 項目 | `persona_wardrobe_outfits.extension_jsonb` |
| `innerwear_sets.styles[].id` | `persona_wardrobe_innerwear_styles.innerwear_style_key` |
| `innerwear_sets.styles[].name` | `persona_wardrobe_innerwear_styles.name` |
| `innerwear_sets.styles[].vibe` | `persona_wardrobe_innerwear_styles.vibe` |
| `innerwear_sets.styles[].min_lv` | `persona_wardrobe_innerwear_styles.min_lv` |
| `innerwear_sets.styles[].tags` などその他の項目 | `persona_wardrobe_innerwear_styles.extension_jsonb` |

JSONの `name` はIDから推測して追加した表示用データです。各衣装・innerwear styleの意味を確認し、同期時にその値を保存します。

## 制約とインデックス

- `persona_wardrobe_assets`: `UNIQUE (persona_id)` とし、1ペルソナにつきヘッダを1件に制限します。
- `persona_wardrobe_outfits`: `UNIQUE (wardrobe_asset_id, outfit_key)` とし、同一ヘッダ内のoutfitキーを一意にします。
- `persona_wardrobe_innerwear_styles`: `UNIQUE (wardrobe_asset_id, innerwear_style_key)` とし、同一ヘッダ内のinnerwear styleキーを一意にします。
- `persona_id`、`wardrobe_asset_id` および `created_at` にはモデル定義に基づくインデックスを設定します。
- ヘッダを削除した場合、そのヘッダに属する詳細も外部キーの `ON DELETE CASCADE` で削除します。

## 読み込みロジック

[comfyui_service.py](../../personyx/bot/services/comfyui_service.py) は、wardrobeヘッダと詳細行を読み込み、生成器が従来のJSON設定と同じ形式で使えるpayloadを再構成します。

- ヘッダの `extension_jsonb` をルート設定として使います。
- outfit詳細の `outfit_key` をJSONの `id` に戻し、列の値と `extension_jsonb` を合わせて `outfits` 配列を構成します。
- innerwear style詳細の `innerwear_style_key` をJSONの `id` に戻し、列の値と `extension_jsonb` を合わせて `innerwear_sets.styles` 配列を構成します。
- 再構成したアセットは `asset_type="wardrobe"`、`asset_key="default"`、`payload=<再構成したJSON>` の形式で `persona_conf["assets"]` に渡します。
- `generate_images` はdefaultのwardrobe payloadを取り出し、`PonyPromptGenerator` の `wardrobe_conf` に渡します。
- wardrobeヘッダがある場合は専用テーブルの内容を使います。ヘッダがない場合は旧 `persona_assets` のレコードを使わず、生成器が従来の `config_paths` からJSONを読み込みます。この方針はscene、camera、expression、environmentにも共通です。

詳細行はキー順で取得します。元JSONの配列順を保持する列はありません。配列順を生成結果や表示上の要件として保持する必要が生じた場合は、順序列の追加が必要です。

## JSON反映処理

JSONファイルを保持し、Pythonスクリプトからwardrobeヘッダとoutfit・innerwear style詳細を作成または更新します。既存ヘッダの詳細行はJSONの内容で置き換えます。dry-runと通常実行のコマンドは[アセット設定のDB反映コマンド](sync_commands.md)を参照してください。

## 反映処理で検証する事項

- JSONルートがオブジェクトで、`colors`、`destructible_base_tags`、`outfits`、`innerwear_sets.styles` が想定する型であること。
- outfitの各要素が必要な列項目を持ち、`extension_jsonb` に格納する項目がオブジェクトまたは配列など想定した型であること。
- innerwear styleの各要素が必要な列項目を持ち、`tags` がオブジェクトであること。
- `outfits[].id` および `innerwear_sets.styles[].id` がそれぞれ一意であること。
- 各 `destructible_tags_key` がルートの `destructible_base_tags` に存在すること。
- JSON反映に失敗した場合、当該wardrobeアセットの更新をトランザクションでロールバックすること。
