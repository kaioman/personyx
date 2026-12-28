import json
import logging
import os
import threading
import docker
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from docker.errors import APIError, DockerException, NotFound

TARGET_CONTAINER_NAME = "runpod-comfyui-cuda13"
START_LOCK = threading.Lock()
DOCKER_CLIENT = docker.from_env()

def start_target_container() -> str:
    """
    固定対象のコンテナを起動し、started または already_running を返す

    Returns
    -------
    str
        コンテナの起動状態を示す文字列。started または already_running
    
    Raises
    ------
    RuntimeError
        コンテナが起動状態に到達しなかった場合に発生する
    """

    with START_LOCK:
        # Docker クライアントを使用して指定されたコンテナを取得
        container = DOCKER_CLIENT.containers.get(TARGET_CONTAINER_NAME)
        # コンテナの状態を更新するために再読み込み
        container.reload()

        # コンテナが既に起動している場合は "already_running" を返す
        if container.status == "running":
            return "already_running"

        try:
            # コンテナを起動する
            container.start()
        except APIError:
            # 別の起動要求と競合し、既に起動してた場合は成功扱いにする
            container.reload()
            # コンテナが既に起動している場合は "already_running" を返す
            if container.status == "running":
                return "already_running"
            raise

        # コンテナの状態を更新するために再読み込み
        container.reload()

        # コンテナが起動状態に到達しなかった場合は RuntimeError を発生させる
        if container.status != "running":
            raise RuntimeError("Container did not reach running state")

        # コンテナが起動状態に到達した場合は "started" を返す
        return "started"

def get_target_container_status() -> str:
    """
    Docker Engine上の状態を返す

    Returns
    -------
    str
        コンテナの状態を示す文字列。running, exited, paused など
        例外が発生した場合は "unknown" を返す
    """
    container = DOCKER_CLIENT.containers.get(TARGET_CONTAINER_NAME)
    container.reload()
    return container.status

class RequestHandler(BaseHTTPRequestHandler):
    """
    コンテナ制御サービスのリクエストハンドラ
    """
    def _send_json(self, status_code: int, payload: dict[str, str]) -> None:
        """
        JSON レスポンスを送信するためのヘルパーメソッド

        Parameters
        ----------
        status_code : int
            HTTP ステータスコード
        payload : dict[str, str]
            レスポンスとして送信する JSON データ
        """
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        """
        GET リクエストを処理するメソッド
        """

        # リクエストパスが /start でない場合は 404 を返す
        if self.path != "/status":
            self._send_json(404, {"status": "failed"})
            return

        # リクエストが開発環境以外からのものである場合は 403 を返す
        if os.environ.get("APP_ENV") != "dev":
            self._send_json(403, {"status": "disabled"})
            return

        try:
            # コンテナの状態を取得する
            status = get_target_container_status()
        except NotFound:
            self._send_json(200, {"status": "not_found"})
        except (DockerException, RuntimeError):
            logging.exception("Failed to get target Docker container status")
            self._send_json(502, {"status": "failed"})
        else:
            self._send_json(200, {"status": status})
        
    def do_POST(self) -> None:
        """
        POST リクエストを処理するメソッド
        """

        # リクエストパスが /start でない場合は 404 を返す
        if self.path != "/start":
            self._send_json(404, {"status": "failed"})
            return

        # リクエストが開発環境以外からのものである場合は 403 を返す
        if os.environ.get("APP_ENV") != "dev":
            self._send_json(403, {"status": "disabled"})
            return

        try:
            # コンテナを起動する
            result = start_target_container()
        except NotFound:
            logging.exception("Target Docker container was not found")
            self._send_json(404, {"status": "failed"})
        except (DockerException, RuntimeError):
            logging.exception("Failed to start target Docker container")
            self._send_json(502, {"status": "failed"})
        else:
            self._send_json(200, {"status": result})

if __name__ == "__main__":
    # ThreadingHTTPServer を使用してコンテナ制御サービスを起動する
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    server = ThreadingHTTPServer(("0.0.0.0", 8765), RequestHandler)
    logging.info(
        "Container control server listening on %s:%s",
        *server.server_address,
    )
    server.serve_forever()
