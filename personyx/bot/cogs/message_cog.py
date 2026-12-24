import os
import io
from typing import Any
import discord
import asyncio
import libcore_hng.utils.app_logger as app_logger
from discord import app_commands
from discord.ext import commands
from services.persona_service import PersonaService
from services.comfyui_service import ComfyUIService
from services.image_service import ImageService, UserNotFoundError
from services.log_service import ChatLogDto, LogService
from services.container_service import ContainerControlError, ContainerService
from helpers.discord_ui_helper import DiscordUIHelper
from factories.discord_response_factory import DiscordResponseFactory
from constants.embed_constants import EmbedColors, EmbedTitles
from pycorex.enums.rating_level import RatingLevel
from pycorex.gemini_client import GeminiClient

class ImageInfoView(discord.ui.View):
    """
    画像情報を表示するためのボタン付きViewクラス
    """

    def __init__(self, info_embed: discord.Embed):
        """
        コンストラクタ

        Parameters
        ----------
        info_embed : discord.Embed
            画像情報を表示するためのEmbedオブジェクト
        """
        super().__init__(timeout=None)
        self.info_embed = info_embed
        self.message: discord.Message | None = None
        self.is_expanded = False
    
    @discord.ui.button(
        label="画像情報を表示",
        style=discord.ButtonStyle.secondary,
        emoji="📋",
    )
    async def toggle_image_info(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        """
        画像情報表示ボタンが押されたときの処理

        Parameters
        ----------
        interaction : discord.Interaction
            インタラクションオブジェクト
        button : discord.ui.Button
            押されたボタンオブジェクト
        
        """
        if self.is_expanded:
            # ペルソナEmbedを残して画像情報Embedだけを取り除く
            embeds = interaction.message.embeds[:1]
            button.label = "画像情報を表示"
        else:
            embeds = [*interaction.message.embeds, self.info_embed]
            button.label = "画像情報を隠す"

        self.is_expanded = not self.is_expanded
        await interaction.response.edit_message(embeds=embeds, view=self)
    
    async def on_timeout(self):
        if self.message:
            for item in self.children:
                item.disabled = True
            await self.message.edit(view=self)

class MessageCog(commands.Cog):
    """
    Discord メッセージをトリガーとしたAI対話制御を担当するCogクラス

    チャネルごとのセッション管理、Personaに基づいたプロンプト構築、
    Gemini APIとの通信を仲介する
    """
    
    def __init__(
            self, 
            bot: commands.Bot, 
            gemini_client: GeminiClient, 
            comfyui_service: ComfyUIService,
            persona_service: PersonaService,
            log_service: LogService,
            image_service: ImageService,
            container_service: ContainerService):
        """
        コンストラクタ

        Parameters
        ----------
        bot : commands.Bot
            Dicord Botのインスタンス
        gemini_client : GeminiClient
            Gemini API通信用クライアント
        comfyui_service : ComfyUIService
            ComfyUI API通信用クライアント
        persona_service : PersonaService
            システムプロンプト構築用サービス
        log_service : LogService
            ログサービス
        image_service : ImageService
            画像生成サービス
        container_service : ContainerService
            コンテナ制御サービス
        """
        self.bot = bot
        self.client = gemini_client
        self.persona_service = persona_service
        self.log_service = log_service
        self.image_service = image_service
        self.sessions: dict[int, any] = {}
        self.comfyui_service = comfyui_service
        self.container_service = container_service
        self.ui_helper = DiscordUIHelper({})
        self.response_factory = DiscordResponseFactory(self.ui_helper, persona_service)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """
        メッセージ受信時に実行されるイベントリスナー
        新規チャンネルの場合はセッションを初期化し、継続中の場合は履歴を保持したまま
        AI 応答を生成し、Discordに送信する

        message : discord.Message
            受信したメッセージオブジェクト
        
        """
        # Bot自身のメッセージは無視する
        if message.author.bot or not message.content:
            return
        
        # ユーザーID取得
        user_id = self.image_service.resolve_discord_user_id(message.author)

        # セッションKey取得
        session_key = (message.channel.id, user_id or "__default__")

        # チャンネル固有のセッションが存在しない場合は新規構築
        if session_key not in self.sessions:
            system_inst = self.persona_service.build_system_instruction(user_id=user_id)
            self.sessions[session_key] = self.client.start_chat_session(
                system_instruction=system_inst,
                temperature=os.getenv("TEMPERATURE", 0.9)
            )
        try:
            # Discordへ送信
            session = self.sessions[session_key]
            response = await self.client.send_chat_message(session, message.content)
            if response and response.text:
                                
                # EmbedとFileオブジェクトを取得する
                embed = self.response_factory.build_chat_embed(response.text, user_id)

                # メッセージ送信
                await message.reply(embed=embed)

                # ログデータDto作成
                log_data = ChatLogDto(
                    user_name=str(message.author),
                    message=message.content,
                    response=response.text
                )

                # ログデータ書き込み
                self.log_service.save_chat_log(log_data)

            else:
                app_logger.error(f"Response empty")
                error_embed = self.response_factory.build_error_embed(
                    "empty_response",
                    user_id=user_id,
                    error=e
                )
                await message.reply(embed=error_embed)

        except Exception as e:
            app_logger.error(f"Chat Error: {e}")
            error_embed = self.response_factory.build_error_embed(
                "chat_error",
                user_id=user_id,
                error=e
            )
            await message.reply(embed=error_embed)

    @app_commands.command(name="status_comfyui", description="ComfyUIコンテナとAPIの状態を確認します")
    async def comfyui_status(self, interaction: discord.Interaction):
        """
        スラッシュコマンド status_comfyui

        Parameters
        ----------
        interaction : discord.Interaction
            インタラクションオブジェクト
        
        """

        # 開発環境以外からのアクセスは拒否する
        if os.environ.get("APP_ENV") != "dev":
            embed = discord.Embed(
                title="🖥️ ComfyUI 状態",
                description="このコマンドは開発環境でのみ利用できます",
                color=EmbedColors.WARNING,
            )
            await interaction.response.send_message(
                embed=embed,
                ephemeral=True,
            )
            return

        # コンテナ状態確認を非同期で実行する
        await interaction.response.defer(ephemeral=True)
        try:
            # ComfyUIコンテナの状態を取得する
            container_status = await self.container_service.get_container_status()
        except ContainerControlError as error:
            app_logger.error(f"ComfyUI container start failed: {error}")
            embed = discord.Embed(
                title="🖥️ ComfyUI 状態",
                color=EmbedColors.ERROR,
            )
            embed.add_field(name="コンテナ", value="状態を取得できませんでした")
            embed.add_field(name="ComfyUI API", value="未確認")
            await interaction.followup.send(
                embed=embed,
                ephemeral=True,
            )
            return

        state_labels = {
            "created": "作成済み (停止中)",
            "restarting": "再起動中",
            "running": "起動中",
            "removing": "削除中",
            "paused": "一時停止中",
            "exited": "停止中",
            "dead": "異常終了",
            "not_found": "対象なし",
        }
        container_label = state_labels.get(
            container_status,
            f"不明 ({container_status})"
        )

        if container_status == "running":
            api_responding = await self.comfyui_service.is_api_responding()
            api_label = "🟢 応答あり" if api_responding else "🟡 応答を確認できませんでした"
            color = EmbedColors.SUCCESS if api_responding else EmbedColors.WARNING
        else:
            api_label = "⚪ 未確認 (コンテナ未起動)"
            color = (
                EmbedColors.ERROR
                if container_status in {"exited", "dead", "not_found"}
                else EmbedColors.WARNING
            )

        embed = discord.Embed(title="🖥️ ComfyUI 状態", color=color)
        embed.add_field(name="コンテナ", value=container_label, inline=False)
        embed.add_field(name="ComfyUI API", value=api_label, inline=False)
        await interaction.followup.send(embed=embed, ephemeral=True)
                
    @app_commands.command(name="start_comfyui", description="開発環境のComfyUIコンテナを起動します")
    async def start_comfyui(self, interaction: discord.Interaction):
        """
        スラッシュコマンド start_comfyui

        Parameters
        ----------
        interaction : discord.Interaction
            インタラクションオブジェクト
        
        """

        # 開発環境以外からのアクセスは拒否する
        if os.environ.get("APP_ENV") != "dev":
            await interaction.response.send_message(
                "このコマンドは開発環境でのみ利用できます",
                ephemeral=True,
            )
            return

        # コンテナ起動処理を非同期で実行する
        await interaction.response.defer(ephemeral=True)
        try:
            # ComfyUIコンテナを起動する
            result = await self.container_service.start_comfyui()
        except ContainerControlError as error:
            app_logger.error(f"ComfyUI container start failed: {error}")
            await interaction.followup.send(
                "ComfyUIコンテナを起動できませんでした",
                ephemeral=True,
            )
            return

        # 起動結果に応じてメッセージを送信する
        if result == "already_running":
            message = "ComfyUIコンテナは既に起動しています"
        else:
            message = "ComfyUIコンテナを起動しました"

        # メッセージ送信
        await interaction.followup.send(message, ephemeral=True)

    @app_commands.command(name="dressup", description="Botをドレスアップします")
    async def dress_up(self, interaction: discord.Interaction):
        """
        スラッシュコマンド dressup

        Parameters
        ----------
        interaction : discord.Interaction
            インタラクションオブジェクト
        """

        # ユーザーID取得
        user_id = self.image_service.resolve_discord_user_id(interaction.user)

        # DressUpMenuViewインスタンス生成
        view = self.DressUpMenuView(
            self.comfyui_service, 
            self.persona_service, 
            self.image_service, 
            self.ui_helper,
            self.response_factory,
            user_id=user_id
        )
        
        # dressup開始前Embedを取得する
        embed = self.response_factory.build_persona_embed(
            "start_messages", 
            "common", 
            user_id=user_id,
            color=EmbedColors.DEFAULT,
            title=EmbedTitles.DRESSUP_SELECT
        )

        # RatingLevel選択前メッセージ送信
        await interaction.response.send_message(
            view=view,
            ephemeral=False,
            embed=embed
        )

        # 変数messageに送信したメッセージを格納してViewを渡す(Timeout時に書き換えするため)
        view.message = await interaction.original_response()

    async def _workflow_autocomplete(self, _: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        """
        ワークフローファイル名のオートコンプリート

        Parameters
        ----------
        interaction : discord.Interaction
            インタラクションオブジェクト
        current : str
            現在入力されているテキスト

        Returns
        -------
        list[app_commands.Choice[str]]
            マッチするワークフローファイルのリスト
        """

        # 有効なワークフローファイルのリスト取得
        workflows = self.comfyui_service.get_available_workflows()

        # 現在入力されているテキストでフィルタリング
        # 25はDiscord APIの上限
        filtered_workflows = [
            w for w in workflows
            if w.lower().startswith(current.lower())
        ][:25]

        return [
            app_commands.Choice(name=workflow, value=workflow)
            for workflow in filtered_workflows
        ]

    @app_commands.command(name="dressup_debug", description="[DEBUG] ワークフロー指定してドレスアップ")
    @app_commands.autocomplete(workflow_file=_workflow_autocomplete)
    async def dress_up_debug(self, interaction: discord.Interaction, workflow_file: str):
        """
        スラッシュコマンド dressup_debug(デバッグ用)
        ワークフローファイルを指定して画像生成を実行 

        Parameters
        ----------
        interaction : discord.Interaction
            インタラクションオブジェクト
        workflow_file : str
            ワークフローファイル名
        """

        # ユーザーID取得
        user_id = self.image_service.resolve_discord_user_id(interaction.user)

        # DressUpMenuViewインスタンス生成
        view = self.DressUpMenuView(
            self.comfyui_service, 
            self.persona_service, 
            self.image_service, 
            self.ui_helper,
            workflow_file=workflow_file, 
            user_id=user_id
        )

        # dressup開始前Embedを取得する
        embed = self.response_factory.build_persona_embed(
            "start_messages",
            "common",
            user_id=user_id,
            color=EmbedColors.DEFAULT,
            title=EmbedTitles.DRESSUP_SELECT_DEBUG
        )

        # RatingLevel選択前メッセージ送信
        await interaction.response.send_message(
            view=view,
            ephemeral=False,
            embed=embed
        )

        # 変数messageに送信したメッセージを格納してViewを渡す(Timeout時に書き換えするため)
        view.message = await interaction.original_response()

    async def _persona_autocomplete(self, interaction: discord.Interaction, current_persona_name: str) -> list[app_commands.Choice[str]]:
        """
        ユーザーが選択可能なペルソナ名を補完する

        Parameters
        ----------
        interaction : discord.Interaction
            インタラクションオブジェクト
        current_persona_name : str
            現在のペルソナ名
        
        """

        user_id = self.image_service.resolve_discord_user_id(interaction.user)
        if not user_id:
            return []

        personas = self.persona_service.list_available_personas(user_id)
        current_persona_lower = current_persona_name.lower()

        return [
            app_commands.Choice(name=persona.name, value=str(persona.id))
            for persona in personas
            if current_persona_lower in persona.name.lower()
        ][:25]

    @app_commands.command(name="change", description="有効なペルソナを切り替えます")
    @app_commands.autocomplete(persona_id=_persona_autocomplete)
    async def change_persona(self, interaction: discord.Interaction, persona_id: str):
        """
        ユーザーの有効ペルソナを切り替える

        Parameters
        ----------
        interaction : discord.Interaction
            インタラクションオブジェクト
        persona_name :  str
            ペルソナ名
        """

        # ユーザーIDを取得する
        user_id = self.image_service.resolve_discord_user_id(interaction.user)
        if not user_id:
            await interaction.response.send_message(
                "Webサイトでログイン済みのユーザーのみ利用できます",
                ephemeral=True,
            )
            return

        try:
            persona = self.persona_service.change_persona(
                user_id=user_id,
                persona_id=persona_id,
            )

            # 既存の会話は変更前ペルソナのシステム指示を保持しているため破棄する
            session_keys = [
                key for key in self.sessions
                if key[1] == user_id
            ]
            for session_key in session_keys:
                del self.sessions[session_key]

            await interaction.response.send_message(
                f"ペルソナを「{persona.name}」に切り替えました。",
                ephemeral=True,
            )
        except ValueError as error:
            await interaction.response.send_message(
                str(error),
                ephemeral=True,
            )
        except Exception as error:
            app_logger.error(f"Persona change error: {error}")
            await interaction.response.send_message(
                "ペルソナの切り替えに失敗しました。",
                ephemeral=True,
            )
        
    class DressUpMenuView(discord.ui.View):

        def __init__(self, 
            comfyui_service: ComfyUIService, 
            persona_service: PersonaService, 
            image_service: ImageService,
            ui_helper: DiscordUIHelper,
            response_factory: DiscordResponseFactory,
            workflow_file: str = "",
            user_id: str | None = None):

            # 基底側コンストラクタにタイムアウト設定を渡す
            super().__init__(timeout=int(os.getenv("VIEW_TIMEOUT", 60)))

            # 各種サービスの設定
            self.comfyui_service = comfyui_service
            self.persona_service = persona_service
            self.image_service = image_service
            self.ui_helper = ui_helper
            self.response_factory = response_factory

            # ComfyUIワークフロー
            self.workflow_file = workflow_file
            # Discordのメッセージオブジェクト
            self.message: discord.Message = None
            # ユーザーID
            self.user_id = user_id

            # システムメッセージ設定を取得
            raw_options = self.persona_service.get_raw_data("system_messages", "rating_options", user_id=self.user_id)
            
            # デコレータで定義したselectメニューのoptionsを上書きする
            self.select_callback.options = [
                discord.SelectOption(**opt) for opt in raw_options
            ]

            # プレースホルダーを取得する
            self.select_callback.placeholder = self.persona_service.get_static_message("system_messages", "rating_placeholder", user_id=user_id)

        @discord.ui.select()
        async def select_callback(self, interaction: discord.Interaction, select: discord.ui.Select):
            """
            RatingLevel選択後の処理

            Parameters
            ----------
            interaction : discord.Interaction
                インタラクションオブジェクト
            select : discord.ui.Select
                選択されたセレクトメニューオブジェクト
            """
            # タイマーストップ
            self.stop()
            
            # 選択されたRatingLevel取得
            rating_level_value = select.values[0]
            rating_level = RatingLevel(int(rating_level_value))

            # dressup開始Embed作成
            embed = self.response_factory.build_persona_embed(
                "start_messages", 
                "generation_image", 
                rating_level_value,
                user_id=self.user_id,
                color=EmbedColors.DEFAULT,
                title=EmbedTitles.DRESSUP_START
            )

            # dressup開始メッセージ送信
            await interaction.response.edit_message(                
                view=None,
                embed=embed,
            )
            
            # ドレスアップ処理を非同期で実行する
            asyncio.create_task(self._execute_dress_up(interaction, rating_level))

        async def _resolve_active_group_name(self, user_id: str | None) -> str | None:
            """
            UserBotProfilesから現在有効なgroup_nameを解決する

            Parameters
            ----------
            user_id : str | None
                Discordユーザーに紐づくアプリ内のuser_id

            Returns
            -------
            str | None
                有効なgroup_nameが存在する場合はその文字列、存在しない場合はNone
            """
            if not user_id:
                return None

            from web.models.user_bot_profiles import UserBotProfiles
            from web.models.bot_profile_groups import BotProfileGroups

            try:
                # UserBotProfilesテーブルから有効なgroup_nameを解決する
                with self.comfyui_service.db_session_factory() as session:
                    assignment = (
                        session.query(UserBotProfiles)
                        .join(UserBotProfiles.group)
                        .filter(
                            UserBotProfiles.user_id == user_id,
                            UserBotProfiles.is_active == True,
                            BotProfileGroups.is_active == True
                        )
                        .order_by(UserBotProfiles.created_at.desc())
                        .first()
                    )

                    if assignment and assignment.group:
                        return assignment.group.name

                    return None
            except Exception as e:
                app_logger.warning(f"Failed to resolve active group_name for user_id={user_id}: {e}")
                return None

        def _build_dress_up_embed(
            self,
            image_record: dict[str, Any],
            rating_level: RatingLevel,
        ) -> tuple[discord.Embed, discord.Embed]:
            """
            生成されたドレスアップ画像の情報を埋め込んだEmbedを構築する

            Parameters
            ----------
            image_record : dict[str, Any]
                生成された画像の情報を含む辞書
            rating_level : RatingLevel
                選択されたレーティングレベル
            
            Returns
            -------
            tuple[discord.Embed, discord.Embed]
                ペルソナの官僚メッセージEmbedと画像情報Embed
            """

            # 生成された画像の情報を取得する
            prompt_data = image_record.get("prompt_data") or {}
            selected_assets = prompt_data.get("selected_assets") or {}
            env_id_str = selected_assets.get("environment_id") or ""
            env_id_parts = [part.strip() for part in env_id_str.split(",")] if env_id_str else []
            env_id_parts.extend([""] * (3 - len(env_id_parts)))

            sections = [
                ("🎬 シーン・演出", [
                    {"label": "🎞️ SceneID", "value": image_record.get("scene_id")},
                    {"label": "😊 表情", "value": selected_assets.get("expression_id")},
                    {"label": "📷 カメラ", "value": selected_assets.get("camera_id")},
                ]),
                ("👗 服装", [
                    {"label": "🧥 服装セット", "value": selected_assets.get("outfits_id")},
                    {"label": "アウター", "items": [
                        {"label": "トップス", "value": selected_assets.get("outer_top")},
                        {"label": "ボトムス", "value": selected_assets.get("outer_bottom")},
                    ]},
                    {"label": "インナー", "items": [
                        {"label": "トップス", "value": selected_assets.get("inner_top")},
                        {"label": "ボトムス", "value": selected_assets.get("inner_bottom")},
                    ]},
                ]),
                ("🌿 環境", [
                    {"label": "📍 場所", "value": env_id_parts[0]},
                    {"label": "💡 ライティング", "value": env_id_parts[1]},
                    {"label": "🧵 質感", "value": env_id_parts[2]},
                ]),
            ]

            persona_embed = self.response_factory.build_persona_embed(
                "finish_messages",
                str(rating_level.value),
                user_id=self.user_id,
                color=EmbedColors.DEFAULT,
                title=EmbedTitles.DRESSUP_COMPLETE(rating_level.value)
            )
            info_embed = self.ui_helper.build_structured_embed(
                title="📋 画像情報",
                sections=sections,
                color=EmbedColors.DEFAULT,
            )
            return persona_embed, info_embed

        async def _send_generated_images(
            self,
            interaction: discord.Interaction,
            images: list[dict[str, Any]],
            rating_level: RatingLevel,
        ) -> None:
            """
            生成されたドレスアップ画像をDiscordに送信する

            Parameters
            ----------
            interaction : discord.Interaction
                インタラクションオブジェクト
            images : list[dict[str, Any]]
                生成された画像の情報リスト
            rating_level : RatingLevel
                選択されたレーティングレベル
            """

            # 生成された画像をDiscordに送信する
            for image_record in images:
                # 画像バイナリをio.BytesIOに変換してdiscord.Fileとして送信する
                image_binary = io.BytesIO(image_record["image_bytes"])
                d_file = discord.File(fp=image_binary, filename=image_record["filename"])

                # 生成された画像の情報を埋め込んだEmbedを構築する
                persona_embed, info_embed = self._build_dress_up_embed(
                    image_record,
                    rating_level
                )

                # 画像とペルソナEmbedを送信し、画像情報はボタン操作で表示する
                view = ImageInfoView(info_embed)
                view.message = await interaction.channel.send(
                    file=d_file,
                    embed=persona_embed,
                    view=view,
                )

        async def _execute_dress_up(self, interaction: discord.Interaction, rating_level: RatingLevel):
            """
            ドレスアップ処理を実行する

            Parameters
            ----------
            interaction : discord.Interaction
                インタラクションオブジェクト
            rating_level : RatingLevel
                レーティングレベル
            """
            try:
                # UserBotProfilesからactiveなgroupを解決する
                group_name = await self._resolve_active_group_name(self.user_id)

                # RatingLevelに応じて画像を生成する
                # Discordユーザー -> アプリ内 user_idを解決して画像生成/保存処理に渡す
                images = await self.comfyui_service.generate_images(
                    rating_level=rating_level, 
                    user_id=self.user_id,
                    group_name=group_name,
                    discord_channel=interaction.channel,
                )

                # 生成画像をDBに保存してDiscordに送信する
                if len(images) > 0:                    
                    try:
                        self.image_service.save_generated_images(images, user_name=interaction.user.name, user_id=self.user_id)
                    except UserNotFoundError as e:
                        await interaction.channel.send(
                            f"⚠️ **[ERROR]** {str(e)}"
                        )
                        return
                    except Exception as db_error:
                        app_logger.error(f"Error saving generated images to DB: {db_error}")
                        err_embed = self.response_factory.build_error_embed(
                            "chat_error",
                            user_id=self.user_id,
                            error=db_error
                        )
                        await interaction.channel.send(
                            embed=err_embed
                        )
                        return

                    # 生成された画像をDiscordに送信する
                    await self._send_generated_images(
                        interaction,
                        images,
                        rating_level,
                    )
                else:
                    # 画像取得件数0件の警告メッセージを表示する
                    fail_embed = self.response_factory.build_warning_embed(
                        "generation_failed",
                        user_id=self.user_id
                    )
                    await interaction.channel.send(embed=fail_embed)

            except Exception as e:
                app_logger.error(f"Error during dress_up: {e}")
                err_embed = self.response_factory.build_error_embed(
                    "chat_error",
                    user_id=self.user_id,
                    error=e
                )
                await interaction.channel.send(embed=err_embed)

        async def on_timeout(self):
            """
            ユーザーが何もせずタイムアウトした時の処理
            """

            if self.message:
                try:
                    # タイムアウトEmbed作成
                    embed = self.response_factory.build_timeout_embed(user_id=self.user_id)
                    
                    # ボタンやセレクトメニューを無効化し、メッセージをタイムアウトメッセージに更新
                    await self.message.edit(
                        view=None,
                        embed=embed,
                    )
                    
                except Exception as e:
                    app_logger.error(f"Timeout Edit Error: {e}")
