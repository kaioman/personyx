import os
import sys
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from web.config import get_app_config
from web.models.personas import Personas

DEFAULT_PERSONA_NAME = "Lotta"
PERSONAS_DIR = PROJECT_ROOT / "bot" / "configs" / "personas"

@contextmanager
def database_session_factory():
    os.environ.setdefault("RUN_MODE", "vscode")
    database_url = get_app_config().database_url
    if not database_url:
        raise ValueError("DATABASE_URLが設定されていません")

    engine = create_engine(database_url)
    try:
        yield sessionmaker(bind=engine)
    finally:
        engine.dispose()

@contextmanager
def database_session(session_factory, dry_run: bool):
    with session_factory() as session:
        yield session
        if dry_run:
            session.rollback()
        else:
            session.commit()

def require_persona(session: Session, persona_id: UUID, persona_name: str) -> Personas:
    persona = (
        session.query(Personas)
        .filter_by(id=persona_id)
        .one_or_none()
    )
    if persona is None:
        raise ValueError(f"ペルソナが見つかりません: {persona_id}")
    if persona.name != persona_name:
        raise ValueError(
            f"ペルソナ名が一致しません。DB上の名前={persona.name!r}"
        )
    return persona