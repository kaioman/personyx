from sqlalchemy import Column, TIMESTAMP, Text, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from pydbx_hng.models.base.base_model import BaseModel

class PersonaSceneAssets(BaseModel):
    """
    ペルソナシーンアセットモデル

    - ペルソナシーンの生成に必要なアセット情報を保持する    
    """

    # テーブル名指定
    __tablename__ = "persona_scene_assets"
    # スキーマ名指定
    __table_args__ = (
        UniqueConstraint(
            "persona_id",
            name="uq_persona_scene_assets_persona",
        ),
        {"schema": "personyx"},
    )

    # 主キー(UUIDはDB側で自動生成)
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )

    # ペルソナID
    persona_id = Column(
        UUID(as_uuid=True),
        ForeignKey("personyx.personas.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # no_bra_mode時に追加するtopタグ
    absence_tags_top = Column(
        Text, 
        nullable=False
    )

    # no_bra_mode時に追加するbottomタグ
    absence_tags_bottom = Column(
        Text, 
        nullable=False
    )

    # 生成日時
    created_at = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
        index=True
    )
    
    # リレーション: ペルソナ定義モデル
    persona = relationship(
        "Personas",
        back_populates="scene_asset",
    )

    # リレーション: ペルソナシーンモデル
    scenes = relationship(
        "PersonaScenes",
        back_populates="scene_asset",
        cascade="all, delete-orphan",
    )

    # リレーション: ペルソナシーングループモデル
    scene_groups = relationship(
        "PersonaSceneGroups",
        back_populates="scene_asset",
        cascade="all, delete-orphan",
    )