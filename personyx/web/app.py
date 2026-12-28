import os
from flask import Flask
from datetime import timedelta
from werkzeug.middleware.proxy_fix import ProxyFix
from web.config import get_app_config
from web.db import init_db
from web.routes.auth import auth_bp
from web.routes.images import images_bp
from web.routes.main import main_bp

APP_VERSION = "0.1.0"

def create_app():
    """
    Flaskアプリファクトリ。重い初期化はここで行う
    """
    
    # アプリ設定取得
    app_cfg = get_app_config()

    # Flaskインスタンス生成
    app = Flask(__name__, template_folder="templates")
    # アプリ設定をFlaskのconfigに反映
    app.config["APP_VERSION"] = APP_VERSION
    secret_key = app_cfg.flask_secret
    if not secret_key:
        raise RuntimeError("FLASK_SECRET_KEY must be configured in encrypted config")

    # セッションの有効期限を設定
    app.secret_key = secret_key
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=31)
    app.config["SESSION_COOKIE_SECURE"] = True
    
    # nginx などのリバースプロキシ経由でのプロトコル・ホスト情報を正しく処理
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

    # DB初期化
    init_db(app_cfg.database_url)

    # ルーティング登録
    app.register_blueprint(images_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)

    return app

if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=5000)
