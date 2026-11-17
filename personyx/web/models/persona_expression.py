from sqlalchemy import Column, TIMESTAMP, String, Text, ForeignKey, Integer, Numeric, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from pydbx_hng.models.base.base_model import BaseModel

class PersonaExpressions(BaseModel):
    """
    ペルソナ表情モデル

    - ペルソナ表情の生成に必要な情報を保持する
    """

    # テーブル名指定
    __tablename__ = "persona_expressions"
    # スキーマ名指定
    __table_args__ = (
        UniqueConstraint(
            "expression_asset_id",
            "expression_key",
            name="uq_persona_expression_key",
        ),
        {"schema": "personyx"},
    )

    # 主キー(UUIDはDB側で自動生成)
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()")
    )

    # 表情アセットID
    expression_asset_id = Column(
        UUID(as_uuid=True),
        ForeignKey("personyx.persona_expression_assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # 表情キー
    expression_key = Column(
        String(255), 
        nullable=False
    )

    # 表情名
    name = Column(
        String(255),
        nullable=False
    )

    # 表情タグ
    tags = Column(
        Text,
        nullable=False
    )

    # minRating
    min_lv = Column(Integer, nullable=False)

    # maxRating
    max_lv = Column(Integer, nullable=False)

    # 重み
    weight = Column(Numeric, nullable=False)

    # 作成日時
    created_at = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
        index=True,
    )

    # リレーション: ペルソナ表情アセットモデル
    expression_asset = relationship(
        "PersonaExpressionAssets",
        back_populates="expressions",
    )