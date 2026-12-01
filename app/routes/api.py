"""JSON API nội bộ — frontend (và bạn) gọi các endpoint này."""

import re

from flask import Blueprint, current_app, jsonify, request

from ..services.tradingview import MARKETS

bp = Blueprint("api", __name__)

TICKER_RE = re.compile(r"^[A-Za-z0-9_.!\-]+:[A-Za-z0-9_.!\-]+$")
MAX_LIMIT = 100
MAX_QUOTES = 50


def tv():
    return current_app.extensions["tradingview"]


def history_client():
    return current_app.extensions["history"]


def _int_arg(name, default, lo, hi):
    try:
        value = int(request.args.get(name, default))
    except ValueError:
        raise ValueError(f"{name} phải là số nguyên")
    return max(lo, min(hi, value))


def _bool_arg(name, default):
    raw = request.args.get(name)
    if raw in (None, ""):
        return default
    if raw.lower() in ("1", "true", "yes"):
        return True
    if raw.lower() in ("0", "false", "no"):
        return False
    raise ValueError(f"{name} phải là 1 hoặc 0")


def _optional_int_arg(name):
    raw = request.args.get(name)
    if raw in (None, ""):
        return None
    try:
        return int(raw)
    except ValueError:
        raise ValueError(f"{name} phải là số nguyên (unix giây)")


def _valid_ticker(ticker):
    if not TICKER_RE.match(ticker):
        raise ValueError(f"Mã không hợp lệ: {ticker!r} (định dạng đúng: HOSE:VNM)")
    return ticker.upper()


@bp.get("/markets")
def markets():
    return jsonify(
        default=current_app.config["DEFAULT_MARKET"],
        markets=[{"id": k, "name": v} for k, v in MARKETS.items()],
    )


@bp.get("/screener")
def screener():
    """GET /api/screener?market=vietnam&sort=market_cap&order=desc&page=1&limit=50&q=VN"""
    data = tv().screener(
        market=request.args.get("market", current_app.config["DEFAULT_MARKET"]),
        sort=request.args.get("sort", "market_cap"),
        order=request.args.get("order", "desc"),
        page=_int_arg("page", 1, 1, 10_000),
        limit=_int_arg("limit", 50, 1, MAX_LIMIT),
        query=(request.args.get("q") or "").strip() or None,
    )
    return jsonify(data)


@bp.get("/quotes")
def quotes():
    """GET /api/quotes?symbols=HOSE:VNM,NASDAQ:AAPL"""
    raw = request.args.get("symbols", "")
    tickers = [_valid_ticker(s.strip()) for s in raw.split(",") if s.strip()]
    if len(tickers) > MAX_QUOTES:
        raise ValueError(f"Tối đa {MAX_QUOTES} mã mỗi lần")
    return jsonify(items=tv().quotes(tickers))


@bp.get("/symbol/<ticker>")
def symbol(ticker):
    """GET /api/symbol/HOSE:VNM"""
    data = tv().symbol(_valid_ticker(ticker))
    if data is None:
        return jsonify(error=f"Không tìm thấy mã {ticker}"), 404
    return jsonify(data)


@bp.get("/history/<ticker>")
def history(ticker):
    """GET /api/history/HOSE:VIC?resolution=D[&adjust=1|0][&from=<unix>&to=<unix>]

    Lấy lịch sử giá theo yêu cầu (nến OHLCV, time = unix giây UTC, giá theo đơn vị đầy đủ).
    resolution: 1, 5, 15, 30, 60 (phút) hoặc D (ngày).
    adjust: 1 (mặc định) = giá điều chỉnh theo cổ tức/thưởng/chia tách; 0 = giá gốc.
        Chỉ có hiệu lực với khung D của cổ phiếu/ETF. Phản hồi có `adjusted` (loại giá thực
        sự trả về) và `adjustable` (có chuyển đổi được hay không).
    """
    ticker = _valid_ticker(ticker)
    exchange, symbol = ticker.split(":", 1)
    if exchange not in current_app.config["HISTORY_EXCHANGES"]:
        raise ValueError(f"Chưa hỗ trợ lịch sử giá cho sàn {exchange}")

    # Cần loại mã: chỉ số có đơn vị giá khác và không có cổ tức/chia tách để điều chỉnh.
    info = tv().symbol(ticker)
    if info is None:
        return jsonify(error=f"Không tìm thấy mã {ticker}"), 404

    resolution = request.args.get("resolution", "D")
    result = history_client().candles(
        symbol,
        resolution,
        start=_optional_int_arg("from"),
        end=_optional_int_arg("to"),
        is_index=info.get("type") == "index",
        adjusted=_bool_arg("adjust", True),
    )
    return jsonify(
        ticker=ticker,
        resolution=resolution,
        adjusted=result["adjusted"],
        adjustable=result["adjustable"],
        count=len(result["candles"]),
        candles=result["candles"],
    )


@bp.get("/search")
def search():
    """GET /api/search?q=vnm"""
    text = (request.args.get("q") or "").strip()
    if len(text) < 1:
        return jsonify(items=[])
    return jsonify(items=tv().search(text))
