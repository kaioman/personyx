import asyncio
import json
import urllib.error
import urllib.request

class ContainerControlError(Exception):
    """
    コンテナ制御サービスへの要求または応答に失敗した場合の例外
    """

class ContainerService:
    """
    限定されたコンテナ制御APIを呼び出すサービス
    """

    # コンテナ制御サービスのエンドポイントURL
    _START_URL = "http://container_control:8765/start"
    # コンテナ制御サービスの状態取得エンドポイントURL
    _STATUS_URL = "http://container_control:8765/status"

    async def start_comfyui(self) -> str:
        """
        固定対象を起動し、started または already_running を返す
        """
        return await asyncio.to_thread(self._request_start)

    def _request_start(self) -> str:
        """
        コンテナ制御サービスに対して ComfyUI の起動要求を送信する
        """

        # POST リクエストを送信するための Request オブジェクトを作成
        request = urllib.request.Request(self._START_URL, data=b"", method="POST")

        try:
            # urllib.request.urlopen を使用してリクエストを送信し、レスポンスを取得
            with urllib.request.urlopen(request, timeout=15) as response:
                payload = json.loads(response.read())
        except urllib.error.HTTPError as error:
            raise ContainerControlError(
                f"Container control service returned HTTP {error.code}"
            ) from error
        except (urllib.error.URLError, TimeoutError) as error:
            raise ContainerControlError(
                "Container control service is unavailable"
            ) from error
        except json.JSONDecodeError as error:
            raise ContainerControlError(
                "Container control service returned invalid JSON"
            ) from error

        # payload が辞書型であることを確認し、status フィールドが期待される値かどうかを確認
        if not isinstance(payload, dict):
            raise ContainerControlError("Container control request failed")

        # status フィールドを取得し、期待される値かどうかを確認
        result = payload.get("status")
        if result not in {"started", "already_running"}:
            raise ContainerControlError("Container control request failed")

        # 期待される値が返された場合はその値を返す
        return result

    async def get_container_status(self) -> str:
        """
        固定対象コンテナのDocker Engine上の状態を返す
        """
        return await asyncio.to_thread(self._request_container_status)

    def _request_container_status(self) -> str:
        """
        コンテナ制御サービスに対して ComfyUI の状態要求を送信する
        """

        # GET リクエストを送信するための Request オブジェクトを作成
        request = urllib.request.Request(self._STATUS_URL, method="GET")
        try:
            # urllib.request.urlopen を使用してリクエストを送信し、レスポンスを取得
            with urllib.request.urlopen(request, timeout=5) as response:
                payload = json.loads(response.read())
        except urllib.error.HTTPError as error:
            raise ContainerControlError(
                f"Container control service returned HTTP {error.code}"
            ) from error
        except (urllib.error.URLError, TimeoutError) as error:
            raise ContainerControlError(
                "Container control service is unavailable"
            ) from error
        except json.JSONDecodeError as error:
            raise ContainerControlError(
                "Container control service returned invalid JSON"
            ) from error

        # payload が辞書型であることを確認し、status フィールドが期待される値かどうかを確認
        if not isinstance(payload, dict):
            raise ContainerControlError("Container control response is invalid")

        # status フィールドを取得し、期待される値かどうかを確認
        status = payload.get("status")
        if status not in (
            "created",
            "restarting",
            "running",
            "removing",
            "paused",
            "exited",
            "dead",
            "not_found",
        ):
            raise ContainerControlError("Container control response is invalid")

        # 期待される値が返された場合はその値を返す
        return status
    