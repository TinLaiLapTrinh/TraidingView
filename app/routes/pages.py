"""Các trang HTML (Jinja) — dữ liệu được frontend lấy qua /api."""

import re

from flask import Blueprint, abort, current_app, redirect, render_template, url_for

from ..services import market_index, sector_index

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
    # Hàng nút "Chỉ số thị trường" ở đầu trang: mở đồ thị chung (VN30, VNMidcap...) như nút đồ thị của từng nhóm ngành.
    return render_template("groups.html", market_indexes=market_index.CATEGORIES)


@bp.get("/rrg")
def rrg_page():
    return render_template("rrg.html")


@bp.get("/hang-hoa")
def commodities_page():
    from ..services.commodities import REFRESH_SECONDS

    return render_template("commodities.html", refresh_interval=REFRESH_SECONDS)


@bp.get("/symbol/<ticker>")
def symbol(ticker):
    # Mã ngành gõ tay có dấu hoặc chữ thường (NGANH:BĐS_TM): chuyển về đúng mã, không thì TICKER_RE báo 404.
    sector = sector_index.canonical(ticker)
    if sector and sector != ticker:
        return redirect(url_for("pages.symbol", ticker=sector))
    if not TICKER_RE.match(ticker):
        abort(404)
    ticker = ticker.upper()
    exchange = ticker.split(":", 1)[0]
    cfg = current_app.config

    # history: vẽ bằng Lightweight Charts từ /api/history; widget: nhúng TradingView;
    # link: sàn mà widget từ chối và không có lịch sử -> chỉ hiện nút mở trên TradingView.
    # Chỉ số nhóm ngành (NGANH:BDS_TM) vẽ bằng cùng biểu đồ, nến tính từ kho.
    if exchange in cfg["HISTORY_EXCHANGES"] or exchange == sector_index.EXCHANGE:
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
        history_exchanges=sorted(cfg["HISTORY_EXCHANGES"] | {sector_index.EXCHANGE}),
        sector_exchange=sector_index.EXCHANGE,
        index_tickers=market_index.TICKERS,  # thanh thông tin: chỉ số không có sổ lệnh, khối ngoại, định giá
        no_tradingview=market_index.NO_TRADINGVIEW,  # chỉ số TradingView không có: ẩn nút "Mở trên TradingView"
        refresh_interval=cfg["REFRESH_INTERVAL"],
        assistant=current_app.extensions["assistant"].public(),  # trợ lý AI: có bật không, model chọn được
    )
