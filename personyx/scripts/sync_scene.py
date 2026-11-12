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
from web.models.persona_scene_assets import PersonaSceneAssets
from web.models.persona_scene_group_scenes import PersonaSceneGroupScene
from web.models.persona_scene_groups import PersonaSceneGroups
from web.models.persona_scenes import PersonaScenes

def resolve_scene_json(persona_name: str, scene_json: Path | None) -> Path:
    if scene_json is not None:
        return scene_json

    if not persona_name or Path(persona_name).name != persona_name:
        raise ValueError(f"不正なペルソナ名です: {persona_name!r}")

    personas_dir = PERSONAS_DIR.resolve()
    path = (personas_dir / persona_name / "assets" / "scene.json").resolve()

    # 相対パスチェック
    try:
        path.relative_to(personas_dir)
    except ValueError as e:
        raise ValueError(f"ペルソナ名が不正です: {persona_name!r}") from e

    return path

def load_scene_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(data, dict):
        raise ValueError("scene.jsonのルートはオブジェクトである必要があります")
    if not isinstance(data.get("_scene_group_catalog"), dict):
        raise ValueError("_scene_group_catalogが見つからないか、形式が不正です")
    if not isinstance(data.get("absence_tags"), dict):
        raise ValueError("absence_tagsが見つからないか、形式が不正です")
    if not isinstance(data.get("scene_logic"), list):
        raise ValueError("scene_logicが見つからないか、形式が不正です")

    catalog = data["_scene_group_catalog"]
    for index, scene in enumerate(data["scene_logic"]):
        if not isinstance(scene, dict):
            raise ValueError(f"scene_logic[{index}]がオブジェクトではありません")

        for group_key in scene.get("scene_groups", []):
            if group_key not in catalog:
                raise ValueError(
                    f"scene_logic[{index}]が未定義のグループで参照しています:"
                    f"{group_key}"
                )

    return data

def inclusion_value(scene: dict, key: str, side: str) -> bool:
    inclusion = scene.get(key, {})
    if not isinstance(inclusion, dict):
        raise ValueError(f"{scene.get('id', '?')}.{key}の形式が不正です")
    return inclusion.get(side, True)

def sync_scene(persona_id: UUID, persona_name: str, data: dict, dry_run: bool) -> tuple[int, int]:

    with database_session_factory() as session_factory:
        with database_session(session_factory, dry_run) as session:
            persona = require_persona(session, persona_id, persona_name)
            
            scene_asset = (
                session.query(PersonaSceneAssets)
                .filter_by(persona_id=persona.id)
                .one_or_none()
            )

            if scene_asset is None:
                scene_asset = PersonaSceneAssets(
                    persona_id=persona.id,
                    absence_tags_top=data["absence_tags"]["top"],
                    absence_tags_bottom=data["absence_tags"]["bottom"],
                )
                session.add(scene_asset)
                session.flush()
            else:
                scene_asset.absence_tags_top = data["absence_tags"]["top"]
                scene_asset.absence_tags_bottom = data["absence_tags"]["bottom"]

                session.query(PersonaSceneGroupScene).filter_by(
                    scene_asset_id=scene_asset.id
                ).delete(synchronize_session=False)
                session.query(PersonaScenes).filter_by(
                    scene_asset_id=scene_asset.id
                ).delete(synchronize_session=False)
                session.query(PersonaSceneGroups).filter_by(
                    scene_asset_id=scene_asset.id
                ).delete(synchronize_session=False)

            group_rows = {
                key: PersonaSceneGroups(
                    scene_asset_id=scene_asset.id,
                    group_key=key,
                    group_label=label,
                )
                for key, label in data["_scene_group_catalog"].items()
            }
            session.add_all(group_rows.values())
            session.flush()

            scene_rows = {}
            for item in data["scene_logic"]:
                resolusion = item.get("suggested_resolution")
                if resolusion is not None and not isinstance(resolusion, dict):
                    raise ValueError(
                        f"{item.get('id', '?')}.suggested_resolutionの形式が不正です"
                    )

                row = PersonaScenes(
                    scene_asset_id=scene_asset.id,
                    scene_key=item["id"],
                    description=item["description"],
                    tags=item["tags"],
                    min_lv=item["min_lv"],
                    max_lv=item["max_lv"],
                    weight=item["weight"],
                    destructible_scene=item["destructible_scene"],
                    inner_inclusion_top=inclusion_value(
                        item, "inner_inclusion", "top"
                    ),
                    inner_inclusion_bottom=inclusion_value(
                        item, "inner_inclusion", "bottom"
                    ),
                    outer_inclusion_top=inclusion_value(
                        item, "outer_inclusion", "top"
                    ),
                    outer_inclusion_bottom=inclusion_value(
                        item, "outer_inclusion", "bottom"
                    ),
                    suggested_resolution_width=(
                        resolusion.get("width") if resolusion else None
                    ),
                    suggested_resolution_height=(
                        resolusion.get("height") if resolusion else None
                    ),
                )
                session.add(row)
                scene_rows[item["id"]] = (item, row)

            session.flush()

            for item, scene_row in scene_rows.values():
                for group_key in item.get("scene_groups", []):
                    session.add(
                        PersonaSceneGroupScene(
                            scene_asset_id=scene_asset.id,
                            scene_id=scene_row.id,
                            scene_group_id=group_rows[group_key].id,
                        )
                    )

            session.flush()

    return len(data["scene_logic"]), len(data["_scene_group_catalog"])

def main() -> int:
    parser = argparse.ArgumentParser(
        description="ペルソナのscene.jsonをDBへ反映します"
    )
    parser.add_argument("--persona-id", required=True, help="ペルソナのUUID")
    parser.add_argument("--persona-name", default=DEFAULT_PERSONA_NAME)
    parser.add_argument("--scene-json", type=Path, default=None)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="DB更新を試行してロールバックします"
    )
    args = parser.parse_args()

    try:
        persona_id = UUID(args.persona_id)
        scene_json_path = resolve_scene_json(args.persona_name, args.scene_json)
        data = load_scene_json(scene_json_path)

        scene_count, group_count = sync_scene(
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
        f"scene={scene_count}, group={group_count}"
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())