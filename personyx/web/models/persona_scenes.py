from sqlalchemy import Boolean, Column, ForeignKey, Integer, Numeric, String, Text, TIMESTAMP, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from pydbx_hng.models.base.base_model import BaseModel

class PersonaScenes(BaseModel):
    """
    ペルソナシーンモデル

    - ペルソナシーンの生成に必要な情報を保持する
    """
    # テーブル名指定
    __tablename__ = "persona_scenes"
    # スキーマ名指定
    __table_args__ = (
        UniqueConstraint(
            "scene_asset_id",
            "scene_key",
            name="uq_persona_scene_key",
        ),
        UniqueConstraint(
            "scene_asset_id",
            "id",
            name="uq_persona_scene_asset_id",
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

    # シーンID
    scene_key = Column(String(255), nullable=False)

    # シーン説明
    description = Column(Text, nullable=False)

    # シーンタグ
    tags = Column(Text, nullable=False)

    # minRating
    min_lv = Column(Integer, nullable=False)

    # maxRating
    max_lv = Column(Integer, nullable=False)

    # 重み
    weight = Column(Numeric, nullable=False)

    # 服破壊の有無
    destructible_scene = Column(Boolean, nullable=False)

    # インナートップスの有無
    inner_inclusion_top = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true")
    )

    # インナーボトムスの有無
    inner_inclusion_bottom = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true")
    )

    # アウタートップスの有無
    outer_inclusion_top = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true")
    )

    # アウターボトムスの有無
    outer_inclusion_bottom = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true")
    )

    # 画像サイズ(幅)
    suggested_resolution_width = Column(Integer, nullable=True)

    # 画像サイズ(高さ)
    suggested_resolution_height = Column(Integer, nullable=True)

    # 作成日時
    created_at = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
        index=True,
    )

    # リレーション: シーンアセットモデル
    scene_asset = relationship(
        "PersonaSceneAssets",
        back_populates="scenes",
    )