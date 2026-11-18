from sqlalchemy import Column, TIMESTAMP, String, ForeignKey, Integer, UniqueConstraint, text, Boolean
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from pydbx_hng.models.base.base_model import BaseModel

class PersonaWardrobeInnerwearStyles(BaseModel):
    """
    ペルソナ衣装(インナー)モデル

    - ペルソナ衣装(インナー)の生成に必要な情報を保持する
    """

    # テーブル名指定
    __tablename__ = "persona_wardrobe_innerwear_styles"
    # スキーマ名指定
    __table_args__ = (
        UniqueConstraint(
            "wardrobe_asset_id",
            "innerwear_style_key",
            name="uq_persona_wardrobe_innerwear_style_key",
        ),
        {"schema": "personyx"},
    )

    # 主キー(UUIDはDB側で自動生成)
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )

    # 衣装アセットID
    wardrobe_asset_id = Column(
        UUID(as_uuid=True),
        ForeignKey("personyx.persona_wardrobe_assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # 衣装(インナー)キー
    innerwear_style_key = Column(
        String(255),
        nullable=False,
    )

    # 衣装(インナー)名
    name = Column(
        String(255),
        nullable=False
    )

    # vibeタグ
    vibe = Column(
        String(100),
        nullable=False
    )

    # minRating
    min_lv = Column(Integer, nullable=False)

    # tagsオブジェクト
    extension_jsonb = Column(
        JSONB,
        nullable=False,
    )

    # 作成日時
    created_at = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
        index=True,
    )

    # リレーション: ペルソナ衣装アセットモデル
    wardrobe_asset = relationship(
        "PersonaWardrobeAssets",
        back_populates="innerwear_styles",
    )