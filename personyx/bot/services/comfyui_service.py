import os
import json
import enum
import asyncio
import urllib.error
import urllib.request
import libcore_hng.utils.app_logger as app_logger
from dataclasses import asdict
from typing import Union, Dict, Any, List, Optional
from sqlalchemy.orm import sessionmaker, Session
from pathlib import Path
from uuid import UUID
from pycorex.comfyui_client import ComfyUIClient
from pycorex.models.comfyui import ComfyUIModel
from pycorex.models.prompt import PromptContextModel
from pycorex.gemini_client import GeminiClient
from pycorex.utils.pony_prompt_generator import PonyPromptGenerator
from pycorex.utils.workflow_editor import NodeModification, WorkflowEditor
from pycorex.utils.workflow_mod import WorkflowMod

MIGRATED_ASSET_SOURCES = {
    "scene": "config_paths_json",
    "camera": "config_paths_json",
    "expression": "config_paths_json",
    "wardrobe": "config_paths_json",
    "environment": "config_paths_json",
}
MIGRATED_ASSET_TYPES = frozenset(MIGRATED_ASSET_SOURCES.keys())

class ComfyUIService:

    def __init__(
            self, 
            gemini_client:GeminiClient,
            comfyui_config: ComfyUIModel,
            charspec_conf_path: str = "",
            db_session_factory: Optional[sessionmaker[Session]] = None,
        ):
        """
        コンストラクタ

        Parameters
        ----------
        gemini_client : GeminiClient
            GeminiClientのインスタンス
        comfyui_config : ComfyUIModel
            ComfyUIの設定モデル
        charspec_conf_path : str
            キャラクター仕様JSONのパス
        db_session_factory : Optional[sessionmaker[Session]], optional
            SQLAlchemyのセッションファクトリ。デフォルトはNone
        """

        # GeminiClientインスタンスを取得
        self.client = gemini_client

        # ComfyUI設定取得
        self.comfyui_config = comfyui_config

        # Comfyui API エンドポイントを取得
        self.comfyui_endpoint = self.comfyui_config.comfyui_endpoint
        # Comfyui API タイムアウト設定を取得
        self.timeout_seconds = self.comfyui_config.timeout_seconds
        # Comfyui API ポーリング設定を取得
        self.polling_interval = self.comfyui_config.polling_interval

        # DBセッションファクトリを取得する
        self.db_session_factory = db_session_factory

        # キャラクター仕様JSONを取得する
        self.charspec_conf = self._load_json(charspec_conf_path)

    async def is_api_responding(self) -> bool:
        """
        ComfyUIのsystem_status APIが正常なJSON応答を返すか確認する
        """
        return await asyncio.to_thread(self._check_api_response)

    def _check_api_response(self) -> bool:
        """
        ComfyUIのsystem_status APIが正常なJSON応答を返すか確認する
        """
        # ComfyUIのsystem_status APIエンドポイントURLを構築
        url = f"{self.comfyui_endpoint.rstrip('/')}/system_stats"
        # GET リクエストを送信するための Request オブジェクトを作成
        request = urllib.request.Request(url, method="GET")

        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                payload = json.loads(response.read())
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            app_logger.error(
                f"ComfyUI API health check failed: {type(error).__name__}"
            )
            return False

        return response.status == 200 and isinstance(payload, dict)
    
    def _get_workflow(self, workflow_file: str = "", workflow_path: str = ""):
        """
        ComfyUI Workflowを取得する

        Parameters
        ----------
        workflow_file : str
            ワークフローファイル名（configs/comfyui/workflow/ 配下の json ファイル）
            未指定の場合はcomfyui_config.jsonのworkflow_pathの設定値から取得
        workflow_path : str
            ワークフローファイルの絶対パス
        """

        # ワークフローパスを取得
        if workflow_path:
            comfyui_workflow_path = Path(workflow_path)
        elif workflow_file:
            comfyui_workflow_path = Path(self.comfyui_config.workflow_path).parent / workflow_file
        else:
            comfyui_workflow_path = Path(self.comfyui_config.workflow_path)

        # ワークフローファイル存在チェック
        if not os.path.exists(comfyui_workflow_path):
            app_logger.error(f"Workflow file not found: {comfyui_workflow_path}")
            raise FileNotFoundError(f"ワークフローファイルが見つかりません: {comfyui_workflow_path}")

        # ワークフローを読み込む
        with open(comfyui_workflow_path, "r", encoding="utf-8") as f:
            workflow = json.load(f)

        # ワークフローが辞書型であることを確認
        if not isinstance(workflow, dict):
            app_logger.error(f"Invalid workflow format: {comfyui_workflow_path}")
            raise ValueError(f"ワークフローの形式が無効です: {comfyui_workflow_path}")

        # ワークフローを返す
        return workflow

    def _load_json(self, path):
        """
        指定したJSONパスを読み込んでdictで返す

        Parameters
        ----------
        path : str
            JSONファイルのパス
        """

        # 指定したJSONパスを読み込んでdictで返す
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _build_missing_persona_config_message(
        self, 
        persona_name: Optional[str] = None,
        group_name: Optional[str] = None,
        user_id: Optional[str] = None) -> str:
        """
        ペルソナ設定がDBに見つからない場合のメッセージを構築する

        Parameters
        ----------
        persona_name : Optional[str]
            ペルソナ名
        group_name : Optional[str]
            グループ名
        user_id : Optional[str]
            ユーザーID

        Returns
        -------
        str
            構築されたメッセージ
        """

        # メッセージを構築する
        persona_label = persona_name or "対象のペルソナ"
        group_label = f"(グループ: {group_name}) " if group_name else ""
        user_label = f"(user_id: {user_id}) " if user_id else ""
        return (
            f"ペルソナ設定がDBに見つかりませんでした。"
            f" {persona_label}{group_label}{user_label}\n"
            "設定画面から persona_config / character_spec / asset / workflow_overrides を登録してください。\n"
            "ファイル JSON へのフォールバックは行いません。"
        )

    def _load_scene_asset_payload(self, session: Session, persona_id: str) -> Optional[dict]:
        """
        ペルソナのシーンアセットとシーンの情報をDBから取得する

        Parameters
        ----------
        session : Session
            SQLAlchemyのセッション
        persona_id : str
            ペルソナID

        Returns
        -------
        Optional[dict]
            ペルソナのシーンアセットとシーンの情報を含む辞書。
            ペルソナのシーンアセットが存在しない場合はNoneを返す。
        """
        from web.models.persona_scene_assets import PersonaSceneAssets
        from web.models.persona_scene_group_scenes import PersonaSceneGroupScene
        from web.models.persona_scene_groups import PersonaSceneGroups
        from web.models.persona_scenes import PersonaScenes

        # ペルソナのシーンアセットを取得する
        scene_asset = (
            session.query(PersonaSceneAssets)
            .filter_by(persona_id=persona_id)
            .one_or_none()
        )
        if scene_asset is None:
            return None

        # シーンアセットに関連するシーングループ、シーン、グループリンクを取得する
        group_rows = (
            session.query(PersonaSceneGroups)
            .filter_by(scene_asset_id=scene_asset.id)
            .order_by(PersonaSceneGroups.group_key)
            .all()
        )
        scene_rows = (
            session.query(PersonaScenes)
            .filter_by(scene_asset_id=scene_asset.id)
            .order_by(PersonaScenes.scene_key)
            .all()
        )
        group_links = (
            session.query(PersonaSceneGroupScene)
            .filter_by(scene_asset_id=scene_asset.id)
            .all()
        )

        # シーングループIDをキーにしてグループキーを取得する辞書を作成
        group_key_by_id = {group.id: group.group_key for group in group_rows}
        groups_by_scene_id: dict = {}
        for link in group_links:
            groups_by_scene_id.setdefault(link.scene_id, []).append(
                group_key_by_id[link.scene_group_id]
            )

        # シーン情報を辞書形式で構築する
        scene_logic = []
        for scene in scene_rows:

            item = {
                "id": scene.scene_key,
                "description": scene.description,
                "tags": scene.tags,
                "min_lv": scene.min_lv,
                "max_lv": scene.max_lv,
                "weight": float(scene.weight),
                "destructible_scene": scene.destructible_scene,
                "inner_inclusion": {
                    "top": scene.inner_inclusion_top,
                    "bottom": scene.inner_inclusion_bottom,
                },
                "outer_inclusion": {
                    "top": scene.outer_inclusion_top,
                    "bottom": scene.outer_inclusion_bottom,
                },
            }

            # シーンに関連するシーングループを取得して追加する
            scene_groups = groups_by_scene_id.get(scene.id)
            if scene_groups:
                item["scene_groups"] = scene_groups

            # シーンの推奨解像度を取得して追加する
            width = scene.suggested_resolution_width
            height = scene.suggested_resolution_height
            if width is not None or height is not None:
                item["suggested_resolution"] = {
                    "width": width,
                    "height": height,
                }

            # シーン情報をリストに追加する
            scene_logic.append(item)

        # シーンアセットの情報を辞書形式で返す
        return {
            "_scene_group_catalog": {
                group.group_key: group.group_label
                for group in group_rows
            },
            "absence_tags": {
                "top": scene_asset.absence_tags_top,
                "bottom": scene_asset.absence_tags_bottom,
            },
            "scene_logic": scene_logic,
        }

    def _load_camera_asset_payload(self, session: Session, persona_id: str) -> Optional[dict]:
        """
        ペルソナのカメラアセットとカメラアングルの情報をDBから取得する

        Parameters
        ----------
        session : Session
            SQLAlchemyのセッション
        persona_id : str
            ペルソナID
        
        Returns
        -------
        Optional[dict]
            ペルソナのカメラアセットとカメラアングルの情報を含む辞書。
            ペルソナのカメラアセットが存在しない場合はNoneを返す。
        """
        from web.models.persona_camera_angles import PersonaCameraAngles
        from web.models.persona_camera_assets import PersonaCameraAssets

        # ペルソナのカメラアセットを取得する
        camera_asset = (
            session.query(PersonaCameraAssets)
            .filter_by(persona_id=persona_id)
            .one_or_none()
        )
        if camera_asset is None:
            return None

        # カメラアセットに関連するカメラアングルを取得する
        angle_rows = (
            session.query(PersonaCameraAngles)
            .filter_by(camera_asset_id=camera_asset.id)
            .order_by(PersonaCameraAngles.camera_angle_key)
            .all()
        )

        # カメラアングル情報を辞書形式で構築する
        camera_angles = []
        for angle in angle_rows:

            # カメラアングルの extension_jsonb が辞書型であることを確認する
            if not isinstance(angle.extension_jsonb, dict):
                raise ValueError(
                    f"カメラアングル {angle.camera_angle_key!r} の extension_jsonb はオブジェクトである必要があります"
                )

            # カメラアングル情報を辞書形式で構築する
            item = dict(angle.extension_jsonb)
            item.update({
                "id": angle.camera_angle_key,
                "name": angle.name,
                "description": angle.description,
                "tags": angle.tags,
                "vibe": angle.vibe,
            })
            camera_angles.append(item)

        # カメラアセットの情報を辞書形式で返す
        return {
            "camera_angles": camera_angles,
        }

    def _load_expression_asset_payload(self, session: Session, persona_id: str) -> Optional[dict]:
        """
        ペルソナの表情アセットの情報をDBから取得する

        Parameters
        ----------
        session : Session
            SQLAlchemyのセッション
        persona_id : str
            ペルソナID
        
        Returns
        -------
        Optional[dict]
            ペルソナの表情アセットの情報を含む辞書。
            ペルソナの表情アセットが存在しない場合はNoneを返す。
        """
        from web.models.persona_expression_assets import PersonaExpressionAssets
        from web.models.persona_expression import PersonaExpressions

        # ペルソナの表情アセットを取得する
        expression_asset = (
            session.query(PersonaExpressionAssets)
            .filter_by(persona_id=persona_id)
            .one_or_none()
        )
        if expression_asset is None:
            return None

        # 表情アセットに関連する表情を取得する
        expression_rows = (
            session.query(PersonaExpressions)
            .filter_by(expression_asset_id=expression_asset.id)
            .order_by(PersonaExpressions.expression_key)
            .all()
        )

        # 表情情報を辞書形式で構築する
        return {
            "expressions": [
                {
                    "id": row.expression_key,
                    "name": row.name,
                    "tags": row.tags,
                    "min_lv": row.min_lv,
                    "max_lv": row.max_lv,
                    "weight": float(row.weight),
                }
                for row in expression_rows
            ]
        }

    def _load_wardrobe_asset_payload(self, session: Session, persona_id: str) -> Optional[dict]:
        """
        ペルソナの衣装アセットの情報をDBから取得する
        
        Parameters
        ----------
        session : Session
            SQLAlchemyのセッション
        persona_id : str
            ペルソナID
        
        Returns
        -------
        Optional[dict]
            ペルソナの衣装アセットの情報を含む辞書。
            ペルソナの衣装アセットが存在しない場合はNoneを返す。
        """
        from web.models.persona_wardrobe_assets import PersonaWardrobeAssets
        from web.models.persona_wardrobe_outfits import PersonaWardrobeOutfits
        from web.models.persona_wardrobe_innerwear_styles import PersonaWardrobeInnerwearStyles

        # ペルソナの衣装アセットを取得する
        wardrobe_asset = (
            session.query(PersonaWardrobeAssets)
            .filter_by(persona_id=persona_id)
            .one_or_none()
        )

        # 衣装アセットが存在しない場合はNoneを返す
        if wardrobe_asset is None:
            return None
        if not isinstance(wardrobe_asset.extension_jsonb, dict):
            raise ValueError(f"衣装アセットの extension_jsonb はオブジェクトである必要があります")

        # 衣装アセットに関連する衣装(アウター)とインナーの情報を取得する
        outfit_rows = (
            session.query(PersonaWardrobeOutfits)
            .filter_by(wardrobe_asset_id=wardrobe_asset.id)
            .order_by(PersonaWardrobeOutfits.outfit_key)
            .all()
        )
        innerwear_rows = (
            session.query(PersonaWardrobeInnerwearStyles)
            .filter_by(wardrobe_asset_id=wardrobe_asset.id)
            .order_by(PersonaWardrobeInnerwearStyles.innerwear_style_key)
            .all()
        )

        # 衣装(アウター)情報を辞書形式で構築する
        outfits = []
        for row in outfit_rows:

            # 衣装(アウター)の extension_jsonb が辞書型であることを確認する
            if not isinstance(row.extension_jsonb, dict):
                raise ValueError(
                    f"衣装(アウター) {row.outfit_key!r} の extension_jsonb はオブジェクトである必要があります"
                )

            # 衣装(アウター)情報を辞書形式で構築する
            item = dict(row.extension_jsonb)
            item.update({
                "id": row.outfit_key,
                "name": row.name,
                "vibe": row.vibe,
                "min_lv": row.min_lv,
                "max_lv": row.max_lv,
                "destructible": row.destructible,
                "destructible_tags_key": row.destructible_tags_key,
            })
            outfits.append(item)

        # インナー情報を辞書形式で構築する
        styles = []
        for row in innerwear_rows:

            # インナーの extension_jsonb が辞書型であることを確認する
            if not isinstance(row.extension_jsonb, dict):
                raise ValueError(
                    f"インナー {row.innerwear_style_key!r} の extension_jsonb はオブジェクトである必要があります"
                )

            # インナー情報を辞書形式で構築する
            item = dict(row.extension_jsonb)
            item.update({
                "id": row.innerwear_style_key,
                "name": row.name,
                "vibe": row.vibe,
                "min_lv": row.min_lv,
            })
            styles.append(item)

        # 衣装アセットの情報を辞書形式で返す
        payload = dict(wardrobe_asset.extension_jsonb)
        payload["outfits"] = outfits
        payload["innerwear_sets"] = {"styles": styles}

        # ペルソナの衣装アセットの情報を返す
        return payload

    def _load_environment_asset_payload(
        self,
        session: Session,
        persona_id: str,
    ) -> Optional[dict]:
        """
        ペルソナの環境アセットの情報をDBから取得する
                
        Parameters
        ----------
        session : Session
            SQLAlchemyのセッション
        persona_id : str
            ペルソナID
        
        Returns
        -------
        Optional[dict]
            ペルソナの環境アセットの情報を含む辞書。
            ペルソナの環境アセットが存在しない場合はNoneを返す。
        """
        from web.models.persona_environment_assets import PersonaEnvironmentAssets
        from web.models.persona_environments import PersonaEnvironments

        # ペルソナの環境アセットを取得する
        environment_asset = (
            session.query(PersonaEnvironmentAssets)
            .filter_by(persona_id=persona_id)
            .one_or_none()
        )
        if environment_asset is None:
            return None

        # 環境アセットに関連する環境の情報を取得する
        environment_types = ("locations", "lightings", "textures")
        payload = {environment_type: [] for environment_type in environment_types}
        environment_rows = (
            session.query(PersonaEnvironments)
            .filter_by(environment_asset_id=environment_asset.id)
            .order_by(
                PersonaEnvironments.environment_type,
                PersonaEnvironments.environment_key,
            )
            .all()
        )

        # 環境情報を辞書形式で構築する
        for row in environment_rows:

            # 環境タイプが定義されていることを確認する
            if row.environment_type not in payload:
                raise ValueError(
                    f"未対応の環境カテゴリです: {row.environment_type!r}"
                )

            # 環境の extension_jsonb が辞書型であることを確認する
            if not isinstance(row.extension_jsonb, dict):
                raise ValueError(
                    f"環境設定 {row.environment_key!r} の "
                    "extension_jsonb はオブジェクトである必要があります"
                )

            # 環境情報を辞書形式で構築する
            item = dict(row.extension_jsonb)
            item.update({
                "id": row.environment_key,
                "tags": row.tags,
                "description": row.description,
            })
            payload[row.environment_type].append(item)

        # 環境アセットの情報を辞書形式で返す
        return payload
    
    def _load_persona_from_db(
        self, 
        user_id: str, 
        group_name: str | None = None
        ) -> tuple[Optional[dict], Optional[str], Optional[str], Optional[dict]]:
        """
        DBからペルソナ情報を取得する

        Parameters
        ----------
        user_id : str
            ユーザーID
        group_name : str | None
            グループ名

        Returns
        -------
        tuple[Optional[dict], Optional[str], Optional[str], Optional[dict]]
            (ペルソナ設定, ペルソナ名, キャラクタースペック, キャラクター仕様)
        """

        from web.models.personas import Personas
        from web.models.persona_character_specs import PersonaCharacterSpecs
        from web.models.persona_assets import PersonaAssets
        from web.models.persona_asset_files import PersonaAssetFiles
        from web.models.persona_workflow_overrides import PersonaWorkflowOverrides
        from web.models.bot_profiles import BotProfiles
        from web.models.bot_profile_groups import BotProfileGroups
        from web.models.user_bot_profiles import UserBotProfiles

        with self.db_session_factory() as session:

            # ユーザーのアクティブなBotProfileを取得する
            query = (
                session.query(UserBotProfiles)
                .join(UserBotProfiles.bot_profile)
                .join(BotProfiles.group)
                .filter(
                    UserBotProfiles.user_id == user_id,
                    UserBotProfiles.is_active == True,
                    BotProfiles.is_active == True,
                    BotProfileGroups.is_active == True
                )
            )

            # group_nameが指定されている場合は、BotProfileGroups.nameでフィルタリングする
            if group_name:
                query = query.filter(BotProfileGroups.name == group_name)

            # 最初のアクティブなBotProfileを取得する
            assignment = query.first()
            if assignment is None:
                return None, None, None, None

            # BotProfileを取得する
            bot_profile = assignment.bot_profile
            if not bot_profile or not bot_profile.active_persona_id:
                return None, None, None, None

            # アクティブなPersonaを取得する
            persona = (
                session.query(Personas)
                .filter_by(id=bot_profile.active_persona_id)
                .first()
            )
            if persona is None:
                return None, None, None, None

            # アクティブなペルソナIDとペルソナ名を取得する
            active_persona_id = str(persona.id)
            persona_name = persona.name

            # キャラクター仕様を取得する
            character_spec = (
                session.query(PersonaCharacterSpecs)
                .filter_by(persona_id=persona.id, is_default=True)                
                .order_by(PersonaCharacterSpecs.created_at.desc())
                .first()
            )
            if character_spec is None:
                return None, None, None, None

            # アセット、アセットファイル(参考画像)、ワークフローオーバーライドを取得する
            asset_rows = (
                session.query(PersonaAssets)
                .filter_by(persona_id=persona.id)
                .all()
            )
            asset_file_rows = (
                session.query(PersonaAssetFiles)
                .filter_by(persona_id=persona.id)
                .all()
            )
            workflow_overrides = (
                session.query(PersonaWorkflowOverrides)
                .filter_by(persona_id=persona.id)
                .all()
            )

            # シーン、カメラ、表情、衣装のアセットペイロードを取得する
            scene_payload = self._load_scene_asset_payload(session, persona.id)
            camera_payload = self._load_camera_asset_payload(session, persona.id)
            expression_payload = self._load_expression_asset_payload(session, persona.id)
            wardrobe_payload = self._load_wardrobe_asset_payload(session, persona.id)
            environment_payload = self._load_environment_asset_payload(session, persona.id)

            # ペルソナ設定を構築する
            persona_conf = dict(persona.persona_config or {})
            persona_conf["persona_id"] = active_persona_id
            persona_conf["persona_name"] = persona_name
            persona_conf["character_spec"] = character_spec.config_json
            persona_conf["assets"] = [
                {
                    "asset_type": row.asset_type,
                    "asset_key": row.asset_key,
                    "payload": row.payload
                }
                for row in asset_rows
                if row.asset_type not in MIGRATED_ASSET_TYPES
            ]

            # シーン、カメラ、表情、衣装のアセットペイロードが存在する場合は、ペルソナ設定に追加する
            if scene_payload is not None:
                persona_conf["assets"].append({
                    "asset_type": "scene",
                    "asset_key": "default",
                    "payload": scene_payload,
                    "source": "persona_scene_tables",
                })
            if camera_payload is not None:
                persona_conf["assets"].append({
                    "asset_type": "camera",
                    "asset_key": "default",
                    "payload": camera_payload,
                    "source": "persona_camera_tables",
                })
            if expression_payload is not None:
                persona_conf["assets"].append({
                    "asset_type": "expression",
                    "asset_key": "default",
                    "payload": expression_payload,
                    "source": "persona_expression_tables",
                })
            if wardrobe_payload is not None:
                persona_conf["assets"].append({
                    "asset_type": "wardrobe",
                    "asset_key": "default",
                    "payload": wardrobe_payload,
                    "source": "persona_wardrobe_tables",
                })
            if environment_payload is not None:
                persona_conf["assets"].append({
                    "asset_type": "environment",
                    "asset_key": "default",
                    "payload": environment_payload,
                    "source": "persona_environment_assets",
                })
            
            # アセットファイル(参考画像)とワークフローオーバーライドをペルソナ設定に追加する
            persona_conf["asset_files"] = [
                {
                    "asset_type": row.asset_type,
                    "asset_key": row.asset_key,
                    "file_url": row.file_url,
                    "file_name": row.file_name,
                    "mime_type": row.mime_type
                }
                for row in asset_file_rows
            ]
            persona_conf["workflow_overrides"] = [
                {
                    "workflow_kind": row.workflow_kind,
                    "workflow_name": row.workflow_name,
                    "workflow_json": row.workflow_json,
                    "is_default": row.is_default
                }
                for row in workflow_overrides
            ]

            # ペルソナ設定、アクティブなペルソナID、ペルソナ名、キャラクタースペックを返す            
            return persona_conf, active_persona_id, persona_name, character_spec.config_json

    def _get_prompt_generator(
        self, 
        charspec_conf: Optional[dict] = None,
        scene_conf: Optional[dict] = None,
        camera_conf: Optional[dict] = None,
        expression_conf: Optional[dict] = None,
        wardrobe_conf: Optional[dict] = None,
        environment_conf: Optional[dict] = None,
    ):
        """
        プロンプトジェネレーターを取得する

        Parameters
        ----------
        charspec_conf : Optional[dict]
            キャラクター仕様の設定
        scene_conf : Optional[dict]
            シーンの設定
        camera_conf : Optional[dict]
            カメラの設定
        expression_conf : Optional[dict]
            表情の設定
        wardrobe_conf : Optional[dict]
            衣装の設定
        environment_conf : Optional[dict]
            環境の設定

        Returns
        -------
        PonyPromptGenerator
            PonyPromptGeneratorのインスタンス
        """
        # PonyPromptGeneratorのインスタンスを作成
        return PonyPromptGenerator(
            persona_conf=charspec_conf or self.charspec_conf,
            scene_conf=scene_conf,
            camera_conf=camera_conf,
            expression_conf=expression_conf,
            wardrobe_conf=wardrobe_conf,
            environment_conf=environment_conf,
        )
     
    def _generate_prompt(self, pony_generator: PonyPromptGenerator, rating_level):
        """
        プロンプトを生成する

        Parameters
        ----------
        pony_generator : PonyPromptGenerator
            プロンプトジェネレーターのインスタンス
        rating_level : RatingLevel
            レーティングレベル
        
        Returns
        -------
        PromptContextModel
            生成されたプロンプトコンテキストモデル
        """
        # PromptContextを生成
        prompt_context = pony_generator.generate_prompt(
            rating_level=rating_level
        )
        return prompt_context

    def _serialize_prompt_context(self, prompt_context):
        """
        プロンプトコンテキストをシリアライズする
        
        Parameters
        ----------
        prompt_context : PromptContextModel
            プロンプトコンテキストモデルインスタンス
        """

        # プロンプトコンテキストを辞書に変換する
        if hasattr(prompt_context, "__dataclass_fields__"):
            raw_data = asdict(prompt_context)
        elif isinstance(prompt_context, dict):
            raw_data = prompt_context
        else:
            raw_data = dict(prompt_context)

        def _serialize(value):
            """
            値をシリアライズする

            Parameters
            ----------
            value : Any
                シリアライズする値
            """

            # 値がenum.Enumの場合は、その値を返す
            if isinstance(value, enum.Enum):
                return value.value
            if isinstance(value, dict):
                return {k: _serialize(v) for k, v in value.items()}
            if isinstance(value, list):
                return [_serialize(v) for v in value]
            return value

        # シリアライズされた辞書を返す
        return _serialize(raw_data)

    def _apply_comfyui_workflow(
            self, 
            workflow: dict[str, Any], 
            prompt_context: PromptContextModel, 
            mod_config: dict[str, Any]):
        """
        ComfyUIワークフローのパラメーターを修正する

        Parameters
        ----------
        workflow : dict[str, Any]
            ComfyUIのワークフローデータ
        prompt_context : PromptContextModel
            プロンプトコンテキストモデルインスタンス
        mod_config : dict[str, Any]
            ワークフローに適用するノード修正用データ
        """

        # ワークフロー修正定義
        modification_list = WorkflowMod.create_modifications(
            prompt_context=prompt_context, 
            mod_config=mod_config,
            batch_size=1
        )

        # WorkflowEditorを使用してワークフローに修正を適用
        return (modification_list, WorkflowEditor.apply_modifications(workflow, modification_list))
    
    def get_available_workflows(self) -> list[str]:
        """
        利用可能なワークフローファイル一覧を取得する

        Returns
        -------
        list[str]
            ワークフローファイルのリスト(拡張子が.jsonのファイルのみ)
        """

        # ワークフロー格納ディレクトリ取得
        workflow_dir = Path(self.comfyui_config.workflow_path).parent

        # ディレクトリの存在チェック
        if not os.path.exists(workflow_dir):
            if not workflow_dir.is_dir():
                app_logger.warning(
                    f"Wofkflow directory not found or is not a directory: {workflow_dir}"
                )
            return []

        # 拡張子がjsonのファイルをリスト化
        workflow = [
            f for f in os.listdir(workflow_dir)
            if f.endswith('.json') and os.path.isfile(os.path.join(workflow_dir, f))
        ]

        # リストをソートして返す
        return sorted(workflow)
    
    async def run_comfyui_api(
            self, 
            workflow_data: Union[Dict[str, Any], str], 
            modification_list: List[NodeModification], 
            prompt_context: PromptContextModel,
            active_persona_id: str,
            user_id: str | None = None):
        """
        ComfyUIのAPIを実行する

        Parameters
        ----------
        workflow_data : Union[Dict[str, Any], str]
            ComfyUIのワークフローデータ
            辞書型、またはワークフローJOSNファイルへのパスを文字列で指定            
        modifications : Optional[List[NodeModification]], optional
            ワークフローに適用するノード修正のリスト。デフォルトはNone
        prompt_context : PromptContextModel
            プロンプトコンテキストモデルインスタンス
        active_persona_id : str
            現在のアクティブなペルソナID
        user_id : str | None
            画像の保存先となるアプリ内ユーザーID
        
        Returns
        -------
        list[dict[str, Any]]
            生成画像リスト
        
        """

        # ComfyUIクライアントを初期化する
        client = ComfyUIClient(
            base_url=self.comfyui_endpoint,
            timeout_seconds=self.timeout_seconds,
            polling_interval=self.polling_interval
        )

        # ワークフローを実行する
        response = await client.run_workflow(workflow_data=workflow_data, modifications=modification_list)
        
        # 生成された画像のリストを初期化する
        gen_image_list = []
        if response and response["result"]:

            # 生成された画像を保存する
            for _, image_bytes in enumerate(response["result"]):

                # 生成された画像のファイル名を取得する
                filename = client.get_gen_filename()

                # ユーザーIDがある場合はUUIDフォルダへ保存する
                user_directory = str(UUID(user_id)) if user_id else None
                output_dir = os.path.join("gen_images", user_directory) if user_directory else "gen_images"
                os.makedirs(output_dir, exist_ok=True)

                # 生成された画像を保存する
                image_path = os.path.join(output_dir, filename)
                with open(image_path, "wb") as image_file:
                    image_file.write(image_bytes)
                app_logger.info(f"Generated image saved to: {image_path}")

                # 生成された画像のメタデータをシリアライズする
                prompt_data = self._serialize_prompt_context(prompt_context)
                selected_assets = prompt_context.selected_assets
                selecetd_assets_data = {}
                if selected_assets is not None:
                    selecetd_assets_data = asdict(selected_assets)
                    prompt_data["selected_assets"] = selecetd_assets_data

                # 生成された画像のワークフローデータを取得する
                workflow_data_json = (response.get("metadata") or {}).get("workflow")
                if workflow_data_json is not None:
                    prompt_data["workflow"] = workflow_data_json

                # 生成された画像の情報をリストに追加する
                gen_image_list.append({
                    "filename": filename,
                    "image_bytes": image_bytes,
                    "rating_level": int(prompt_context.prompt_level),
                    "scene_id": str(
                        selecetd_assets_data.get("scene_id")
                        or prompt_context.scene_id
                        or "unknown"
                    ),
                    "prompt_data": prompt_data,
                    "persona_id": active_persona_id
                })
        else:
            app_logger.warning("No images were generated from ComfyUI.")

        # 生成された画像情報のリストを返す
        return gen_image_list
    
    async def generate_images(self, 
        rating_level, 
        workflow_file: str = "", 
        user_id: str | None = None, 
        group_name: str | None = None,
        discord_channel: Any = None):
        """
        画像を生成する

        Parameters
        ----------
        rating_level : RatingLevel
            レーティングレベル
        workflow_file : str
            ワークフローファイル名（configs/comfyui/workflow/ 配下の json ファイル）
            未指定の場合はcomfyui_config.jsonのworkflow_pathの設定値から取得
        user_id : str
            ユーザーID
        group_name : str | None
            グループ名
        discord_channel : Any
            Discordのチャンネルオブジェクト（メッセージ送信に使用）
        
        Returns
        -------
        list
            生成された画像情報のリスト
        """

        # プロンプトジェネレーターインスタンスを取得する
        charspec_conf = self.charspec_conf
        active_persona_id = None
        workflow_overrides = []
        scene_conf = None
        camera_conf = None
        expression_conf = None
        wardrobe_conf = None
        environment_conf = None
        asset_sources = {
            "scene": "config_paths_json",
            "camera": "config_paths_json",
            "expression": "config_paths_json",
            "wardrobe": "config_paths_json",
            "environment": "config_paths_json",
        }

        # character_secを取得
        if user_id and self.db_session_factory:
            (
                loaded_persona_conf, 
                active_persona_id, 
                persona_name, 
                character_spec_json
            ) = self._load_persona_from_db(user_id, group_name)

            # ペルソナ設定がDBに存在しない場合は、警告メッセージをログに出力して空のリストを返す
            if loaded_persona_conf is None:
                message = self._build_missing_persona_config_message(
                    persona_name=persona_name,
                    group_name=group_name,
                    user_id=user_id
                )
                if discord_channel is not None:
                    await discord_channel.send(message)
                app_logger.warning(message)
                return []

            # キャラクター仕様をDBから取得したものに置き換える
            charspec_conf = character_spec_json or self.charspec_conf
            default_assets = {
                asset["asset_type"]: asset
                for asset in loaded_persona_conf.get("assets", [])
                if asset["asset_key"] == "default"
            }
            dedicated_asset_payloads = {}

            # DBから取得したアセットのソースとペイロードを確認し、専用のアセットが存在する場合はそれを使用する
            for asset_type, expected_source in MIGRATED_ASSET_SOURCES.items():
                asset = default_assets.get(asset_type)
                if asset is None or asset.get("source") != expected_source:
                    continue
                asset_sources[asset_type] = expected_source
                dedicated_asset_payloads[asset_type] = asset["payload"]

            # DBから取得した専用のアセットペイロードを使用して、シーン、カメラ、表情、衣装、環境の設定を上書きする
            scene_conf = dedicated_asset_payloads.get("scene")
            camera_conf = dedicated_asset_payloads.get("camera")
            expression_conf = dedicated_asset_payloads.get("expression")
            wardrobe_conf = dedicated_asset_payloads.get("wardrobe")
            environment_conf = dedicated_asset_payloads.get("environment")

            # DBから取得したペルソナ設定をログに出力する
            app_logger.info(
                f"Loaded persona config from DB: persona_id={active_persona_id},"
                f"persona_name={persona_name}"
            )

            # DBから取得したワークフローオーバーライドを取得する
            workflow_overrides = loaded_persona_conf.get("workflow_overrides", [])

        def _list_count(payload: Optional[dict], *keys: str) -> int | str:
            """
            指定されたキーのリストに基づいて、ネストされた辞書内のリストの長さを取得する
            
            Parameters
            ----------
            payload : Optional[dict]
                ネストされた辞書
            keys : str
                ネストされた辞書内のキーのパス

            Returns
            -------
            int | str
                リストの長さ、または "n/a"（リストが存在しない場合）
            """

            # 指定されたキーのパスに基づいて、ネストされた辞書内の値を取得する
            value = payload
            for key in keys:
                if not isinstance(value, dict):
                    return "n/a"
                value = value.get(key)

            # 値がリストの場合はその長さを返し、そうでない場合は "n/a" を返す
            return len(value) if isinstance(value, list) else "n/a"

        app_logger.info(
            "Prompt asset sources/counts: "
            f"scene={asset_sources['scene']}"
            f"(items={_list_count(scene_conf, 'scene_logic')}),"
            f"camera={asset_sources['camera']}"
            f"(angles={_list_count(camera_conf, 'camera_angles')}),"
            f"expression={asset_sources['expression']}"
            f"(items={_list_count(expression_conf, 'expressions')}),"
            f"wardrobe={asset_sources['wardrobe']}"
            f"(outfits={_list_count(wardrobe_conf, 'outfits')},"
            f"innerwear_styles={_list_count(wardrobe_conf, 'innerwear_sets', 'styles')}),"
            f"environment={asset_sources['environment']}"
            f"(locations={_list_count(environment_conf, 'locations')},"
            f"lightings={_list_count(environment_conf, 'lightings')},"
            f"textures={_list_count(environment_conf, 'textures')})"
        )

        # プロンプトGenerator取得
        prompt_generator = self._get_prompt_generator(
            charspec_conf=charspec_conf,
            scene_conf=scene_conf,
            camera_conf=camera_conf,
            expression_conf=expression_conf,
            wardrobe_conf=wardrobe_conf,
            environment_conf=environment_conf,
        )

        # プロンプトを生成する
        prompt_context = self._generate_prompt(prompt_generator, rating_level)

        # ワークフローオーバーライドのデフォルトを取得する
        default_api_override = next(
            (
                row for row in workflow_overrides
                if row["workflow_kind"] == "api" and row["is_default"]
            ),
            None,
        )
        default_template_override = next(
            (
                row for row in workflow_overrides
                if row["workflow_kind"] == "template" and row["is_default"]
            ),
            None,
        )
        
        # ワークフローファイルパスを取得する
        if workflow_file:
            workflow = self._get_workflow(workflow_file=workflow_file)
            mod_config = prompt_generator.mod_config
        elif default_api_override is not None:
            if default_template_override is None:
                raise ValueError(
                    "デフォルトAPIワークフローに対応するデフォルトtemplateがありません。"
                )
            workflow = default_api_override["workflow_json"]
            mod_config = default_template_override["workflow_json"]
        else:
            workflow = prompt_generator.workflow_data
            mod_config = prompt_generator.mod_config

        # ワークフローファイルのパラメーターを変更する
        modification_list, configured_workflow = self._apply_comfyui_workflow(
            workflow, prompt_context, mod_config
        )

        # Comfyui APIに処理をリクエストする
        return await self.run_comfyui_api(
            configured_workflow, 
            modification_list, 
            prompt_context, 
            active_persona_id,
            user_id=user_id,
        )
