# アセット設定のDB反映コマンド

## 実行前の準備

リポジトリのルートディレクトリで PowerShell を開き、対象ペルソナのDB上のUUIDを設定します。

```powershell
$personaId = "<対象ペルソナのUUID>"
```

各スクリプトは、既定でペルソナ名 `Lotta` のJSONを読み込みます。別のペルソナを対象にする場合は、`--persona-name` にDB上のペルソナ名を指定してください。JSONファイルの場所を変更する場合は、各スクリプトのJSONオプションを指定できます。

## scene.json

まず `--dry-run` でDB更新を試行します。dry-runではトランザクションをロールバックするため、DBには保存されません。

```powershell
python .\personyx\scripts\sync_scene.py --persona-id $personaId --persona-name Lotta --dry-run
```

確認後、`--dry-run` を外してDBへ反映します。

```powershell
python .\personyx\scripts\sync_scene.py --persona-id $personaId --persona-name Lotta
```

## camera.json

まず `--dry-run` でDB更新を試行します。dry-runではトランザクションをロールバックするため、DBには保存されません。

```powershell
python .\personyx\scripts\sync_camera.py --persona-id $personaId --persona-name Lotta --dry-run
```

確認後、`--dry-run` を外してDBへ反映します。

```powershell
python .\personyx\scripts\sync_camera.py --persona-id $personaId --persona-name Lotta
```

## expressions.json

まず `--dry-run` でDB更新を試行します。dry-runではトランザクションをロールバックするため、DBには保存されません。

```powershell
python .\personyx\scripts\sync_expression.py --persona-id $personaId --persona-name Lotta --dry-run
```

確認後、`--dry-run` を外してDBへ反映します。

```powershell
python .\personyx\scripts\sync_expression.py --persona-id $personaId --persona-name Lotta
```

## wardrobe.json

まず `--dry-run` でDB更新を試行します。dry-runではトランザクションをロールバックするため、DBには保存されません。

```powershell
python .\personyx\scripts\sync_wardrobe.py --persona-id $personaId --persona-name Lotta --dry-run
```

確認後、`--dry-run` を外してDBへ反映します。

```powershell
python .\personyx\scripts\sync_wardrobe.py --persona-id $personaId --persona-name Lotta
```

## environments.json

まず `--dry-run` でDB更新を試行します。dry-runではトランザクションをロールバックするため、DBには保存されません。

```powershell
python .\personyx\scripts\sync_environment.py --persona-id $personaId --persona-name Lotta --dry-run
```

確認後、`--dry-run` を外してDBへ反映します。

```powershell
python .\personyx\scripts\sync_environment.py --persona-id $personaId --persona-name Lotta
```

## 補足

- `--persona-id` は必須です。ペルソナ名とUUIDがDB上のレコードに一致することも検証されます。
- `--persona-name` は省略可能で、省略時は `Lotta` が使われます。
- JSONファイルの既定パスは `personyx\bot\configs\personas\<ペルソナ名>\assets\` 以下の各アセットJSONです。
- 実行前にJSONファイルを更新した場合、dry-runで出力とエラーを確認してから通常実行してください。
