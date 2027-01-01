"""Các trang HTML (Jinja) — dữ liệu được frontend lấy qua /api."""

import re

from flask import Blueprint, abort, current_app, redirect, render_template, request, url_for
from sqlalchemy.exc import SQLAlchemyError

from ..services import market_index, sector_index, store

bp = Blueprint("pages", __name__)

TICKER_RE = re.compile(r"^[A-Za-z0-9_.!\-]+:[A-Za-z0-9_.!\-]+$")


@bp.get("/")
def home():
    """Trang chủ: tổng quan thị trường (số liệu từ /api/home/..., services/home.py)."""
    return render_template("home.html")


@bp.get("/bang-gia")
def index():
    """Bảng giá. Trước 25/12/2026 là trang chủ; giữ tên endpoint để các link "Bảng giá" không phải đổi. Từ 01/01/2027 thị trường
    Việt Nam là bảng điện (js/board.js), ?market=<nước khác> vẫn là bảng TradingView cũ (js/screener.js)."""
    return render_template(
        "index.html",
        vietnam=request.args.get("market", current_app.config["DEFAULT_MARKET"]) == "vietnam",
        default_market=current_app.config["DEFAULT_MARKET"],
        refresh_interval=current_app.config["REFRESH_INTERVAL"],
    )


@bp.get("/filter")
def filter_page():
    return render_template("filter.html")


@bp.get("/tin-hieu")
def signals_page():
    """Trang Tín hiệu: mã do server tự lọc theo bộ lọc đã chọn (services/signals.py), số liệu từ /api/signals."""
    return render_template("signals.html")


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


@bp.get("/lai-suat")
def rates_page():
    from ..services.rates import REFRESH_SECONDS, SLOW_REFRESH_SECONDS

    return render_template("rates.html", refresh_interval=REFRESH_SECONDS, slow_refresh=SLOW_REFRESH_SECONDS)


@bp.get("/tin-tuc")
def news_page():
    """Trang Tin tức: tin tổng hợp các báo, lọc mã cổ phiếu, nhóm ngành, báo, chữ (services/news.py, số liệu từ /api/news)."""
    from ..services.news import CACHE_TTL, FILING_SOURCES, PAGE_SIZE, SOURCES

    return render_template("news.html", sources=SOURCES, filing_sources=FILING_SOURCES, refresh_interval=CACHE_TTL,
                           page_size=PAGE_SIZE)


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
    if exchange == "HNX" and ticker not in market_index.TICKERS:  # mã HNX đã sang HOSE: link cũ mở đúng mã mới
        try:
            now = store.moved_tickers().get(ticker)
        except SQLAlchemyError:  # kho chưa tạo bảng hoặc đang lỗi: vẫn mở trang theo mã cũ
            now = None
        if now:
            return redirect(url_for("pages.symbol", ticker=now))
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
