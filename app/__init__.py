from dotenv import load_dotenv
from flask import Flask, jsonify, request

load_dotenv()  # đọc .env (nếu có) trước khi Config đọc biến môi trường


def create_app(config_object="app.config.Config"):
    app = Flask(__name__)
    app.config.from_object(config_object)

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

    from .routes.api import bp as api_bp
    from .routes.pages import bp as pages_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.errorhandler(TradingViewError)
    @app.errorhandler(HistoryError)
    def handle_upstream_error(exc):
        return jsonify(error=str(exc)), 502

    @app.errorhandler(ValueError)
    def handle_value_error(exc):
        return jsonify(error=str(exc)), 400

    @app.errorhandler(404)
    def handle_404(exc):
        if request.path.startswith("/api/"):
            return jsonify(error="Không tìm thấy"), 404
        return exc

    return app
