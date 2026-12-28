from pycorex.configs.pycorex import PyCorexConfig
from bot.models.discord import DiscordModel
from shared.configs.personyx_db import PersonyxDbModel
from shared.configs.personyx_web import PersonyxWebModel

class PersonyxConfig(PyCorexConfig):
    """
    Personyx共通設定クラス
    """
    
    discord: DiscordModel = DiscordModel()
    """ Discord設定クラスモデル"""

    personyx_web: PersonyxWebModel = PersonyxWebModel()
    """ personyx_webコンテナ設定モデル """

    personyx_db: PersonyxDbModel = PersonyxDbModel()
    """ personyx_dbコンテナ設定モデル """