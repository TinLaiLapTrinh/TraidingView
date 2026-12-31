"""Trang Tín hiệu: tự lọc điểm mua theo Ichimoku Trịnh Phát, theo dõi tới khi chốt lời hoàn toàn hoặc chấm dứt, báo mua gia tăng.

Người dùng chốt:
- 25/12/2026: lọc lại trong giờ giao dịch bằng giá trong phiên (VPS, qua services/filters.py); ngoài giờ chỉ quét lại khi kho có
  phiên mới (sau bước tự cập nhật 15:30). Báo bằng thông báo Windows và ô nhỏ trong trang.
- 26/12/2026:
  * Điểm mua (BUY_SPEC): tạm CHỈ theo Ichimoku Trịnh Phát (tài liệu ITP người dùng gửi, các phương pháp khác thêm lại sau): một
    trong 5 chiến lược của tài liệu (ichimoku_tp.py), bắt buộc Chikou thoáng, đủ thanh khoản. Nhóm chỉ báo nào cũng đạt
    (GROUP_PRESETS) thì ghi "Nhóm n" vào ghi chú; mã nhiều nhóm đồng thuận được xếp trước (tin cậy hơn).
  * 31/12/2026 (người dùng yêu cầu "áp dụng các bộ lọc đã backtest"): mã đạt điểm mua mà trùng bộ lọc đã backtest (TESTED_PRESETS) được xếp
    trước hết và ghi tên bộ lọc; bộ "Nền khô gần đỉnh" (DRY_SPEC) là nguồn điểm mua thứ hai, chiến lược riêng dry_base.
  * Mua gia tăng (ADDON_SPEC): mã đang theo dõi có phiên KL ≥ 4 lần TB20 kèm nến xanh mạnh -> mục mới nằm trên mục cũ, với giá
    vào, hỗ trợ, kháng cự, cắt lỗ, mục tiêu mới. Mục cũ giữ nguyên.
  * Cắt lỗ quanh 4% giá vốn cho mọi mục (stop_of: giá vào − STOP_COST %, làm tròn bước giá). Thoát khác theo tài liệu, theo
    chiến lược chính của mục (cột strategy): song kiếm, breakout khi giá cắt xuống Kijun; vượt mây khi Chikou chui lại vào mây.
    Mục tiêu luôn đặt (ichimoku_tp.target_of): cản cứng gần nhất, không có thì đỉnh gần nhất, vượt mọi đỉnh 52 tuần thì nhịp
    đo. Chạm mục tiêu thì bán 1/2 (half_price, half_at), phần còn lại bán hết khi có tín hiệu yếu (_exit). Mục gia tăng và mục
    cũ (strategy trống): mục tiêu cản đầu tiên cách ≥ 3 ATR (services/trade_levels.py), chạm là bán hết. Người dùng sửa tay
    mục tiêu được (target_manual), lần quét sau không ghi đè.
  * Luôn tự động, không chỉnh tay, không quét tay: quét SCAN_EVERY phút một lần trong phiên; giữa hai lần quét, mỗi phút xem
    giá realtime DNSE của mã đang theo dõi (watch_live): chạm cắt lỗ hoặc mục tiêu thì xử lý và báo ngay.
  * Mọi thay đổi của mục ghi vào signal_events (báo, cắt lỗ, mục tiêu, bán 1/2, đóng, ghi chú): bấm vào mã trên trang để xem.
  * Trang có hai thẻ: các mục đang theo dõi, và MAX_CLOSED mục gần nhất đã loại khỏi danh sách (chốt lời hoàn toàn hoặc chấm
    dứt), vẫn theo dõi giá sau khi đóng.

Một lần quét (scan):
1. Lọc điểm mua toàn thị trường, đồng thời lấy giá và mốc (ATR, cản) của các mã đang theo dõi (filters.run track=, extra=).
2. Mục đang theo dõi: cập nhật giá, đưa cắt lỗ về giá vào − 4% (mục thêm trước luật này), thoát theo luật của mục (_exit): lỗ
   là "chấm dứt", lời là "chốt lời hoàn toàn" (lý do đứng trước ghi chú cũ).
3. Mã đang theo dõi (trừ mã vừa chấm dứt có lỗ) đạt điều kiện gia tăng: thêm mục gia tăng (mỗi mã tối đa một mục mới mỗi ngày).
4. Mã mới đạt điểm mua (và đạt bộ lọc đã lưu người dùng chọn cho trang này ở trang Bộ lọc, nếu có: _user_filter): xét bộ lọc đã backtest và nhóm chỉ
   báo, thêm tối đa MAX_NEW_PER_SCAN mã (trùng nhiều bộ đã backtest trước, rồi nhiều nhóm, nhiều chiến lược, thanh khoản), không quá MAX_ACTIVE mục đang theo dõi; mã vừa đóng trong ngày không vào lại ngay.
5. Giữ MAX_CLOSED mục đã đóng gần nhất, xóa phần cũ hơn (cùng lịch sử của chúng).

Mốc quét gần nhất ở instance/signals.json. Luồng nền chỉ run.py bật (start), create_app không bật, nên CLI và test không gọi
mạng. Hai kiểu báo: ô nhỏ góc phải trong trang (trình duyệt tự so danh sách, js/signal-watch.js) và thông báo Windows do server
hiện ngay khi có thay đổi (os_notify.py, notifier do start gắn; không cần mở tab).
"""

import json
import logging
import math
import os
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy import inspect, select
from sqlalchemy.exc import SQLAlchemyError

from .. import db
from ..models import SignalEntry, SignalEvent, Symbol
from . import filters, ichimoku_tp, os_notify, store, trade_levels
from .filter_criteria import LIQUID, chikou_text, ichi_snapshot, pct, vn
from .scan_lock import exclusive

log = logging.getLogger(__name__)

VN_TZ = timezone(timedelta(hours=7))
MAX_CLOSED = 20  # người dùng chốt 26/12/2026: theo dõi 20 mục gần nhất đã loại (chốt lời hoàn toàn hoặc chấm dứt)
MAX_ACTIVE = 30  # mục đang theo dõi tối đa: đủ thì không thêm điểm mua mới (mục gia tăng vẫn thêm), tránh danh sách phình khi
#                  thị trường rơi mạnh và hàng trăm mã cùng đạt điểm mua
MAX_NEW_PER_SCAN = 5  # điểm mua mới tối đa mỗi lần quét
SCAN_EVERY = 15  # phút giữa hai lần quét trong phiên; luôn tự động, không chỉnh tay (người dùng chốt 26/12/2026)
SCAN_FROM, SCAN_UNTIL = (9, 0), (15, 0)  # giờ VN quét định kỳ; ngoài giờ chỉ quét khi kho có phiên mới
LIVE_MAX_AGE = 120  # giây: lần quét lấy lại giá VPS nếu bản đang giữ cũ hơn chừng này
CHECK_EVERY = 60  # giây: luồng nền xem đã tới lượt quét chưa; chưa thì xem giá realtime (watch_live)
START_DELAY = 45  # giây sau khi mở server mới xét quét lần đầu (sau bước tự cập nhật)
NOTE_MAX = 255
MAX_OS_TOASTS = 4  # thông báo Windows tối đa mỗi lần; nhiều hơn thì gộp phần còn lại vào thông báo cuối
ADD_VOLUME = 4  # mua gia tăng: KL ≥ 4 lần TB20 (người dùng chọn 26/12/2026)
ADD_CANDLE = 3  # và nến xanh mạnh: tăng ≥ 3%, đóng cửa ở 30% trên cùng biên độ (tiêu chí strong_candle)
STOP_COST = 4.0  # % dưới giá vào: cắt lỗ của mọi mục (người dùng chốt 26/12/2026: "cắt lỗ quanh 4% giá vốn")
STOP_TEXT = f"giá vốn − {STOP_COST:g}%"
CLOSE_LABEL = {"target": "Chốt lời hoàn toàn", "removed": "Chấm dứt"}  # chữ của người dùng (26/12/2026)

# Điểm mua (người dùng chốt 26/12/2026): một trong 5 chiến lược Ichimoku Trịnh Phát, bắt buộc Chikou thoáng (tiêu chí ichimoku_tp
# ở filter_criteria.py, luật ở ichimoku_tp.py). Năm điểm mua cũ (trendline, outband BB, hỗ trợ cứng...) vẫn có ở trang Bộ lọc.
BUY_SPEC = {"name": "Điểm mua Ichimoku Trịnh Phát", "logic": "all", "conditions": [
    {"id": "ichimoku_tp", "params": {"strategy": "any", "gate": "yes"}}, LIQUID]}
# Dao găm, cường độ yếu không có tín hiệu yếu riêng: sau khi bán 1/2 ở mục tiêu, giá cắt xuống Kijun là tín hiệu yếu
HALF_KIJUN = ("dagger", "weak")
ADDON_SPEC = {"name": "Mua gia tăng", "logic": "all", "conditions": [
    {"id": "volume_spike", "params": {"n": 20, "ratio": ADD_VOLUME}},
    {"id": "strong_candle", "params": {"direction": "up", "min": ADD_CANDLE}}, LIQUID]}
# Nhóm chỉ báo của biểu đồ (bộ lọc mẫu "Nhóm chỉ báo"); Nhóm 4 Tương quan cần VNINDEX trong kho nên chưa có.
GROUP_PRESETS = (("group_trade", "Nhóm 1"), ("group_strength", "Nhóm 2"), ("group_mood", "Nhóm 3"), ("group_west", "Nhóm 5"),
                 ("group_market", "Nhóm 6"))
# Bộ lọc đã backtest (loc_backtest/, 31/12/2026). Điểm mua Ichimoku trùng ít nhất một bộ lãi bình quân +2,46% / +0,66% mỗi lệnh (2018–2022 /
# 2023–2026, sau phí, cắt lỗ 4%), không trùng bộ nào +1,34% / +0,33%; trùng từ hai bộ +3,03% / +0,77%: nên xếp theo số bộ trùng.
TESTED_PRESETS = (("bt_dry_base", "Nền khô"), ("bt_leader", "Sát đỉnh"), ("bt_money", "Tiền vào"), ("bt_band", "BB mở"))
# Chỉ bộ này đủ tốt để tự làm điểm mua: +2,56% / +1,09% mỗi lệnh, khoảng 1–2 mã mỗi phiên. Ba bộ kia mỗi phiên 15–30 mã, lãi 2023–2026 chỉ
# nhỉnh hơn phí, dùng một mình sẽ lấp đầy danh sách mà không thêm được gì.
DRY_SPEC = {"preset": "bt_dry_base"}
DRY = "dry_base"  # cột strategy; thoát khi giá xuống dưới MA20, đúng cách đã đo
STRATEGY_NAMES = {**ichimoku_tp.NAMES, DRY: "Nền khô gần đỉnh"}


class SignalError(Exception):
    """Trang Tín hiệu chưa dùng được (chưa có bảng) — route trả 503."""


class SignalBusy(Exception):
    """Đang quét (server này hoặc server khác cùng database) — luồng nền bỏ qua lượt này."""


def _vn_now():
    return datetime.now(VN_TZ)


def _utc_naive(now):
    """Giờ lưu DB: UTC không múi giờ (như các bảng khác, MySQL DATETIME không giữ múi)."""
    return now.astimezone(timezone.utc).replace(tzinfo=None)


def _iso(dt):
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z") if dt else None


def _vn_date(dt):
    return dt.replace(tzinfo=timezone.utc).astimezone(VN_TZ).date() if dt else None


def _r2(x):
    return round(x, 2) if x is not None else None


def _sym(ticker):
    return ticker.partition(":")[2]


def duplicates(rows):
    """[(mục thừa, mục giữ lại)]: cùng một tín hiệu bị ghi hai lần. So theo mã trần, vì mã đổi sàn (HNX:NTP -> HOSE:NTP, 28/12/2026) vẫn
    là một mã. Mục mua thừa: báo khi mục mua trước của mã đó chưa đóng. Mục gia tăng thừa: cùng mã, cùng ngày (luật mỗi mã một mục
    mới mỗi ngày). Mua lại sau khi mục trước đã đóng là lệnh khác, không phải trùng. Giữ mục báo trước; riêng mục người dùng đã
    sửa tay mục tiêu thì ưu tiên giữ."""
    out, kept = [], defaultdict(list)
    for row in sorted(rows, key=lambda r: (r.signaled_at or datetime.min, r.id or 0)):
        same = kept[(_sym(row.ticker), row.kind or "buy")]
        prev = same[-1] if same else None
        if prev is None or not _same_signal(prev, row):
            same.append(row)
        elif row.target_manual and not prev.target_manual and row.status == prev.status:
            same[-1] = row
            out.append((prev, row))
        else:
            out.append((row, prev))
    return out


def _same_signal(prev, row):
    if row.kind == "add":
        return _vn_date(prev.signaled_at) == _vn_date(row.signaled_at)
    return prev.removed_at is None or (row.signaled_at or datetime.min) < prev.removed_at


def _blend(row, price):
    """Giá bình quân của cả mục: đã bán 1/2 ở mục tiêu thì (giá bán 1/2 + giá) ÷ 2, chưa thì chính giá."""
    return (row.half_price + price) / 2 if row.half_price else price


def _change(row, price):
    return round((_blend(row, price) / row.price - 1) * 100, 2) if price and row.price else None


def _join(*parts):
    return " · ".join(p for p in parts if p)[:NOTE_MAX]


def tick_of(price, exchange):
    """Bước giá cổ phiếu (đồng): HOSE dưới 10.000 là 10, dưới 50.000 là 50, từ 50.000 là 100; HNX, UPCoM là 100."""
    if exchange == "HOSE":
        return 10 if price < 10_000 else 50 if price < 50_000 else 100
    return 100


def stop_of(price, ticker):
    """Cắt lỗ quanh 4% giá vốn: giá vào − STOP_COST %, làm tròn tới bước giá gần nhất của sàn (đặt lệnh được). Làm tròn lên mà
    chạm giá vào (mã giá rất thấp) thì lấy bước giá phía dưới."""
    raw = price * (1 - STOP_COST / 100)
    tick = tick_of(raw, ticker.partition(":")[0])
    stop = round(raw / tick) * tick
    if stop >= price:
        stop = math.floor(raw / tick) * tick
    return float(stop) if stop > 0 else _r2(raw)


def exit_rule(sid):
    """Một câu: mục thoát thế nào (hiện khi bấm vào mã). sid None: mục gia tăng, mục cũ."""
    head = f"Cắt lỗ {STOP_TEXT}"
    if sid == "cloud":
        return f"{head}; Chikou chui lại vào mây thì bán hết; chạm mục tiêu bán 1/2"
    if sid in ("swords", "breakout"):
        return f"{head}; giá cắt xuống Kijun thì bán hết; chạm mục tiêu bán 1/2"
    if sid == DRY:
        return f"{head}; giá xuống dưới MA20 thì bán hết; chạm mục tiêu bán 1/2"
    if sid in HALF_KIJUN:
        return f"{head}; chạm mục tiêu bán 1/2, sau đó giá cắt xuống Kijun thì bán hết"
    return f"{head}; chạm mục tiêu bán hết"


def _plan(s):
    """Số liệu thêm của filters.run cho trang này: ATR và các cản phía trên (trade_levels.plan, cho mục gia tăng, mục cũ), số
    liệu Ichimoku Trịnh Phát ở nến cuối (chiến lược đạt, mục tiêu, Kijun, mây ở vị trí Chikou) và nến (cùng danh sách
    ichi_snapshot đã dùng, không chép) để tính mục tiêu cho mục Ichimoku còn thiếu."""
    return {**trade_levels.plan(s.tuples(trade_levels.HARD_BARS)), "ichi": ichi_snapshot(s), "candles": s.tuples(len(s)),
            "ma20": sum(s.c[-20:]) / 20 if len(s) >= 20 else None}


def _exit_data(extra):
    """Số liệu để xét thoát: của Ichimoku, thêm MA20 cho mục Nền khô."""
    return {**(extra.get("ichi") or {}), "ma20": extra.get("ma20")}


def buy_note(snap, groups, tested=()):
    """Ghi chú của điểm mua: chiến lược đạt (kèm chi tiết), xu hướng (bước 1 của tài liệu), Chikou, bộ lọc đã backtest và nhóm chỉ báo cũng đạt."""
    passed = "Đã backtest: " + ", ".join(tested) if tested else ""
    if not snap or not snap["hits"]:
        return _join(passed, ", ".join(groups))
    parts = []
    for sid, name in ichimoku_tp.STRATEGIES:
        h = snap["hits"].get(sid)
        if not h:
            continue
        if sid == "dagger":
            parts.append(f"{name} ({h['support_src']} {vn(h['support'])}, rơi {vn(h['drop'], 1)} ATR)")
        elif sid == "weak":
            why = ", ".join(ichimoku_tp.REVERSAL_NAMES.get(x, "Nhóm 6 bật") for x in h["confirm"])
            parts.append(f"{name} ({h['support_src']} {vn(h['support'])}{', ' + why if why else ''})")
        elif sid == "breakout":
            parts.append(name + (" mạnh" if h["strong"] else ""))
        else:
            parts.append(name)
    tr = snap.get("trend")
    return _join(", ".join(parts), f"Xu hướng {tr['trend']}" if tr else "", chikou_text(snap), passed, ", ".join(groups))


def in_session(now):
    return now.weekday() < 5 and SCAN_FROM <= (now.hour, now.minute) < SCAN_UNTIL


def _session_text():
    return f"{SCAN_FROM[0]:02d}:{SCAN_FROM[1]:02d}–{SCAN_UNTIL[0]:02d}:{SCAN_UNTIL[1]:02d}"


def rules():
    """Các câu mô tả luật của trang (API trả về, về sau gửi trợ lý AI; trang không còn hiện bảng luật)."""
    d = ichimoku_tp.DEFAULTS
    g = lambda x: f"{x:g}".replace(".", ",")  # noqa: E731 — 5 thay vì 5,0
    return [
        "Điểm mua theo Ichimoku Trịnh Phát (9 – 17 – 26 – 26 – 65 – 129), một trong 5 chiến lược: Mua tại dao găm (rơi "
        f"≥ {g(d['drop'])} ATR về chạm dao găm phẳng ≥ {d['flat']} phiên); Song kiếm hợp bích (Tenkan trùng Kijun, phá đỉnh gần "
        "nhất); Vượt mây (Chikou vượt lên mây và ao sen); Breakout (2 kiếm trùng suốt nền, phá đỉnh, Chikou trên mây); Cường độ yếu "
        f"(2 kiếm cách ≥ {g(d['far'])} ATR, chạm dao găm phẳng / mây dày, chờ một tín hiệu đảo chiều). Song kiếm, vượt mây, "
        "breakout chỉ mua khi giá đã trên cả hai dao găm (không còn dao găm kháng cự).",
        f"Bắt buộc Chikou thoáng (trong {g(d['reach'])} ATR phía trên Chikou không có mây / ao sen dày, dao găm phẳng), GTGD TB20 "
        f"≥ {vn(LIQUID['params']['min'])} tỷ. Nhóm chỉ báo cũng đạt (" + ", ".join(label for _, label in GROUP_PRESETS) +
        ") ghi trong ghi chú; mã nhiều nhóm xếp trước.",
        "Điểm mua thứ hai: Nền khô gần đỉnh (dải Bollinger co hẹp nhất 60 phiên, KL cạn, cách đỉnh 52 tuần không quá 15%), bán hết khi giá "
        "xuống dưới MA20. Mã trùng bộ lọc đã backtest (" + ", ".join(label for _, label in TESTED_PRESETS) + ") xếp trước.",
        f"Cắt lỗ quanh {g(STOP_COST)}% giá vốn (giá vào − {g(STOP_COST)}%, làm tròn bước giá) cho mọi mục. Thoát khác theo tài "
        "liệu: song kiếm, breakout khi giá cắt xuống Kijun; vượt mây khi Chikou chui lại vào mây. Mục tiêu luôn đặt, theo Price "
        f"Action / SMC: cản cứng gần nhất phía trên (vùng ≥ {ichimoku_tp.HARD_MIN} đỉnh / đáy cũ trong 52 tuần, hoặc dao găm); "
        "không có thì đỉnh gần nhất; giá đã vượt mọi đỉnh 52 tuần thì nhịp đo (đỉnh vừa vượt + chiều cao nền). Chạm mục tiêu: bán "
        "1/2, phần còn lại bán hết khi có tín hiệu yếu (luật thoát trên; dao găm, cường độ yếu thêm giá cắt xuống Kijun).",
        f"Mua gia tăng: mã đang theo dõi có KL ≥ {ADD_VOLUME} lần TB20 và nến xanh mạnh (tăng ≥ {ADD_CANDLE}%) → mục mới trên mục cũ, "
        f"mục tiêu cản đầu tiên cách ≥ {g(trade_levels.REWARD_RISK * trade_levels.STOP_ATR)} ATR, chạm là bán hết.",
        f"Luôn tự động: quét {SCAN_EVERY} phút một lần trong phiên ({_session_text()}, thứ Hai – thứ Sáu), ngoài giờ quét lại khi kho "
        "có phiên mới; giữa hai lần quét, giá realtime chạm cắt lỗ hoặc mục tiêu thì xử lý và báo ngay.",
    ]


def os_messages(added, closed, partial=()):
    """Chữ thông báo Windows, cùng cách viết với SignalCore.message (signal-core.js) để thông báo trong trang và thông báo
    Windows giống nhau. partial: mục vừa bán 1/2 ở mục tiêu."""
    msgs = []
    for a in added:
        sym = _sym(a["ticker"])
        levels = " · ".join(x for x in (f"Cắt lỗ {vn(a['stop'])}" if a.get("stop") else "",
                                        f"Mục tiêu {vn(a['target'])}" if a.get("target") else "") if x)
        head = "Gia tăng" if a.get("kind") == "add" else "Điểm mua"
        msgs.append({"title": f"{head}: {sym} giá {vn(a['price'])}",
                     "body": " — ".join(x for x in (levels, a.get("note")) if x), "tag": f"{sym}-{a.get('kind', 'buy')}"})
    for p in partial:
        sym = _sym(p["ticker"])
        ch = p.get("change")
        msgs.append({"title": f"Bán 1/2 {sym}" + (f" ({pct(ch, 2)})" if ch is not None else ""), "body": p.get("note") or "",
                     "tag": f"{sym}-half"})
    for c in closed:
        sym = _sym(c["ticker"])
        ch = c.get("change")
        head = CLOSE_LABEL.get(c.get("status"), CLOSE_LABEL["removed"])
        msgs.append({"title": f"{head} {sym}" + (f" ({pct(ch, 2)})" if ch is not None else ""), "body": c.get("note") or "",
                     "tag": f"{sym}-{c.get('status', 'removed')}"})
    if len(msgs) > MAX_OS_TOASTS:
        rest = msgs[MAX_OS_TOASTS - 1:]
        msgs = msgs[:MAX_OS_TOASTS - 1] + [{"title": f"Tín hiệu: thêm {len(rest)} thay đổi khác",
                                            "body": "; ".join(m["title"] for m in rest)[:NOTE_MAX], "tag": "more"}]
    return msgs


class SignalService:
    """app.extensions["signals"]. Không gọi mạng khi tạo; chỉ scan() mới lọc (và có thể hỏi VPS), watch_live() mới đăng ký giá
    DNSE.

    notifier: đối tượng có show(messages) (os_notify.WindowsToast), do signals.start gắn khi chạy run.py; None thì không báo về
    máy (CLI, test)."""

    def __init__(self, folder, notifier=None):
        self.path = os.path.join(folder, "signals.json")
        self.notifier = notifier
        self._file_lock = threading.Lock()
        self._scan_lock = threading.Lock()
        self._has_table = False
        self._live_sub = None  # đăng ký giá DNSE của mã đang theo dõi (watch_live), một Subscriber dùng chung kết nối của app
        self._live_syms = frozenset()
        self._live = {}  # lần xem giá realtime gần nhất: {"at", "checked"}

    # ----- File trạng thái -----
    def _read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        return data if isinstance(data, dict) else {}

    def _write(self, data):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def state(self):
        st = self._read().get("state")
        return st if isinstance(st, dict) else {}

    def _save_state(self, **changes):
        with self._file_lock:
            data = self._read()
            data.pop("config", None)  # file trước 26/12/2026 còn chu kỳ, tự quét, bật thông báo: nay luôn tự động
            data["state"] = {**(data.get("state") if isinstance(data.get("state"), dict) else {}), **changes}
            self._write(data)

    # ----- Bảng signal_entries -----
    def _check_table(self):
        if self._has_table:
            return
        try:
            self._has_table = inspect(db.engine).has_table(SignalEntry.__tablename__)
        except SQLAlchemyError as exc:
            raise SignalError(f"Không đọc được database: {exc}") from exc
        if not self._has_table:
            raise SignalError("Chưa có bảng signal_entries trong database: chạy `flask --app run.py db upgrade`")

    def _rows(self):
        self._check_table()
        return list(db.session.execute(select(SignalEntry)).scalars())

    def _get(self, entry_id):
        self._check_table()
        row = db.session.get(SignalEntry, entry_id)
        if row is None:
            raise ValueError(f"Mục {entry_id} không có trong danh sách tín hiệu")
        return row

    @staticmethod
    def _log(row, kind, text, stamp):
        """Ghi một dòng lịch sử thay đổi của mục (bảng signal_events)."""
        row.events.append(SignalEvent(kind=kind, text=text[:NOTE_MAX], at=stamp))

    @staticmethod
    def _order(rows):
        """Mục đang theo dõi trước: gom theo mã (mã có mục mới nhất lên đầu), trong một mã mục mới nằm trên mục cũ. Sau đó
        MAX_CLOSED mục đã đóng, mới đóng trước."""
        active = [r for r in rows if r.status == "active"]
        newest = defaultdict(lambda: datetime.min)
        for r in active:
            newest[r.ticker] = max(newest[r.ticker], r.signaled_at or datetime.min)
        active.sort(key=lambda r: (newest[r.ticker], r.ticker, r.signaled_at or datetime.min, r.id or 0), reverse=True)
        closed = sorted((r for r in rows if r.status != "active"),
                        key=lambda r: (r.removed_at or datetime.min, r.id or 0), reverse=True)
        return active + closed[:MAX_CLOSED]

    def entries(self):
        """Danh sách mục kèm tên, sàn, % thay đổi, giá hiện tại, cách thoát, lịch sử thay đổi (thứ tự xem _order).

        now_price: mục đang theo dõi là giá lúc quét gần nhất; mục đã đóng là giá đóng cửa mới nhất trong kho (theo dõi giá sau
        khi đóng; trang thay bằng giá realtime nếu có)."""
        rows = self._rows()
        extra = {id(d) for d, _ in duplicates(rows)}  # bản ghi trùng chờ lần quét kế tiếp xóa: không hiện
        rows = self._order([r for r in rows if id(r) not in extra])
        syms = sorted({_sym(r.ticker) for r in rows})
        # Theo sàn đang niêm yết: mục báo trước khi mã đổi sàn vẫn mở đúng biểu đồ, đúng giá realtime
        listed = {s: (t, n) for s, t, n in db.session.execute(
            select(Symbol.symbol, Symbol.ticker, Symbol.name).where(Symbol.symbol.in_(syms), Symbol.active.is_(True))).all()} if rows else {}
        closes = store.last_closes(_sym(r.ticker) for r in rows if r.status != "active")
        out = []
        for r in rows:
            sym = _sym(r.ticker)
            ticker, name = listed.get(sym, (r.ticker, None))
            exch = ticker.partition(":")[0]
            active = r.status == "active"
            out.append({
                "id": r.id, "ticker": ticker, "symbol": sym, "exchange": exch, "name": name,
                "kind": r.kind or "buy", "strategy": r.strategy, "strategy_name": STRATEGY_NAMES.get(r.strategy),
                "status": r.status, "price": r.price, "support": r.support, "resistance": r.resistance,
                "atr": r.atr, "stop": r.stop, "target": r.target, "target_auto": r.target_auto, "target_src": r.target_src,
                "target_manual": bool(r.target_manual), "last_price": r.last_price,
                "now_price": r.last_price if active else closes.get(sym),
                "half_price": r.half_price, "half_at": _iso(r.half_at), "change": _change(r, r.last_price), "note": r.note,
                "exit_rule": exit_rule(r.strategy),
                "signaled_at": _iso(r.signaled_at), "removed_at": _iso(r.removed_at), "updated_at": _iso(r.updated_at),
                "history": [{"at": _iso(e.at), "kind": e.kind, "text": e.text} for e in r.events],
            })
        return out

    def remove(self, entry_id):
        """Xóa hẳn một mục khỏi danh sách (nút ✕ trên trang), cùng lịch sử của nó."""
        db.session.delete(self._get(entry_id))
        db.session.commit()

    def set_note(self, entry_id, note):
        """Người dùng tự sửa ghi chú (yêu cầu 26/12/2026). Khi mục đóng, lý do đóng được thêm vào trước ghi chú, không xóa ghi chú."""
        if not isinstance(note, str):
            raise ValueError("Ghi chú phải là chữ")
        note = " ".join(note.split())  # gộp khoảng trắng, bỏ xuống dòng: ô ghi chú hiện một đoạn
        if len(note) > NOTE_MAX:
            raise ValueError(f"Ghi chú tối đa {NOTE_MAX} ký tự (đang {len(note)})")
        row = self._get(entry_id)
        if (row.note or "") == note:
            return
        row.note = note or None
        self._log(row, "note", f"Sửa ghi chú: {note}" if note else "Xóa ghi chú", _utc_naive(_vn_now()))
        db.session.commit()

    def set_target(self, entry_id, value):
        """Người dùng sửa tay mục tiêu (đồng) khi máy đặt sai (yêu cầu 26/12/2026); None hoặc "" là trả về mục tiêu tự tính.
        Chỉ sửa mục đang theo dõi, chưa bán 1/2. Lần quét sau không ghi đè số tự sửa."""
        row = self._get(entry_id)
        if row.status != "active":
            raise ValueError("Chỉ sửa được mục tiêu của mục đang theo dõi")
        if row.half_price:
            raise ValueError("Mục này đã bán 1/2 ở mục tiêu, phần còn lại giữ tới tín hiệu yếu: không sửa mục tiêu nữa")
        old = row.target
        if value is None or value == "":
            row.target, row.target_manual = row.target_auto, False
            text = f"Trả về mục tiêu tự tính {vn(row.target)}" + (f" ({row.target_src})" if row.target_src else "")
        else:
            try:
                v = float(value)
            except (TypeError, ValueError):
                raise ValueError("Mục tiêu phải là số (đồng)") from None
            if not math.isfinite(v) or v <= 0:
                raise ValueError("Mục tiêu phải lớn hơn 0")
            if row.stop and v <= row.stop:
                # Chặn nhầm đơn vị: nhập 31,5 (nghìn đồng) thay vì 31500 sẽ nằm dưới cắt lỗ
                raise ValueError(f"Mục tiêu phải trên giá cắt lỗ {vn(row.stop)} (giá theo đồng, ví dụ 31500)")
            row.target, row.target_manual = round(v, 2), True
            text = f"Sửa tay mục tiêu {vn(old)} → {vn(row.target)}" if old else f"Sửa tay mục tiêu {vn(row.target)}"
        if row.target != old:
            self._log(row, "target", text, _utc_naive(_vn_now()))
        db.session.commit()

    def overview(self):
        st = self.state()
        return {
            "rules": rules(),
            "entries": self.entries(),
            "state": {**st, "next_scan": self.next_scan(_vn_now(), st), "running": self._scan_lock.locked(),
                      "live_check": dict(self._live)},
            "limits": {"max_closed": MAX_CLOSED, "max_active": MAX_ACTIVE, "max_new_per_scan": MAX_NEW_PER_SCAN,
                       "scan_every": SCAN_EVERY, "session": _session_text(), "stop_pct": STOP_COST,
                       "live": current_app.extensions.get("dnse") is not None, "os_notify": self.os_notify_ready()},
        }

    # ----- Thông báo về máy -----
    def os_notify_ready(self):
        return bool(self.notifier and self.notifier.available())

    def _notify(self, added, closed, partial=()):
        if not (self.os_notify_ready() and (added or closed or partial)):
            return
        try:
            self.notifier.show(os_messages(added, closed, partial))
        except Exception as exc:  # noqa: BLE001 — thông báo hỏng không được làm hỏng lần quét đã lưu
            log.warning("Tín hiệu: không gửi được thông báo Windows: %s", exc)

    # ----- Lịch quét -----
    def next_scan(self, now, st=None):
        """Giờ VN (HH:MM) của lần quét định kỳ kế tiếp trong phiên hôm nay, hoặc None (ngoài giờ)."""
        st = st if st is not None else self.state()
        if not in_session(now):
            return None
        last = st.get("last_scan_ts")
        at = now if not last else max(now, datetime.fromtimestamp(last, VN_TZ) + timedelta(minutes=SCAN_EVERY))
        return at.strftime("%H:%M") if in_session(at) else None

    def due(self, now):
        """Lý do cần quét lúc này (chuỗi), hoặc None."""
        st = self.state()
        last = st.get("last_scan_ts")
        if in_session(now) and (not last or now.timestamp() - last >= SCAN_EVERY * 60):
            return "định kỳ trong phiên"
        latest = store.latest_times()
        store_time = max(latest.values()) if latest else None
        if store_time and store_time != st.get("store_time"):
            return "kho có phiên mới"
        return None

    # ----- Quét -----
    def scan(self, reason="tự động", now=None):
        """Lọc lại và cập nhật danh sách. Trả {added, closed, partial, updated, matched, live, warnings, at}. Ném SignalBusy nếu
        đang quét hoặc đang xem giá realtime."""
        if not self._scan_lock.acquire(blocking=False):
            raise SignalBusy("Đang quét, chờ vài giây")
        try:
            with exclusive("signals", os.path.dirname(self.path)) as ok:
                if not ok:
                    raise SignalBusy("Server khác đang quét cùng database")
                # MySQL đọc theo ảnh chụp lúc giao dịch bắt đầu (due() đã mở giao dịch): bỏ ảnh cũ để thấy mục server kia vừa ghi
                db.session.rollback()
                return self._scan(reason, now or _vn_now())
        except Exception as exc:
            db.session.rollback()
            if not isinstance(exc, (SignalError, SignalBusy, ValueError)):
                self._save_state(error=f"{type(exc).__name__}: {str(exc)[:200]}", error_at=(now or _vn_now()).isoformat())
            raise
        finally:
            self._scan_lock.release()

    def _scan(self, reason, now):
        started = time.monotonic()
        rows = self._tidy(self._rows())
        active = [r for r in rows if r.status == "active"]
        common = {"live": "auto", "now": now, "live_max_age": LIVE_MAX_AGE}
        buy = filters.run(BUY_SPEC, track={_sym(r.ticker) for r in active}, extra=_plan, **common)
        tracked = buy["tracked"]
        warnings = list(buy["warnings"])
        stamp, today = _utc_naive(now), now.date()

        # 1. Mục đang theo dõi: cập nhật giá, cắt lỗ về giá vào − 4%, chạm cắt lỗ thì chấm dứt, chạm mục tiêu thì bán 1/2
        #    (điểm mua Ichimoku) hoặc đóng.
        closed, partial, stopped, updated = [], [], set(), 0
        for row in active:
            info = tracked.get(_sym(row.ticker))
            if not info:
                continue  # mã không còn trong kho/danh sách mã: giữ nguyên, lần sau xét lại
            price = info["close"]
            row.last_price = price
            updated += 1
            extra = info.get("extra") or {}
            if row.stop is None and row.strategy is None:
                self._fill(row, extra, stamp)  # mục trước 26/12/2026 chưa có ATR: lấy ATR hiện tại, tính mục tiêu một lần
            if row.strategy and row.target is None and not row.target_manual and extra.get("candles"):
                # Mục Ichimoku thêm trước luật "luôn đặt mục tiêu" (26/12/2026): tính theo giá vào ở nến hiện tại
                target, src = ichimoku_tp.target_at(extra["candles"], row.price)
                row.target_auto, row.target_src = _r2(target), src
                row.target = row.target_auto
                if target:
                    self._log(row, "target", f"Mục tiêu tự tính {vn(target)} ({src})", stamp)
            self._restop(row, stamp)
            if self._step(row, price, _exit_data(extra), stamp, closed, partial) == "removed":
                stopped.add(row.ticker)

        # 2. Mua gia tăng: mã đang theo dõi (kể cả vừa đóng có lời, trừ vừa chấm dứt có lỗ), chưa có mục mới hôm nay.
        #    Mọi phép "đã có chưa" so theo mã trần: mã đổi sàn vẫn là một mã.
        signaled_today = {_sym(r.ticker) for r in rows if _vn_date(r.signaled_at) == today}
        holders = {r.ticker for r in active} - stopped
        adds = []
        if holders:
            res = filters.run(ADDON_SPEC, only={_sym(t) for t in holders}, extra=_plan, **common)
            adds = [it for it in res["items"] if it["symbol"] not in signaled_today]

        # 3. Điểm mua mới.
        open_now = {_sym(r.ticker) for r in rows if r.status == "active"}
        closed_today = {_sym(r.ticker) for r in rows if r.status != "active" and _vn_date(r.removed_at) == today}
        dry = filters.run(DRY_SPEC, extra=_plan, **common)
        ichi = {it["symbol"] for it in buy["items"]}
        found = buy["items"] + [{**it, "dry": True} for it in dry["items"] if it["symbol"] not in ichi]
        fresh = [it for it in found if it["symbol"] not in open_now and it["symbol"] not in closed_today]
        fresh, user_filter = self._user_filter(fresh, common, warnings)
        names = {it["symbol"] for it in fresh + adds}
        groups = self._labels(GROUP_PRESETS, names, common)
        tested = self._labels(TESTED_PRESETS, names, common)
        hits = lambda it: 1 if it.get("dry") else it["checks"][0]["value"] or 0  # noqa: E731 — số chiến lược Ichimoku đạt
        fresh.sort(key=lambda it: (-len(tested.get(it["ticker"], [])), -len(groups.get(it["ticker"], [])), -hits(it), -it["liquidity"]))
        room = max(0, MAX_ACTIVE - len(open_now))
        if fresh and room < min(len(fresh), MAX_NEW_PER_SCAN):
            warnings.append(f"Đang theo dõi {len(open_now)} mục (tối đa {MAX_ACTIVE}): chỉ thêm {room} điểm mua mới")

        added = []
        for it in adds:
            ch = it["checks"]
            head = f"Gia tăng: KL {vn(ch[0]['value'], 1)}× TB20, {pct(ch[1]['value'])}"
            added.append(self._add(it, "add", stamp, _join(head, ", ".join(groups.get(it["ticker"], [])))))
        for it in fresh[:min(MAX_NEW_PER_SCAN, room)]:
            added.append(self._add(it, "buy", stamp, buy_note((it.get("extra") or {}).get("ichi"), groups.get(it["ticker"], []),
                                                               tested.get(it["ticker"], []))))

        # 4. Giữ MAX_CLOSED mục đã đóng gần nhất (xóa kèm lịch sử).
        done = sorted((r for r in rows if r.status != "active"), key=lambda r: (r.removed_at or datetime.min, r.id or 0),
                      reverse=True)
        for r in done[MAX_CLOSED:]:
            db.session.delete(r)
        db.session.commit()

        summary = {
            "at": now.isoformat(), "reason": reason, "added": added, "closed": closed, "partial": partial, "updated": updated,
            "matched": len(found), "scanned": buy["scanned"], "live": buy["live"], "filter": user_filter, "warnings": warnings,
            "elapsed_ms": round((time.monotonic() - started) * 1000),
        }
        self._save_state(last_scan_ts=now.timestamp(), last_scan=now.isoformat(), store_time=buy["store_time"],
                         last=summary, error=None)
        log.info("Tín hiệu (%s): %d mã đạt điểm mua, thêm %d, bán 1/2 %d, đóng %d", reason, len(found), len(added),
                 len(partial), len(closed))
        self._notify(added, closed, partial)
        return summary

    def _tidy(self, rows):
        """Đầu mỗi lần quét: đổi mục sang sàn mới nếu mã đã chuyển sàn, xóa bản ghi trùng (duplicates). Trả các mục còn lại."""
        moved = store.moved_tickers()
        for r in rows:
            r.ticker = moved.get(r.ticker, r.ticker)
        dup = duplicates(rows)
        for r, keep in dup:
            log.info("Tín hiệu: xóa mục trùng #%s %s (giữ #%s)", r.id, r.ticker, keep.id)
            db.session.delete(r)
        gone = {id(r) for r, _ in dup}
        return [r for r in rows if id(r) not in gone]

    # ----- Giá realtime giữa hai lần quét -----
    def watch_live(self, now=None):
        """Luồng nền gọi mỗi phút khi chưa tới lượt quét: giá realtime DNSE của mã đang theo dõi chạm cắt lỗ hoặc mục tiêu thì bán
        1/2 hoặc đóng ngay và báo, không chờ lần quét kế tiếp (người dùng 26/12/2026: "khi vi phạm thì thông báo và chuyển
        đổi"). Chỉ trong phiên, khi app có DNSE, và chỉ dùng giá khớp của hôm nay. Tín hiệu yếu theo Kijun / mây cần nến nên vẫn
        chờ lần quét. Dùng chung kết nối DNSE của app (một Subscriber), ngoài phiên thì bỏ đăng ký.
        Trả {checked, closed, partial}, hoặc None nếu lượt này không xem."""
        now = now or _vn_now()
        stream = current_app.extensions.get("dnse")
        if stream is None:
            return None
        if not in_session(now):
            self._unwatch(stream)
            return None
        if not self._scan_lock.acquire(blocking=False):
            return None  # đang quét: lần quét tự xử lý
        try:
            with exclusive("signals", os.path.dirname(self.path)) as ok:
                if not ok:
                    return None  # server khác đang xử lý cùng danh sách
                db.session.rollback()  # như scan(): đọc bản mới nhất, khỏi đóng lại mục server kia vừa đóng
                return self._watch_live(stream, now)
        except Exception:
            db.session.rollback()
            raise
        finally:
            self._scan_lock.release()

    def _watch_live(self, stream, now):
        rows = [r for r in self._rows() if r.status == "active"]
        self._rewatch(stream, {_sym(r.ticker): r.ticker for r in rows})
        stamp, today = _utc_naive(now), now.date()
        closed, partial, checked = [], [], 0
        for row in rows:
            q = stream.quote(_sym(row.ticker))
            t = q.get("time") if q else None
            if not q or not q.get("price") or not t or datetime.fromtimestamp(t / 1000, VN_TZ).date() != today:
                continue  # chưa có giá, hoặc giá khớp của phiên trước
            checked += 1
            self._restop(row, stamp)
            self._step(row, q["price"], None, stamp, closed, partial)
        db.session.commit()
        self._live = {"at": now.isoformat(), "checked": checked}
        if closed or partial:
            log.info("Tín hiệu (giá realtime): bán 1/2 %d, đóng %d", len(partial), len(closed))
            self._notify([], closed, partial)
        return {"checked": checked, "closed": closed, "partial": partial}

    def _rewatch(self, stream, wanted):
        """Đăng ký lại giá DNSE khi danh sách mã đang theo dõi đổi. wanted: {mã: ticker}."""
        syms = frozenset(wanted)
        if syms == self._live_syms and (self._live_sub is not None or not syms):
            return
        self._unwatch(stream)
        if syms:
            self._live_sub, self._live_syms = stream.subscribe(wanted), syms

    def _unwatch(self, stream):
        if self._live_sub is not None:
            stream.unsubscribe(self._live_sub)
        self._live_sub, self._live_syms = None, frozenset()

    # ----- Luật của một mục -----
    def _restop(self, row, stamp):
        """Cắt lỗ của mục là giá vào − 4% (stop_of); mục thêm trước luật này (cắt lỗ theo tài liệu hoặc 2 ATR) đổi ở lần quét /
        lần xem giá đầu tiên. Ghi lịch sử khi đổi."""
        want = stop_of(row.price, row.ticker)
        if row.stop is not None and abs(row.stop - want) < 0.005:
            return
        text = f"Cắt lỗ {vn(row.stop)} → {vn(want)}" if row.stop else f"Cắt lỗ {vn(want)}"
        row.stop = want
        self._log(row, "stop", f"{text} ({STOP_TEXT})", stamp)

    def _step(self, row, price, snap, stamp, closed, partial):
        """Làm theo _exit ở giá này: bán 1/2 hoặc đóng hẳn, lý do đứng trước ghi chú cũ, ghi lịch sử; thêm vào partial / closed.
        Trả status của _exit (None nếu không làm gì)."""
        status, why = self._exit(row, price, snap)
        if not status:
            return None
        row.last_price = price
        if status == "half":
            # Bán 1/2 ở đúng mục tiêu (lệnh chờ bán ở mục tiêu), như cách đo trong docs/bo-loc-va-tin-hieu.md
            row.half_price, row.half_at, row.note = row.target, stamp, _join(why, row.note)
            self._log(row, "half", why, stamp)
            partial.append({"ticker": row.ticker, "note": row.note, "change": _change(row, row.target)})
        else:
            row.status, row.removed_at, row.note = status, stamp, _join(why, row.note)
            self._log(row, "close", f"{CLOSE_LABEL[status]}: {why}", stamp)
            closed.append({"ticker": row.ticker, "status": status, "note": row.note, "change": _change(row, price)})
        return status

    @staticmethod
    def _user_filter(items, common, warnings):
        """Bộ lọc người dùng chọn cho trang Tín hiệu ở trang Bộ lọc (bộ lọc đã lưu, cột Tín hiệu; người dùng yêu cầu 26/12/2026):
        chỉ giữ điểm mua mới đạt cả bộ lọc đó. Không lọc mục đang theo dõi. Trả (items, {name, kept, of} hoặc None nếu chưa chọn).
        Bộ lọc không chạy được (tiêu chí đã bỏ...) thì không thêm điểm mua mới lần này và báo trong warnings, không âm thầm bỏ lọc."""
        svc = current_app.extensions.get("saved_filters")
        spec = svc.spec_for("signals") if svc else None
        if spec is None:
            return items, None
        info = {"name": spec["name"], "kept": 0, "of": len(items)}
        if not items:
            return items, info
        try:
            res = filters.run(spec, only={it["symbol"] for it in items}, **common)
        except ValueError as exc:
            warnings.append(f"Bộ lọc {spec['name']} không chạy được ({exc}): lần quét này không thêm điểm mua mới")
            return [], {**info, "error": str(exc)}
        warnings.extend(w for w in res["warnings"] if w not in warnings)
        keep = {it["ticker"] for it in res["items"]}
        out = [it for it in items if it["ticker"] in keep]
        return out, {**info, "kept": len(out)}

    @staticmethod
    def _labels(presets, symbols, common):
        """{ticker: ["Nhóm 1", ...]}: bộ lọc mẫu nào trong presets cũng đạt, chỉ xét các mã đưa vào."""
        out = defaultdict(list)
        for preset, label in presets if symbols else ():
            for it in filters.run({"preset": preset}, only=symbols, **common)["items"]:
                out[it["ticker"]].append(label)
        return out

    @staticmethod
    def _exit(row, price, snap):
        """(status, lý do) nếu mục phải làm gì ở giá này, không thì (None, None). "target" / "removed" là đóng hẳn (chốt lời hoàn
        toàn / chấm dứt; lời lỗ tính cả phần đã bán 1/2, _blend); "half" là bán 1/2 ở mục tiêu, mục vẫn theo dõi.
        - Mọi mục: giá chạm cắt lỗ (giá vào − 4%) thì đóng hẳn.
        - Điểm mua Ichimoku (người dùng chốt 26/12/2026: "thông thường bán 1 nửa, đến khi yếu thì bán hết"): giá chạm mục tiêu
          thì bán 1/2; phần còn lại bán hết khi có tín hiệu yếu = luật thoát của tài liệu (vượt mây: Chikou chui mây; song kiếm,
          breakout: giá cắt xuống Kijun; Nền khô: giá dưới MA20), dao găm / cường độ yếu sau khi bán 1/2 thêm giá cắt xuống Kijun (HALF_KIJUN).
        - Mục gia tăng, mục cũ bán hết ở mục tiêu.
        snap None (xem giá realtime): không có Kijun, mây nên chỉ xét cắt lỗ và mục tiêu."""
        sid, snap = row.strategy, snap or {}
        outcome = "target" if _blend(row, price) > row.price else "removed"
        target_src = "tự chỉnh" if row.target_manual else row.target_src
        if row.stop and price <= row.stop:
            return outcome if row.half_price else "removed", f"Chạm cắt lỗ {vn(row.stop)} ({STOP_TEXT}), giá {vn(price)}"
        level = snap.get("chikou_cloud")
        if sid == "cloud" and level and price < level:
            return outcome, f"Chikou chui mây (đỉnh mây ở vị trí Chikou {vn(level)}), giá {vn(price)}"
        kijun = snap.get("kijun")
        weak_kijun = sid in ("swords", "breakout") or (row.half_price and sid in HALF_KIJUN)
        if weak_kijun and kijun and price < kijun:
            return outcome, f"Giá cắt xuống Kijun {vn(kijun)}, giá {vn(price)}"
        ma20 = snap.get("ma20")
        if sid == DRY and ma20 and price < ma20:
            return outcome, f"Giá xuống dưới MA20 {vn(ma20)}, giá {vn(price)}"
        if row.target and price >= row.target and not row.half_price:
            if sid:
                return "half", f"Bán 1/2 ở mục tiêu {vn(row.target)} ({target_src}), giá {vn(price)}"
            return "target", f"Chốt lời hoàn toàn ở mục tiêu {vn(row.target)} ({target_src}), giá {vn(price)}"
        return None, None

    def _fill(self, row, plan, stamp=None):
        """Mục gia tăng, mục cũ: ATR, mục tiêu (cản đầu tiên đủ biên) theo giá vào của mục (giữ mục tiêu người dùng đã tự sửa).
        stamp: ghi lịch sử (mục cũ được tính bổ sung)."""
        a = (plan or {}).get("atr")
        if not a:
            return
        row.atr = _r2(a)
        target, src = trade_levels.pick_target(plan["levels"], row.price, a)
        row.target_auto, row.target_src = _r2(target), src
        if not row.target_manual:
            row.target = row.target_auto
        if stamp and target:
            self._log(row, "target", f"Mục tiêu tự tính {vn(target)} ({src})", stamp)

    @staticmethod
    def _fill_ichi(row, snap):
        """Điểm mua Ichimoku: chiến lược chính, mục tiêu của ichimoku_tp.target_of (cản cứng, đỉnh gần nhất hoặc nhịp đo)."""
        row.strategy, row.atr = ichimoku_tp.primary(snap["hits"]), _r2(snap["atr"])
        row.target_auto, row.target_src = _r2(snap["target"]), snap["target_src"]
        row.target = row.target_auto

    def _add(self, it, kind, stamp, note):
        row = SignalEntry(ticker=it["ticker"], kind=kind, status="active", price=it["close"], last_price=it["close"],
                          support=it["support"], resistance=it["resistance"], target_manual=False, note=note or None,
                          signaled_at=stamp)
        plan = it.get("extra") or {}
        snap = plan.get("ichi")
        if it.get("dry"):
            row.strategy, row.atr = DRY, _r2(plan.get("atr"))
            target, src = ichimoku_tp.target_at(plan["candles"], row.price) if plan.get("candles") else (None, None)
            row.target_auto, row.target_src = _r2(target), src
            row.target = row.target_auto
        elif kind == "buy" and snap and snap["hits"]:
            self._fill_ichi(row, snap)
        else:
            self._fill(row, plan)
        row.stop = stop_of(row.price, row.ticker)
        # Dữ liệu đã báo (giữ nguyên dù về sau mục tiêu, cắt lỗ, ghi chú đổi)
        head = "Báo gia tăng" if kind == "add" else " ".join(x for x in ("Báo mua", STRATEGY_NAMES.get(row.strategy)) if x)
        levels = [f"giá vào {vn(row.price)}", f"cắt lỗ {vn(row.stop)} ({STOP_TEXT})"]
        if row.target:
            levels.append(f"mục tiêu {vn(row.target)}" + (f" ({row.target_src})" if row.target_src else ""))
        levels += [f"{name} {vn(v)}" for name, v in (("hỗ trợ", row.support), ("kháng cự", row.resistance)) if v]
        self._log(row, kind, f"{head}: {', '.join(levels)}" + (f" — {note}" if note else ""), stamp)
        db.session.add(row)
        return {"ticker": row.ticker, "kind": kind, "strategy": row.strategy, "price": row.price, "support": row.support,
                "resistance": row.resistance, "stop": row.stop, "target": row.target, "note": row.note}

    # ----- Luồng nền -----
    def loop(self, app):
        time.sleep(START_DELAY)
        while True:
            try:
                with app.app_context():
                    now = _vn_now()
                    reason = self.due(now)
                    if reason:
                        self.scan(reason, now)
                    else:
                        self.watch_live(now)
            except SignalBusy:
                pass
            except SignalError as exc:
                log.warning("Tín hiệu: %s", exc)
                time.sleep(15 * 60)  # chưa có bảng: khỏi báo mỗi phút
            except Exception as exc:  # noqa: BLE001 — luồng nền không được chết
                log.exception("Tín hiệu: lỗi khi quét: %s", exc)
            finally:
                with app.app_context():
                    db.session.remove()
            time.sleep(CHECK_EVERY)


def start(app, page_url=None):
    """Bật luồng quét tín hiệu và thông báo Windows (run.py gọi). page_url: trang Tín hiệu, mở khi bấm thông báo.
    SIGNAL_SCAN=0 thì không quét tự động (server thử nghiệm). Trả SignalService hoặc None."""
    svc = app.extensions["signals"]
    if os_notify.available():
        svc.notifier = os_notify.WindowsToast(page_url)
    if not app.config.get("SIGNAL_SCAN", True):
        print(" * Tín hiệu: tắt quét tự động (SIGNAL_SCAN=0)")
        return None
    threading.Thread(target=svc.loop, args=(app,), name="signal-scan", daemon=True).start()
    print(f" * Tín hiệu: quét {SCAN_EVERY} phút một lần trong phiên {_session_text()}, ngoài giờ quét lại khi kho có phiên mới; "
          "giữa hai lần quét xem giá realtime DNSE để cắt lỗ / chốt lời ngay")
    return svc
