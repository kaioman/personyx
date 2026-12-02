import os
import hashlib
import tempfile
from flask import Blueprint, abort, render_template, request, send_file, session, send_from_directory
from PIL import Image, ImageOps
from sqlalchemy.orm import joinedload
from werkzeug.utils import safe_join
from web.config import get_app_config
from web.db import get_session
from web.models.images import Images

images_bp = Blueprint("images", __name__)

@images_bp.route("/gen_images/<path:filename>")
def gen_image_file(filename):
    """
    画像パス取得処理

    Parameter
    ---------
    filename : str
        ファイル名    
    """
    app_cfg = get_app_config()
    return send_from_directory(app_cfg.gen_images_dir, filename)

@images_bp.route("/gen_image_thumbnails/<path:filename>")
def gen_image_thumbnail(filename):
    """
    ギャラリー一覧用のサムネイルを生成・配信する

    Parameter
    ---------
    filename : str
        ファイル名
    """
    # 画像ファイルの存在確認
    app_cfg = get_app_config()
    image_path = safe_join(app_cfg.gen_images_dir, filename)
    if image_path is None or not os.path.isfile(image_path):
        abort(404)

    # サムネイルのキャッシュディレクトリを作成し、キャッシュキーを生成
    image_stat = os.stat(image_path)
    cache_dir = os.path.join(app_cfg.gen_images_dir, ".gallery-thumbnails")
    os.makedirs(cache_dir, exist_ok=True)

    # キャッシュキーを生成する
    cache_key = hashlib.sha256(
        f"{filename}:{image_stat.st_mtime_ns}:{image_stat.st_size}".encode("utf-8")
    ).hexdigest()
    thumbnail_path = os.path.join(cache_dir, f"{cache_key}.webp")

    # サムネイルが存在しない場合は生成する
    if not os.path.exists(thumbnail_path):
        # 一時ファイルを作成してサムネイルを生成する
        fd, temporary_path = tempfile.mkstemp(dir=cache_dir, suffix=".webp")
        # 一時ファイルのファイルディスクリプタを閉じる
        os.close(fd)
        try:
            # サムネイルを生成する
            with Image.open(image_path) as source:
                thumbnail = ImageOps.exif_transpose(source)
                thumbnail.thumbnail((480, 480), Image.Resampling.LANCZOS)
                has_transparency = (
                    "A" in thumbnail.getbands()
                    or "transparency" in thumbnail.info
                )
                thumbnail = thumbnail.convert("RGBA" if has_transparency else "RGB")
                thumbnail.save(temporary_path, format="WEBP", quality=78, method=6)
            # 一時ファイルをサムネイルキャッシュに移動する
            os.replace(temporary_path, thumbnail_path)
        finally:
            # 一時ファイルが残っている場合は削除する
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)

    # サムネイルを配信する
    return send_file(
        thumbnail_path,
        mimetype="image/webp",
        conditional=True,
        max_age=86400,
    )

@images_bp.route("/images")
def images():
    """
    生成画像ギャラリーページを表示するルート
    """

    # 検索条件取得
    rating = request.args.get("rating", type=int)
    scene_id = request.args.get("scene_id", type=str)

    # ユーザー情報取得
    user_name = session.get("user_name")
    user_id = session.get("user_id")

    # 生成画像情報をDBから取得する
    with get_session() as db_session:
        ratings = [r[0] for r in db_session.query(Images.rating_level).distinct().order_by(Images.rating_level).all()]
        scene_ids = [s[0] for s in db_session.query(Images.scene_id).distinct().order_by(Images.scene_id).all()]

        if user_id is None:
            items = []
        else:
            q = db_session.query(Images).options(joinedload(Images.user))
            q = q.filter(Images.user_id == user_id)
            if rating is not None:
                q = q.filter(Images.rating_level == rating)
            if scene_id:
                q = q.filter(Images.scene_id == scene_id)

            items = q.order_by(Images.created_at.desc()).limit(200).all()

    # アプリ設定取得
    app_cfg = get_app_config()

    # 生成画像ページにリダイレクトする
    return render_template(
        "images.html",
        images=items,
        ratings=ratings,
        scene_ids=scene_ids,
        selected_rating=rating,
        selected_scene_id=scene_id,
        items_per_page=app_cfg.items_per_page,
        user_name=user_name
    )
