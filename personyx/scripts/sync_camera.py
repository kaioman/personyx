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
from web.models.persona_camera_angles import PersonaCameraAngles
from web.models.persona_camera_assets import PersonaCameraAssets

def resolve_camera_json(persona_name: str, camera_json: Path | None) -> Path:
    if camera_json is not None:
        return camera_json

    if not persona_name or Path(persona_name).name != persona_name:
        raise ValueError(f"不正なペルソナ名です: {persona_name!r}")

    personas_dir = PERSONAS_DIR.resolve()
    path = (personas_dir / persona_name / "assets" / "camera.json").resolve()

    # 相対パスチェック
    try:
        path.relative_to(personas_dir)
    except ValueError as e:
        raise ValueError(f"ペルソナ名が不正です: {persona_name!r}") from e

    return path

def load_camera_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(data, dict):
        raise ValueError("camera.jsonのルートはオブジェクトである必要があります")
    if not isinstance(data.get("target_model"), str):
        raise ValueError("target_modelが見つからないか、形式が不正です")
    if not isinstance(data.get("camera_angles"), list):
        raise ValueError("camera_anglesが見つからないか、形式が不正です")

    required_fields = ("id", "name", "description", "tags", "vibe")
    for index, angle in enumerate(data["camera_angles"]):
        if not isinstance(angle, dict):
            raise ValueError(f"camera_angles[{index}]がオブジェクトではありません")

        for field in required_fields:
            if field not in angle:
                raise ValueError(
                    f"camera_angles[{index}]に{field}がありません"
                )

    return data

def sync_camera(persona_id: UUID, persona_name: str, data: dict, dry_run: bool) -> int:
    with database_session_factory() as session_factory:
        with database_session(session_factory, dry_run) as session:
            persona = require_persona(session, persona_id, persona_name)

            camera_asset = (
                session.query(PersonaCameraAssets)
                .filter_by(persona_id=persona.id)
                .one_or_none()
            )

            if camera_asset is None:
                camera_asset = PersonaCameraAssets(
                    persona_id=persona.id,
                    target_model=data["target_model"],
                )
                session.add(camera_asset)
                session.flush()
            else:
                camera_asset.target_model = data["target_model"]
                session.query(PersonaCameraAngles).filter_by(
                    camera_asset_id=camera_asset.id
                ).delete(synchronize_session=False)

            angle_rows = []
            column_keys = {
                "id",
                "name",
                "description",
                "tags",
                "vibe",
            }

            for item in data["camera_angles"]:
                extension_jsonb = {
                    key: value
                    for key, value in item.items()
                    if key not in column_keys
                }

                angle_rows.append(
                    PersonaCameraAngles(
                        camera_asset_id=camera_asset.id,
                        camera_angle_key=item["id"],
                        name=item["name"],
                        description=item["description"],
                        tags=item["tags"],
                        vibe=item["vibe"],
                        extension_jsonb=extension_jsonb,
                    )
                )

            session.add_all(angle_rows)
            session.flush()

    return len(data["camera_angles"])

def main() -> int:
    parser = argparse.ArgumentParser(
        description="ペルソナのcamera.jsonをDBへ反映します"
    )
    parser.add_argument("--persona-id", required=True, help="ペルソナのUUID")
    parser.add_argument("--persona-name", default=DEFAULT_PERSONA_NAME)
    parser.add_argument("--camera-json", type=Path, default=None)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="DB更新を試行してロールバックします"
    )
    args = parser.parse_args()

    try:
        persona_id = UUID(args.persona_id)
        camera_json_path = resolve_camera_json(
            args.persona_name, 
            args.camera_json
        )
        data = load_camera_json(camera_json_path)

        angle_count = sync_camera(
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
        f"camera_angle={angle_count}"
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())