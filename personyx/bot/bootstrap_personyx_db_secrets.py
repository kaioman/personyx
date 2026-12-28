import os
import tempfile
import shared.configs.initialize_app as app
from pathlib import Path

def _write_secret_file(
    directory: Path,
    name: str,
    value: str,
    postgres_gid: int,
) -> None:
    fd, temporary_path = tempfile.mkstemp(dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as secret_file:
            secret_file.write(value)
        os.chown(temporary_path, 0, postgres_gid)
        os.chmod(temporary_path, 0o440)
        os.replace(temporary_path, directory / name)
    finally:
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)

def main() -> None:
    config = app.setup(__file__)
    personyx_db_config = config.personyx_db
    values = {
        "POSTGRES_PASSWORD": personyx_db_config.postgres_password,
        "APP_DB_PASSWORD": personyx_db_config.app_db_password,
    }

    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ValueError(
            f"PostgreSQL secrets are missing from encrypted config: {', '.join(missing)}"            
        )

    secret_directory = Path(os.environ["PERSONYX_SECRET_DIR"])
    secret_directory.mkdir(parents=True, exist_ok=True)
    postgres_gid = int(os.environ["PERSONYX_POSTGRES_GID"])
    os.chown(secret_directory, 0, postgres_gid)
    os.chmod(secret_directory, 0o710)

    for name, value in values.items():
        _write_secret_file(secret_directory, name, value, postgres_gid)

if __name__ == "__main__":
    main()
