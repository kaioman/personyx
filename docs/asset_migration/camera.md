# camera.json テーブル変更案

## 目的と範囲

ペルソナの `camera.json` をデータベースで管理するためのテーブル構成と読み込み方針です。JSONファイルは当面保持し、Pythonの反映スクリプトからDBを更新します。

対象ファイル: [camera.json](../../personyx/bot/configs/personas/Lotta/assets/camera.json)

本書は設計と現行実装を記録します。`persona_camera_assets` と `persona_camera_angles` のテーブル、同期スクリプト、Botの読み込み処理は実装済みです。

## テーブル構成

スキーマは既存テーブルと同じ `personyx` とします。1ペルソナにつき1つのcameraヘッダを持ち、ヘッダに複数のカメラアングルを関連付けます。

### `persona_camera_assets` — cameraヘッダ

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `persona_id` | UUID | 不可 | `personyx.personas.id` への外部キー。`ON DELETE CASCADE`。UNIQUEとし、ペルソナごとにヘッダを1件に制限 |
| `target_model` | VARCHAR(255) | 不可 | `camera.json` の `target_model` |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

### `persona_camera_angles` — カメラアングル詳細

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `camera_asset_id` | UUID | 不可 | `personyx.persona_camera_assets.id` への外部キー。`ON DELETE CASCADE` |
| `camera_angle_key` | VARCHAR(255) | 不可 | JSONの `id`。`camera_asset_id` と合わせて一意 |
| `name` | VARCHAR(255) | 不可 | アングル名 |
| `description` | TEXT | 不可 | アングルの説明 |
| `tags` | TEXT | 不可 | タグ文字列 |
| `vibe` | VARCHAR(100) | 不可 | 雰囲気・印象 |
| `extension_jsonb` | JSONB | 不可 | 列に分けないアングル設定 |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

`camera_angle_key` はJSON上の識別子、`id` はDB内部の主キーとして分けます。`suggested_resolution` のようなオブジェクトや `best_for` のような配列は、共通名の `extension_jsonb` に格納します。現在の値の例は次のとおりです。

```json
{
  "suggested_resolution": {
    "width": 1024,
    "height": 1024
  },
  "best_for": ["lv1", "lv2"]
}
```

## 制約とインデックス

- `persona_camera_assets`: `UNIQUE (persona_id)` とし、1ペルソナにつきヘッダを1件に制限します。
- `persona_camera_angles`: `UNIQUE (camera_asset_id, camera_angle_key)` とし、同一ヘッダ内のアングルキーを一意にします。
- `persona_id`、`camera_asset_id` および `created_at` にはモデル定義に基づくインデックスを設定します。
- ヘッダを削除した場合、そのヘッダに属するアングルも外部キーの `ON DELETE CASCADE` で削除します。

## 読み込みロジック

[comfyui_service.py](../../personyx/bot/services/comfyui_service.py) は、cameraヘッダと詳細行から従来のアセットpayloadを再構成します。

- ヘッダの `target_model` をpayloadの `target_model` に戻します。
- 詳細の `camera_angle_key` をJSONの `id` に戻し、`name`、`description`、`tags`、`vibe` と `extension_jsonb` の各項目を合わせて `camera_angles` 配列を構成します。
- 再構成したアセットは、従来どおり `asset_type="camera"`、`asset_key="default"`、`payload=<再構成したJSON>` の形式で後続処理へ渡します。
- cameraヘッダがある場合は専用テーブルの内容を使います。ヘッダがない場合は旧 `persona_assets` のレコードを使わず、生成器が従来の `config_paths` からJSONを読み込みます。この方針はscene、expression、wardrobe、environmentにも共通です。

アングルは `camera_angle_key` 順で取得します。元JSONの配列順を維持する列はないため、順序が業務上重要になった場合は順序列の追加が必要です。

## JSON反映処理

[sync_camera.py](../../personyx/scripts/sync_camera.py) がJSONを読み込み、対象ペルソナのcameraヘッダとアングル詳細を作成または更新します。既存ヘッダの場合はアングル詳細を置き換えます。`--dry-run` を指定すると更新を試行した後にロールバックします。

dry-runと通常実行のコマンドは、[アセット設定のDB反映コマンド](sync_commands.md)を参照してください。

## 反映処理で検証する事項

- JSONルートがオブジェクトで、`target_model` が文字列、`camera_angles` が配列であること。
- 各アングルがオブジェクトで、`id`、`name`、`description`、`tags`、`vibe` を持つこと。
- アングルキーの重複は、`UNIQUE (camera_asset_id, camera_angle_key)` 制約で検出すること。
- JSON反映に失敗した場合、当該cameraアセットの更新をトランザクションでロールバックすること。
