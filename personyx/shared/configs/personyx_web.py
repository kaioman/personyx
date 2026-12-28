from libcore_hng.core.base_config_model import BaseConfigModel

class PersonyxWebModel(BaseConfigModel):
    """
    personyx_webコンテナ設定
    """

    flask_secret_key: str = ""
    """ Flaskシークレットキー """