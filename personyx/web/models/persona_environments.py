from sqlalchemy import CheckConstraint, Column, TIMESTAMP, String, Text, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from pydbx_hng.models.base.base_model import BaseModel

class PersonaEnvironments(BaseModel):
    """
    ペルソナ環境モデル

    - ペルソナ環境の生成に必要な情報を保持する
    """

    # テーブル名指定
    __tablename__ = "persona_environments"
    # スキーマ名指定
    __table_args__ = (
        UniqueConstraint(
            "environment_asset_id",
            "environment_type",
            "environment_key",
            name="uq_persona_environment_key",
        ),
        CheckConstraint(
            "environment_type IN ('locations', 'lightings', 'textures')",
            name="ck_persona_environment_type",
        ),
        {"schema": "personyx"},
    )

    # 主キー(UUIDはDB側で自動生成)
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )

    # 環境アセットID
    environment_asset_id = Column(
        UUID(as_uuid=True),
        ForeignKey("personyx.persona_environment_assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # JSONのコレクション名
    environment_type = Column(
        String(50), 
        nullable=False
    )

    # JSONの各項目のid
    environment_key = Column(
        String(255), 
        nullable=False
    )

    # 環境タグ
    tags = Column(
        Text,
        nullable=False
    )

    # 説明
    description = Column(
        Text,
        nullable=False
    )

    # 拡張JSON
    extension_jsonb = Column(
        JSONB,
        nullable=False
    )

    # 作成日時
    created_at = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
        index=True,
    )

    # リレーション: ペルソナ環境アセットモデル
    environment_asset = relationship(
        "PersonaEnvironmentAssets",
        back_populates="environments",
    )