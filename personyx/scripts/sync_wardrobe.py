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
from web.models.persona_wardrobe_assets import PersonaWardrobeAssets
from web.models.persona_wardrobe_outfits import PersonaWardrobeOutfits
from web.models.persona_wardrobe_innerwear_styles import PersonaWardrobeInnerwearStyles

def resolve_wardrobe_json(
    persona_name: str,
    wardrobe_json: Path | None,
) -> Path:
    if wardrobe_json is not None:
        return wardrobe_json

    if not persona_name or Path(persona_name).name != persona_name:
        raise ValueError(f"不正なペルソナ名です: {persona_name!r}")

    persona_dir = PERSONAS_DIR.resolve()
    path = (persona_dir / persona_name / "assets" / "wardrobe.json").resolve()

    try:
        path.relative_to(persona_dir)
    except ValueError as e:
        raise ValueError(f"ペルソナ名が不正です: {persona_name!r}") from e

    return path

def require_string(item: dict, field: str, location: str) -> str:
    value = item.get(field)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{location}.{field}は空でない文字列である必要があります")
    return value

def require_integer(item: dict, field: str, location: str) -> int:
    value = item.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{location}.{field}は整数である必要があります")
    return value

def load_wardrobe_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(data, dict):
        raise ValueError("wardrobe.jsonのルートはオブジェクトである必要があります")

    colors = data.get("colors")
    if (
        not isinstance(colors, list)
        or any(not isinstance(color, str) for color in colors)
    ):
        raise ValueError("colorsは文字列の配列である必要があります")

    destructible_base_tags = data.get("destructible_base_tags")
    if not isinstance(destructible_base_tags, dict):
        raise ValueError(
            "destructible_base_tagsが見つからないか、形式が不正です"
        )
    for key, tags in destructible_base_tags.items():
        if (
            not isinstance(key, str)
            or not isinstance(tags, list)
            or any(not isinstance(tag, str) for tag in tags)
        ):
            raise ValueError(
                "destructible_base_tagsは文字列キーと文字列配列の辞書である必要があります"
            )

    outfits = data.get("outfits")
    if not isinstance(outfits, list):
        raise ValueError("outfitsが見つからないか、形式が不正です")

    outfits_keys = set()
    for index, outfit in enumerate(outfits):
        location = f"outfits[{index}]"
        if not isinstance(outfit, dict):
            raise ValueError(f"{location}はオブジェクトである必要があります")

        outfit_key = require_string(outfit, "id", location)
        if outfit_key in outfits_keys:
            raise ValueError(f"{location}.idが重複しています: {outfit_key}")
        outfits_keys.add(outfit_key)

        require_string(outfit, "name", location)
        require_string(outfit, "vibe", location)
        require_integer(outfit, "min_lv", location)
        require_integer(outfit, "max_lv", location)

        if not isinstance(outfit.get("destructible"), bool):
            raise ValueError(f"{location}.destructibleは真偽値である必要があります")

        tags = outfit.get("tags")
        if not isinstance(tags, dict):
            raise ValueError(f"{location}.tagsはオブジェクトである必要があります")

        destructible_tags_key = require_string(
            outfit, "destructible_tags_key", location
        )
        if destructible_tags_key not in destructible_base_tags:
            raise ValueError(
                f"{location}.destructible_tags_keyが未定義です: "
                f"{destructible_tags_key}"
            )

    innerwear_sets = data.get("innerwear_sets")
    if not isinstance(innerwear_sets, dict):
        raise ValueError("innerwear_setsが見つからないか、形式が不正です")

    styles = innerwear_sets.get("styles")
    if not isinstance(styles, list):
        raise ValueError("innerwear_sets.stylesが見つからないか、形式が不正です")

    style_keys = set()
    for index, style in enumerate(styles):
        location = f"innerwear_sets.styles[{index}]"
        if not isinstance(style, dict):
            raise ValueError(f"{location}はオブジェクトである必要があります")

        style_key = require_string(style, "id", location)
        if style_key in style_keys:
            raise ValueError(f"{location}.idが重複しています: {style_key}")
        style_keys.add(style_key)

        require_string(style, "name", location)
        require_string(style, "vibe", location)
        require_integer(style, "min_lv", location)

        if not isinstance(style.get("tags"), dict):
            raise ValueError(f"{location}.tagsはオブジェクトである必要があります")

    return data

def sync_wardrobe(
    persona_id: UUID,
    persona_name: str,
    data: dict,
    dry_run: bool,
) -> tuple[int, int]:
    with database_session_factory() as session_factory:
        with database_session(session_factory, dry_run) as session:
            persona = require_persona(session, persona_id, persona_name)

            wardrobe_asset = (
                session.query(PersonaWardrobeAssets)
                .filter_by(persona_id=persona.id)
                .one_or_none()
            )

            root_extension = {
                key: value
                for key, value in data.items()
                if key not in {"outfits", "innerwear_sets"}
            }

            if wardrobe_asset is None:
                wardrobe_asset = PersonaWardrobeAssets(
                    persona_id=persona.id,
                    extension_jsonb=root_extension,
                )
                session.add(wardrobe_asset)
                session.flush()
            else:
                wardrobe_asset.extension_jsonb = root_extension

                session.query(PersonaWardrobeOutfits).filter_by(
                    wardrobe_asset_id=wardrobe_asset.id
                ).delete(synchronize_session=False)
                session.query(PersonaWardrobeInnerwearStyles).filter_by(
                    wardrobe_asset_id=wardrobe_asset.id
                ).delete(synchronize_session=False)

            outfit_column_keys = {
                "id",
                "name",
                "vibe",
                "min_lv",
                "max_lv",
                "destructible",
                "destructible_tags_key",
            }
            outfit_rows = [
                PersonaWardrobeOutfits(
                    wardrobe_asset_id=wardrobe_asset.id,
                    outfit_key=item["id"],
                    name=item["name"],
                    vibe=item["vibe"],
                    min_lv=item["min_lv"],
                    max_lv=item["max_lv"],
                    destructible=item["destructible"],
                    destructible_tags_key=item["destructible_tags_key"],
                    extension_jsonb={
                        key: value
                        for key, value in item.items()
                        if key not in outfit_column_keys
                    },
                )
                for item in data["outfits"]
            ]

            innerwear_column_keys = {
                "id",
                "name",
                "vibe",
                "min_lv",
            }
            innerwear_rows = [
                PersonaWardrobeInnerwearStyles(
                    wardrobe_asset_id=wardrobe_asset.id,
                    innerwear_style_key=item["id"],
                    name=item["name"],
                    vibe=item["vibe"],
                    min_lv=item["min_lv"],
                    extension_jsonb={
                        key: value
                        for key, value in item.items()
                        if key not in innerwear_column_keys
                    },
                )
                for item in data["innerwear_sets"]["styles"]
            ]

            session.add_all(outfit_rows)
            session.add_all(innerwear_rows)
            session.flush()

    return len(data["outfits"]), len(data["innerwear_sets"]["styles"])

def main() -> int:
    parser = argparse.ArgumentParser(
        description="ペルソナのwardrobe.jsonをDBへ反映します"
    )
    parser.add_argument("--persona-id", required=True, help="ペルソナのUUID")
    parser.add_argument("--persona-name", default=DEFAULT_PERSONA_NAME)
    parser.add_argument("--wardrobe-json", type=Path, default=None)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="DB更新を試行してロールバックします"
    )
    args = parser.parse_args()

    try:
        persona_id = UUID(args.persona_id)
        wardrobe_json_path = resolve_wardrobe_json(
            args.persona_name, 
            args.wardrobe_json
        )
        data = load_wardrobe_json(wardrobe_json_path)

        outfit_count, innerwear_style_count = sync_wardrobe(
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
        f"outfits={outfit_count},"
        f"innerwear_styles={innerwear_style_count}"
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
