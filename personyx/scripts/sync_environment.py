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
from web.models.persona_environment_assets import PersonaEnvironmentAssets
from web.models.persona_environments import PersonaEnvironments

ENVIRONMENT_TYPES = ("locations", "lightings", "textures")

def resolve_environments_json(persona_name: str, environments_json: Path | None) -> Path:
    if environments_json is not None:
        return environments_json

    if not persona_name or Path(persona_name).name != persona_name:
        raise ValueError(f"不正なペルソナ名です: {persona_name!r}")

    personas_dir = PERSONAS_DIR.resolve()
    path = (personas_dir / persona_name / "assets" / "environments.json").resolve()

    # 相対パスチェック
    try:
        path.relative_to(personas_dir)
    except ValueError as e:
        raise ValueError(f"ペルソナ名が不正です: {persona_name!r}") from e

    return path

def require_string(item: dict, field: str, location: str) -> str:
    value = item.get(field)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{location}.{field}は空でない文字列である必要があります")
    return value

def load_environments_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(data, dict):
        raise ValueError("environments.jsonのルートはオブジェクトである必要があります")

    unknown_fields = set(data) - set(ENVIRONMENT_TYPES)
    if unknown_fields:
        raise ValueError(
            f"未対応のルート項目があります: {', '.join(sorted(unknown_fields))}"
        )

    for environment_type in ENVIRONMENT_TYPES:

        items = data.get(environment_type)
        if not isinstance(items, list):
            raise ValueError(
                f"{environment_type}が見つからないか、形式が不正です"
            )

        environment_keys = set()
        for index, item in enumerate(items):
            location = f"{environment_type}[{index}]"
            if not isinstance(item, dict):
                raise ValueError(f"{location}はオブジェクトである必要があります")

            environment_key = require_string(item, "id", location)
            if environment_key in environment_keys:
                raise ValueError(
                    f"{location}.idが重複しています: {environment_key}"
                )
            environment_keys.add(environment_key)

            require_string(item, "tags", location)
            require_string(item, "description", location)

            incompatible_outfits = item.get("not_compatible_outfits")
            if (
                not isinstance(incompatible_outfits, list)
                or any(
                    not isinstance(outfit_key, str) or not outfit_key
                    for outfit_key in incompatible_outfits
                )
            ):
                raise ValueError(
                    f"{location}.not_compatible_outfitsは"
                    "空でない文字列の配列である必要があります"
                )
            
    return data

def sync_environments(persona_id: UUID, persona_name: str, data: dict, dry_run: bool) -> dict[str, int]:
    with database_session_factory() as session_factory:
        with database_session(session_factory, dry_run) as session:
            persona = require_persona(session, persona_id, persona_name)

            environment_asset = (
                session.query(PersonaEnvironmentAssets)
                .filter_by(persona_id=persona.id)
                .one_or_none()
            )

            if environment_asset is None:
                environment_asset = PersonaEnvironmentAssets(
                    persona_id=persona.id,
                )
                session.add(environment_asset)
                session.flush()
            else:
                session.query(PersonaEnvironments).filter_by(
                    environment_asset_id=environment_asset.id
                ).delete(synchronize_session=False)

            environment_rows = []
            for environment_type in ENVIRONMENT_TYPES:
                for item in data[environment_type]:
                    extension_jsonb = {
                        key: value
                        for key, value in item.items()
                        if key not in {"id", "tags", "description"}
                    }

                    environment_rows.append(
                        PersonaEnvironments(
                            environment_asset_id=environment_asset.id,
                            environment_type=environment_type,
                            environment_key=item["id"],
                            tags=item["tags"],
                            description=item["description"],
                            extension_jsonb=extension_jsonb,
                        )
                    )

            session.add_all(environment_rows)
            session.flush()

    return {
        environment_type: len(data[environment_type])
        for environment_type in ENVIRONMENT_TYPES
    }

def main() -> int:
    parser = argparse.ArgumentParser(
        description="ペルソナのenvironments.jsonをDBへ反映します"
    )
    parser.add_argument("--persona-id", required=True, help="ペルソナのUUID")
    parser.add_argument("--persona-name", default=DEFAULT_PERSONA_NAME)
    parser.add_argument("--environments-json", type=Path, default=None)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="DB更新を試行してロールバックします"
    )
    args = parser.parse_args()

    try:
        persona_id = UUID(args.persona_id)
        environments_json_path = resolve_environments_json(
            args.persona_name, 
            args.environments_json
        )
        data = load_environments_json(environments_json_path)

        environment_count = sync_environments(
            persona_id=persona_id,
            persona_name=args.persona_name,
            data=data,
            dry_run=args.dry_run,
        )
    except (OSError, ValueError, KeyError, SQLAlchemyError) as e:
        print(f"エラー: {e}", file=sys.stderr)
        return 1

    action = "dry-run完了（ロールバック済み）" if args.dry_run else "反映完了"
    counts_summary = ", ".join(
        f"{environment_type}={count}"
        for environment_type, count in environment_count.items()
    )
    print(
        f"{action}: persona_id={persona_id},"
        f"{counts_summary}"
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())