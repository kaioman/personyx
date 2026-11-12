from sqlalchemy import  Column, PrimaryKeyConstraint, ForeignKeyConstraint, Index
from sqlalchemy.dialects.postgresql import UUID
from pydbx_hng.models.base.base_model import BaseModel

class PersonaSceneGroupScene(BaseModel):
    """
    PersonaSceneGroupScenesモデル

    - ペルソナシーンのグループに属するシーン情報を保持する
    """
    # テーブル名指定
    __tablename__ = "persona_scene_group_scenes"
    # スキーマ名指定
    __table_args__ = (
        PrimaryKeyConstraint(
            "scene_asset_id",
            "scene_id",
            "scene_group_id",
            name="pk_persona_scene_group_scenes",
        ),
        ForeignKeyConstraint(
            [
                "scene_asset_id", 
                "scene_id"
            ],
            [
                "personyx.persona_scenes.scene_asset_id",
                "personyx.persona_scenes.id",
            ],
            ondelete="CASCADE",
            name="fk_scene_group_scene_scene",
        ),
        ForeignKeyConstraint(
            [
                "scene_asset_id", 
                "scene_group_id"
            ],
            [
                "personyx.persona_scene_groups.scene_asset_id",
                "personyx.persona_scene_groups.id",
            ],
            ondelete="CASCADE",
            name="fk_scene_group_scene_group",
        ),
        Index(
            "ix_scene_group_scenes_group",
            "scene_asset_id",
            "scene_group_id",
        ),
        {"schema": "personyx"},
    )

    # シーンアセットID
    scene_asset_id = Column(UUID(as_uuid=True), nullable=False)

    # シーンID
    scene_id = Column(UUID(as_uuid=True), nullable=False)

    # シーングループID
    scene_group_id = Column(UUID(as_uuid=True), nullable=False)