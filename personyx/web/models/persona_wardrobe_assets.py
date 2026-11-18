from sqlalchemy import Column, TIMESTAMP, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from pydbx_hng.models.base.base_model import BaseModel

class PersonaWardrobeAssets(BaseModel):
    """
    ペルソナの衣装アセットモデル

    - ペルソナの衣装アセットの生成に必要な情報を保持する
    """

    # テーブル名指定
    __tablename__ = "persona_wardrobe_assets"
    # スキーマ名指定
    __table_args__ = (
        UniqueConstraint(
            "persona_id",
            name="uq_persona_wardrobe_assets_persona",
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

    # colors, destructible_base_tagsなどのルート設定
    extension_jsonb = Column(
        JSONB,
        nullable=False,
    )

    # 作成日時
    created_at = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
        index=True
    )

    # リレーション: ペルソナ定義モデル
    persona = relationship(
        "Personas",
        back_populates="wardrobe_asset",
    )

    # リレーション: ペルソナ服装モデル
    outfits = relationship(
        "PersonaWardrobeOutfits",
        back_populates="wardrobe_asset",
        cascade="all, delete-orphan",
    )

    # リレーション: ペルソナ下着モデル
    innerwear_styles = relationship(
        "PersonaWardrobeInnerwearStyles",
        back_populates="wardrobe_asset",
        cascade="all, delete-orphan",
    )
