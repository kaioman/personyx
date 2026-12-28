from logging.config import fileConfig

from sqlalchemy import engine_from_config
from sqlalchemy import pool

import os
from dotenv import load_dotenv
from alembic import context
from web.config import get_app_config

current_dir = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(current_dir, "..", "personyx-service", ".env")

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config
database_url = get_app_config().database_url
if not database_url:
    raise RuntimeError("DATABASE_URL is not configured in encrypted config")
config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
#import os
#import sys
#sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'personyx', 'bot'))
#from models import Base
from pydbx_hng.models.base.base_model import BaseModel
from models.users import Users # noqa: F401
from models.user_accounts import UserAccounts # noqa: F401
from models.images import Images # noqa: F401
from models.logs import Logs # noqa: F401
from models.personas import Personas # noqa: F401
from models.persona_character_specs import PersonaCharacterSpecs # noqa: F401
from models.persona_assets import PersonaAssets # noqa: F401
from models.persona_asset_files import PersonaAssetFiles # noqa: F401
from models.persona_workflow_overrides import PersonaWorkflowOverrides # noqa: F401
from models.workflows import Workflows # noqa: F401
from models.bot_profile_groups import BotProfileGroups # noqa: F401
from models.bot_profiles import BotProfiles # noqa: F401
from models.user_bot_profiles import UserBotProfiles # noqa: F401
from models.persona_scene_assets import PersonaSceneAssets # noqa: F401
from models.persona_scene_group_scenes import PersonaSceneGroupScene # noqa: F401
from models.persona_scene_groups import PersonaSceneGroups # noqa: F401
from models.persona_scenes import PersonaScenes # noqa: F401
from models.persona_camera_assets import PersonaCameraAssets # noqa: F401
from models.persona_camera_angles import PersonaCameraAngles # noqa: F401
from models.persona_expression_assets import PersonaExpressionAssets # noqa: F401
from models.persona_expression import PersonaExpressions # noqa: F401
from models.persona_wardrobe_assets import PersonaWardrobeAssets # noqa: F401
from models.persona_wardrobe_outfits import PersonaWardrobeOutfits # noqa: F401
from models.persona_wardrobe_innerwear_styles import PersonaWardrobeInnerwearStyles # noqa: F401
from models.persona_environment_assets import PersonaEnvironmentAssets # noqa: F401
from models.persona_environments import PersonaEnvironments # noqa: F401

target_metadata = BaseModel.metadata

# Set database URL from environment variables
#db_url = f"postgresql://{os.environ.get('DB_USER', 'personyx')}:{os.environ.get('DB_PASSWORD', 'personyx_pass')}@{os.environ.get('DB_HOST', 'db')}:{os.environ.get('DB_PORT', '5432')}/{os.environ.get('DB_NAME', 'personyx')}"
#config.set_main_option("sqlalchemy.url", db_url)

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
