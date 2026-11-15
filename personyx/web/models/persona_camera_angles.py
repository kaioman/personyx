from sqlalchemy import Column, TIMESTAMP, String, Text, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from pydbx_hng.models.base.base_model import BaseModel

class PersonaCameraAngles(BaseModel):
    """
    ペルソナカメラアングルモデル

    - ペルソナカメラアングルの生成に必要な情報を保持する
    """

    # テーブル名指定
    __tablename__ = "persona_camera_angles"
    # スキーマ名指定
    __table_args__ = (
        UniqueConstraint(
            "camera_asset_id",
            "camera_angle_key",
            name="uq_persona_camera_angle_key",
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
    camera_asset_id = Column(
        UUID(as_uuid=True),
        ForeignKey("personyx.persona_camera_assets.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    # カメラアングルキー
    camera_angle_key = Column(
        String(255), 
        nullable=False
    )

    # カメラアングル名
    name = Column(
        String(255),
        nullable=False
    )

    # 説明
    description = Column(
        Text,
        nullable=False
    )

    # カメラアングルタグ
    tags = Column(
        Text,
        nullable=False
    )

    # vibe
    vibe = Column(
        String(100),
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

    # リレーション: ペルソナカメラアセットモデル
    camera_asset = relationship(
        "PersonaCameraAssets",
        back_populates="camera_angles",
    )