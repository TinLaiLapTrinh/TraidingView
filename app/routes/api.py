"""JSON API nội bộ — frontend (và bạn) gọi các endpoint này."""

import json
import logging
import re
import time

from flask import Blueprint, Response, current_app, jsonify, request, stream_with_context

from .. import db
from ..services import market_index, sector_index, stock_panel
from ..services.dnse import BAR_RESOLUTIONS, SECOND_RESOLUTIONS, DnseError
from ..services.history import HistoryError
from ..services.tradingview import MARKETS
from ..services.vps import VpsError

bp = Blueprint("api", __name__)

TICKER_RE = re.compile(r"^[A-Za-z0-9_.!\-]+:[A-Za-z0-9_.!\-]+$")
MAX_LIMIT = 100
MAX_QUOTES = 50
MAX_BARS = 5  # nến realtime chỉ dành cho trang chi tiết: tối đa 4 ô biểu đồ
SSE_KEEPALIVE = 15  # giây: gửi dòng chú thích để proxy/trình duyệt không cắt kết nối im lặng
RRG_PUSH_INTERVAL = 1.0  # giây: RRG realtime đẩy tối đa một lần mỗi giây (mỗi lần tính ~50 ms)
MAX_GROUP_QUERY = 50  # ký tự: từ khóa lọc của trang Nhóm ngành
MAX_GROUP_OFFSET = 1000  # nhóm: chặn offset vô lý (hiện có 40 nhóm)

log = logging.getLogger(__name__)


def tv():
    return current_app.extensions["tradingview"]


def history_client():
    return current_app.extensions["history"]


def sectors():
    return current_app.extensions["sector_index"]


def _sector_code(ticker):
    """Phần sau dấu hai chấm nếu là mã chỉ số ngành (NGANH:BDS_TM), không thì None."""
    exchange, _, code = ticker.partition(":")
    return code if exchange == sector_index.EXCHANGE else None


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


def _attach_groups(items):
    """Gắn `group` (nhóm ngành kiểu CTCK, bảng symbols) vào các dòng có `ticker`."""
    from sqlalchemy import select

    from ..models import Symbol

    tickers = [it.get("ticker") for it in items if it.get("ticker")]
    if not tickers:
        return items
    groups = dict(
        db.session.execute(select(Symbol.ticker, Symbol.group_name).where(Symbol.ticker.in_(tickers))).all()
    )
    for it in items:
        it["group"] = groups.get(it.get("ticker"))
    return items


@bp.get("/groups")
def groups_list():
    """GET /api/groups?offset=0&limit=6&q=ngân — mã xếp theo nhóm ngành kiểu CTCK (Họ Vin, Ngân hàng, BĐS_KCN...), theo trang.

    Mỗi mã kèm giá đóng cửa phiên gần nhất trong kho nến, % thay đổi so với phiên trước và vốn hóa.
    Trong nhóm, mã xếp theo vốn hóa giảm dần. `ticker` của nhóm: mã chỉ số ngành mở được trên trang
    biểu đồ (NGANH:BDS_TM), null với ETF và Khác. `next` là offset của trang sau (null khi hết), `index` là
    mọi nhóm khớp để vẽ chip. Bảng đầy đủ được giữ 10 phút, các trang cắt từ bản đó (services/groups.py).
    """
    from ..services import groups as groups_svc

    q = request.args.get("q", "")[:MAX_GROUP_QUERY]
    offset = _int_arg("offset", 0, 0, MAX_GROUP_OFFSET)
    limit = _int_arg("limit", groups_svc.PAGE_SIZE, 1, groups_svc.MAX_PAGE)
    return jsonify(groups_svc.board_page(current_app.extensions["groups"].data(), q, offset, limit))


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
    _attach_groups(data.get("items") or [])
    return jsonify(data)


@bp.get("/quotes")
def quotes():
    """GET /api/quotes?symbols=HOSE:VNM,NASDAQ:AAPL"""
    raw = request.args.get("symbols", "")
    tickers = [_valid_ticker(s.strip()) for s in raw.split(",") if s.strip()]
    if len(tickers) > MAX_QUOTES:
        raise ValueError(f"Tối đa {MAX_QUOTES} mã mỗi lần")
    return jsonify(items=tv().quotes(tickers))


@bp.get("/commodities")
def commodities():
    """GET /api/commodities — bảng giá hàng hóa theo nhóm (trang /hang-hoa), từ hợp đồng tương lai trên TradingView.

    Mỗi mặt hàng: price, change (theo đơn vị `unit`), change_pct, perf_w, perf_1m (%), high_52w, low_52w, pos_52w
    (% trong khoảng 52 tuần), volume, open_interest (hợp đồng), delay_min (phút trễ của nguồn), price_time (unix ms, giờ
    thị trường của giá đang hiện), session (market, out_of_session, holiday...), digits (chữ số thập phân nên hiện),
    related (cổ phiếu liên quan, ticker lấy theo bảng symbols). `missing`: mã TradingView không trả giá.
    """
    from ..models import Symbol
    from ..services import commodities as cm

    quotes = tv().futures(cm.TICKERS)
    rows = (
        db.session.query(Symbol.symbol, Symbol.ticker)
        .filter(Symbol.symbol.in_(cm.RELATED_SYMBOLS), Symbol.active.is_(True))
        .all()
    )
    return jsonify(source="TradingView", **cm.board(quotes, cm.resolve_related(rows)))


def _symbol_info(ticker):
    """Thông tin một mã (đầu trang, thanh thông tin, trợ lý AI), None nếu không có.

    Chỉ số nhóm ngành (NGANH:BDS_TM) tính từ kho nến; chỉ số thị trường TradingView không có (HNX30, VNX50...) tính từ
    nến ngày, trường `source` ghi nguồn nến; mã khác hỏi TradingView.
    """
    code = _sector_code(ticker)
    if code is not None:
        return sectors().info(code)
    ix = market_index.get(ticker)
    if ix is not None and not ix.tv:
        result = _index_history(ix, "D", None, None)
        return market_index.info(ix, result["candles"], result["source"])
    data = tv().symbol(ticker)
    if isinstance(data, dict):
        data.setdefault("ticker", ticker.upper())
        if ix is not None:  # chỉ số không có nhóm ngành trong bảng symbols; TradingView ghi tên tiếng Anh ("VNMidcap Index")
            data["description"] = market_index.description(ix)
        else:
            _attach_groups([data])
    return data


@bp.get("/symbol/<ticker>")
def symbol(ticker):
    """GET /api/symbol/HOSE:VNM — mã chỉ số ngành (NGANH:BDS_TM) và chỉ số thị trường TradingView không có (HNX:HNX30)
    tính từ nến, không hỏi TradingView."""
    ticker = _valid_ticker(ticker)
    data = _symbol_info(ticker)
    if data is None:
        code = _sector_code(ticker)
        return jsonify(error=f"Không có nhóm ngành {code}" if code is not None else f"Không tìm thấy mã {ticker}"), 404
    return jsonify(data)


@bp.get("/history/<ticker>")
def history(ticker):
    """GET /api/history/HOSE:VIC?resolution=D[&adjust=1|0][&from=<unix>&to=<unix>]

    Lấy lịch sử giá theo yêu cầu (nến OHLCV, time = unix giây UTC, giá theo đơn vị đầy đủ).
    resolution: 1, 5, 15, 30, 60 (phút) hoặc D (ngày); 1S, 5S, 15S, 30S (giây, xem _second_history).
    adjust: 1 (mặc định) = giá điều chỉnh theo cổ tức/thưởng/chia tách; 0 = giá gốc.
        Chỉ có hiệu lực với khung D của cổ phiếu/ETF. Phản hồi có `adjusted` (loại giá thực
        sự trả về) và `adjustable` (có chuyển đổi được hay không).
    Khung 60, và khung D của chỉ số, lấy từ DNSE; lỗi hoặc không có mã thì lùi về VNDirect. `source` cho biết nguồn
    thực sự dùng. Chỉ số lấy DNSE vì giá cao, thấp giống AmiBroker của người dùng (chọn ngày 24/12/2026, xem dnse.py).
    Mã chỉ số ngành (NGANH:BDS_TM): xem _sector_history. Chỉ số thị trường (HOSE:VNMIDCAP...): xem _index_history.
    """
    ticker = _valid_ticker(ticker)
    exchange, symbol = ticker.split(":", 1)
    if exchange == sector_index.EXCHANGE:
        return _sector_history(ticker, symbol)
    if exchange not in current_app.config["HISTORY_EXCHANGES"]:
        raise ValueError(f"Chưa hỗ trợ lịch sử giá cho sàn {exchange}")
    resolution = request.args.get("resolution", "D")
    start, end = _optional_int_arg("from"), _optional_int_arg("to")

    ix = market_index.get(ticker)
    if ix is not None:  # biết sẵn là chỉ số và tên ở từng nguồn: khỏi hỏi TradingView loại mã
        if resolution in SECOND_RESOLUTIONS:
            raise ValueError("Nến giây chỉ có cho cổ phiếu/ETF sàn có giá realtime (không có cho chỉ số)")
        result = _index_history(ix, resolution, start, end)
        return jsonify(ticker=ticker, resolution=resolution, adjusted=False, adjustable=False, source=result["source"],
                       count=len(result["candles"]), candles=result["candles"])

    # Cần loại mã: chỉ số có đơn vị giá khác và không có cổ tức/chia tách để điều chỉnh.
    info = tv().symbol(ticker)
    if info is None:
        return jsonify(error=f"Không tìm thấy mã {ticker}"), 404

    if resolution in SECOND_RESOLUTIONS:
        return _second_history(ticker, exchange, symbol, info, resolution)
    is_index = info.get("type") == "index"
    adjusted = _bool_arg("adjust", True)
    source = "DNSE"
    chart = current_app.extensions["dnse_chart"]
    if resolution == "60":
        result = _dnse_history(lambda: chart.hourly(symbol, start, end, is_index=is_index), symbol, "1 giờ", is_index)
    elif resolution == "D" and is_index:
        result = _dnse_history(lambda: chart.daily(symbol, start, end), symbol, "ngày", is_index)
    else:
        result = None
    if result is None:
        source = "VNDirect"
        result = history_client().candles(symbol, resolution, start=start, end=end, is_index=is_index, adjusted=adjusted)
    return jsonify(
        ticker=ticker,
        resolution=resolution,
        adjusted=result["adjusted"],
        adjustable=result["adjustable"],
        source=source,
        count=len(result["candles"]),
        candles=result["candles"],
    )


def _sector_history(ticker, code):
    """Nến ngày của chỉ số nhóm ngành, tính từ kho nến (services/sector_index.py).

    Chỉ có khung D (Tuần, Tháng do biểu đồ gộp). Giá ghép từ giá điều chỉnh nên `adjusted` là true và không
    chuyển sang giá gốc được; `kind` = "sector" để biểu đồ hiện 2 số lẻ và ghi chú riêng.
    """
    if request.args.get("resolution", "D") != "D":
        raise ValueError("Chỉ số ngành chỉ có khung Ngày, Tuần, Tháng (tính từ nến ngày trong kho)")
    data = sectors().history(code, _optional_int_arg("from"), _optional_int_arg("to"))
    if data is None:
        return jsonify(error=f"Không có nhóm ngành {code}"), 404
    return jsonify(
        ticker=ticker,
        resolution="D",
        adjusted=True,
        adjustable=False,
        source="StockBoard",
        kind="sector",
        members=len(data["members"]),
        count=len(data["candles"]),
        candles=data["candles"],
    )


def _index_history(ix, resolution, start, end):
    """Nến của chỉ số thị trường (services/market_index.py): {candles, adjusted, adjustable, source}.

    Khung 1 giờ và Ngày lấy DNSE nếu DNSE có chỉ số này (giá cao, thấp giống AmiBroker của người dùng), lỗi thì lùi về
    VNDirect và `source` nói rõ; không có ở VNDirect thì báo lỗi DNSE (502). Nến ngày DNSE của VN100 chỉ từ 27/08/2025:
    ghép phần cũ hơn của VNDirect vào trước (market_index.SPLICE_OLDER), `source` ghi ngày ghép. Khung phút chỉ có ở
    VNDirect, tên mã theo VNDirect (VNMIDCAP -> VNMID). Nến lỗi của nguồn (râu vọt hàng chục %) được cắt về thân nến
    (market_index.repair), `source` ghi số nến đã sửa.
    """
    result = _index_candles(ix, resolution, start, end)
    candles, fixed = market_index.repair(result["candles"])
    source = result["source"] + (f" · sửa {fixed} nến lỗi" if fixed else "")
    return {**result, "candles": candles, "source": source}


def _index_candles(ix, resolution, start, end):
    """Nến của chỉ số như nguồn trả (xem _index_history)."""
    chart = current_app.extensions["dnse_chart"]
    frame = {"60": "1 giờ", "D": "ngày"}.get(resolution)
    if ix.dnse and frame:
        try:
            if resolution == "60":
                candles = chart.hourly(ix.symbol, start, end, is_index=True)
            else:
                candles = chart.daily(ix.symbol, start, end)
            if not candles:
                raise DnseError(f"DNSE không có nến {frame} của chỉ số {ix.name}")
        except DnseError as exc:
            if not ix.vnd:
                raise
            log.warning("Nến %s %s: lùi về VNDirect (%s)", frame, ix.symbol, exc)
        else:
            source = "DNSE"
            if resolution == "D" and start is None and ix.ticker in market_index.SPLICE_OLDER:
                try:
                    older = history_client().candles(ix.vnd, "D", end=end, is_index=True)["candles"]
                except HistoryError as exc:  # vẫn trả nến DNSE; `source` đúng với nến trả về
                    log.warning("Nến ngày cũ của %s từ VNDirect: bỏ qua (%s)", ix.symbol, exc)
                    older = []
                candles, since = market_index.splice(candles, older)
                if since:
                    source = f"DNSE (trước {since}: VNDirect)"
            return {"candles": candles, "adjusted": False, "adjustable": False, "source": source}
    if not ix.vnd:
        raise ValueError(f"Chỉ số {ix.name} chỉ có khung 1 giờ trở lên (VNDirect không có chỉ số này)")
    result = history_client().candles(ix.vnd, resolution, start=start, end=end, is_index=True)
    return {**result, "source": "VNDirect"}


def _dnse_history(fetch, symbol, frame, is_index):
    """Nến DNSE (fetch() gọi DnseChartClient), hoặc None nếu phải lùi về VNDirect: DNSE lỗi hoặc không có mã."""
    try:
        candles = fetch()
    except DnseError as exc:
        log.warning("Nến %s %s: lùi về VNDirect (%s)", frame, symbol, exc)
        return None
    return {"candles": candles, "adjusted": not is_index, "adjustable": False} if candles else None


def _second_history(ticker, exchange, symbol, info, resolution):
    """Nến giây của phiên gần nhất có giao dịch, gom từ nhật ký lệnh khớp DNSE (lô chẵn).

    DNSE không có nến giây sẵn: app tải nhật ký lệnh khớp qua REST rồi gom lại, sau đó nến đang chạy
    cập nhật theo từng lệnh khớp qua /api/stream?bars=5S. Giá gốc (không điều chỉnh), chỉ có nến ở
    những giây có khớp lệnh; from/to bị bỏ qua. Chỉ cổ phiếu/ETF sàn có giá realtime.
    """
    rt = current_app.extensions.get("dnse")
    if rt is None:
        return jsonify(error="Nến giây cần giá realtime DNSE: thiếu DNSE_API_KEY / DNSE_API_SECRET trong .env"), 503
    if exchange not in current_app.config["REALTIME_EXCHANGES"] or info.get("type") == "index":
        raise ValueError("Nến giây chỉ có cho cổ phiếu/ETF sàn có giá realtime (không có cho chỉ số)")
    try:
        candles = rt.trade_bars(symbol, resolution)
    except DnseError as exc:
        return jsonify(error=f"Không lấy được nhật ký lệnh khớp từ DNSE: {exc}"), 502
    return jsonify(
        ticker=ticker,
        resolution=resolution,
        adjusted=False,
        adjustable=False,
        source="DNSE",
        count=len(candles),
        candles=candles,
    )


# ---------- Thanh thông tin bên phải trang biểu đồ ----------
def _panel_stock(ticker):
    """(sàn, mã) của mã sàn Việt Nam cho thanh thông tin; sàn khác báo 400."""
    ticker = _valid_ticker(ticker)
    exchange, _, symbol = ticker.partition(":")
    if exchange not in current_app.config["HISTORY_EXCHANGES"]:
        raise ValueError(f"Thanh thông tin chỉ có cho mã sàn {', '.join(sorted(current_app.config['HISTORY_EXCHANGES']))}")
    return ticker, exchange, symbol


@bp.get("/panel/overview/<ticker>")
def panel_overview(ticker):
    """GET /api/panel/overview/HOSE:FPT — chỉ số cơ bản, sở hữu, cổ tức tiền; khối ngoại, tự doanh, giá trị giao dịch 20 phiên
    (VNDirect)."""
    ticker, _, symbol = _panel_stock(ticker)
    h = history_client()
    data = stock_panel.overview(
        h.ratios_cached(symbol, stock_panel.PROFILE_RATIOS),
        h.foreign_flow(symbol, stock_panel.FLOW_DAYS),
        h.proprietary_flow(symbol, stock_panel.FLOW_DAYS),
        h.cash_dividends(symbol),
        h.trading_values(symbol, stock_panel.FLOW_DAYS),
    )
    return jsonify(ticker=ticker, source="VNDirect", **data)


@bp.get("/panel/book/<ticker>")
def panel_book(ticker):
    """GET /api/panel/book/HOSE:FPT — 3 bước giá mua, bán và khối ngoại trong phiên (ảnh chụp bảng giá VPS)."""
    ticker, _, symbol = _panel_stock(ticker)
    feed = current_app.extensions.get("vps")
    if feed is None:
        return jsonify(error="Sổ lệnh cần nguồn VPS, đang tắt (VPS_ENABLED=0 trong .env)"), 503
    try:
        book = feed.order_book(symbol)
    except VpsError as exc:
        return jsonify(error=f"Không lấy được sổ lệnh từ VPS: {exc}"), 502
    return jsonify(ticker=ticker, source="VPS", book=book)


@bp.get("/panel/trades/<ticker>")
def panel_trades(ticker):
    """GET /api/panel/trades/HOSE:FPT — lệnh khớp phiên gần nhất kèm bên chủ động (DNSE): mua bán chủ động, các mức giá,
    VWAP, POC, vùng 70% khối lượng. Xem stock_panel.summarize_trades."""
    ticker, exchange, symbol = _panel_stock(ticker)
    rt = current_app.extensions.get("dnse")
    if rt is None:
        return jsonify(error="Lệnh khớp cần giá realtime DNSE: thiếu DNSE_API_KEY / DNSE_API_SECRET trong .env"), 503
    try:
        day, trades = rt.day_trades(symbol)
    except DnseError as exc:
        return jsonify(error=f"Không lấy được lệnh khớp từ DNSE: {exc}"), 502
    return jsonify(ticker=ticker, source="DNSE", **stock_panel.summarize_trades(trades, exchange, day))


@bp.get("/filter")
def filter_screen():
    """GET /api/filter?type=price_cross_sma&period=5&direction=up

    Lọc cổ phiếu trong nước theo điều kiện kỹ thuật, tính trên kho nến nội bộ.
    """
    from ..services import filters

    ftype = request.args.get("type", "price_cross_sma")
    if ftype != "price_cross_sma":
        raise ValueError(f"Loại bộ lọc chưa hỗ trợ: {ftype}")
    period = _int_arg("period", 5, 1, 400)
    direction = request.args.get("direction", "up")
    items = filters.price_cross_sma(period, direction=direction)
    return jsonify(
        type=ftype, period=period, direction=direction, count=len(items), items=items
    )


def _sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@bp.get("/realtime")
def realtime_status():
    """GET /api/realtime — giá realtime DNSE có bật không, trạng thái kết nối."""
    rt = current_app.extensions.get("dnse")
    return jsonify(
        enabled=rt is not None,
        exchanges=sorted(current_app.config["REALTIME_EXCHANGES"]),
        status=rt.status() if rt else None,
        symbols=rt.watched() if rt else [],
    )


@bp.get("/stream")
def stream():
    """GET /api/stream?symbols=HOSE:FPT,HNX:SHS[&bars=HOSE:FPT@5,HNX:SHS@D] — Server-Sent Events, giá realtime (DNSE).

    Sự kiện `quote`: JSON một mã (ticker, symbol, price, change, change_pct, open, high, low,
    volume, value, ref, ceiling, floor, time = unix mili giây), giá theo đơn vị đầy đủ (đồng).
    Sự kiện `bar` (khi có `bars`: danh sách ticker@khung, khung là 1|5|15|30|60|D|1S|5S|15S|30S; ghi mỗi
    khung thì áp dụng cho mọi mã trong `symbols`; tối đa MAX_BARS cặp mã và khung): nến đang
    chạy {ticker, symbol, resolution, time, open, high, low, close, volume}, cùng quy ước /api/history
    (time = unix giây UTC đầu nến), dùng để biểu đồ chạy theo thời gian thực. Nến giây gom từ từng
    lệnh khớp, kèm `prev` = nến liền trước (đã đóng) để không lỡ lệnh khớp cuối của nến đó.
    Sự kiện `status`: trạng thái kết nối tới DNSE ({state: idle|connecting|connected|error, error, limited}).
    Mã thuộc sàn ngoài REALTIME_EXCHANGES bị bỏ qua.
    """
    rt = current_app.extensions.get("dnse")
    if rt is None:
        return jsonify(error="Chưa bật giá realtime: thiếu DNSE_API_KEY / DNSE_API_SECRET trong .env"), 503

    raw = request.args.get("symbols", "")
    tickers = [_valid_ticker(s.strip()) for s in raw.split(",") if s.strip()]
    if len(tickers) > MAX_QUOTES:
        raise ValueError(f"Tối đa {MAX_QUOTES} mã mỗi lần")
    exchanges = current_app.config["REALTIME_EXCHANGES"]
    wanted = {}  # mã DNSE -> ticker như frontend gửi
    for ticker in tickers:
        exchange, symbol = ticker.split(":", 1)
        if exchange in exchanges:
            wanted.setdefault(symbol, ticker)
    if not wanted:
        raise ValueError(f"Không có mã nào thuộc sàn có giá realtime ({', '.join(sorted(exchanges))})")

    bars = {}  # dict thay cho set: bỏ cặp trùng mà giữ thứ tự
    for item in (request.args.get("bars") or "").split(","):
        if not item.strip():
            continue
        ticker, _, res = item.strip().rpartition("@")
        if res not in BAR_RESOLUTIONS and res not in SECOND_RESOLUTIONS:
            raise ValueError(f"Khung nến phải là một trong: {', '.join([*BAR_RESOLUTIONS, *SECOND_RESOLUTIONS])}")
        ticker = ticker and _valid_ticker(ticker)
        bars.update({(symbol, res): None for symbol, t in wanted.items() if not ticker or t == ticker})
    if len(bars) > MAX_BARS:
        raise ValueError(f"Nến realtime: tối đa {MAX_BARS} cặp mã và khung mỗi lần")

    sub = rt.subscribe(wanted, list(bars))

    def event(key):
        if isinstance(key, tuple):  # nến
            bar = rt.bar(*key)
            return _sse("bar", dict(bar, ticker=sub.tickers[key[0]])) if bar else ""
        q = rt.quote(key)
        return _sse("quote", dict(q, ticker=sub.tickers[key])) if q else ""

    def events():
        try:
            yield "retry: 3000\n\n"
            last_status = rt.status()
            yield _sse("status", last_status)
            for key in [*sub.symbols, *sub.bars]:  # dữ liệu đã có sẵn trong bộ nhớ: gửi ngay
                yield event(key)
            while True:
                dirty, status_changed = sub.wait(SSE_KEEPALIVE)
                if status_changed and rt.status() != last_status:
                    last_status = rt.status()
                    yield _sse("status", last_status)
                for key in dirty:
                    yield event(key)
                if not dirty and not status_changed:
                    yield ": keep-alive\n\n"
        finally:
            rt.unsubscribe(sub)

    resp = Response(events(), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Accel-Buffering"] = "no"  # nginx: không gom buffer
    # Trình duyệt đóng trước khi generator kịp chạy thì `finally` ở trên không chạy: hủy ở đây.
    resp.call_on_close(lambda: rt.unsubscribe(sub))
    return resp


def _rrg_params():
    return dict(
        group=request.args.get("group", "sector"),
        sector=(request.args.get("sector") or "").strip() or None,
        tf=request.args.get("tf", "D"),
        window=_int_arg("window", 14, 5, 60),
        tail=_int_arg("tail", 10, 1, 30),
        limit=_int_arg("limit", 20, 3, 40),
    )


@bp.get("/rrg")
def rrg():
    """GET /api/rrg?group=sector|stock[&sector=Banks,Securities]&tf=D|W&window=14&tail=10&limit=20

    RRG so với VNINDEX. group=sector: các nhóm ngành; group=stock: cổ phiếu (vốn hóa lớn nhất,
    tối đa `limit` mỗi ngành; từ 4 ngành trở lên thì bớt còn ~3 x limit / số ngành) của một hoặc
    nhiều nhóm ngành. Mỗi item có `sector` (khóa nhóm ngành) để tô màu theo ngành. Điểm cuối dùng
    giá realtime VPS (`live`).
    """
    return jsonify(current_app.extensions["rrg"].compute(**_rrg_params()))


@bp.get("/rrg/stream")
def rrg_stream():
    """GET /api/rrg/stream?<tham số như /api/rrg> — Server-Sent Events, RRG chạy theo giá realtime.

    Sự kiện `rrg`: cùng JSON với /api/rrg; gửi ngay khi mở, rồi mỗi khi nguồn VPS có giá mới
    (tối đa một lần mỗi RRG_PUSH_INTERVAL giây). Sự kiện `rrg-error`: {error} khi lần tính lỗi
    (luồng vẫn giữ, lần sau tính lại). Tham số sai -> 400 / chưa đủ dữ liệu -> 503 ngay từ đầu.
    """
    svc = current_app.extensions["rrg"]
    params = _rrg_params()
    first = svc.compute(**params)  # kiểm tra tham số + dữ liệu trước khi mở luồng
    db.session.remove()

    def events():
        yield "retry: 3000\n\n"
        yield _sse("rrg", first)
        seen = svc.version()
        last_sent = time.monotonic()
        while True:
            time.sleep(RRG_PUSH_INTERVAL)
            now = time.monotonic()
            version = svc.version()
            if version != seen:
                seen = version
                try:
                    payload = _sse("rrg", svc.compute(**params))
                except Exception as exc:  # noqa: BLE001  giữ luồng, báo lỗi cho trang
                    log.warning("RRG stream: %s", exc)
                    payload = _sse("rrg-error", {"error": str(exc)})
                finally:
                    db.session.remove()  # không giữ giao dịch DB mở suốt luồng dài
                yield payload
                last_sent = now
            elif now - last_sent >= SSE_KEEPALIVE:
                svc.touch()  # thị trường im: vẫn báo nguồn VPS là còn người xem
                yield ": keep-alive\n\n"
                last_sent = now

    resp = Response(stream_with_context(events()), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Accel-Buffering"] = "no"
    return resp


@bp.get("/search")
def search():
    """GET /api/search?q=vnm — kèm chỉ số thị trường ("vn30", "mid cap", "chỉ số") và chỉ số nhóm ngành ("bđs", "ngành").

    Thứ tự: mã trùng đúng chữ gõ (chỉ số trước), chỉ số ngành, chỉ số thị trường, rồi kết quả TradingView. Phím Enter mở
    kết quả đầu: gõ "VIN" vẫn ra mã VIN, gõ "VN30" ra chỉ số VN30, gõ "ngân hàng" ra nhóm ngành của app trước VNFIN."""
    text = (request.args.get("q") or "").strip()
    if len(text) < 1:
        return jsonify(items=[])
    items = tv().search(text)
    found = sector_index.search(text) + market_index.search(text)
    if found:
        typed = text.upper()
        hit = lambda it: it.get("symbol") == typed or it.get("ticker") == typed  # noqa: E731
        ours = {it["ticker"] for it in found}
        items = [it for it in items if it.get("ticker") not in ours]
        exact = [it for it in found if hit(it)] + [it for it in items if hit(it)]
        items = exact + [it for it in found if it not in exact] + [it for it in items if it not in exact]
    return jsonify(items=items)


# ---------- Trợ lý AI (services/assistant.py) ----------

MAX_CHATS = 100  # chat tối đa mỗi lần liệt kê


def assistant():
    return current_app.extensions["assistant"]


def _json_body():
    """Thân JSON dạng object. Bắt buộc Content-Type application/json: trang web lạ không gửi hộ được nếu không qua CORS."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ValueError("Cần gửi JSON dạng object (Content-Type: application/json)")
    return body


def _assistant_info(ticker):
    """Thông tin mã cho ngữ cảnh: (info, lời ghi chú nếu thiếu). Cùng nguồn với /api/symbol (_symbol_info).

    Nguồn lỗi thì vẫn phân tích được bằng số liệu biểu đồ: lỗi được ghi thẳng vào ngữ cảnh để mô hình (và người đọc
    ngữ cảnh) biết thiếu phần nào, không im lặng bỏ qua.
    """
    from ..services.tradingview import TradingViewError

    code = _sector_code(ticker)
    try:
        info = _symbol_info(ticker)
    except TradingViewError as exc:
        return None, f"không lấy được thông tin mã từ TradingView ({exc})"
    except (HistoryError, DnseError) as exc:
        return None, f"không lấy được nến ngày của chỉ số ({exc})"
    if info is None and code is not None:
        raise ValueError(f"Không có nhóm ngành {code}")
    return info, None if info else "TradingView không có thông tin mã này"


def _assistant_market(ticker, view):
    """Nến ngày VNINDEX cho phần thị trường chung, sức mạnh tương đối (Wyckoff): (nến, lời ghi chú nếu không có).

    Chỉ ở khung Ngày (nến tuần, tháng của mã không khớp được với nến ngày của chỉ số). Nguồn lỗi thì ghi vào ngữ cảnh,
    không im lặng bỏ qua.
    """
    from ..services import wyckoff
    from ..services.history import HistoryError

    exchange, _, symbol = ticker.partition(":")
    if exchange not in current_app.config["HISTORY_EXCHANGES"] and exchange != sector_index.EXCHANGE:
        return None, "mã nước ngoài: không so với VNINDEX"
    if symbol == "VNINDEX":
        return None, None
    if view.get("res") != "D":
        return None, "chỉ so với VNINDEX ở khung Ngày"
    end = int(time.time())
    first = view["candles"][0][0] if view.get("candles") else end
    try:
        rows = history_client().candles("VNINDEX", "D", start=min(first, end - wyckoff.MARKET_DAYS * 86400), end=end,
                                        is_index=True)["candles"]
    except HistoryError as exc:
        return None, f"không lấy được VNINDEX từ VNDirect ({exc})"
    candles = [[c["time"], c["open"], c["high"], c["low"], c["close"], c.get("volume")] for c in rows]
    return (candles, None) if candles else (None, "VNDirect không trả nến VNINDEX")


@bp.get("/assistant/chats")
def assistant_chats():
    """GET /api/assistant/chats?ticker=HOSE:FPT&q=kháng cự&limit=30 — lịch sử chat, mới nhất trước.

    ticker: chỉ chat của mã đó; q: tìm trong tiêu đề, mã và nội dung tin. Mỗi chat có count (số tin) và preview (đầu câu
    trả lời gần nhất). Thời gian là unix mili giây.
    """
    ticker = request.args.get("ticker")
    return jsonify(items=assistant().chats(
        ticker=_valid_ticker(ticker) if ticker else None,
        query=(request.args.get("q") or "").strip()[:100] or None,
        limit=_int_arg("limit", 30, 1, MAX_CHATS),
    ))


@bp.post("/assistant/chats")
def assistant_new_chat():
    """POST /api/assistant/chats {ticker, model, view} — chat mới kèm ngữ cảnh, gửi ngay câu "Phân tích FPT khung Ngày".

    view: số liệu ô biểu đồ đang xem (xem clean_view). Trả chat (kèm `context` đã gửi) và hai tin: câu hỏi, câu trả lời
    đang chạy (status running). Theo dõi câu trả lời qua /api/assistant/messages/<id>/stream. 503: chưa có khóa, đang bận.
    """
    from ..services.assistant import clean_view

    body = _json_body()
    ticker = _valid_ticker(str(body.get("ticker") or ""))
    view = clean_view(body.get("view"))
    model = body.get("model")
    svc = assistant()
    svc.pick_model(model)  # báo thiếu khóa, model sai trước khi hỏi TradingView
    info, note = _assistant_info(ticker)
    market, market_note = _assistant_market(ticker, view)
    return jsonify(svc.start_chat(ticker, view, info=info, info_note=note, model_id=model,
                                  market=market, market_note=market_note)), 201


@bp.get("/assistant/chats/<int:chat_id>")
def assistant_chat(chat_id):
    """GET /api/assistant/chats/12 — một chat với ngữ cảnh và mọi tin (tin đang chạy có phần chữ đã viết)."""
    data = assistant().chat(chat_id)
    return jsonify(data) if data else (jsonify(error=f"Không có chat {chat_id}"), 404)


@bp.post("/assistant/chats/<int:chat_id>/messages")
def assistant_ask(chat_id):
    """POST /api/assistant/chats/12/messages {content, model} — hỏi tiếp trong chat, dùng lại ngữ cảnh của chat."""
    body = _json_body()
    data = assistant().ask(chat_id, body.get("content") if isinstance(body.get("content"), str) else "", body.get("model"))
    return (jsonify(data), 201) if data else (jsonify(error=f"Không có chat {chat_id}"), 404)


@bp.get("/assistant/messages/<int:message_id>")
def assistant_message(message_id):
    """GET /api/assistant/messages/34 — trạng thái một tin (running/done/error), kèm ticker, title của chat."""
    data = assistant().message(message_id)
    return jsonify(data) if data else (jsonify(error=f"Không có tin {message_id}"), 404)


@bp.get("/assistant/messages/<int:message_id>/stream")
def assistant_stream(message_id):
    """GET /api/assistant/messages/34/stream — Server-Sent Events, chữ của câu trả lời ngay khi mô hình viết ra.

    Sự kiện `snapshot` {text}: toàn bộ chữ đã có (mở lại luồng giữa chừng thì thay hẳn, không nối); `delta` {text}: phần
    mới; `end`: tin cuối cùng (như /api/assistant/messages/<id>), sau đó trang phải tự đóng luồng. Tin đã xong từ trước
    thì gửi `end` ngay.
    """
    svc = assistant()
    msg = svc.message(message_id)
    if msg is None:
        return jsonify(error=f"Không có tin {message_id}"), 404
    job = svc.job(message_id)
    db.session.remove()

    def events():
        yield "retry: 3000\n\n"
        if job is None:
            yield _sse("end", msg)
            return
        seen, sent = None, 0
        while True:
            version, text, status, error, final = job.wait(seen, SSE_KEEPALIVE)
            if version == seen:
                yield ": keep-alive\n\n"
                continue
            if seen is None:
                yield _sse("snapshot", {"text": text})
            elif len(text) > sent:
                yield _sse("delta", {"text": text[sent:]})
            seen, sent = version, len(text)
            if status != "running":
                yield _sse("end", dict(msg, status=status, error=error, content=final, finished_at=int(time.time() * 1000)))
                return

    resp = Response(events(), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Accel-Buffering"] = "no"
    return resp
