"""Hai tab của trang Nhóm ngành (người dùng yêu cầu 31/12/2026): "Phân nhóm" xếp cột như bảng điện sstock.vn, "Biểu đồ nhỏ".

Phân nhóm (board): mỗi ngành một thẻ, đầu thẻ có % của chỉ số ngành và dãy sức mạnh 5 phiên; mỗi mã một dòng SM, giá, %, khối lượng.
- Sức mạnh (SM, 0–100) là thứ hạng, không phải điểm tốt xấu: trung bình hai thứ hạng lợi suất 20 phiên và 60 phiên của mã so với
  mọi mã trong kho, rồi xếp hạng lại; 90 = mạnh hơn 90% số mã. Ngành thì so chỉ số ngành với nhau. sstock.vn không công bố công
  thức nên số không trùng của họ. Tính trên nến ngày đã đóng cửa, không gồm phiên đang chạy.
- Giá, %, khối lượng lấy từ bảng giá phiên VNDirect dùng chung với trang chủ (giữ 30 giây); nguồn lỗi thì lùi về phiên cuối của kho và
  `live` = False.

Biểu đồ nhỏ (charts): điểm hiện tại, điểm và % thay đổi so với phiên gần nhất, đường nhỏ theo SPANS.
- Điểm trong phiên của chỉ số ngành = điểm đóng cửa phiên trước × bình quân mức tăng giảm của các mã, đúng tỉ trọng mà
  sector_index.composite_candles đang giữ trong tháng (weights_before). Kho nạp xong nến ngày thì dùng lại điểm trong kho.
- Đường trong ngày dựng từ nến 5 phút, đường 1 tuần từ nến giờ của tối đa PATH_MEMBERS mã nặng nhất mỗi ngành (đủ mọi mã thì phải
  gọi hơn 600 mã): vì vậy các điểm giữa đường là gần đúng, điểm đóng cửa mỗi phiên và điểm cuối là số đúng.
"""

import logging
import threading
import time
from bisect import bisect_left, bisect_right
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import select

from .. import db
from ..models import Candle, Fundamental, Sector, SectorCandle, Symbol
from . import market_index, store
from .cache import Refresher
from .groups import OTHER_GROUP, group_change, order_key
from .history import HistoryError
from .sector_index import CORE, SECTORS, capped_weights, recipe_of, ticker_of

log = logging.getLogger(__name__)

TAIL_DAYS = 110  # ngày lịch: đủ 60 phiên lợi suất cộng 5 phiên nhìn lại, kể cả dịp Tết
SHORT, LONG = 20, 60  # phiên: hai lợi suất của điểm sức mạnh
TRAIL = 5  # số phiên trong dãy sức mạnh của ngành, như sstock.vn
VALUE_SESSIONS = 20  # phiên: giá trị khớp bình quân, để ẩn mã gần như không giao dịch
BASE_TTL = 600  # giây: phần chỉ đổi khi nạp kho

SPANS = {"2h": "2,5 giờ", "1d": "1 ngày", "1w": "1 tuần", "1m": "1 tháng"}
BARS_2H = 30  # nến 5 phút = 2,5 giờ giao dịch (đúng một buổi sáng 9:00–11:30)
WEEK, MONTH = 5, 22  # phiên
PATH_MEMBERS = 12  # mã nặng nhất mỗi ngành để dựng đường trong phiên
MINUTE_TTL = 240  # giây: nến 5 phút của cả rổ (~350 lần gọi VNDirect), chỉ gọi khi có người mở khung trong ngày
FETCH_WORKERS = 12  # như nến giờ của RRG
DAY = 86400

INDEXES = ("HOSE:VNINDEX", "HOSE:VN30", "HOSE:VNMIDCAP", "HOSE:VNSMALLCAP", "UPCOM:UPCOMINDEX")


# ---------- Phần thuần ----------
def ranks(values):
    """{khóa: thứ hạng 0–100} theo giá trị tăng dần (100 = lớn nhất); bằng nhau thì cùng hạng. Một mục thì 50."""
    if len(values) < 2:
        return {k: 50.0 for k in values}
    order = sorted(values.values())
    n = len(order) - 1
    return {k: (bisect_left(order, v) + bisect_right(order, v) - 1) / 2 / n * 100 for k, v in values.items()}


def strength(series, back=0):
    """{khóa: SM 0–100} từ {khóa: [giá đóng cửa cũ -> mới]}, tính tại phiên cách phiên cuối `back` phiên. Thiếu phiên thì không có khóa."""
    short, long = {}, {}
    for key, closes in series.items():
        end = len(closes) - 1 - back
        if end < LONG or not closes[end - SHORT] or not closes[end - LONG]:
            continue
        short[key] = closes[end] / closes[end - SHORT]
        long[key] = closes[end] / closes[end - LONG]
    a, b = ranks(short), ranks(long)
    return {k: round(v) for k, v in ranks({k: a[k] + b[k] for k in a}).items()}


def _before(series, day):
    """(thời điểm, giá) của phiên cuối cùng trước `day` trong (times, closes); None nếu không có."""
    times, closes = series
    i = bisect_left(times, day) - 1
    return (times[i], closes[i]) if i >= 0 else None


def weights_before(closes, day, shares=None):
    """{mã: tỉ trọng, tổng 1} mà chỉ số ngành đang giữ khi bước vào phiên `day` (unix giây 00:00 UTC): chia theo phiên cuối tháng
    trước như composite_candles rồi trôi theo giá tới phiên liền trước. closes: {mã: (times, closes)}; shares None = chia đều."""
    g = time.gmtime(day)
    month_start = day - (g.tm_mday - 1) * DAY
    base, now = {}, {}
    for sym, series in closes.items():
        old, last = _before(series, month_start), _before(series, day)
        if old and last and old[1] > 0 and last[1] > 0 and (shares is None or shares.get(sym)):
            base[sym], now[sym] = old[1], last[1]
    parts = {s: 1 / len(base) for s in base} if shares is None else capped_weights({s: shares[s] * c for s, c in base.items()})
    hold = {s: w * now[s] / base[s] for s, w in parts.items()}
    total = sum(hold.values())
    return {s: v / total for s, v in hold.items()} if total > 0 else {}


def path(level, weights, refs, bars):
    """Đường điểm trong một phiên: [(thời điểm, điểm)]. level: điểm đóng cửa phiên trước; refs: {mã: giá phiên trước}; bars:
    {mã: {thời điểm: giá}}. Mã chưa khớp ở mốc nào thì giữ giá gần nhất trước đó."""
    use = {s: w for s, w in weights.items() if refs.get(s) and bars.get(s)}
    total = sum(use.values())
    if not total or not level:
        return []
    last = {s: 1.0 for s in use}
    out = []
    for t in sorted({t for s in use for t in bars[s]}):
        for s in use:
            c = bars[s].get(t)
            if c:
                last[s] = c / refs[s]
        out.append((t, round(level * sum(w * last[s] for s, w in use.items()) / total, 2)))
    return out


def _tile(kind, name, ticker, value, ref, points):
    """Một ô biểu đồ nhỏ. ref: điểm đóng cửa phiên trước (mốc của điểm và % thay đổi)."""
    change = round(value - ref, 2) if value is not None and ref else None
    return {"kind": kind, "name": name, "ticker": ticker, "value": value, "ref": ref, "change": change,
            "pct": round((value / ref - 1) * 100, 2) if change is not None else None, "points": points}


def _day(iso):
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp())


# ---------- Service ----------
class SectorBoard:
    """home: giá phiên (session_stocks); rrg: nến giờ đang giữ sẵn của trang RRG; history: nến 5 phút VNDirect."""

    def __init__(self, history, home, rrg):
        self._history, self._home, self._rrg = history, home, rrg
        self._lock = threading.Lock()
        self._kept = None  # (hết hạn, dữ liệu nền)
        self._minutes = {}  # mã -> (hết hạn, ngày, {thời điểm: giá})
        self._refresh = Refresher("sector-board")

    # ----- dữ liệu nền -----
    def _base(self):
        kept = self._kept
        if kept and kept[0] > time.monotonic():
            return kept[1]
        if kept:
            self._refresh.run("base", self._load)
            return self._kept[1]
        with self._lock:  # nhiều người mở trang cùng lúc lần đầu: chỉ một người đọc kho
            return self._kept[1] if self._kept else self._load()

    def _load(self):
        last, rows = store.candle_tails(TAIL_DAYS, Candle.time, Candle.close, Candle.volume)
        closes, value, volume = {}, {}, {}
        for sym, t, c, v in rows:
            times, cs = closes.setdefault(sym, ([], []))
            times.append(t)
            cs.append(c)
            value.setdefault(sym, []).append(c * (v or 0))
            volume[sym] = v
        stocks = [r._asdict() for r in db.session.execute(
            select(Symbol.ticker, Symbol.symbol, Symbol.name, Symbol.type, Symbol.group_name, Fundamental.market_cap)
            .outerjoin(Fundamental, Fundamental.ticker == Symbol.ticker).where(Symbol.active.is_(True))
        )]
        since = (last or 0) - TAIL_DAYS * DAY
        index = {}
        for code, t, c in db.session.execute(
            select(SectorCandle.code, SectorCandle.time, SectorCandle.close).where(SectorCandle.time >= since)
            .order_by(SectorCandle.code, SectorCandle.time)
        ):
            times, cs = index.setdefault(code, ([], []))
            times.append(t)
            cs.append(c)
        members = {code: text.split() for code, text in db.session.execute(select(Sector.code, Sector.members))}
        caps = {s["symbol"]: s["market_cap"] for s in stocks}
        shares = {s: cap / closes[s][1][-1] for s, cap in caps.items() if cap and s in closes and closes[s][1][-1]}
        lines = {code: cs for code, (_, cs) in index.items()}
        data = {
            "last": last, "closes": closes, "stocks": stocks, "index": index, "members": members, "shares": shares, "volume": volume,
            "value": {s: sum(v[-VALUE_SESSIONS:]) / len(v[-VALUE_SESSIONS:]) for s, v in value.items()},
            "strength": strength({s: cs for s, (ts, cs) in closes.items() if ts[-1] == last}),
            "trail": [strength(lines, back) for back in range(TRAIL - 1, -1, -1)],
        }
        self._kept = (time.monotonic() + BASE_TTL, data)
        return data

    def strength_now(self):
        """{mã: SM 0–100} cho trang khác dùng, không bắt chờ: chưa đọc kho lần nào thì đọc ngầm và trả {} (lần gọi sau có số)."""
        if self._kept is None:
            self._refresh.run("base", self._base)
        return self._base()["strength"] if self._kept else {}

    def _quotes(self):
        """(ngày của phiên, {mã: dòng giá}); (None, {}) khi VNDirect lỗi: trang vẫn hiện bằng số trong kho."""
        try:
            iso, stocks = self._home.session_stocks()
        except HistoryError:
            log.warning("Nhóm ngành: chưa có giá phiên, dùng nến trong kho", exc_info=True)
            return None, {}
        return _day(iso), {s["symbol"]: s for s in stocks}

    def _weights(self, base, code, day):
        closes = {s: base["closes"][s] for s in base["members"].get(code, ()) if s in base["closes"]}
        return weights_before(closes, day, None if recipe_of(code) == CORE else base["shares"])

    def _level(self, base, code, day, quotes):
        """(điểm hiện tại, điểm phiên trước) của chỉ số ngành; (None, None) nếu ngành chưa có bản lưu."""
        times, cs = base["index"].get(code, ((), ()))
        if not cs:
            return None, None
        if not day or day <= times[-1]:  # kho đã có nến của phiên này: dùng đúng số trên biểu đồ
            return cs[-1], cs[-2] if len(cs) > 1 else None
        weights = {s: w for s, w in self._weights(base, code, day).items() if s in quotes}
        total = sum(weights.values())
        if not total:
            return cs[-1], cs[-2] if len(cs) > 1 else None
        return round(cs[-1] * (1 + sum(w * quotes[s]["pct"] for s, w in weights.items()) / total / 100), 2), cs[-1]

    # ----- tab Phân nhóm -----
    def board(self):
        """{session (unix giây), live, groups: [{name, ticker, change_pct, strength: [5 số], members: [...]}]}.

        Mã trong nhóm xếp theo % giảm dần; `value` là giá trị khớp bình quân 20 phiên (đồng) để trang ẩn mã ít giao dịch."""
        base = self._base()
        day, quotes = self._quotes()
        groups = {}
        for s in base["stocks"]:
            sym = s["symbol"]
            q = quotes.get(sym)
            _, cs = base["closes"].get(sym, ((), ()))
            if q:
                price, pct, volume, tone = q["price"], q["pct"], q["volume"], q["tone"]
            else:  # ETF không có trong bảng giá phiên; hoặc nguồn đang lỗi
                price = cs[-1] if cs else None
                pct = (cs[-1] / cs[-2] - 1) * 100 if len(cs) > 1 and cs[-2] else None
                volume = base["volume"].get(sym)
                tone = "flat" if not pct else "up" if pct > 0 else "down"
            groups.setdefault(s["group_name"] or OTHER_GROUP, []).append({
                "ticker": s["ticker"], "symbol": sym, "name": s["name"], "price": price, "tone": tone, "volume": volume,
                "change_pct": round(pct, 2) if pct is not None else None, "strength": base["strength"].get(sym),
                "market_cap": s["market_cap"], "value": round(base["value"].get(sym) or 0),
            })
        out = []
        for name in sorted(groups, key=order_key):
            ticker = ticker_of(name)
            code = ticker.split(":")[1] if ticker else None
            value, ref = self._level(base, code, day, quotes) if code else (None, None)
            members = sorted(groups[name], key=lambda m: (m["change_pct"] is None, -(m["change_pct"] or 0), m["symbol"]))
            out.append({
                "name": name, "ticker": ticker, "members": members,
                "change_pct": round((value / ref - 1) * 100, 2) if value and ref else group_change(members),
                "strength": [row.get(code) for row in base["trail"]] if code else [],
            })
        return {"session": day or base["last"], "live": day is not None, "groups": out}

    # ----- tab Biểu đồ nhỏ -----
    def charts(self, span, index_candles):
        """{span, session, live, items: [ô]} cho các chỉ số thị trường rồi các ngành. index_candles(ix, khung, từ) -> nến của chỉ số thị
        trường (route đưa vào: cách chọn DNSE hay VNDirect nằm ở đó). Điểm trong `points` là [unix giây UTC, điểm]."""
        if span not in SPANS:
            raise ValueError(f"span phải là một trong: {', '.join(SPANS)}")
        base = self._base()
        day, quotes = self._quotes()
        items = self._index_tiles(span, day or base["last"] or 0, index_candles)
        lines, pending = self._sector_lines(base, span, day, quotes)
        for code, name in SECTORS.items():
            value, ref = self._level(base, code, day, quotes)
            if value is None:
                continue
            points = lines.get(code) or []
            if points and points[-1][1] != value:
                # Điểm cuối luôn là số đang hiện; trong phiên thì đặt thêm một mốc sau nến cuối.
                points = points[:-1] + [[points[-1][0], value]]
            items.append(_tile("sector", name, ticker_of(name), value, ref, points))
        return {"span": span, "session": day or base["last"], "live": day is not None, "pending": pending, "items": items}

    def _sector_lines(self, base, span, day, quotes):
        """({CODE: [[t, điểm]]} của từng ngành, đang nạp hay không).

        Lần đầu mở khung trong ngày phải gọi nến vài trăm mã: nạp ở luồng nền và trả điểm số trước (pending), trang hỏi lại sau."""
        if span == "1m":
            out = {}
            for code, (times, cs) in base["index"].items():
                line = [[t, c] for t, c in zip(times, cs)]
                if day and times and day > times[-1]:
                    line.append([day, self._level(base, code, day, quotes)[0]])
                out[code] = line[-MONTH:]
            return out, False
        day = day or base["last"]
        if not day:
            return {}, False
        weights = {}
        for code in base["index"]:
            w = self._weights(base, code, day)
            weights[code] = dict(sorted(w.items(), key=lambda kv: -kv[1])[:PATH_MEMBERS])
        symbols = sorted({s for w in weights.values() for s in w})
        if span == "1w":
            if not self._rrg.hourly_ready(symbols):
                self._refresh.run("hourly", lambda: self._rrg.hourly(symbols))
                if not self._rrg.hourly_ready(symbols):
                    return {}, True
            return self._lines(base, weights, self._rrg.hourly(symbols), WEEK, day, quotes), False
        before = max((prev[0] for prev in (_before(s, day) for s in base["index"].values()) if prev), default=day)
        bars = self._minute_closes(symbols, day, before)
        if bars is None:
            return {}, True
        if span == "1d":
            return self._lines(base, weights, bars, 1, day, quotes), False
        # 2,5 giờ gần nhất: đầu phiên thì lấy tiếp cuối phiên trước cho đủ
        return {code: line[-BARS_2H:] for code, line in self._lines(base, weights, bars, 2, day, quotes).items()}, False

    @staticmethod
    def _ref(base, sym, day, quotes):
        """Giá mốc của phiên `day`: tham chiếu của sở (đúng cả ngày không hưởng quyền), thiếu thì giá đóng cửa phiên trước trong kho."""
        q = quotes.get(sym)
        if q and q.get("ref"):
            return q["ref"]
        prev = _before(base["closes"][sym], day)
        return prev[1] if prev else None

    def _lines(self, base, weights, bars, count, day, quotes):
        """Đường của `count` phiên gần nhất nối nhau, từ nến giờ hoặc nến 5 phút {mã: {thời điểm: giá}}."""
        days = {}  # ngày -> {mã: {thời điểm: giá}}
        for sym, closes in bars.items():
            for t, c in closes.items():
                days.setdefault(t - t % DAY, {}).setdefault(sym, {})[t] = c
        sessions = [d for d in sorted(days) if d <= day][-count:]
        out = {}
        for code, w in weights.items():
            series, line = base["index"][code], []
            closed = dict(zip(*series))
            for d in sessions:
                prev = _before(series, d)
                refs = {s: self._ref(base, s, d, quotes if d == day else {}) for s in w}
                part = [list(p) for p in path(prev[1], w, refs, days[d])] if prev else []
                if part and d in closed:
                    part[-1][1] = closed[d]  # nến giờ hay thiếu đợt ATC: chốt phiên bằng điểm đóng cửa đúng
                line += part
            out[code] = line
        return out

    def _minute_closes(self, symbols, day, before):
        """{mã: {thời điểm: giá}} nến 5 phút của phiên `day` và phiên liền trước (`before`). Nạp ở luồng nền;
        hết hạn thì trả bản cũ, chưa có mã nào thì trả None."""
        def need():
            now = time.monotonic()
            return [s for s in symbols if self._minutes.get(s, (0, None))[0] <= now or self._minutes[s][1] != day]

        def held():
            return any(self._minutes.get(s, (0, None))[1] == day for s in symbols)

        if todo := need():
            self._refresh.run("minutes", lambda: self._fetch_minutes(todo, day, before))
        if not held():
            return None
        return {s: self._minutes[s][2] for s in symbols if s in self._minutes and self._minutes[s][1] == day}

    def _fetch_minutes(self, symbols, day, before):
        def fetch(sym):
            try:
                rows = self._history.candles(sym, "5", start=before, end=day + DAY - 1)["candles"]
            except Exception:  # noqa: BLE001  một mã lỗi không được làm hỏng cả trang; giữ bản cũ của mã đó
                return sym, None
            return sym, {c["time"]: c["close"] for c in rows}

        with ThreadPoolExecutor(FETCH_WORKERS) as pool:
            got = list(pool.map(fetch, symbols))
        until = time.monotonic() + MINUTE_TTL
        for sym, bars in got:
            old = self._minutes.get(sym)
            if bars is not None:
                self._minutes[sym] = (until, day, bars)
            else:
                self._minutes[sym] = (until, day, old[2] if old and old[1] == day else {})

    def _index_tiles(self, span, day, index_candles):
        app = current_app._get_current_object()

        def build(ticker):
            ix = market_index.get(ticker)
            try:
                with app.app_context():
                    def closes(res, back):
                        return [(c["time"], c["close"]) for c in index_candles(ix, res, day - back * DAY)]

                    daily, minutes = closes("D", 45), closes("5", 6)
                    points = closes("60", 12) if span == "1w" else minutes
            except Exception:  # noqa: BLE001  nguồn của một chỉ số lỗi: bỏ ô đó, các ô khác vẫn hiện
                log.warning("Nhóm ngành: không có nến của %s", ticker, exc_info=True)
                return None
            if not daily:
                return None
            # Nến ngày của phiên đang chạy có thể chưa có ở nguồn: khi đó lấy điểm của nến 5 phút, để khung nào cũng ra một số.
            if minutes and minutes[-1][0] - minutes[-1][0] % DAY > daily[-1][0]:
                daily.append((minutes[-1][0] - minutes[-1][0] % DAY, minutes[-1][1]))
            value, ref = daily[-1][1], daily[-2][1] if len(daily) > 1 else None
            if span == "1m":
                points = daily[-MONTH:]
            elif span == "2h":
                points = points[-BARS_2H:]
            else:
                days = sorted({t - t % DAY for t, _ in points})[-(WEEK if span == "1w" else 1):]
                points = [p for p in points if days and p[0] >= days[0]]
            line = [[t, round(c, 2)] for t, c in points]
            if line:
                line[-1][1] = round(value, 2)
            return _tile("index", ix.name.split(" · ")[0], ix.ticker, round(value, 2), ref, line)

        with ThreadPoolExecutor(len(INDEXES)) as pool:
            return [t for t in pool.map(build, INDEXES) if t]
