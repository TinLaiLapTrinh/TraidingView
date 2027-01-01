"""JSON API nội bộ — frontend (và bạn) gọi các endpoint này."""

import json
import logging
import re
import time

from flask import Blueprint, Response, current_app, jsonify, request, stream_with_context

from .. import db
from ..services import ai_quota, market_index, sector_index, stock_panel
from ..services.ai_forecast import NotEnoughData
from ..services.dnse import BAR_RESOLUTIONS, SECOND_RESOLUTIONS, DnseError
from ..services.history import HistoryError
from ..services.tradingview import MARKETS, TradingViewError
from ..services.vps import VpsError
from . import guard

bp = Blueprint("api", __name__)

TICKER_RE = re.compile(r"^[A-Za-z0-9_.!\-]+:[A-Za-z0-9_.!\-]+$")
MAX_LIMIT = 100
MAX_QUOTES = 50
MAX_BOARD_SYMBOLS = 300  # mã mỗi danh mục theo dõi, khớp MAX_TICKERS của watchlist.js
MAX_BARS = 5  # nến realtime chỉ dành cho trang chi tiết: tối đa 4 ô biểu đồ
SSE_KEEPALIVE = 15  # giây: gửi dòng chú thích để proxy/trình duyệt không cắt kết nối im lặng
RRG_PUSH_INTERVAL = 1.0  # giây: RRG realtime đẩy tối đa một lần mỗi giây (mỗi lần tính ~50 ms)
MAX_GROUP_QUERY = 50  # ký tự: từ khóa lọc của trang Nhóm ngành
MAX_GROUP_OFFSET = 1000  # nhóm: chặn offset vô lý (hiện có 40 nhóm)
MAX_NEWS_QUERY = 60  # ký tự: ô tìm của trang Tin tức
MAX_NEWS_OFFSET = 2000  # tin: chặn offset vô lý (thường có 500–700 tin sau khi bỏ trùng)
NEWS_SYMBOL = re.compile(r"[A-Z0-9]{3,10}")  # mã lọc tin: cổ phiếu 3 ký tự, chứng quyền, chứng chỉ quỹ dài hơn
CURVE_WORKERS = 5  # luồng lấy song song lịch sử các kỳ hạn của đường cong lãi suất (đo 26/12/2026: 9 kỳ hạn TPCP ~2,8 s)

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
    Từ 31/12/2026 trang Nhóm ngành dùng /api/groups/board và /api/groups/charts; đường này giữ cho script gọi API ngoài trang.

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


@bp.get("/groups/board")
def groups_board():
    """GET /api/groups/board — tab Phân nhóm: mọi ngành một lần, giá phiên đang chạy, % chỉ số ngành, sức mạnh (services/sector_board.py)."""
    return jsonify(current_app.extensions["sector_board"].board())


@bp.get("/groups/charts")
def groups_charts():
    """GET /api/groups/charts?span=1d — tab Biểu đồ nhỏ: điểm, thay đổi, đường nhỏ của chỉ số thị trường và từng ngành.

    span: 2h (2,5 giờ giao dịch gần nhất), 1d, 1w, 1m."""
    return jsonify(current_app.extensions["sector_board"].charts(
        request.args.get("span", "1d"), lambda ix, res, start: _index_history(ix, res, start, None)["candles"]
    ))


# ---------- Trang chủ (services/home.py) ----------
def home_service():
    return current_app.extensions["home"]


@bp.get("/home/<block>")
def home_block(block):
    """GET /api/home/world | market | liquidity | board | depth | story | derivatives | events — từng khối của trang chủ, khối nào lỗi nguồn
    chỉ khối đó báo lỗi.

    world: chỉ số thế giới; market: thống kê từng sàn và toàn thị trường; liquidity: khối lượng khớp cộng dồn trong ngày; board: bản đồ, mã kéo đè, ngành, danh sách nhanh; depth: mức giảm từ đỉnh,
    độ rộng, khối ngoại, định giá; story: tiêu đề, ô số chính, nhận định theo quy tắc; derivatives: VN30F1M, OI, khối ngoại trên
    phái sinh theo phiên (ảnh bản tin); events: lịch sự kiện.
    """
    svc = home_service()
    blocks = {"world": svc.world, "market": svc.market, "board": svc.board, "depth": svc.depth, "story": svc.story,
              "liquidity": svc.liquidity, "derivatives": svc.derivatives}
    if block == "events":
        return jsonify(items=svc.events())
    if block not in blocks:
        return jsonify(error="Không có khối này"), 404
    return jsonify(blocks[block]())


@bp.get("/home/mood")
def home_mood():
    """GET /api/home/mood — đồng hồ tâm lý thị trường 0–100 của VN30, VNINDEX, MidCap, SmallCap, hai khung Ngắn hạn, Trung hạn
    (services/market_mood.py). Mỗi đồng hồ: điểm, điểm phiên trước, vùng (Sợ hãi / Trung tính / Hưng phấn), các thành phần kèm
    cách tính, đường điểm 250 phiên. Lần đầu chưa có số liệu (đang tính từ kho, 1–2 phút) trả 503, trang tự hỏi lại."""
    return jsonify(current_app.extensions["market_mood"].mood())


@bp.get("/home/flow")
def home_flow():
    """GET /api/home/flow?range=1Y|3Y|5Y hoặc ?from=2026-06-22&to=2026-12-21 — dòng tiền cộng dồn (tỷ đồng) của VN30,
    BLUECHIP, MIDCAP, SMALLCAP từ phiên đầu của khoảng chọn. Dòng tiền một phiên = giá trị giao dịch × vị trí giá đóng cửa
    trong biên độ ngày (services/market_mood.py)."""
    span = request.args.get("range", "1Y").upper()
    start, end = request.args.get("from") or None, request.args.get("to") or None
    for value in (start, end):
        if value and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Ngày phải có dạng YYYY-MM-DD")
    return jsonify(current_app.extensions["market_mood"].flow(span, start, end))


@bp.get("/home/chart/<code>")
def home_chart(code):
    """GET /api/home/chart/VNINDEX?days=1|5 — nến 5 phút trong ngày của VNINDEX, VN30, UPCOM, kèm giá đóng cửa phiên trước (ref)."""
    return jsonify(home_service().chart(code.upper(), _int_arg("days", 1, 1, 5)))


@bp.put("/home/events")
def home_save_events():
    """PUT /api/home/events {items: [{date: "2026-12-28", text}]} — thay cả lịch sự kiện."""
    body = request.get_json(silent=True)
    return jsonify(items=home_service().save_events(body.get("items") if isinstance(body, dict) else None))


@bp.get("/moved")
def moved():
    """GET /api/moved — {"HNX:SHS": "HOSE:SHS"}: mã đã đổi sàn, để trình duyệt sửa danh mục theo dõi, tab, hình vẽ đã lưu."""
    from ..services import store

    return jsonify(tickers=store.moved_tickers())


@bp.get("/markets")
def markets():
    return jsonify(
        default=current_app.config["DEFAULT_MARKET"],
        markets=[{"id": k, "name": v} for k, v in MARKETS.items()],
    )


@bp.get("/screener")
def screener():
    """GET /api/screener?market=vietnam&sort=market_cap&order=desc&page=1&limit=50&q=VN

    Thị trường Việt Nam lấy từ VNDirect (services/home.py, price_board): đủ ~1.515 cổ phiếu cả ba sàn, đúng sàn sau đợt
    chuyển HNX -> HOSE; bộ quét TradingView chỉ liệt kê 1.221 mã (28/12/2026). `source` ghi nguồn thực sự dùng. VNDirect lỗi mà chưa có bản nào thì
    lùi về TradingView, `fallback` nói rõ. Thị trường khác: TradingView."""
    args = dict(
        market=request.args.get("market", current_app.config["DEFAULT_MARKET"]),
        sort=request.args.get("sort", "market_cap"),
        order=request.args.get("order", "desc"),
        page=_int_arg("page", 1, 1, 10_000),
        limit=_int_arg("limit", 50, 1, MAX_LIMIT),
        query=(request.args.get("q") or "").strip() or None,
    )
    if args["market"] == "vietnam":
        try:
            return jsonify(home_service().price_board(**{k: v for k, v in args.items() if k != "market"}))
        except HistoryError as exc:
            log.warning("Bảng giá: VNDirect lỗi, lùi về TradingView (%s)", exc)
            fallback = f"VNDirect đang lỗi ({exc}): tạm dùng TradingView, thiếu gần 300 mã (UPCOM nhỏ, mã vừa chuyển sàn)"
        data = {**tv().screener(**args), "source": "TradingView", "fallback": fallback}
    else:
        data = {**tv().screener(**args), "source": "TradingView"}
    _attach_groups(data.get("items") or [])
    return jsonify(data)


@bp.get("/board/views")
def board_views():
    """GET /api/board/views — các bảng của trang Bảng giá: {baskets, sectors: [{name, count}], poll (giây giữa hai lần hỏi)}."""
    return jsonify(current_app.extensions["board"].views())


def _board_view():
    """(view, danh sách mã) từ ?view=...&symbols=HOSE:FPT,...; symbols chỉ dùng cho view LIST (danh mục theo dõi)."""
    raw = [s.strip() for s in request.args.get("symbols", "").split(",") if s.strip()]
    if len(raw) > MAX_BOARD_SYMBOLS:
        raise ValueError(f"Tối đa {MAX_BOARD_SYMBOLS} mã mỗi danh mục")
    return request.args.get("view", "VN30"), [_valid_ticker(s) for s in raw]


@bp.get("/board")
def board():
    """GET /api/board?view=VN30&since=0 — một bảng của bảng điện (services/board.py).

    view: VN30 và các rổ, HOSE, UPCOM, ETF, CW, FUTURE, BOND, DEAL, ODD, NGANH:<tên nhóm>, LIST (kèm symbols). rows là mảng theo thứ tự
    fields. since = seq của lần trước: chỉ trả dòng vừa đổi (full = false); 0 thì trả cả bảng."""
    view, tickers = _board_view()
    return jsonify(current_app.extensions["board"].read(view, tickers, _int_arg("since", 0, 0, 2**53)))


@bp.get("/board/indexes")
def board_indexes():
    """GET /api/board/indexes — dải chỉ số trên đầu bảng điện: VN-Index, VN30, UPCoM (VPS, gồm thỏa thuận) kèm đồ thị trong ngày, toàn thị trường, basis."""
    return jsonify(current_app.extensions["board"].indexes())


@bp.get("/board/top")
def board_top():
    """GET /api/board/top — HOSE: tăng mạnh, giảm mạnh, giá trị khớp, khối ngoại mua ròng, bán ròng (services/board.py: top_lists)."""
    return jsonify(current_app.extensions["board"].top())


@bp.get("/board/export")
def board_export():
    """GET /api/board/export?view=VN30 — cả bảng thành file Excel; giá theo đồng, khối lượng theo cổ phiếu."""
    view, tickers = _board_view()
    data, name = current_app.extensions["board"].export(view, tickers)
    return Response(data, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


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
    """GET /api/commodities — bảng giá hàng hóa theo ngành (trang /hang-hoa): TradingView (hợp đồng tương lai, giá giao
    ngay realtime), Simplize (giá trong nước theo ngày), SJC (vàng miếng). Xem services/commodities.py.

    `groups`: [{key, name, sectors, items}]; một mặt hàng có thể ở nhiều nhóm (`main`: nhóm chính). Mỗi mặt hàng: price,
    change (theo `unit`), change_pct, perf_w, perf_1m, perf_3m (%), high_52w, low_52w, pos_52w (% trong khoảng 52 tuần),
    volume, open_interest, delay_min, price_time (unix ms, giờ của giá), as_of (unix giây, ngày của giá theo ngày), session,
    digits, status (live, d10, d15, late, lost) và status_text, spark ([[unix giây, giá]] 3 tháng, null khi chưa nạp),
    related (ticker theo bảng symbols, role "sells" bán ra hoặc "buys" mua làm nguyên liệu, change_pct % phiên này, null
    khi VNDirect lỗi). `compare`: giá thế giới quy ra đồng so với Việt Nam. `errors`: nguồn lỗi (các nguồn khác vẫn trả);
    `pending`: đồ thị nhỏ đang nạp lần đầu. Mọi nguồn lỗi và chưa từng có số -> 502.
    """
    from ..models import Symbol
    from ..services import commodities as cm

    rows = (
        db.session.query(Symbol.symbol, Symbol.ticker)
        .filter(Symbol.symbol.in_(cm.RELATED_SYMBOLS), Symbol.active.is_(True))
        .all()
    )
    try:
        changes = {s["symbol"]: round(s["pct"], 2) for s in home_service().session_stocks()[1]}
    except HistoryError:  # bảng hàng hóa vẫn hiện, chỉ mất % cạnh mã cổ phiếu
        changes = {}
    return jsonify(current_app.extensions["commodities"].snapshot(cm.resolve_related(rows), changes))


@bp.get("/rates")
def rates():
    """GET /api/rates — danh sách lãi suất, tỷ giá theo mục (trang /lai-suat): điều hành NHNN, OMO, liên ngân hàng, TPCP, ngân
    hàng thương mại, Mỹ, thế giới, tỷ giá.

    Mỗi mục: key, name, desc, items. Mỗi dòng: key, name, ticker (mã TradingView hoặc null), kind, step, live (có số
    realtime), value (theo unit: %/năm, điểm, đồng), digits, change_bp (so với phiên/kỳ trước: bp, điểm, đồng), as_of (ngày của số; số realtime là null).
    `missing`: khóa không có số. `errors`: nguồn lỗi (TradingView, Dữ Liệu Kinh Tế), các nguồn còn lại vẫn trả; mọi nguồn
    đều lỗi -> 502. `default`: đường chính và đường so sánh khi mở trang lần đầu; `max_compare`: số đường so sánh tối đa.
    """
    from ..services import rates as rt

    errors, quotes = [], []
    try:
        quotes = tv().rates(rt.TICKERS)
    except TradingViewError as exc:
        errors.append(f"TradingView: {exc}")
    tables, dlkt_errors = current_app.extensions["dulieukinhte"].tables(rt.TABLES_USED)
    errors += dlkt_errors
    if not quotes and not tables:
        return jsonify(error="; ".join(errors) or "Không có số liệu"), 502
    return jsonify(errors=errors, **rt.board(quotes, tables))


def _rate_bars(item):
    """Nến ngày của một loại lãi suất theo nguồn của nó (TradingView hoặc Dữ Liệu Kinh Tế)."""
    from ..services import rates as rt
    from ..services.dulieukinhte import DlktError

    if item.ticker:
        return tv().daily_history(item.ticker)
    points = rt.dlkt_points(item, {item.table: current_app.extensions["dulieukinhte"].table(item.table)})
    if points is None:
        raise DlktError(f"Dữ Liệu Kinh Tế không còn chuỗi {item.sid} ({item.name}): có thể đã đổi cấu trúc bảng")
    return rt.bars_of(points)


@bp.get("/rates/history/<key>")
def rate_history(key):
    """GET /api/rates/history/vn-10y?resolution=60 — lịch sử một loại lãi suất và thông tin cơ bản.

    points: [{time (unix giây, 00:00 UTC của ngày), value (%/năm; DXY: điểm; tỷ giá: đồng)}] tăng dần, giá thị trường (market) thêm
    open, high, low; step: true thì vẽ bậc thang (chỉ đổi ở ngày công bố); live: có số realtime; source: {name, url};
    prev_label: "so với" gì. stats: xem rates.stats (luôn theo nến ngày). resolution: "D" (mặc định) hoặc 15, 60, 240
    (rates.INTRADAY; chỉ giá thị trường, time là giờ mở nến UTC). Khóa, khung lạ -> 400; nguồn lỗi -> 502.
    """
    from ..services import rates as rt

    item = rt.get(key)
    resolution = rt.check_resolution(item, request.args.get("resolution", "D"))
    # đang có người xem realtime thì ghép số mới nhất (chỉ mã TradingView)
    quote = current_app.extensions["rate_quotes"].quote(item.ticker) if item.ticker else None
    intraday = tv().intraday_history(item.ticker, resolution) if resolution != "D" else None
    return jsonify(**rt.history(item, _rate_bars(item), quote, resolution, intraday))


@bp.get("/rates/macro")
def rate_macro():
    """GET /api/rates/macro — phần Vĩ mô của trang Lãi suất: lạm phát, tăng trưởng, thương mại, việc làm của Việt Nam, Mỹ,
    Trung Quốc (Trading Economics qua TradingView). Mỗi dòng: số mới nhất, kỳ (T11/2026, Q3/2026, 2025), kỳ trước, cùng kỳ
    năm trước, đường nhỏ các kỳ gần nhất; xem rates.macro. Server giữ 1 giờ, hết hạn thì nạp lại ngầm. Chỉ tiêu lỗi thì để
    trống, mọi chỉ tiêu lỗi -> 502."""
    from ..services import rates as rt

    got = tv().economics_histories(rt.MACRO_TICKERS)
    if not any(got.values()):
        raise TradingViewError("TradingView không trả số liệu vĩ mô nào")
    return jsonify(**rt.macro({it.key: got.get(it.ticker) for it in rt.MACRO_ITEMS}))


@bp.get("/rates/omo")
def rate_omo():
    """GET /api/rates/omo — thanh khoản thị trường mở (NHNN qua Dữ Liệu Kinh Tế): bơm/hút ròng từng phiên, cộng dồn 5 và
    20 phiên, OMO và tín phiếu đang lưu hành (tỷ đồng), lãi suất trúng thầu mỗi kỳ hạn. Xem rates.omo. Nguồn lỗi -> 502."""
    from ..services import rates as rt

    return jsonify(**rt.omo(current_app.extensions["dulieukinhte"].table("omo")))


@bp.get("/rates/deposits")
def rate_deposits():
    """GET /api/rates/deposits — lãi suất tiết kiệm các ngân hàng (Stockbiz): kênh online, counter (tại quầy), mỗi ngân
    hàng kèm ngày áp dụng; tóm tắt mỗi kỳ hạn (thấp, cao nhất, trung vị, bình quân Big4). Xem rates.deposit_board.

    Stockbiz lỗi thì lấy bảng tại quầy của CafeF và ghi lý do vào trường ``fallback`` (giao diện hiện rõ). Cả hai lỗi -> 502."""
    from ..services import rates as rt
    from ..services.cafef import CafefError
    from ..services.stockbiz import StockbizError

    try:
        return jsonify(**rt.deposit_board(current_app.extensions["stockbiz"].deposits()))
    except StockbizError as exc:
        primary = str(exc)
    try:
        raw = current_app.extensions["cafef"].deposits()
    except CafefError as exc:
        raise CafefError(f"{primary}; dự phòng cũng lỗi: {exc}") from exc
    note = f"{primary}. Đang dùng CafeF: chỉ có lãi suất tại quầy, không có ngày áp dụng từng ngân hàng."
    return jsonify(**rt.deposit_board(raw, source=rt.CAFEF, fallback=note))


@bp.get("/rates/curve/<kind>")
def rate_curve(kind):
    """GET /api/rates/curve/tpcp | lnh — đường cong lãi suất theo kỳ hạn: mức mới nhất và mức 1 tuần, 1 tháng, 1 năm trước
    (rates.curve). Lấy song song lịch sử các kỳ hạn (TradingView giữ 300 giây); kỳ hạn lỗi thì để trống và ghi vào
    errors, mọi kỳ hạn lỗi -> 502."""
    from concurrent.futures import ThreadPoolExecutor

    from ..services import rates as rt
    from ..services.dulieukinhte import DlktError

    items = rt.curve_items(kind)  # kind lạ -> ValueError -> 400
    app = current_app._get_current_object()

    def fetch(item):
        with app.app_context():
            try:
                return _rate_bars(item), None
            except (TradingViewError, DlktError) as exc:
                return None, exc

    with ThreadPoolExecutor(max_workers=CURVE_WORKERS) as pool:
        results = list(pool.map(fetch, items))
    failed = [(it, exc) for it, (_, exc) in zip(items, results) if exc]
    errors = [f"{it.name}: {exc}" for it, exc in failed]
    if len(failed) == len(items):
        raise type(failed[0][1])("; ".join(errors))
    return jsonify(errors=errors, **rt.curve(kind, {it.key: bars for it, (bars, _) in zip(items, results)}))


@bp.get("/rates/banks")
def rate_banks():
    """GET /api/rates/banks — lợi suất tài sản sinh lời, chi phí vốn, NIM từng ngân hàng ở quý mới nhất (báo cáo tài chính,
    Vietnam Bank Reports), kèm thay đổi so với quý trước. Xem rates.bank_yields. Nguồn lỗi -> 502."""
    from ..services import rates as rt

    return jsonify(**rt.bank_yields(current_app.extensions["bankreports"].raw()))


@bp.get("/rates/stream")
def rate_stream():
    """GET /api/rates/stream?keys=vn-tai-cap-von,fed — Server-Sent Events, số lãi suất realtime (websocket báo giá
    TradingView, một kết nối cho cả app).

    Sự kiện `status`: {state: idle|connecting|connected|error, error}. Sự kiện `rate`: một dòng danh sách {key, value,
    change_bp, time (unix giây của số cuối, số vĩ mô là null), session} mỗi khi số đổi; mở luồng thì gửi ngay số đã có.
    Sự kiện `line` (chỉ các khóa trong `keys`: những đường đang vẽ, tối đa 1 + MAX_COMPARE): {key, point {time, value},
    stats} như /api/rates/history sau khi ghép số realtime. Khóa không có số realtime (số NHNN, HNX qua Dữ Liệu Kinh Tế)
    được nhận nhưng không có sự kiện `line`. Khóa lạ -> 400.
    """
    from ..services import rates as rt

    keys = list(dict.fromkeys(k.strip() for k in (request.args.get("keys") or "").split(",") if k.strip()))
    if len(keys) > 1 + rt.MAX_COMPARE:
        raise ValueError(f"Tối đa {1 + rt.MAX_COMPARE} đường mỗi lần")
    charted = {rt.get(k).ticker for k in keys} - {None}
    by_ticker = {it.ticker: it for it in rt.ITEMS if it.ticker}
    feed = current_app.extensions["rate_quotes"]
    client = tv()
    sub = feed.subscribe()

    def event(ticker):
        quote = feed.quote(ticker)
        item = by_ticker.get(ticker)
        if quote is None or item is None:
            return ""
        out = _sse("rate", rt.live_row(item, quote))
        if ticker in charted:
            try:  # lịch sử thường đã nằm trong bộ nhớ (trang vừa tải); lỗi thì vẫn gửi dòng danh sách
                out += _sse("line", rt.line(item, client.daily_history(ticker), quote))
            except TradingViewError as exc:
                log.warning("Lãi suất realtime: không lấy được lịch sử %s: %s", ticker, exc)
        return out

    def events():
        try:
            yield "retry: 3000\n\n"
            last_status = feed.status()
            yield _sse("status", last_status)
            for ticker in feed.tickers:  # số đã có trong bộ nhớ: gửi ngay
                yield event(ticker)
            while True:
                dirty, status_changed = sub.wait(SSE_KEEPALIVE)
                if status_changed and feed.status() != last_status:
                    last_status = feed.status()
                    yield _sse("status", last_status)
                for ticker in dirty:
                    yield event(ticker)
                if not dirty and not status_changed:
                    yield ": keep-alive\n\n"
        finally:
            feed.unsubscribe(sub)

    resp = Response(events(), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Accel-Buffering"] = "no"
    resp.call_on_close(lambda: feed.unsubscribe(sub))  # trình duyệt đóng trước khi generator kịp chạy
    return resp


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
    if data is None and ticker.split(":", 1)[0] in current_app.config["HISTORY_EXCHANGES"]:
        return home_service().stock_info(ticker)  # TradingView không có mã: kho + VNDirect, `fallback` ghi rõ
    if isinstance(data, dict):
        data.setdefault("ticker", ticker.upper())
        if ix is not None:  # chỉ số không có nhóm ngành trong bảng symbols; TradingView ghi tên tiếng Anh ("VNMidcap Index")
            data["description"] = market_index.description(ix)
        else:
            _attach_groups([data])
    return data


# ---------- Tin tức (services/news.py) ----------
def news_service():
    return current_app.extensions["news"]


@bp.get("/news")
def news_board():
    """GET /api/news?group=Ngân hàng&source=CafeF&q=lãi suất&symbol=FPT&offset=10&limit=10 — tin tổng hợp các báo (trang
    /tin-tuc).

    Bài đăng lại ở nhiều báo chỉ có một dòng, các báo khác ở `also`. group: nhóm ngành (tên như trang Nhóm ngành), source:
    tên báo, q: chữ trong tiêu đề hoặc tóm tắt (không dấu cũng được), symbol: mã cổ phiếu (FPT hoặc HOSE:FPT; khi có thì
    lấy tin theo mã của CafeF, VNDirect và bài báo nhắc mã, source được chọn thêm nguồn của VNDirect như HOSE, UBCKNN).
    Trả {items, total (số tin sau mọi bộ lọc), all (số tin khi chưa lọc nhóm), next (offset trang sau hoặc null), groups:
    [{name, count}] (số tin mỗi nhóm sau khi lọc báo và chữ), sources: trạng thái từng nguồn, fetched_at}.
    """
    from ..services import news

    group = request.args.get("group", "").strip()
    source = request.args.get("source", "").strip()
    symbol = request.args.get("symbol", "").strip().upper().rpartition(":")[2]  # "HOSE:FPT" cũng được
    if symbol and not NEWS_SYMBOL.fullmatch(symbol):
        raise ValueError(f"Mã {symbol!r} không hợp lệ: 3 ký tự chữ, số như FPT, HPG")
    if group and group not in news.NEWS_GROUPS:
        raise ValueError(f"Không có nhóm ngành {group!r}")
    if source and source not in news.SOURCES + news.FILING_SOURCES:
        raise ValueError(f"Không có nguồn tin {source!r} (có: {', '.join(news.SOURCES)})")
    if source in news.FILING_SOURCES and not symbol:
        raise ValueError(f"Nguồn {source} chỉ có khi lọc theo mã cổ phiếu")
    q = request.args.get("q", "").strip()[:MAX_NEWS_QUERY]
    offset = _int_arg("offset", 0, 0, MAX_NEWS_OFFSET)
    limit = _int_arg("limit", news.PAGE_SIZE, 1, news.MAX_PAGE)
    kwargs = dict(group=group or None, source=source or None, q=q, offset=offset, limit=limit)
    if symbol:
        kwargs["symbol"] = symbol
    return jsonify(news_service().board(**kwargs))


@bp.get("/news/symbol/<ticker>")
def news_symbol(ticker):
    """GET /api/news/symbol/HOSE:FPT — mục Tin tức của trang biểu đồ.

    scope "company" (cổ phiếu, chứng chỉ quỹ): tin doanh nghiệp CafeF, tin gắn mã VNDirect (công bố thông tin kèm file,
    quyền cổ đông, báo cáo phân tích) và bài báo nhắc mã; mỗi nguồn đọc được không ở `sources`. scope "group" (mã chỉ số ngành
    NGANH:BDS_TM): tin của nhóm ngành đó. scope "market" (chỉ số thị trường): tin mới nhất của các báo.
    """
    from ..services import news

    ticker = _valid_ticker(ticker)
    exchange, _, code = ticker.partition(":")
    svc = news_service()
    if exchange == sector_index.EXCHANGE:
        name = sector_index.SECTORS.get(code)
        if not name:
            raise ValueError(f"Không có nhóm ngành {code}")
        return jsonify(ticker=ticker, scope="group", group=name, **svc.board(group=name, limit=news.COMPANY_MAX))
    if exchange not in current_app.config["HISTORY_EXCHANGES"]:
        raise ValueError("Tin tức chỉ có cho mã sàn HOSE, HNX, UPCOM")
    if ticker in market_index.TICKERS:
        return jsonify(ticker=ticker, scope="market", **svc.board(limit=news.COMPANY_MAX))
    return jsonify(ticker=ticker, scope="company", **svc.company(code))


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
    type=stock: người gọi biết chắc là cổ phiếu, khỏi hỏi TradingView loại mã (mã chỉ số trong danh sách cũng không hỏi).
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

    # Cần loại mã: chỉ số có đơn vị giá khác và không có cổ tức/chia tách để điều chỉnh. type=stock: người gọi biết chắc là
    # cổ phiếu (ảnh bản tin lấy mã từ bản đồ thị trường), khỏi hỏi TradingView: mỗi lần xuất ảnh hỏi 50 mã, sáng 28/12/2026
    # TradingView chặn 403 làm thiếu 17/50 mã. TradingView tra không ra (mã mới niêm yết TradingView chưa thêm) thì lấy loại
    # mã trong kho: nến vẫn từ DNSE / VNDirect như mọi mã.
    from ..services import store

    known = request.args.get("type")
    if known not in (None, "stock"):
        raise ValueError("type chỉ nhận stock")
    info = {"type": "stock"} if known else tv().symbol(ticker) or store.listing(ticker)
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


@bp.get("/forecast/ai/<ticker>")
def forecast_ai(ticker):
    """GET /api/forecast/ai/HOSE:HPG[?adjust=1|0] — đường Dự đoán AI (đường tím của Ichimoku dự phóng), khung Ngày.

    Nến lấy qua chính route /api/history (khung D, cùng tham số adjust) để trùng bộ nến biểu đồ đang vẽ, kể cả nguồn lùi
    dự phòng; phép tính ở services/ai_forecast.py (cùng code trang backtest). Ít hơn ai_forecast.MIN_BARS phiên thì 503.
    """
    ticker = _valid_ticker(ticker)
    if request.args.get("resolution", "D") != "D":
        raise ValueError("Dự đoán AI chỉ có khung Ngày")
    resp = current_app.make_response(history(ticker))
    if resp.status_code != 200:
        return resp
    data = resp.get_json()
    key = f"{ticker}|{int(bool(data.get('adjusted')))}"
    try:
        out = current_app.extensions["ai_forecast"].forecast(key, data["candles"])
    except NotEnoughData as exc:
        return jsonify(error=str(exc)), 503
    return jsonify(ticker=ticker, adjusted=data.get("adjusted"), source=data.get("source"), **out)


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


@bp.get("/panel/financials/<ticker>")
def panel_financials(ticker):
    """GET /api/panel/financials/HOSE:PNJ?period=quarter|year — tab Tài chính của thanh Thông tin: 5 quý (hoặc 5 năm) gần nhất
    của kết quả kinh doanh, cân đối kế toán, lưu chuyển tiền tệ (BCTC VNDirect, đồng), chỉ số tự tính, F-Score, điểm 5 trục và
    lưới lọc 3 khung thời gian (services/financials.py). Mã chưa có BCTC (ETF, chứng quyền) trả 404."""
    ticker, _, _ = _panel_stock(ticker)
    period = request.args.get("period", "quarter")
    if period not in ("quarter", "year"):
        raise ValueError("period chỉ nhận quarter hoặc year")
    try:
        return jsonify(current_app.extensions["financials"].panel(ticker, annual=period == "year"))
    except LookupError as exc:
        return jsonify(error=str(exc)), 404


@bp.get("/report/company/<ticker>")
def company_report(ticker):
    """GET /api/report/company/HOSE:PNJ — báo cáo phân tích cơ bản dạng slide (PDF 1280×720, tải về máy), số tự tính từ BCTC
    VNDirect và kho giá (services/company_report.py), in PDF bằng Chrome/Edge chạy ẩn (services/pdf_render.py).
    ?format=html trả bản HTML (mở bằng trình duyệt rồi in ra PDF). Máy không có Chrome/Edge: 503 kèm lời báo."""
    from ..services import company_report as report_svc
    from ..services import pdf_render

    ticker, _, _ = _panel_stock(ticker)
    try:
        data = current_app.extensions["financials"].report(ticker)
    except LookupError as exc:
        return jsonify(error=str(exc)), 404
    html = report_svc.render(data)
    name = report_svc.file_name(data)
    if request.args.get("format") == "html":
        return Response(html, mimetype="text/html", headers={"Content-Disposition": f'attachment; filename="{name}.html"'})
    try:
        pdf = pdf_render.html_to_pdf(html, current_app.config.get("BROWSER_PATH") or None)
    except pdf_render.PdfError as exc:
        return jsonify(error=str(exc), html=f"/api/report/company/{ticker}?format=html"), 503
    return Response(pdf, mimetype="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})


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


def _filter_run(spec, live, symbols=None):
    """Chạy bộ lọc; kho nến trống thì 503 thay vì 500. symbols: chỉ xét các mã này và trả đủ kết quả từng mã ở `tracked`."""
    from ..services import filters

    try:
        if symbols is None:
            return jsonify(filters.run(spec, live=live))
        return jsonify(filters.run(spec, live=live, only=symbols, track=symbols))
    except LookupError as exc:
        return jsonify(error=str(exc)), 503


MAX_FILTER_SYMBOLS = 500  # trang Quản lý danh mục gửi mọi mã trong danh mục khách


def _filter_symbols(raw):
    """["HOSE:FPT", "vnm"] -> ["FPT", "VNM"] (dạng mã của kho nến); sai thì ValueError."""
    if not isinstance(raw, list) or len(raw) > MAX_FILTER_SYMBOLS or not all(isinstance(x, str) for x in raw):
        raise ValueError(f"symbols phải là danh sách tối đa {MAX_FILTER_SYMBOLS} mã")
    out = []
    for x in raw:
        sym = x.strip().upper().split(":")[-1]
        if not re.fullmatch(r"[A-Z0-9]{1,20}", sym):
            raise ValueError(f"Mã không hợp lệ: {x!r}")
        out.append(sym)
    return sorted(set(out))


def saved_filters_svc():
    """Bộ lọc đã lưu của người đang dùng: admin (và lúc tắt đăng nhập) dùng bản chung, client dùng bản riêng của mình."""
    if guard.is_admin():
        return current_app.extensions["saved_filters"]
    return current_app.extensions["saved_filters_users"].get(guard.owner_id())


def check_ai_quota():
    """Hết hạn mức token AI hôm nay thì QuotaError (429). Tắt đăng nhập: không giới hạn như trước."""
    user = guard.current_user()
    if user is not None:
        ai_quota.check(user, current_app.config["AI_TOKEN_LIMIT"])


@bp.get("/filters/saved")
def saved_filters_list():
    """GET /api/filters/saved — bộ lọc đã lưu theo thứ tự: {items: [{id, no, name, spec, text, count, created, updated, uses}],
    uses: {signals, portfolio} (id bộ lọc đang dùng cho từng chức năng hoặc null), max, functions}."""
    return jsonify(saved_filters_svc().overview())


@bp.post("/filters/saved")
def saved_filters_create():
    """POST /api/filters/saved  {"name": "Ngân hàng vượt mây", "spec": {"conditions": [...], "logic": "all", ...}} — lưu thành
    bộ lọc mới ở cuối danh sách; không gửi tên thì đặt "Bộ lọc N". Trả bộ lọc vừa lưu và danh sách mới."""
    body = _json_body()
    item = saved_filters_svc().create(body.get("spec"), body.get("name"))
    return jsonify(item=item, **saved_filters_svc().overview()), 201


@bp.put("/filters/saved/<int:fid>")
def saved_filters_update(fid):
    """PUT /api/filters/saved/3  {"name": "..."} đổi tên, {"spec": {...}} ghi đè điều kiện, gửi cả hai cũng được."""
    body = _json_body()
    if "name" not in body and "spec" not in body:
        raise ValueError("Gửi name và/hoặc spec")
    item = saved_filters_svc().update(fid, name=body.get("name"), spec=body.get("spec"))
    return jsonify(item=item, **saved_filters_svc().overview())


@bp.delete("/filters/saved/<int:fid>")
def saved_filters_delete(fid):
    """DELETE /api/filters/saved/3 — xóa; chức năng đang dùng bộ lọc này thì thôi dùng."""
    saved_filters_svc().delete(fid)
    return jsonify(saved_filters_svc().overview())


@bp.put("/filters/saved/order")
def saved_filters_order():
    """PUT /api/filters/saved/order  {"ids": [3, 1, 2]} — đặt lại số thứ tự (phải đủ mọi bộ lọc)."""
    saved_filters_svc().reorder(_json_body().get("ids"))
    return jsonify(saved_filters_svc().overview())


@bp.put("/filters/saved/uses")
def saved_filters_uses():
    """PUT /api/filters/saved/uses  {"signals": 3} hoặc {"portfolio": null} — chọn bộ lọc dùng cho trang Tín hiệu (lọc thêm ứng
    viên điểm mua) hoặc trang Quản lý danh mục (đánh dấu mã đạt / không đạt)."""
    saved_filters_svc().set_uses(_json_body())
    return jsonify(saved_filters_svc().overview())


@bp.get("/filter")
def filter_screen():
    """GET /api/filter?type=price_cross_sma&period=5&direction=up — dạng cũ (một điều kiện giá cắt SMA), giữ cho link cũ.

    Chạy bằng engine mới với tiêu chí price_cross_ma (SMA, trong 1 phiên). Lọc nhiều điều kiện: POST /api/filter/run."""
    ftype = request.args.get("type", "price_cross_sma")
    if ftype != "price_cross_sma":
        raise ValueError(f"Loại bộ lọc chưa hỗ trợ: {ftype} (dùng POST /api/filter/run)")
    period = _int_arg("period", 5, 2, 200)
    direction = request.args.get("direction", "up")
    if direction not in ("up", "down"):
        raise ValueError("direction phải là 'up' hoặc 'down'")
    spec = {"conditions": [{"id": "price_cross_ma", "params": {"kind": "SMA", "n": period, "direction": direction, "within": 1}}]}
    return _filter_run(spec, live=False)


@bp.get("/filter/catalog")
def filter_catalog():
    """GET /api/filter/catalog — danh mục tiêu chí (ba nhóm Kỹ thuật, Cơ bản, Dòng tiền), bộ lọc mẫu, sàn, nhóm ngành.

    Mỗi tiêu chí: id, group, section, label, desc, unit, needs (fundamental | live | null), params [{key, label, type
    (int | float | choice), default, min, max, step, options, optional}]. Đủ để giao diện (hoặc trợ lý AI) dựng điều kiện."""
    from ..services import filters
    from ..services.filter_criteria import public_catalog
    from ..services.groups import GROUP_NAMES

    return jsonify(**public_catalog(), exchanges=list(filters.EXCHANGES), sectors=GROUP_NAMES,
                   limits={"conditions": filters.MAX_CONDITIONS, "results": filters.MAX_LIMIT})


@bp.post("/filter/run")
def filter_run():
    """POST /api/filter/run  {"conditions": [{"id": "rsi_range", "params": {"min": 50, "max": 70}}], "logic": "all",
    "exchanges": ["HOSE"], "groups": ["Ngân hàng"], "limit": 200, "live": "auto"}  hoặc  {"preset": "breakout_volume"}

    hoặc  {"saved": 3, "symbols": ["FPT", "HOSE:VNM"]}

    logic: all (thỏa tất cả) | any (ít nhất một) | min (ít nhất min_match); điều kiện có "required": true thì luôn phải đạt.
    live: auto (giá trong phiên VPS khi đang giờ giao dịch), true, false (chỉ nến cuối ngày của kho).
    saved: chạy bộ lọc đã lưu số đó (/api/filters/saved). symbols: chỉ xét các mã này (tối đa 500), `tracked` có kết quả từng mã
    kể cả mã không đạt (trang Quản lý danh mục đánh dấu mã trong danh mục).
    Trả mã đạt sắp theo điểm (số điều kiện đạt) rồi GTGD TB20; giá theo đồng, xem filters.run."""
    body = _json_body()
    live = body.pop("live", "auto")
    if live not in ("auto", True, False):
        raise ValueError("live phải là auto, true hoặc false")
    symbols = _filter_symbols(body.pop("symbols")) if body.get("symbols") is not None else None
    if body.get("saved") is not None:
        fid = body.pop("saved")
        if isinstance(fid, bool) or not isinstance(fid, int):
            raise ValueError("saved phải là số của bộ lọc đã lưu")
        item = saved_filters_svc().get(fid)
        body = {**item["spec"], "name": f"{item['no']}. {item['name']}", **({"limit": body["limit"]} if "limit" in body else {})}
    return _filter_run(body, live, symbols)


@bp.get("/filter/symbol/<path:ticker>")
def filter_symbol(ticker):
    """GET /api/filter/symbol/HOSE:FPT — một mã đang đạt những bộ lọc mẫu nào (mục Tín hiệu của thanh bên phải trang biểu đồ).

    tested: bốn bộ đã backtest, cả khi chưa đạt: {id, name, passed, met, checks: [{ok, text}], backtest}. others: mẫu khác đang đạt.
    basis: số liệu của phiên nào. Dùng nến cuối ngày của kho, không hỏi giá VPS."""
    from ..services import filters

    return jsonify(filters.symbol_presets(_filter_symbols([_valid_ticker(ticker)])[0]))


def signals_svc():
    return current_app.extensions["signals"]


def _signals_call(fn, *args):
    """Lỗi riêng của trang Tín hiệu -> mã HTTP: chưa có bảng 503."""
    from ..services.signals import SignalError

    try:
        return fn(*args)
    except SignalError as exc:
        return jsonify(error=str(exc)), 503
    except LookupError as exc:
        return jsonify(error=str(exc)), 503


@bp.get("/signals")
def signals_overview():
    """GET /api/signals — trang Tín hiệu (luôn tự động, không có cấu hình): luật (rules), các mục đang theo dõi và 20 mục gần nhất
    đã loại (chốt lời hoàn toàn hoặc chấm dứt), lần quét gần nhất, lần xem giá realtime gần nhất (state.live_check).

    entries: id, ticker, kind (buy | add), status (active | target = chốt lời hoàn toàn | removed = chấm dứt), price (giá vào),
    support, resistance, stop (cắt lỗ giá vào − 4%), target, target_auto, last_price (giá lúc quét / giá đóng), now_price (đang
    theo dõi: như last_price; đã đóng: giá đóng cửa mới nhất trong kho) (đồng), atr, target_src, target_manual, half_price (đã bán
    1/2 ở giá này, đồng), half_at, change (% so với giá vào, dương là lời; đã bán 1/2 thì trên giá bình quân hai nửa), note,
    exit_rule (cách thoát), signaled_at, removed_at (ISO UTC), history ([{at, kind, text}] lịch sử thay đổi, cũ -> mới).
    Trình duyệt hỏi mỗi phút để báo."""
    return _signals_call(lambda: jsonify(signals_svc().overview()))


@bp.delete("/signals/<int:entry_id>")
def signals_remove(entry_id):
    """DELETE /api/signals/12 — xóa một mục khỏi danh sách tín hiệu."""
    return _signals_call(lambda: (signals_svc().remove(entry_id), jsonify(signals_svc().overview()))[1])


@bp.put("/signals/<int:entry_id>/note")
def signals_note(entry_id):
    """PUT /api/signals/12/note  {"note": "..."} — người dùng tự sửa ghi chú của một mục (tối đa 255 ký tự, rỗng = xóa)."""
    note = _json_body().get("note", "")
    return _signals_call(lambda: (signals_svc().set_note(entry_id, note), jsonify(signals_svc().overview()))[1])


@bp.put("/signals/<int:entry_id>/target")
def signals_target(entry_id):
    """PUT /api/signals/12/target  {"target": 31500} — người dùng sửa tay mục tiêu (đồng) của mục đang theo dõi;
    {"target": null} trả về mục tiêu tự tính."""
    target = _json_body().get("target")
    return _signals_call(lambda: (signals_svc().set_target(entry_id, target), jsonify(signals_svc().overview()))[1])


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
        weight=request.args.get("weight", "cap"),
        focus=(request.args.get("focus") or "").strip().upper()[:20] or None,
    )


@bp.get("/rrg/members")
def rrg_members():
    """GET /api/rrg/members: mã đang có trên RRG kèm nhóm ngành, cho ô tra cứu của trang."""
    return jsonify({"items": current_app.extensions["rrg"].members()})


@bp.get("/rrg")
def rrg():
    """GET /api/rrg?group=sector|stock[&sector=Banks,Securities]&tf=30|H|D|W&window=14&tail=10&limit=20

    RRG so với VNINDEX. group=sector: các nhóm ngành; group=stock: cổ phiếu (vốn hóa lớn nhất,
    tối đa `limit` mỗi ngành; từ 4 ngành trở lên thì bớt còn ~3 x limit / số ngành) của một hoặc
    nhiều nhóm ngành. weight=cap|value: gia quyền chỉ số ngành theo vốn hóa hay giá trị khớp; focus=FPT: luôn
    trả mã này. Mỗi item có `sector` (khóa nhóm ngành) để tô màu theo ngành. Điểm cuối dùng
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
        owner=guard.owner_id(),
    ))


@bp.post("/assistant/chats")
def assistant_new_chat():
    """POST /api/assistant/chats {ticker, model, view, content?} — chat mới kèm ngữ cảnh, gửi ngay câu hỏi đầu.

    content: câu người dùng tự gõ (chat tự do); bỏ trống trường này thì câu hỏi đầu là "Phân tích FPT khung Ngày".
    view: số liệu ô biểu đồ đang xem (xem clean_view). Trả chat (kèm `context` đã gửi) và hai tin: câu hỏi, câu trả lời
    đang chạy (status running). Theo dõi câu trả lời qua /api/assistant/messages/<id>/stream. 503: chưa có khóa, đang bận.
    """
    from ..services.assistant import clean_question, clean_view

    body = _json_body()
    ticker = _valid_ticker(str(body.get("ticker") or ""))
    view = clean_view(body.get("view"))
    content = body.get("content")
    question = None if content is None else clean_question(content if isinstance(content, str) else "")
    model = body.get("model")
    svc = assistant()
    svc.pick_model(model)  # báo thiếu khóa, model sai, câu hỏi trống trước khi hỏi TradingView
    check_ai_quota()
    info, note = _assistant_info(ticker)
    market, market_note = _assistant_market(ticker, view)
    return jsonify(svc.start_chat(ticker, view, info=info, info_note=note, model_id=model,
                                  market=market, market_note=market_note, question=question, owner=guard.owner_id())), 201


@bp.get("/assistant/chats/<int:chat_id>")
def assistant_chat(chat_id):
    """GET /api/assistant/chats/12 — một chat với ngữ cảnh và mọi tin (tin đang chạy có phần chữ đã viết)."""
    data = assistant().chat(chat_id, owner=guard.owner_id())
    return jsonify(data) if data else (jsonify(error=f"Không có chat {chat_id}"), 404)


@bp.post("/assistant/chats/<int:chat_id>/messages")
def assistant_ask(chat_id):
    """POST /api/assistant/chats/12/messages {content, model} — hỏi tiếp trong chat, dùng lại ngữ cảnh của chat."""
    body = _json_body()
    check_ai_quota()
    data = assistant().ask(chat_id, body.get("content") if isinstance(body.get("content"), str) else "", body.get("model"),
                           owner=guard.owner_id())
    return (jsonify(data), 201) if data else (jsonify(error=f"Không có chat {chat_id}"), 404)


@bp.get("/assistant/messages/<int:message_id>")
def assistant_message(message_id):
    """GET /api/assistant/messages/34 — trạng thái một tin (running/done/error), kèm ticker, title của chat."""
    data = assistant().message(message_id, owner=guard.owner_id())
    return jsonify(data) if data else (jsonify(error=f"Không có tin {message_id}"), 404)


@bp.get("/assistant/messages/<int:message_id>/stream")
def assistant_stream(message_id):
    """GET /api/assistant/messages/34/stream — Server-Sent Events, chữ của câu trả lời ngay khi mô hình viết ra.

    Sự kiện `snapshot` {text}: toàn bộ chữ đã có (mở lại luồng giữa chừng thì thay hẳn, không nối); `delta` {text}: phần
    mới; `end`: tin cuối cùng (như /api/assistant/messages/<id>), sau đó trang phải tự đóng luồng. Tin đã xong từ trước
    thì gửi `end` ngay. Chỉ tin của trang biểu đồ; ô Trợ lý danh mục dùng /api/portfolio/ai/messages/<id>/stream (qua đăng nhập).
    """
    return assistant_sse(message_id)


def assistant_sse(message_id, prefix=None):
    """Luồng SSE của một tin. prefix: loại chat (assistant.KINDS) được phép đọc, None = chỉ chat trang biểu đồ."""
    svc = assistant()
    msg = svc.message(message_id, prefix=prefix, owner=guard.owner_id())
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
