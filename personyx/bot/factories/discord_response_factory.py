import discord
from typing import Optional
from services.persona_service import PersonaService
from helpers.discord_ui_helper import DiscordUIHelper
from constants.embed_constants import EmbedColors, EmbedTitles

class DiscordResponseFactory:
    """
    Discordのレスポンスを生成するファクトリクラス
    """

    def __init__(self, ui_helper: DiscordUIHelper, persona_service: PersonaService):
        """
        コンストラクタ

        Parameters
        ----------
        ui_helper : DiscordUIHelper
            DiscordのUIヘルパー
        persona_service : PersonaService
            ペルソナサービス
        """
        self.ui_helper = ui_helper
        self.persona_service = persona_service

    def update_persona(self, user_id: str):
        """
        ペルソナ設定を更新する

        Parameters
        ----------
        user_id : str
            ユーザーID
        """
        # ペルソナ設定取得
        persona_entity = self.persona_service._load_persona(user_id)

        # ペルソナ設定を辞書に変換
        persona_config = dict(persona_entity.persona_config)
        if persona_entity.icon_url is not None:
            persona_config["persona_icon_url"] = persona_entity.icon_url
        
        # ペルソナ設定を更新
        self.ui_helper.update_config(persona_config)

    def build_chat_embed(self, text: str, user_id: str, color: Optional[int] = None, title: Optional[str] = None) -> discord.Embed:
        """
        チャット用のEmbedを生成する

        Parameters
        ----------
        text : str
            Embedの本文
        user_id : str
            ユーザーID
        color : Optional[int], optional
            Embedの色, by default None
        title : Optional[str], optional
            Embedのタイトル, by default None
        
        Returns
        -------
        discord.Embed
            生成されたEmbed
        """
        # ペルソナ設定を更新
        self.update_persona(user_id)

        # Embedを生成する
        embed = self.ui_helper.get_chat_embed(description=text, color=color, title=title)
        
        # Embedを返す
        return embed
        
    def build_persona_embed(self, category: str, key:str, *args, user_id: Optional[str] = None, color: Optional[int] = None, title: Optional[str] = None) -> discord.Embed:
        """
        ペルソナ設定に基づいたEmbedを生成する

        Parameters
        ----------
        category : str
            メッセージのカテゴリ
        key : str
            メッセージのキー
        *args : tuple
            メッセージのフォーマット引数
        user_id : Optional[str], optional
            ユーザーID, by default None
        color : Optional[int], optional
            Embedの色, by default None
        title : Optional[str], optional
            Embedのタイトル, by default None 

        Returns
        -------
        discord.Embed
            生成されたEmbed
        """
        # ペルソナ設定を更新する
        if user_id:
            self.update_persona(user_id)

        # メッセージを取得する
        message_content = self.persona_service.get_static_message(category, key, *args, user_id=user_id)

        # EmbedとFileを生成して返す
        return self.build_chat_embed(
            text=message_content,
            user_id=user_id,
            color=color,
            title=title
        )

    def build_warning_embed(self, error_key: str, user_id: str, **kwargs) -> discord.Embed:
        """
        警告用のEmbedを生成する

        Parameters
        ----------
        error_key : str
            エラーキー
        user_id : str
            ユーザーID
        **kwargs : dict
            メッセージのフォーマット引数

        Returns
        -------
        discord.Embed
            生成された警告用Embed
        """
        # 警告メッセージを取得
        warning_text = self.persona_service.get_formatted_error_message(
            "system_messages",
            error_key,
            **kwargs, 
            user_id=user_id
        )

        # 警告メッセージEmbedを返す
        return self.build_chat_embed(
            text=warning_text,
            user_id=user_id,
            color=EmbedColors.WARNING,
            title=EmbedTitles.WARNING
        )
    
    def build_error_embed(self, error_key: str, user_id: str, color: int = EmbedColors.ERROR, title: str = EmbedTitles.ERROR, **kwargs) -> discord.Embed:
        """
        エラー用のEmbedを生成する

        Parameters
        ----------
        error_key : str
            エラーキー
        user_id : str
            ユーザーID
        color : int, optional
            Embedの色, by default EmbedColors.ERROR
        title : str, optional
            Embedのタイトル, by default EmbedTitles.ERROR
        **kwargs : dict
            メッセージのフォーマット引数
        
        Returns
        -------
        discord.Embed
            生成されたエラー用Embed
        """
        # システムエラーメッセージを取得
        error_text = self.persona_service.get_formatted_error_message(
            "system_messages", 
            error_key, 
            **kwargs, 
            user_id=user_id
        )

        #  UIヘルパーでEmbedを作成して返す
        return self.ui_helper.get_chat_embed(description=error_text, color=color, title=title)

    def build_timeout_embed(self, user_id: str) -> discord.Embed:
        """
        タイムアウト用のEmbedを生成する

        Parameters
        ----------
        user_id : str
            ユーザーID
        
        Returns
        -------
        discord.Embed
            生成されたタイムアウト用Embed
        """
        # タイムアウトEmbedを返す
        return self.build_persona_embed(
            category="system_messages",
            key="view_timeout",
            user_id=user_id,
            color=EmbedColors.TIMEOUT,
            title=EmbedTitles.TIMEOUT
        )