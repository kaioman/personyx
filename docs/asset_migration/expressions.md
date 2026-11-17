# expressions.json テーブル変更案

## 目的と範囲

ペルソナの `expressions.json` をデータベースで管理するためのテーブル構成と読み込み方針です。JSONファイルは当面保持し、Pythonの反映スクリプトからDBを更新します。

対象ファイル: [expressions.json](../../personyx/bot/configs/personas/Lotta/assets/expressions.json)

本書は設計と現行実装を記録します。`persona_expression_assets` と `persona_expressions` のテーブル、および同期スクリプトは実装済みです。Botの新テーブルからの読み込み処理は今後の対応範囲です。

## テーブル構成

スキーマは既存テーブルと同じ `personyx` とします。1ペルソナにつき1つのexpressionヘッダを持ち、ヘッダに複数の表情設定を関連付けます。

### `persona_expression_assets` — expressionヘッダ

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `persona_id` | UUID | 不可 | `personyx.personas.id` への外部キー。`ON DELETE CASCADE`。UNIQUEとし、ペルソナごとにヘッダを1件に制限 |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

`target_model` はアセットヘッダに持たせません。キャラクター仕様の `target_model` を共通の正とし、camera、expressionなどのアセット一式と常に一致させます。

### `persona_expressions` — 表情詳細

| 列 | 型 | NULL | 制約・用途 |
| --- | --- | --- | --- |
| `id` | UUID | 不可 | 主キー。DB側で生成 |
| `expression_asset_id` | UUID | 不可 | `personyx.persona_expression_assets.id` への外部キー。`ON DELETE CASCADE` |
| `expression_key` | VARCHAR(255) | 不可 | JSONの `id`。`expression_asset_id` と合わせて一意 |
| `name` | VARCHAR(255) | 不可 | 表情名 |
| `tags` | TEXT | 不可 | タグ文字列 |
| `min_lv` | INTEGER | 不可 | 適用する最小レベル |
| `max_lv` | INTEGER | 不可 | 適用する最大レベル |
| `weight` | NUMERIC | 不可 | 選択ウェイト |
| `created_at` | TIMESTAMPTZ | 不可 | 既定値 `NOW()` |

`expression_key` はJSON上の識別子、`id` はDB内部の主キーとして分けます。現在のJSONにはオブジェクトや配列などの拡張項目がないため、`extension_jsonb` は設けません。

## JSON項目と列の対応

| JSON項目 | 格納先 |
| --- | --- |
| `expressions[].id` | `persona_expressions.expression_key` |
| `expressions[].name` | `persona_expressions.name` |
| `expressions[].tags` | `persona_expressions.tags` |
| `expressions[].min_lv` | `persona_expressions.min_lv` |
| `expressions[].max_lv` | `persona_expressions.max_lv` |
| `expressions[].weight` | `persona_expressions.weight` |

## 制約とインデックス

- `persona_expression_assets`: `UNIQUE (persona_id)` とし、1ペルソナにつきヘッダを1件に制限します。
- `persona_expressions`: `UNIQUE (expression_asset_id, expression_key)` とし、同一ヘッダ内の表情キーを一意にします。
- `persona_id`、`expression_asset_id` および `created_at` にはモデル定義に基づくインデックスを設定します。
- ヘッダを削除した場合、そのヘッダに属する表情詳細も外部キーの `ON DELETE CASCADE` で削除します。

## 読み込みロジック

Botの新テーブルからの読み込みは未実装です。実装時は `PersonaExpressionAssets` と `PersonaExpressions` から従来のJSON payloadを再構成し、既存の後続処理へ渡す形式を維持します。

- 詳細の `expression_key` をJSONの `id` に戻し、`name`、`tags`、`min_lv`、`max_lv`、`weight` と合わせて `expressions` 配列を構成します。
- 再構成したアセットは、`asset_type="expression"`、`asset_key="default"`、`payload={"expressions": [...]}` の形式で渡す想定です。
- 新しいexpressionヘッダがある場合、旧 `persona_assets` のexpressionレコードは同時に読み込まず、新テーブルの内容を使います。ヘッダがないペルソナでは旧レコードの読み込みを継続する段階移行方式とします。
- DBにJSONの配列順を保持する列はありません。元JSONの並びが必要になった場合は順序列の追加が必要です。順序を使わない場合でも、読み込みクエリには安定した `expression_key` 順を指定します。

## JSON反映処理

[sync_expression.py](../../personyx/scripts/sync_expression.py) がJSONを読み込み、対象ペルソナのexpressionヘッダと詳細を作成または更新します。既存ヘッダの場合は詳細行を全件置き換えます。`--dry-run` を指定すると更新を試行した後にロールバックします。

dry-runと通常実行のコマンドは、[アセット設定のDB反映コマンド](sync_commands.md)を参照してください。

## 反映処理で検証する事項

- JSONルートがオブジェクトで、`expressions` が配列であること。
- 各要素がオブジェクトで、`id`、`name`、`tags`、`min_lv`、`max_lv`、`weight` を持ち、各値が想定する型であること。
- 表情キーの重複は、`UNIQUE (expression_asset_id, expression_key)` 制約で検出すること。
- JSON反映に失敗した場合、当該expressionアセットの更新をトランザクションでロールバックすること。
