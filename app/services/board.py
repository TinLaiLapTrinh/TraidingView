"""Trang Bảng giá kiểu bảng điện công ty chứng khoán (người dùng yêu cầu 01/01/2027): 3 bước giá mỗi bên, khớp lệnh, khối ngoại, room.

File này không gọi mạng, chỉ ghép: SSI iBoard (ssi.py) cho cổ phiếu HOSE, UPCOM, rổ chỉ số, ETF, chứng quyền, lô lẻ; VPS (vps.py) cho
phái sinh, trái phiếu đại chúng, dải chỉ số và làm dự phòng khi SSI lỗi; VNDirect (home.py) cho thỏa thuận và đồ thị chỉ số. Phản hồi luôn ghi nguồn
thực sự dùng (source) và lý do phải dùng dự phòng (fallback).

Không có bảng HNX: cổ phiếu HNX giao dịch ở HOSE từ 28/12/2026, cả VNDirect lẫn SSI còn 0 mã HNX (kiểm 01/01/2027).

Mỗi bảng nguồn (Source) hỏi nguồn tối đa một lần mỗi vài giây cho MỌI người xem và chỉ khi có người đang xem. Trình duyệt hỏi lại với
`since` (seq của lần trước) nên chỉ nhận dòng vừa đổi: cả sàn HOSE ~715 dòng nhưng mỗi lần thường chỉ vài chục dòng đổi. Giá khớp của các
mã đang hiện trên màn hình còn được đè bằng lệnh khớp DNSE (realtime.js), nhanh hơn số ở đây vài giây.
"""

import logging
import re
import threading
import time
from datetime import datetime

from . import xlsx_lite
from .history import HistoryError
from .home import VN_TZ
from .ssi import SsiError
from .vps import VpsError

log = logging.getLogger(__name__)

# Rổ chỉ số: (mã rổ ở SSI, tên hiện)
BASKETS = (("VN30", "VN30"), ("VN100", "VN100"), ("VNMID", "VNMidcap"), ("VNSML", "VNSmallcap"), ("VNDIAMOND", "VN Diamond"),
           ("VNFINLEAD", "VNFinLead"))
# Bảng lấy từ SSI: khóa -> đường dẫn
SSI_PATHS = {
    "HOSE": "/stock/exchange/hose", "UPCOM": "/stock/exchange/upcom", "ETF": "/stock/type/e/hose", "CW": "/stock/cw/hose",
    "ODD": "/stock/exchange/hose?boardId=ODD_LOT", **{code: f"/stock/group/{code}" for code, _ in BASKETS},
}
TITLES = {**dict(BASKETS), "HOSE": "HOSE", "UPCOM": "UPCOM", "ETF": "ETF", "CW": "Chứng quyền", "ODD": "Lô lẻ HOSE", "FUTURE": "Phái sinh",
          "BOND": "Trái phiếu", "DEAL": "Thỏa thuận"}
SECTOR = "NGANH:"  # NGANH:<tên nhóm ngành của groups.py>

# Mã gửi trình duyệt theo thứ tự cột này (mảng thay vì object: cả sàn HOSE nhẹ hơn khoảng ba lần). b = bên mua, a = bên bán.
FIELDS = ("ticker", "symbol", "name", "kind", "ref", "ceiling", "floor", "price", "last", "change", "pct",
          "b1", "bv1", "b2", "bv2", "b3", "bv3", "a1", "av1", "a2", "av2", "a3", "av3",
          "volume", "high", "low", "fb", "fs", "room", "value", "cap", "group", "deal_volume", "deal_value", "fn", "expected")
# fn: khối ngoại mua ròng (đồng); expected: 1 khi giá là giá dự kiến khớp của phiên ATO, ATC


# Giây giữa hai lần hỏi nguồn trong giờ giao dịch
POLL = 2  # SSI; trình duyệt cũng hỏi lại theo nhịp này
SLOW = {"FUTURE": 3, "BOND": 30, "DEAL": 15}  # trái phiếu: 2 lần gọi VPS, ít khớp; thỏa thuận: VNDirect, home.py vốn giữ 30 giây
FALLBACK_POLL = 15  # SSI lỗi, hỏi VPS: HOSE phải 8 lần gọi mỗi lượt, VPS lại hay chặn IP
IDLE_POLL = 60  # ngoài giờ, ngày nghỉ
INDEX_POLL = 3  # dải chỉ số (VPS, một lần gọi cho mọi người xem)
INDEX_RETRY = 60  # giây: VPS lỗi thì dải chỉ số dùng VNDirect chừng này rồi mới hỏi lại VPS
INDEX_WAIT = 1.5  # giây chờ VPS mỗi lần trang hỏi: nối VPS lần đầu có khi mất 5 giây, không để dải chỉ số trống suốt lúc đó
TOP_COUNT = 30  # mã mỗi danh sách Top
TOP_MIN_VALUE = 1e9  # đồng khớp lệnh: mã khớp vài trăm cổ phiếu đã chạm trần không tính là tăng mạnh
SSI_RETRY = 60  # giây: SSI vừa lỗi thì dùng dự phòng chừng này rồi mới thử lại
ERROR_RETRY = 10  # giây: cả hai nguồn lỗi, không dồn thêm lượt gọi
LISTING_TTL = 12 * 3600  # danh mục mã của VPS (phái sinh, trái phiếu)
TRADING = ((8, 40), (15, 10))  # phái sinh mở 8:45; sau 15:00 còn số chốt
VPS_KINDS = {"D": "future", "T": "bond"}  # loại mã trong danh mục VPS


class BoardError(Exception):
    """Không nguồn nào trả được bảng đang hỏi."""


def phase(day, now):
    """Chữ trạng thái phiên HOSE theo đồng hồ; day: ngày (ISO) của số liệu, None nếu nguồn không ghi."""
    at = (now.hour, now.minute)
    if now.weekday() >= 5:
        return "Ngày nghỉ"
    if day and day != now.date().isoformat():
        return "Trước giờ mở cửa" if at < (9, 15) else "Không có phiên hôm nay"
    for until, name in (((9, 0), "Trước giờ mở cửa"), ((9, 15), "ATO"), ((11, 30), "Khớp lệnh liên tục"), ((13, 0), "Nghỉ trưa"),
                        ((14, 30), "Khớp lệnh liên tục"), ((14, 45), "ATC"), ((15, 0), "Thỏa thuận")):
        if at < until:
            return name
    return "Đóng cửa"


def trading(now):
    return now.weekday() < 5 and TRADING[0] <= (now.hour, now.minute) < TRADING[1]


def auction(now):
    """Phiên khớp định kỳ của HOSE: lệnh chờ không có giá số là lệnh ATO / ATC."""
    at = (now.hour, now.minute)
    return "ATO" if (9, 0) <= at < (9, 15) else "ATC" if (14, 30) <= at < (14, 45) else None


def pack(r, info, label=None, shares=None):
    """Dòng của ssi.row_fields / vps.board_fields -> mảng theo FIELDS. info: (nhóm, tên, vốn hóa) trong kho hoặc None. Biết số cổ phiếu
    lưu hành (shares) thì vốn hóa tính theo giá đang chạy, không dùng vốn hóa cũ của kho."""
    group, name, cap = info or (None, None, None)
    price, ref = r["price"], r["ref"]
    if shares and (price or ref):
        cap = round(shares * (price or ref))
    change = round(price - ref, 2) if price and ref else None
    levels = []
    for side in ("bids", "asks"):
        for p, v in r[side]:
            levels += [p if p or not v else label, v]
    prefix = {"future": "PS", "bond": "TP"}.get(r["kind"]) or r.get("exchange") or "HOSE"
    return [f"{prefix}:{r['symbol']}", r["symbol"], r["name"] or name or "", r["kind"], ref, r["ceiling"], r["floor"], price, r["last"],
            change, round(change / ref * 100, 2) if change is not None else None, *levels,
            r["volume"], r["high"], r["low"], r["foreign_buy"], r["foreign_sell"], r["room"], r["value"], cap,
            r.get("info") or group, None, None, r["foreign_net"], 1 if r["expected"] else None]


def deal_rows(stocks):
    """Cổ phiếu có giao dịch thỏa thuận trong phiên (home.stock_rows), giá trị lớn trước. Giá là giá khớp lệnh: VNDirect chỉ có tổng
    khối lượng, giá trị thỏa thuận của mỗi mã, không có từng lệnh."""
    out = []
    for s in sorted((s for s in stocks if s["deal"] > 0), key=lambda s: -s["deal"]):
        row = dict.fromkeys(FIELDS)
        traded = s["volume"] > 0
        row.update(ticker=s["ticker"], symbol=s["symbol"], name=s["name"] or "", kind="stock", ref=round(s["ref"]), ceiling=s["ceiling"],
                   floor=s["floor"], volume=s["volume"] or None, value=s["match"] or None, cap=s["cap"],
                   group=s["group"], deal_volume=s.get("deal_volume") or None, deal_value=s["deal"])
        if traded:
            row.update(high=s["high"], low=s["low"], price=round(s["price"]), change=round(s["price"] - s["ref"]), pct=round(s["pct"], 2))
        out.append([row[k] for k in FIELDS])
    return out


def top_lists(rows):
    """Các danh sách Top từ dòng bảng (mảng theo FIELDS): [{key, name, rows: [{ticker, symbol, ref, ceiling, floor, kind, price, pct, value}]}].
    value: đồng (giá trị khớp hoặc giá trị ròng của khối ngoại)."""
    at = {k: FIELDS.index(k) for k in ("ticker", "symbol", "kind", "ref", "ceiling", "floor", "price", "pct", "value", "fn")}
    stocks = [{k: row[i] for k, i in at.items()} for row in rows if row[at["price"]]]
    liquid = [s for s in stocks if (s["value"] or 0) >= TOP_MIN_VALUE and s["pct"] is not None]
    lists = (("gain", "Tăng mạnh", "value", sorted((s for s in liquid if s["pct"] > 0), key=lambda s: -s["pct"])),
             ("loss", "Giảm mạnh", "value", sorted((s for s in liquid if s["pct"] < 0), key=lambda s: s["pct"])),
             ("value", "Giá trị khớp", "value", sorted((s for s in stocks if s["value"]), key=lambda s: -s["value"])),
             ("fbuy", "NN mua ròng", "fn", sorted((s for s in stocks if (s["fn"] or 0) > 0), key=lambda s: -s["fn"])),
             ("fsell", "NN bán ròng", "fn", sorted((s for s in stocks if (s["fn"] or 0) < 0), key=lambda s: s["fn"])))
    return [{"key": key, "name": name, "rows": [{**{k: v for k, v in s.items() if k != "fn"}, "value": s[of]} for s in found[:TOP_COUNT]]}
            for key, name, of, found in lists]


class Source:
    """Một bảng nguồn: các dòng gần nhất, mỗi dòng nhớ seq của lần đổi cuối."""

    def __init__(self):
        self.lock = threading.Lock()  # giữ trong lúc gọi mạng: cùng lúc chỉ một lượt hỏi cho mỗi bảng
        self.rows = {}  # ticker -> (mảng theo FIELDS, seq)
        self.set_seq = 0  # seq lần cuối danh sách mã hoặc thứ tự đổi: phải gửi lại cả bảng
        self.until = 0.0  # time.monotonic(): trước lúc này không hỏi lại
        self.meta = {}  # source, fallback, stale, day, time


class BoardService:
    def __init__(self, ssi, vps, home, now=None):
        self.ssi, self.vps, self.home = ssi, vps, home
        self._now = now or (lambda: datetime.now(VN_TZ))
        self._sources = {}
        self._guard = threading.Lock()  # bảo vệ _seq và các dòng; không giữ khi gọi mạng
        self._seq = int(time.time() * 1000)  # tăng qua mỗi lần khởi động lại: seq cũ của trình duyệt luôn nhỏ hơn -> gửi lại cả bảng
        self._ssi_down = {}  # khóa bảng -> (time.monotonic() được thử lại SSI, lời báo lỗi)
        self._listing = (0.0, [])  # (hết hạn, danh mục VPS)
        self._index = {"until": 0.0, "rows": {}, "time": None, "error": None, "busy": None}  # dải chỉ số VPS; busy: luồng đang hỏi
        self._alive = {}  # BOND -> mã VPS còn trả số: lần sau khỏi hỏi mã đã hủy

    # ----- Nguồn -----
    def _from_vps(self, key):
        """(các dòng, tên nguồn) từ VPS: bảng chính của phái sinh, trái phiếu; dự phòng của các bảng SSI đã từng có danh sách mã."""
        if self.vps is None:
            raise VpsError("VPS đang tắt (VPS_ENABLED=0)")
        if key in ("FUTURE", "BOND"):
            expires, listing = self._listing
            if time.monotonic() >= expires:
                listing = self.vps.listing()
                self._listing = (time.monotonic() + LISTING_TTL, listing)
                self._alive.clear()
            code = "D" if key == "FUTURE" else "T"
            known = {r["symbol"]: r for r in listing if r["type"] == code}
            rows = self.vps.board_rows(self._alive.get(key) or sorted(known), VPS_KINDS[code])
            if not rows:
                raise VpsError("VPS trả danh sách rỗng")
            self._alive[key] = [r["symbol"] for r in rows]
            if key == "BOND":  # phần lớn trái phiếu cả phiên không khớp lệnh: mã có giao dịch lên đầu
                rows.sort(key=lambda r: (-(r["value"] or 0), r["symbol"]))
            for r in rows:
                r["name"] = known.get(r["symbol"], {}).get("name", "")
            if key == "FUTURE":  # "VN30 Index Futures 012027" -> "VN30 tháng 01/2027"
                for r in rows:
                    r["name"] = re.sub(r"^(\S+) Index Futures (\d{2})(\d{4})$", r"HĐTL \1 tháng \2/\3", r["name"])
                    r["info"] = " · ".join(x for x in (r["name"], r["info"]) if x)
            return rows
        if key == "ODD":
            raise VpsError("VPS không có bảng lô lẻ")
        source = self._sources.get(key)
        with self._guard:
            old = {row[1]: row for row, _ in source.rows.values()} if source else {}
        if not old:
            kinds = {"HOSE": "S", "UPCOM": "S", "ETF": "E"}
            if key not in kinds:
                raise VpsError("chưa có danh sách mã để hỏi VPS")
            codes = [r for r in self.vps.listing() if r["type"] == kinds[key] and r["exchange"] == ("UPCOM" if key == "UPCOM" else "HOSE")]
            old = {r["symbol"]: [None, None, r["name"], "etf" if key == "ETF" else "stock"] for r in codes}
        rows = self.vps.board_rows(sorted(old), "stock")
        if not rows:
            raise VpsError("VPS trả danh sách rỗng")
        for r in rows:
            r["name"], r["kind"] = old[r["symbol"]][2], old[r["symbol"]][3]
            r["exchange"] = "UPCOM" if key == "UPCOM" else "HOSE"
            if r["kind"] == "cw":
                r["info"] = old[r["symbol"]][FIELDS.index("group")]
        return rows

    def _fetch(self, key, now):
        """(mảng các dòng, meta, giây tới lần hỏi sau)."""
        if key == "DEAL":
            try:
                day, stocks = self.home.session_stocks()
            except HistoryError as exc:
                raise BoardError(str(exc)) from exc
            return deal_rows(stocks), {"source": "VNDirect", "day": day}, SLOW[key]
        meta, wait = {"source": "VPS"}, SLOW.get(key, POLL)
        if key in SSI_PATHS:
            retry, reason = self._ssi_down.get(key, (0.0, ""))
            if time.monotonic() >= retry:
                try:
                    rows = self.ssi.rows(SSI_PATHS[key])
                    self._ssi_down.pop(key, None)
                    return self._pack(rows, now), {"source": "SSI", "day": max((r["day"] for r in rows if r["day"]), default=None)}, wait
                except SsiError as exc:
                    reason = str(exc)
                    self._ssi_down[key] = (time.monotonic() + SSI_RETRY, reason)
                    log.warning("Bảng giá %s: %s", key, reason)
            meta["fallback"], wait = f"SSI đang lỗi ({reason}), tạm dùng VPS", FALLBACK_POLL
        try:
            return self._pack(self._from_vps(key), now), meta, wait
        except VpsError as exc:
            raise BoardError(f"{reason}; {exc}" if key in SSI_PATHS else str(exc)) from exc

    def _pack(self, rows, now):
        info, shares = self.home.listing_info(), self.home.listing_shares()
        label = auction(now)
        # Kho chỉ có nhóm, vốn hóa của cổ phiếu, ETF; VPS không ghi ngày nên meta của bảng VPS không có day
        return [pack(r, info.get(r["symbol"]), label, shares.get(r["symbol"])) for r in rows]

    def _source(self, key):
        """Bảng nguồn `key` đã làm mới nếu tới hạn. Người khác đang hỏi nguồn mà đã có số cũ thì dùng luôn số cũ, không xếp hàng."""
        with self._guard:
            src = self._sources.setdefault(key, Source())
        if time.monotonic() < src.until or not src.lock.acquire(blocking=not src.rows):
            return src
        try:
            if time.monotonic() < src.until:
                return src
            now = self._now()
            try:
                rows, meta, wait = self._fetch(key, now)
            except BoardError as exc:
                src.until = time.monotonic() + ERROR_RETRY
                src.meta = {**src.meta, "stale": str(exc)}
                if not src.rows:
                    raise
                log.warning("Bảng giá %s: dùng số lần trước (%s)", key, exc)
                return src
            self._store(src, rows, {**meta, "time": int(now.timestamp() * 1000)})
            today = now.date().isoformat()
            closed = not trading(now) or (meta.get("day") not in (None, today) and now.hour >= 10)  # ngày lễ: 10 giờ vẫn là số phiên trước
            src.until = time.monotonic() + (max(wait, IDLE_POLL) if closed else wait)
            return src
        finally:
            src.lock.release()

    def _store(self, src, rows, meta):
        with self._guard:
            self._seq += 1
            old = src.rows
            new = {}
            for row in rows:
                before = old.get(row[0])
                new[row[0]] = before if before and before[0] == row else (row, self._seq)
            if list(new) != list(old) or meta.get("day") != src.meta.get("day"):
                src.set_seq = self._seq
            src.rows, src.meta = new, meta

    # ----- Các bảng -----
    def _plan(self, view, tickers):
        """(tên bảng, [khóa nguồn], hàm lọc dòng hoặc None, thứ tự ticker hoặc None)."""
        if view in TITLES:
            return TITLES[view], [view], None, None
        if view.startswith(SECTOR):
            name = view[len(SECTOR):]
            at = FIELDS.index("group")
            return name, ["HOSE", "UPCOM", *(["ETF"] if name == "ETF" else [])], lambda row: row[at] == name, None
        if view == "LIST":
            keys = []
            for t in tickers:
                exchange, _, code = t.partition(":")
                if exchange == "UPCOM":
                    key = "UPCOM"
                elif exchange in ("HOSE", "HNX"):  # mã HNX cũ trong danh mục: nay ở HOSE
                    key = "CW" if re.fullmatch(r"C[A-Z]{3}\d{4}", code) else "HOSE" if len(code) == 3 or code.startswith("FUC") else "ETF"
                else:
                    continue  # mã nước ngoài, chỉ số: bảng điện không có
                if key not in keys:
                    keys.append(key)
            return "Danh mục", keys, None, [t.replace("HNX:", "HOSE:", 1) for t in tickers]
        raise ValueError(f"Không có bảng giá: {view}")

    def read(self, view, tickers=(), since=0):
        title, keys, keep, wanted = self._plan(view, tickers)
        sources = [self._source(k) for k in keys]
        with self._guard:
            seq = self._seq
            full = not since or since > seq or any(s.set_seq > since for s in sources)
            merged = {}
            for s in sources:
                merged.update(s.rows)
            pairs = [merged[t] for t in wanted if t in merged] if wanted is not None else list(merged.values())
            rows = [row for row, at in pairs if (full or at > since) and (keep is None or keep(row))]
            metas = [dict(s.meta) for s in sources]
        now = self._now()
        names = list(dict.fromkeys(m["source"] for m in metas if m.get("source")))
        day = max((m["day"] for m in metas if m.get("day")), default=None)
        out = {"view": view, "title": title, "seq": seq, "full": full, "fields": FIELDS, "rows": rows, "source": " + ".join(names),
               "session": day, "phase": phase(day, now), "trading": trading(now), "time": min((m["time"] for m in metas if m.get("time")), default=None)}
        for k in ("fallback", "stale"):
            text = next((m[k] for m in metas if m.get(k)), None)
            if text:
                out[k] = text
        return out

    def views(self):
        """Nhóm ngành có cổ phiếu đang giao dịch trong kho, xếp theo tên, kèm số mã."""
        count = {}
        for group, _, _ in self.home.listing_info().values():
            if group and group != "ETF":
                count[group] = count.get(group, 0) + 1
        return {"baskets": [{"id": k, "name": n} for k, n in BASKETS], "poll": POLL,
                "sectors": [{"name": n, "count": c} for n, c in sorted(count.items())]}

    def _ask_index(self):
        """Hỏi VPS ở luồng riêng, ghi vào _index."""
        got = self._index
        try:
            rows = self.vps.index_board()
            got.update(rows=rows, error=None, time=int(self._now().timestamp() * 1000),
                       until=time.monotonic() + (INDEX_POLL if trading(self._now()) else IDLE_POLL))
        except VpsError as exc:
            log.warning("Dải chỉ số: %s", exc)
            got.update(rows={}, error=str(exc), until=time.monotonic() + INDEX_RETRY)
        finally:
            got["busy"] = None

    def _live_index(self):
        """{mã: số liệu VPS}; rỗng khi VPS tắt, lỗi hoặc chưa kịp trả lời."""
        if self.vps is None:
            return {}
        with self._guard:
            worker = self._index["busy"]
            if worker is None and time.monotonic() >= self._index["until"]:
                worker = self._index["busy"] = threading.Thread(target=self._ask_index, daemon=True)
                worker.start()
        if worker:
            worker.join(INDEX_WAIT)
        return self._index["rows"]

    def indexes(self):
        """Dải chỉ số. Điểm, khối lượng, giá trị (gồm thỏa thuận như bảng công ty chứng khoán), số mã tăng giảm từ VPS, chậm nhất
        INDEX_POLL giây; VPS lỗi thì từ VNDirect và ghi `fallback`. Số mã trần, sàn, đồ thị trong ngày, thỏa thuận, khối ngoại từ trang
        chủ (home.py, giữ 30 giây). total: HOSE + UPCOM."""
        market = self.home.market()
        live = self._live_index()
        items = []
        for r in market["rows"]:
            item = {k: r.get(k) for k in ("code", "name", "ticker", "close", "change", "pct", "up", "flat", "down", "ceil", "floor")}
            item.update(volume=r.get("all_volume"), value=r.get("all_value"))
            try:
                chart = self.home.chart(r["code"], 1)
                item.update(ref=chart["ref"], points=[[c["time"], c["close"], c["volume"]] for c in chart["candles"]])
            except (HistoryError, ValueError):
                item.update(ref=None, points=[])
            item.update(live.get(r["code"], {}))
            items.append(item)
        floors = [i for i in items if i["code"] in ("VNINDEX", "UPCOM")]
        whole = market.get("total") or {}
        total = {k: sum(i[k] or 0 for i in floors) for k in ("volume", "value", "up", "flat", "down", "ceil", "floor")}
        total.update(deal=whole.get("deal"), foreign=whole.get("foreign"))
        out = {"session": market["session"], "items": items, "total": total, "basis": market.get("basis"), "stale": market["stale"],
               "source": "VPS" if live else "VNDirect", "poll": INDEX_POLL if trading(self._now()) else IDLE_POLL}
        if self._index["error"] and not live:
            out["fallback"] = f"VPS đang lỗi ({self._index['error']}), chỉ số lấy từ VNDirect, chậm hơn"
        return out

    def top(self):
        """Top tăng, giảm, giá trị, khối ngoại mua bán ròng của cổ phiếu HOSE: lấp chỗ trống dưới các bảng ngắn."""
        data = self.read("HOSE")
        return {"lists": top_lists(data["rows"]), "source": data["source"], "session": data["session"], "trading": data["trading"]}

    def export(self, view, tickers=()):
        """(bytes file Excel, tên file) của cả bảng đang xem."""
        data = self.read(view, tickers)
        heads = (("symbol", "Mã"), ("name", "Tên"), ("ceiling", "Trần"), ("floor", "Sàn"), ("ref", "TC"),
                 ("b3", "Mua giá 3"), ("bv3", "Mua KL 3"), ("b2", "Mua giá 2"), ("bv2", "Mua KL 2"), ("b1", "Mua giá 1"), ("bv1", "Mua KL 1"),
                 ("price", "Giá khớp"), ("last", "KL khớp"), ("change", "+/-"), ("pct", "+/- (%)"),
                 ("a1", "Bán giá 1"), ("av1", "Bán KL 1"), ("a2", "Bán giá 2"), ("av2", "Bán KL 2"), ("a3", "Bán giá 3"), ("av3", "Bán KL 3"),
                 ("volume", "Tổng KL"), ("high", "Cao"), ("low", "Thấp"), ("fb", "NN mua"), ("fs", "NN bán"), ("fn", "NN ròng (đồng)"), ("room", "Room"),
                 ("value", "GT khớp (đồng)"), ("cap", "Vốn hóa (đồng)"), ("group", "Ngành / thông tin"))
        if view == "DEAL":
            heads = tuple(h for h in heads if h[0] in ("symbol", "name", "ref", "price", "change", "pct", "volume", "value", "cap", "group")) + (
                ("deal_volume", "KL thỏa thuận"), ("deal_value", "GT thỏa thuận (đồng)"))
        at = [FIELDS.index(k) for k, _ in heads]
        slug = re.sub(r"[^A-Za-z0-9]+", "-", view).strip("-").lower()
        return (xlsx_lite.write([(re.sub(r"[\[\]:*?/\\]", " ", data["title"])[:31], [h for _, h in heads], [[row[i] for i in at] for row in data["rows"]])]),
                f"bang-gia-{slug}-{data['session'] or self._now().date().isoformat()}.xlsx")
