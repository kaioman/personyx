from libcore_hng.core.base_config_model import BaseConfigModel

class PersonyxDbModel(BaseConfigModel):
    """
    personyx_dbコンテナ設定
    """

    database_url: str = ""
    """ アプリケーションのデータベース接続URL"""

    postgres_password: str = ""
    """ POSTGRESDBパスワード """

    app_db_password: str = ""
    """ personyx_pg12パスワード """