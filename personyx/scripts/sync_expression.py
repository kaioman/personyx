import sys
import json
import argparse
from pathlib import Path
from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError

from sync_common import(
    DEFAULT_PERSONA_NAME,
    PERSONAS_DIR,
    database_session,
    database_session_factory,
    require_persona,
)
from web.models.persona_expression_assets import PersonaExpressionAssets
from web.models.persona_expression import PersonaExpressions

def resolve_expressions_json(persona_name: str, expressions_json: Path | None) -> Path:
    if expressions_json is not None:
        return expressions_json

    if not persona_name or Path(persona_name).name != persona_name:
        raise ValueError(f"不正なペルソナ名です: {persona_name!r}")

    personas_dir = PERSONAS_DIR.resolve()
    path = (personas_dir / persona_name / "assets" / "expressions.json").resolve()

    # 相対パスチェック
    try:
        path.relative_to(personas_dir)
    except ValueError as e:
        raise ValueError(f"ペルソナ名が不正です: {persona_name!r}") from e

    return path

def load_expressions_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(data, dict):
        raise ValueError("expressions.jsonのルートはオブジェクトである必要があります")

    expressions = data.get("expressions")
    if not isinstance(expressions, list):
        raise ValueError("expressionsが見つからないか、形式が不正です")

    required_fields = ("id", "name", "tags", "min_lv", "max_lv", "weight")
    for index, expression in enumerate(expressions):
        if not isinstance(expression, dict):
            raise ValueError(f"expression[{index}]がオブジェクトではありません")

        for field in required_fields:
            if field not in expression:
                raise ValueError(
                    f"expressions[{index}]に{field}がありません"
                )

        for field in ("id", "name", "tags"):
            if not isinstance(expression[field], str):
                raise ValueError(
                    f"expressions[{index}].{field}は文字列である必要があります"
                )

        for field in ("min_lv", "max_lv"):
            if (
                not isinstance(expression[field], int)
                or isinstance(expression[field], bool)
            ):
                raise ValueError(
                    f"expressions[{index}].{field}は整数である必要があります"
                )

        weight = expression["weight"]
        if (
            not isinstance(weight, (int, float))
            or isinstance(weight, bool)
        ):
            raise ValueError(
                f"expressions[{index}].weightは数値である必要があります"
            )
        
    return data

def sync_expressions(persona_id: UUID, persona_name: str, data: dict, dry_run: bool) -> int:
    with database_session_factory() as session_factory:
        with database_session(session_factory, dry_run) as session:
            persona = require_persona(session, persona_id, persona_name)

            expression_asset = (
                session.query(PersonaExpressionAssets)
                .filter_by(persona_id=persona.id)
                .one_or_none()
            )

            if expression_asset is None:
                expression_asset = PersonaExpressionAssets(
                    persona_id=persona.id,
                )
                session.add(expression_asset)
                session.flush()
            else:
                session.query(PersonaExpressions).filter_by(
                    expression_asset_id=expression_asset.id
                ).delete(synchronize_session=False)

            expression_rows = [
                PersonaExpressions(
                    expression_asset_id=expression_asset.id,
                    expression_key=item["id"],
                    name=item["name"],
                    tags=item["tags"],
                    min_lv=item["min_lv"],
                    max_lv=item["max_lv"],
                    weight=item["weight"],
                )
                for item in data["expressions"]
            ]

            session.add_all(expression_rows)
            session.flush()

    return len(data["expressions"])

def main() -> int:
    parser = argparse.ArgumentParser(
        description="ペルソナのexpressions.jsonをDBへ反映します"
    )
    parser.add_argument("--persona-id", required=True, help="ペルソナのUUID")
    parser.add_argument("--persona-name", default=DEFAULT_PERSONA_NAME)
    parser.add_argument("--expressions-json", type=Path, default=None)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="DB更新を試行してロールバックします"
    )
    args = parser.parse_args()

    try:
        persona_id = UUID(args.persona_id)
        expressions_json_path = resolve_expressions_json(
            args.persona_name, 
            args.expressions_json
        )
        data = load_expressions_json(expressions_json_path)

        expression_count = sync_expressions(
            persona_id=persona_id,
            persona_name=args.persona_name,
            data=data,
            dry_run=args.dry_run,
        )
    except (OSError, ValueError, KeyError, SQLAlchemyError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1

    action = "dry-run完了（ロールバック済み）" if args.dry_run else "反映完了"
    print(
        f"{action}: persona_id={persona_id},"
        f"expressions={expression_count}"
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())