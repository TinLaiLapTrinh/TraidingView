"""Các trang HTML (Jinja) — dữ liệu được frontend lấy qua /api."""

import re

from flask import Blueprint, abort, current_app, render_template

bp = Blueprint("pages", __name__)

TICKER_RE = re.compile(r"^[A-Za-z0-9_.!\-]+:[A-Za-z0-9_.!\-]+$")


@bp.get("/")
def index():
    return render_template(
        "index.html",
        default_market=current_app.config["DEFAULT_MARKET"],
        refresh_interval=current_app.config["REFRESH_INTERVAL"],
    )


@bp.get("/filter")
def filter_page():
    return render_template("filter.html")


@bp.get("/nhom-nganh")
def groups_page():
    return render_template("groups.html")


@bp.get("/rrg")
def rrg_page():
    return render_template("rrg.html")


@bp.get("/symbol/<ticker>")
def symbol(ticker):
    if not TICKER_RE.match(ticker):
        abort(404)
    ticker = ticker.upper()
    exchange = ticker.split(":", 1)[0]
    cfg = current_app.config

    # history: vẽ bằng Lightweight Charts từ /api/history; widget: nhúng TradingView;
    # link: sàn mà widget từ chối và không có lịch sử -> chỉ hiện nút mở trên TradingView.
    if exchange in cfg["HISTORY_EXCHANGES"]:
        chart_mode = "history"
    elif exchange in cfg["WIDGET_UNSUPPORTED_EXCHANGES"]:
        chart_mode = "link"
    else:
        chart_mode = "widget"

    return render_template(
        "symbol.html",
        ticker=ticker,
        exchange=exchange,
        chart_mode=chart_mode,
        refresh_interval=cfg["REFRESH_INTERVAL"],
    )
