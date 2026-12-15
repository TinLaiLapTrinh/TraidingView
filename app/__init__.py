import os

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

load_dotenv()  # đọc .env (nếu có) trước khi Config đọc biến môi trường

# Extension dùng chung (khởi tạo rỗng, gắn vào app trong create_app).
db = SQLAlchemy()
migrate = Migrate()


def create_app(config_object="app.config.Config"):
    app = Flask(__name__)
    app.config.from_object(config_object)

    # Cơ sở dữ liệu (code-first: schema ở app/models.py, migration do Flask-Migrate quản).
    # DATABASE_URL trống -> dùng SQLite trong instance/ để chạy được mà không cần MySQL.
    os.makedirs(app.instance_path, exist_ok=True)
    db_uri = app.config.get("DATABASE_URL") or (
        "sqlite:///" + os.path.join(app.instance_path, "stockboard.db")
    )
    app.config["SQLALCHEMY_DATABASE_URI"] = db_uri
    app.config.setdefault("SQLALCHEMY_TRACK_MODIFICATIONS", False)
    db.init_app(app)
    # render_as_batch chỉ cần cho SQLite (ALTER hạn chế); MySQL/Postgres thì không.
    migrate.init_app(app, db, render_as_batch=db_uri.startswith("sqlite"))
    from . import models  # noqa: F401  (để Alembic "thấy" models khi autogenerate)

    from .services.history import HistoryClient, HistoryError
    from .services.tradingview import TradingViewClient, TradingViewError

    app.extensions["tradingview"] = TradingViewClient(
        timeout=app.config["REQUEST_TIMEOUT"],
        cache_ttl=app.config["CACHE_TTL"],
    )
    app.extensions["history"] = HistoryClient(
        timeout=app.config["REQUEST_TIMEOUT"],
        cache_ttl=app.config["HISTORY_CACHE_TTL"],
    )

    # Giá realtime DNSE: chỉ tạo đối tượng, CHƯA kết nối. WebSocket mở khi có người xem đầu
    # tiên (/api/stream), nên chạy CLI/test không đụng tới DNSE.
    app.extensions["dnse"] = None
    if app.config["DNSE_API_KEY"] and app.config["DNSE_API_SECRET"]:
        from .services.dnse import DnseRestClient, DnseStream

        key, secret = app.config["DNSE_API_KEY"], app.config["DNSE_API_SECRET"]
        app.extensions["dnse"] = DnseStream(
            key,
            secret,
            ws_url=app.config["DNSE_WS_URL"],
            rest=DnseRestClient(
                key, secret, base_url=app.config["DNSE_REST_URL"], timeout=app.config["REQUEST_TIMEOUT"]
            ),
            board=app.config["DNSE_BOARD"],
            max_symbols=app.config["DNSE_MAX_SYMBOLS"],
        )

    # RRG + nguồn giá VPS: chỉ tạo đối tượng; kết nối mở khi có người xem RRG đầu tiên.
    from .services.rrg import RrgService
    from .services.vps import VpsFeed

    feed = None
    if app.config["VPS_ENABLED"]:
        feed = VpsFeed(
            ws_url=app.config["VPS_WS_URL"], api_url=app.config["VPS_API_URL"], timeout=app.config["REQUEST_TIMEOUT"]
        )
    app.extensions["vps"] = feed
    app.extensions["rrg"] = RrgService(
        app.extensions["history"],
        feed,
        exchanges=sorted(app.config["RRG_EXCHANGES"]),
        min_value=app.config["RRG_MIN_VALUE"],
    )

    @app.context_processor
    def realtime_context():
        return {
            "realtime": {
                "enabled": app.extensions.get("dnse") is not None,
                "exchanges": sorted(app.config["REALTIME_EXCHANGES"]),
            }
        }

    from .routes.api import bp as api_bp
    from .routes.pages import bp as pages_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    from .cli import register_cli

    register_cli(app)

    @app.errorhandler(TradingViewError)
    @app.errorhandler(HistoryError)
    def handle_upstream_error(exc):
        return jsonify(error=str(exc)), 502

    @app.errorhandler(ValueError)
    def handle_value_error(exc):
        return jsonify(error=str(exc)), 400

    from .services.rrg import RrgError

    @app.errorhandler(RrgError)
    def handle_rrg_error(exc):
        return jsonify(error=str(exc)), 503

    @app.errorhandler(404)
    def handle_404(exc):
        if request.path.startswith("/api/"):
            return jsonify(error="Không tìm thấy"), 404
        return exc

    return app
