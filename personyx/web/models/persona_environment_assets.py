from sqlalchemy import Column, TIMESTAMP, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from pydbx_hng.models.base.base_model import BaseModel

class PersonaEnvironmentAssets(BaseModel):
    """
    ペルソナの環境アセットモデル

    - ペルソナの環境アセットの生成に必要な情報を保持する
    """

    # テーブル名指定
    __tablename__ = "persona_environment_assets"
    # スキーマ名指定
    __table_args__ = (
        UniqueConstraint(
            "persona_id",
            name="uq_persona_environment_assets_persona",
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
        back_populates="environment_asset",
    )

    # リレーション: ペルソナ環境モデル
    environments = relationship(
        "PersonaEnvironments",
        back_populates="environment_asset",
        cascade="all, delete-orphan",
    )

