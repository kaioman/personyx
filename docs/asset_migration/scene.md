# scene.json テーブル変更案

## 目的と範囲

Lotta の `scene.json` をペルソナに関連付けてデータベースで管理するためのテーブル案です。JSONファイルは当面保持し、Pythonの反映処理からデータを登録・更新します。

対象ファイル: [scene.json](../../personyx/bot/configs/personas/Lotta/assets/scene.json)

本書ではテーブル設計と現行実装を記録します。scene用テーブル、JSON反映スクリプト、BotのDB読み込み処理は実装済みです。

## テーブル構成

スキーマは既存テーブルと同じ `personyx` とします。1ペルソナにつき1つのsceneヘッダを持ち、ヘッダにscene詳細とグループカタログを関連付けます。sceneとグループの対応は中間テーブルで表します。

### `persona_scene_assets` — sceneヘッダ

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `persona_id` | UUID | 不可 | `personyx.personas.id` への外部キー。`ON DELETE CASCADE`。UNIQUEとし、ペルソナごとにヘッダを1件に制限 |
| `absence_tags_top` | TEXT | 不可 | `absence_tags.top` |
| `absence_tags_bottom` | TEXT | 不可 | `absence_tags.bottom` |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

`scene.json` に `target_model` はないため、ヘッダには設けません。`absence_tags` は項目数が少ないため、別テーブルにはせずヘッダの列として保持します。

### `persona_scenes` — scene詳細

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `scene_asset_id` | UUID | 不可 | `persona_scene_assets.id` への外部キー。`ON DELETE CASCADE` |
| `scene_key` | VARCHAR(255) | 不可 | JSONの `id`。`scene_asset_id` と合わせて一意 |
| `description` | TEXT | 不可 | sceneの説明 |
| `tags` | TEXT | 不可 | タグ文字列をそのまま保持 |
| `min_lv` | INTEGER | 不可 | 最小レベル |
| `max_lv` | INTEGER | 不可 | 最大レベル |
| `weight` | NUMERIC | 不可 | 選択ウェイト |
| `destructible_scene` | BOOLEAN | 不可 | 衣装破壊可能なsceneか |
| `inner_inclusion_top` | BOOLEAN | 不可 | 既定値 `TRUE` |
| `inner_inclusion_bottom` | BOOLEAN | 不可 | 既定値 `TRUE` |
| `outer_inclusion_top` | BOOLEAN | 不可 | 既定値 `TRUE` |
| `outer_inclusion_bottom` | BOOLEAN | 不可 | 既定値 `TRUE` |
| `suggested_resolution_width` | INTEGER | 可 | 推奨解像度の幅。未指定時はNULL |
| `suggested_resolution_height` | INTEGER | 可 | 推奨解像度の高さ。未指定時はNULL |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

`scene_key` はJSON上の識別子、`id` はDB内部の主キーとして分けます。`suggested_resolution` はJSONオブジェクトではなく、幅と高さをそれぞれ整数列に格納します。未指定時の値はNULLとし、幅・高さの組み合わせに関する追加制約は設けません。

`inner_inclusion` と `outer_inclusion` は `top`・`bottom` に分解します。JSONで値が省略されている場合は既定値の `TRUE` を使い、明示された `false` はそのまま保持します。

### `persona_scene_groups` — グループカタログ

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `scene_asset_id` | UUID | 不可 | `persona_scene_assets.id` への外部キー。`ON DELETE CASCADE` |
| `group_key` | VARCHAR(100) | 不可 | カタログのキー。`scene_asset_id` と合わせて一意 |
| `group_label` | TEXT | 不可 | カタログの表示名 |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

### `persona_scene_group_scenes` — sceneとグループの対応

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `scene_asset_id` | UUID | 不可 | sceneヘッダの識別子 |
| `scene_id` | UUID | 不可 | `persona_scenes.id` を参照 |
| `scene_group_id` | UUID | 不可 | `persona_scene_groups.id` を参照 |

3列を複合主キーとします。複合外部キーにも `scene_asset_id` を含め、sceneとグループが同じヘッダに属することをDBで保証します。sceneに `scene_groups` がない場合、中間テーブルには行を作りません。

## 制約とインデックス

- `persona_scenes`: `UNIQUE (scene_asset_id, scene_key)`。
- `persona_scenes`: `UNIQUE (scene_asset_id, id)`。中間テーブルからの複合外部キー参照に使用。
- `persona_scene_groups`: `UNIQUE (scene_asset_id, group_key)`。
- `persona_scene_groups`: `UNIQUE (scene_asset_id, id)`。中間テーブルからの複合外部キー参照に使用。
- 中間テーブル: `(scene_asset_id, scene_id, scene_group_id)` を複合主キーとし、scene・グループそれぞれへの複合外部キーを設定。
- 外部キー列には既存モデルの方針に合わせてインデックスを設定。中間テーブルにはグループからsceneを検索するための `(scene_asset_id, scene_group_id)` インデックスも設定。
- `extension_jsonb` は現在格納対象がないため追加しません。必要なデータが生じた場合にAlembicで追加します。

## 読み込みロジックへの変更案

[comfyui_service.py](../../personyx/bot/services/comfyui_service.py) は、sceneヘッダ・詳細・グループカタログ・対応テーブルからデータを読み、次のJSON構造を再構成します。

- `_scene_group_catalog`: グループキーと表示名の辞書
- `absence_tags`: `top`・`bottom` の辞書
- `scene_logic`: scene詳細の配列。グループ対応を `scene_groups` 配列として組み立て、包含設定を `inner_inclusion`・`outer_inclusion` の辞書に、解像度を `suggested_resolution` オブジェクトに戻す

再構成したsceneを、従来どおり `asset_type="scene"`、`asset_key="default"`、`payload=<再構成したJSON>` のアセット要素として後続処理へ渡します。これにより、DB読み込み先を変更しながら、後続処理が期待するアセット形式を維持します。

移行対象の5種類（scene、camera、expression、wardrobe、environment）は、旧 `persona_assets` のレコードを読み込みません。専用テーブルにヘッダがある場合はそのデータを使い、ヘッダがない場合は生成器が従来の `config_paths` からJSONを読み込みます。`persona_assets` テーブルに残る対象レコードは、この読み込み経路では参照されません。

## 反映処理で検証する事項

- sceneキーがヘッダ内で一意であること。
- 各sceneのグループキーが同じヘッダのカタログに存在すること。
- `min_lv`、`max_lv`、`weight`、包含設定および解像度の型が想定どおりであること。
- JSONの反映に失敗した場合、当該sceneアセットの更新をトランザクションでロールバックすること。
