from sqlalchemy import Column, ForeignKey, String, Text, TIMESTAMP, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from pydbx_hng.models.base.base_model import BaseModel

class PersonaSceneGroups(BaseModel):
    """
    PersonaSceneGroupsモデル

    - ペルソナシーンのグループ情報を保持する
    """

    # テーブル名指定
    __tablename__ = "persona_scene_groups"
    # スキーマ名指定
    __table_args__ = (
        UniqueConstraint(
            "scene_asset_id",
            "group_key",
            name="uq_persona_scene_group_key",
        ),
        UniqueConstraint(
            "scene_asset_id",
            "id",
            name="uq_persona_scene_group_asset_id",
        ),
        {"schema": "personyx"},
    )

    # 主キー(UUIDはDB側で自動生成)
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )

    # シーンアセットID
    scene_asset_id = Column(
        UUID(as_uuid=True),
        ForeignKey("personyx.persona_scene_assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # グループキー
    group_key = Column(String(100), nullable=False)

    # グループラベル
    group_label = Column(Text, nullable=False)

    # 作成日時
    created_at = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
        index=True,
    )

    # リレーションシップ: シーンアセットモデル
    scene_asset = relationship(
        "PersonaSceneAssets",
        back_populates="scene_groups",
    )
    