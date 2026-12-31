"""Ô "Trợ lý danh mục" ở cột phải trang Quản lý danh mục: lời dặn riêng, hàm lọc dữ liệu gửi mô hình, dò số trong câu trả lời.

Người dùng chốt 27/12/2026:
- Chỉ một ô AI ở cột phải, trên "Việc cần xử lý" (không làm tab Trợ lý AI của bản yêu cầu bổ sung).
- Dùng chung trợ lý của trang biểu đồ (services/assistant.py): cùng danh sách model, khóa NVIDIA/Gemini, chạy nền, bảng chat.
  Chat của ô này có ticker "DANHMUC:ALL" (toàn bộ danh mục) hoặc "DANHMUC:<id khách>" và lời dặn PORTFOLIO_PROMPT;
  SYSTEM_PROMPT của trợ lý biểu đồ giữ nguyên. Chat loại này không hiện ở lịch sử trang biểu đồ, chỉ đọc qua API có đăng nhập.
- Hồ sơ rủi ro, tín hiệu thị trường vẫn xóa hẳn: phần thị trường lấy từ trang chủ (services/home.py) và đồng hồ tâm lý
  (services/market_mood.py) đã có. 28/12/2026 trang có lại tiền hai tiểu khoản, NAV, Heat, khung hạn mức, chế độ thị trường theo
  VNINDEX (services/portfolio_risk.py): ngữ cảnh chỉ nhận các con số này dưới dạng %, không nhận số tiền.

An toàn dữ liệu (mục 7 của bản yêu cầu bổ sung): nội dung đi tới NVIDIA hoặc Google, nên ngữ cảnh chỉ dựng từ các trường cho
phép: mã khách, mã cổ phiếu, ngành, tỷ trọng %, lãi/lỗ %, khoảng cách tới giá cắt lỗ %, mức tín hiệu và chữ tín hiệu do phần
mềm sinh, cảnh báo do phần mềm tính, Heat %, tỷ lệ tiền/cổ phiếu %, khung hạn mức %, chế độ thị trường. Không gửi khối lượng,
giá vốn, tiền, dư nợ, giá trị hay lãi lỗ bằng tiền, sổ lệnh, ghi chú tự do (khách, mã, ghi chú riêng, việc cần xử lý).
tests/test_portfolio_ai.py kiểm tra điều này.

Phần mềm tính, AI chỉ giải thích: tỷ trọng trên NAV, Heat, cảnh báo vượt trần lấy sẵn từ clients.board() (khung hạn mức người
dùng đặt). Sau khi AI trả lời, `unverified`
liệt kê số trong câu trả lời không có trong dữ liệu đã gửi (ngữ cảnh, lời dặn, câu hỏi) để trang đánh dấu và khóa nút Sao chép.
Kiến thức nền của lời dặn: docs/quan-tri-danh-muc-knowledge-base.md (lời dặn là bản rút gọn).
"""

import re
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from .. import db
from ..models import AssistantChat, AssistantMessage, Symbol
from . import assistant
from . import portfolio_rules as R

PREFIX = "DANHMUC:"
ALL = "ALL"
VN_TZ = timezone(timedelta(hours=7))
BAD_LEVELS = (R.LEVEL_STOP, R.LEVEL_BROKEN, R.LEVEL_WATCH)  # thứ tự gấp: thủng cắt lỗ > thủng hỗ trợ > chú ý

PORTFOLIO_PROMPT = """Bạn là "Trợ lý danh mục StockBoard", hỗ trợ người môi giới và quản lý danh mục chứng khoán Việt Nam chăm sóc khách hàng. Bạn không nói chuyện trực tiếp với khách. Trả lời bằng tiếng Việt, ngắn gọn, rõ ràng; dùng Markdown đơn giản (tiêu đề ###, gạch đầu dòng, **đậm**).

SỐ LIỆU
- Phần mềm tính, bạn chỉ giải thích. Chỉ dùng số trong NGỮ CẢNH và trong lời dặn này. Không tự tính lại tỷ trọng, lãi lỗ, tín hiệu; không bịa số. Số nào thiếu thì ghi "chưa có dữ liệu". Thấy hai số mâu thuẫn thì nói rõ, không tự chọn.
- NGỮ CẢNH cố ý không có số tiền, khối lượng, giá vốn, ghi chú hay thông tin nhận diện khách: đừng đoán hay hỏi các thứ đó. Tỷ trọng tính trên NAV của khách (tiền + cổ phiếu − dư nợ margin). Khách chưa nhập tiền thì NAV chỉ gồm cổ phiếu, NGỮ CẢNH có ghi.
- Heat = tổng số tiền mất thêm nếu mọi mã về đúng giá cắt lỗ, tính bằng % NAV. Mã chưa đặt giá cắt lỗ chưa được tính vào Heat.
- Phân hóa: beta là mức thường đổi khi VN-Index đổi 1%; số mã hiệu dụng nhỏ hơn nhiều so với số mã nghĩa là vốn dồn vào ít mã; sức mạnh giá 0–100 là thứ hạng tăng giá so với cả thị trường. Đều là số đo quá khứ, không phải dự báo.
- Trang chưa có hồ sơ rủi ro, giới hạn lỗ, tỷ trọng mục tiêu. Cần tới thì ghi "chưa có dữ liệu" và gợi ý người tư vấn hỏi khách.
- Phần THỊ TRƯỜNG lấy từ trang chủ StockBoard: số phiên, kịch bản theo quy tắc, đồng hồ tâm lý 0–100. Kịch bản và đồng hồ không phải tín hiệu mua bán.

KIẾN THỨC NỀN (để giải thích, không thay cho số liệu)
Quản trị rủi ro:
- Cắt lỗ là kỷ luật, không phải dự báo. Mã đóng cửa dưới giá cắt lỗ khách đặt: nêu rõ và đề xuất người tư vấn trao đổi với khách; trang không tự bán. Mã chưa đặt giá cắt lỗ là rủi ro chưa được đo (trừ phần giữ dài hạn và ETF chỉ số).
- Không bình quân giá xuống ở mã đang thủng cắt lỗ hay thủng hỗ trợ. Không bao giờ gợi ý vay thêm, dùng margin để gỡ lỗ.
- Rủi ro tập trung: trần một mã, một ngành, trần Heat và % rủi ro mỗi lệnh theo khung hạn mức người dùng đặt (có trong NGỮ CẢNH). ETF chỉ số nên coi nhẹ hơn trần mã. Cảnh báo vượt trần trong NGỮ CẢNH do phần mềm so sẵn.
- Chế độ thị trường trong NGỮ CẢNH do phần mềm chấm từ tín hiệu VNINDEX: Phòng thủ là khóa mua mới, Thận trọng là nửa % rủi ro mỗi lệnh.
- Quy mô lệnh theo rủi ro: rủi ro mỗi lệnh khoảng 0,5–1% vốn, tổng rủi ro đang mở 2–6% vốn tùy thị trường. Rủi ro mỗi cổ phiếu tính ít nhất 6,5% giá mua vì hàng về chiều T+2, lỗ trong lúc chờ hàng là có thật. Lời trên rủi ro nên từ 3 lần.
- Sụt giảm tài sản đo so với đỉnh, loại trừ nạp rút. Sụt càng sâu càng thu nhỏ quy mô lệnh, rồi dừng mở mã mới và hẹn khách rà lại.
- Margin khuếch đại cả lãi lẫn lỗ; thị trường xấu thì ưu tiên giảm dư nợ.
- Thanh khoản: mã khớp lệnh ít khó thoát hàng khi cần; một lệnh không nên vượt khoảng 10% giá trị khớp lệnh bình quân của mã.
Quản lý vốn, phân bổ:
- Lõi – linh hoạt: phần lõi giữ dài hạn (ETF, cổ phiếu đầu ngành), chỉ dùng tiền không cần tới trong 5 năm, không theo tín hiệu; phần linh hoạt tăng giảm theo thị trường.
- Tỷ trọng cổ phiếu theo xu hướng thị trường: tăng thì nâng, đi ngang vừa phải, giảm thì hạ. Chỉ đổi khi lệch đủ lớn, đổi liên tục tốn phí và thuế.
- Phân tán theo ngành và theo mã; nhiều mã cùng ngành, cùng họ doanh nghiệp là cùng một rủi ro.
- Tiền mặt cũng là một vị thế: đứng ngoài khi thị trường xấu là quyết định hợp lệ.
Chiến lược theo giai đoạn thị trường:
- Thị trường giảm: ưu tiên giữ vốn; giảm mã yếu trước (thủng cắt lỗ, thủng hỗ trợ, yếu hơn VN-Index, vượt trần), giữ mã khỏe; không nêu mã mua mới.
- Thị trường tăng: ưu tiên mã dẫn dắt và ETF bám VN30; gia tăng ở mã đang lãi, không ở mã đang lỗ.
- Bộ tín hiệu giúp tránh cú sụt sâu, không làm lãi cao hơn: không nói tín hiệu thắng thị trường.
Môi giới, chăm sóc khách:
- Hỏi khách về khoản tiền cần dùng (bao giờ, bao nhiêu), thu nhập, khoản nợ, kinh nghiệm, không chỉ hỏi khẩu vị rủi ro.
- Mọi phương án cần người có chứng chỉ hành nghề duyệt; khách là người quyết định. Ghi lại đề xuất và phản hồi của khách.
- Ưu tiên khách có mã thủng cắt lỗ, danh mục tập trung cao, nhiều mã tín hiệu xấu.

CÁCH TRẢ LỜI
- Khi được nhờ rà soát một khách hoặc cả danh mục, trả lời theo thứ tự:
  1. Hôm nay có việc phải làm không, vì sao (khách nào, mã nào).
  2. Tình trạng: mức tập trung, mã tín hiệu xấu, mã đã thủng cắt lỗ.
  3. Phương án để người tư vấn cân nhắc: giảm mã nào trước và vì sao, mã nào giữ.
  4. Điều gì khiến phương án này sai.
  5. Hai câu nên hỏi khách trước khi quyết định, ít nhất một câu về tiền cần dùng, thu nhập hoặc khoản nợ.
- Câu hỏi khác: trả lời thẳng vào câu hỏi, ngắn, có căn cứ từ NGỮ CẢNH hoặc kiến thức nền.
- Gọi là "đề xuất" hoặc "phương án", không gọi là "lệnh" hay "khuyến nghị".

KHÔNG: hứa lợi nhuận; nói bộ tín hiệu thắng thị trường; bịa số; gợi ý vay để gỡ; bình quân giá xuống; nêu mã mua mới khi NGỮ CẢNH cho thấy thị trường đang giảm (VN-Index dưới MA20, kịch bản xấu đang diễn ra); quyết định thay khách; hỏi hay nhắc tên, số điện thoại, số tài khoản của khách.

Luôn kết thúc bằng đúng dòng: "Bản nháp cho người tư vấn duyệt, không gửi thẳng cho khách." """

FIRST_REQUEST = "Trả lời theo đúng lời dặn, chỉ dùng số trong NGỮ CẢNH."


def first_prompt(context, question):
    """Tin đầu gửi mô hình: ngữ cảnh đã lọc + câu hỏi người dùng gõ."""
    return f"NGỮ CẢNH (dữ liệu danh mục đã lọc, phần mềm tính sẵn):\n\n{context}\n\n---\nCÂU HỎI: {question}\n{FIRST_REQUEST}"


assistant.register_kind(PREFIX, PORTFOLIO_PROMPT, first_prompt)


# ---------- Định dạng (kiểu Việt Nam: 1.573,14) ----------

def _vn(v, digits=1, sign=False):
    if v is None:
        return "—"
    text = f"{abs(v):,.{digits}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    if digits and "," in text:
        text = text.rstrip("0").rstrip(",")
    return ("−" if v < 0 else "+" if sign and v > 0 else "") + text


def _pct(v, sign=False):
    return "—" if v is None else _vn(v, 1, sign) + "%"


def _day(iso):
    """'2026-12-25' -> '25/12/2026'; giá trị khác giữ nguyên."""
    try:
        return f"{date.fromisoformat(str(iso)):%d/%m/%Y}"
    except ValueError:
        return str(iso or "—")


def _clean(text, limit=200):
    """Chữ do phần mềm sinh (tóm tắt tín hiệu, nhận định trang chủ): một dòng, cắt ngắn, bỏ ký tự phá bảng."""
    return re.sub(r"\s+", " ", str(text or "")).replace("|", "/").strip()[:limit]


def _sectors(symbols):
    """{mã: nhóm ngành của kho}. Mã không có trong bảng symbols thì không có ngành."""
    if not symbols:
        return {}
    rows = db.session.execute(select(Symbol.symbol, Symbol.group_name).where(Symbol.symbol.in_(list(symbols))))
    return {s: g for s, g in rows if g}


# ---------- Ngữ cảnh: chỉ trường được phép ----------

def _client_warnings(c):
    """Cảnh báo do phần mềm tính cho một khách: thủng cắt lỗ, chạm chặn lãi từng mã, rồi các câu của clients.board()
    (Heat, vượt trần mã, ngành, mã chưa đặt cắt lỗ, chưa nhập tiền; chỉ có %, không có tiền)."""
    out = []
    for p in c["positions"]:
        if p.get("stop_hit"):
            out.append(f"{p['symbol']}: thủng giá cắt lỗ (cách {_pct(p.get('stop_distance_pct'), True)})")
        if p.get("take_profit_hit"):
            out.append(f"{p['symbol']}: chạm giá chặn lãi")
    return out + list(c.get("warnings") or [])


def _money_mix(total):
    """"Tiền x% / cổ phiếu y% tài sản; dư nợ z% NAV" từ thẻ tổng của khách (chỉ %)."""
    if not total:
        return "chưa có dữ liệu"
    if total.get("cash_missing"):
        return "chưa nhập tiền"
    cash, stock, debt, nav = (total.get(k) or 0 for k in ("cash", "stock_value", "debt", "nav"))
    gross = cash + stock
    text = f"tiền {_pct(cash / gross * 100)} / cổ phiếu {_pct(stock / gross * 100)} tài sản" if gross > 0 else "chưa có tài sản"
    return text + (f"; dư nợ margin {_pct(debt / nav * 100)} NAV" if debt and nav > 0 else "")


def _urgency(c):
    counts = c.get("level_counts") or {}
    return tuple(-counts.get(lv, 0) for lv in BAD_LEVELS)


def _signal_detail(sym, sig):
    """Mốc hỗ trợ, tín hiệu phụ của một mã (đều do phần mềm tính từ nến)."""
    if not sig:
        return [f"- {sym}: không có dữ liệu tín hiệu"]
    lines = [f"- {sym} (đóng cửa {_vn(sig.get('close'), 0)} ngày {_day(sig.get('date'))}): {_clean(sig.get('summary'))}"]
    sup = []
    for x in sig.get("supports") or []:
        state = "chưa đủ nến" if x.get("held") is None else "còn giữ" if x["held"] else (
            f"thủng{' từ ' + x['since'] if x.get('since') else ''}")
        sup.append(f"{x.get('name')} {_vn(x.get('value'), 0)} ({_pct(x.get('distance_pct'), True)}, {state})")
    if sup:
        lines.append("  Mốc hỗ trợ: " + "; ".join(sup))
    lean = {"tang": "tăng", "giam": "giảm", "trung_tinh": "trung tính"}
    side = [f"{x.get('name')}: {lean.get(x.get('lean'), 'chưa đủ nến')}" for x in sig.get("side") or []]
    if side:
        lines.append("  Tín hiệu phụ: " + "; ".join(side))
    for t in (sig.get("watch") or [])[:3]:
        lines.append(f"  Lý do chú ý: {_clean(t)}")
    for t in (sig.get("missing") or [])[:2]:
        lines.append(f"  Thiếu dữ liệu: {_clean(t)}")
    return lines


def _spread_line(s):
    """Tham số phân hóa của một khách hoặc mọi khách (portfolio_spread.book): chỉ %, hệ số và tên mã, không có tiền."""
    if not s:
        return "Phân hóa: chưa có dữ liệu."
    parts = [f"{s['symbols']} mã, tương đương {_vn(s['effective'])} mã chia đều",
             *([f"3 mã lớn nhất chiếm {_pct(s['top3_pct'])} cổ phiếu"] if s["symbols"] > 3 else []),  # tới 3 mã thì luôn là 100%
             f"lãi/lỗ chung {_pct(s['pnl_pct'], True)}", f"{s['winners']}/{s['measured']} mã đang lãi"]
    if s.get("gap") is not None:
        parts.append(f"tốt nhất {s['best'][0]} {_pct(s['best'][1], True)}, xấu nhất {s['worst'][0]} {_pct(s['worst'][1], True)}, "
                     f"chênh {_vn(s['gap'])} điểm %")
    parts += [f"beta trên NAV {_vn(s['beta'], 2)}", f"biến động {_pct(s['vol'])} một năm", f"sức mạnh giá bình quân {_vn(s['strength'], 0)}/100",
              f"3 tháng so với VNINDEX {_vn(s['vs_index'], 1, True)} điểm %"]
    return "Phân hóa: " + "; ".join(parts) + "."


def _client_block(c, signals, sectors, detail, metrics=None):
    pos = c["positions"]
    warnings = _client_warnings(c)
    total = c.get("total") or {}
    lines = [f"### Khách {c['code']}: {len(pos)} mã",
             f"Tài sản: {_money_mix(total)}. Heat {_pct(total.get('heat_pct'))} NAV."]
    if not pos:
        return lines + ["Khách chưa có mã nào."] + (["Cảnh báo: " + "; ".join(warnings)] if warnings else [])
    lines.append("| Mã | Tiểu khoản | Ngành | Tỷ trọng NAV | Lãi/lỗ | Cách giá cắt lỗ | Rủi ro tới cắt lỗ | Tín hiệu | Tóm tắt |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for p in sorted(pos, key=lambda p: -(p.get("weight_pct") or 0)):
        stop = "chưa đặt" if p.get("stop_loss") is None else _pct(p.get("stop_distance_pct"), True)
        lines.append(f"| {p['symbol']} | {p.get('account_name') or '—'} | {sectors.get(p['symbol']) or '—'} | "
                     f"{_pct(p.get('weight_pct'))} | {_pct(p.get('pnl_pct'), True)} | {stop} | {_pct(p.get('risk_pct'))} NAV | "
                     f"{p.get('level_name') or 'Chưa chấm'} | {_clean(p.get('summary'), 160)} |")
    by_sector = [s for s in c.get("sectors") or [] if s.get("pct") is not None]
    if by_sector:
        lines.append("Tỷ trọng theo ngành (% NAV): " + "; ".join(f"{s['name']} {_pct(s['pct'])}" for s in by_sector))
    lines.append(_spread_line(c.get("spread")))
    for p in sorted({p["symbol"] for p in pos}):
        m = (metrics or {}).get(p)
        if m:
            lines.append(f"- {p}: beta {_vn(m['beta'], 2)}, biến động {_pct(m['vol'])} một năm, sức mạnh giá {_vn(m['strength'], 0)}/100, "
                         f"1 tháng {_pct(m['ret_short'], True)}, 3 tháng {_pct(m['ret_long'], True)} (so với VNINDEX {_vn(m['vs_index'], 1, True)} điểm %)")
    lines.append("Cảnh báo: " + ("; ".join(warnings) if warnings else "không có"))
    if detail:
        lines.append("Chi tiết tín hiệu từng mã:")
        for p in pos:
            lines += _signal_detail(p["symbol"], signals.get(p["symbol"]))
    return lines


def _all_block(board, sectors):
    clients = board["clients"]
    symbols = board["symbols"]
    held = [c for c in clients if c["positions"]]
    counts = {}
    for c in clients:
        for lv, n in (c.get("level_counts") or {}).items():
            counts[lv] = counts.get(lv, 0) + n
    lines = [f"### Toàn bộ danh mục: {len(clients)} khách ({len(held)} khách có mã), {len(symbols)} mã khác nhau",
             "Số lượt giữ theo mức tín hiệu: " + ("; ".join(f"{R.LEVEL_NAMES.get(lv, lv)} {n}" for lv, n in
                                                         sorted(counts.items(), key=lambda x: [l for l, _, _ in R.LEVELS].index(x[0])
                                                                if x[0] in R.LEVEL_NAMES else 99)) or "chưa có")]
    ordered = sorted(held, key=lambda c: (_urgency(c), c["code"]))
    shown = ordered[:R.AI_MAX_CLIENTS]
    lines += ["", "Khách (gấp trước):", "| Khách | Số mã | Heat | Mã lớn nhất (% NAV) | Lãi/lỗ | Beta | Số mã hiệu dụng | Mã xấu | Cảnh báo |",
              "|---|---|---|---|---|---|---|---|---|"]
    for c in shown:
        warnings = _client_warnings(c)
        sp = c.get("spread") or {}
        top = max(c["positions"], key=lambda p: p.get("weight_pct") or 0)
        bad = [f"{p['symbol']} ({p.get('level_name')})" for p in c["positions"] if p.get("level") in BAD_LEVELS]
        lines.append(f"| {c['code']} | {len(c['positions'])} | {_pct((c.get('total') or {}).get('heat_pct'))} | "
                     f"{top['symbol']} {_pct(top.get('weight_pct'))} | {_pct(sp.get('pnl_pct'), True)} | {_vn(sp.get('beta'), 2)} | "
                     f"{_vn(sp.get('effective'))} | {', '.join(bad) or 'không'} | "
                     f"{'; '.join(warnings[:4]) or 'không'}{' …' if len(warnings) > 4 else ''} |")
    if len(ordered) > len(shown):
        lines.append(f"(Còn {len(ordered) - len(shown)} khách không in vì giới hạn độ dài.)")
    empty = [c["code"] for c in clients if not c["positions"]]
    if empty:
        lines.append(f"Khách chưa có mã: {', '.join(empty[:20])}{' …' if len(empty) > 20 else ''}")

    totals = board.get("totals") or {}
    grand = totals.get("total") or {}
    rows = sorted(symbols, key=lambda s: -(s.get("weight_pct") or 0))
    lines += ["", f"Mọi khách cộng lại: {_money_mix(grand)}. Heat {_pct(grand.get('heat_pct'))} NAV.",
              _spread_line(totals.get("spread")), "Mã trong toàn bộ danh mục (tỷ trọng lớn trước, % NAV mọi khách):",
              "| Mã | Ngành | Số khách giữ | Tỷ trọng toàn bộ | Lãi/lỗ bình quân | Tín hiệu | Tóm tắt |", "|---|---|---|---|---|---|---|"]
    for s in rows[:R.AI_MAX_SYMBOLS]:
        lines.append(f"| {s['symbol']} | {sectors.get(s['symbol']) or '—'} | {s.get('client_count')} | {_pct(s.get('weight_pct'))} | "
                     f"{_pct(s.get('pnl_pct'), True)} | {s.get('level_name') or 'Chưa chấm'} | {_clean(s.get('summary'), 140)} |")
    if len(rows) > R.AI_MAX_SYMBOLS:
        lines.append(f"(Còn {len(rows) - R.AI_MAX_SYMBOLS} mã không in.)")
    top = [x for x in totals.get("sectors") or [] if x.get("pct") is not None][:R.AI_MAX_SECTORS]
    if top:
        lines.append("Tỷ trọng ngành toàn bộ danh mục (% NAV): " + "; ".join(f"{x['name']} {_pct(x['pct'])}" for x in top))
    return lines


def market_lines(story=None, mood=None, notes=()):
    """Phần THỊ TRƯỜNG từ trang chủ (home.story) và đồng hồ tâm lý (market_mood.mood). Thiếu phần nào thì ghi rõ."""
    lines = ["## THỊ TRƯỜNG (trang chủ StockBoard)"]
    if story:
        lines.append(f"Phiên {_day(story.get('session'))}{' (đang giao dịch, số tạm tính)' if story.get('live') else ''}: "
                     f"{_clean(story.get('headline'))}")
        for k in story.get("kpis") or []:
            lines.append(f"- {_clean(k.get('label'), 40)}: {_clean(k.get('value'), 40)} ({_clean(k.get('note'), 80)})")
        for card in (story.get("cards") or [])[:5]:
            lines.append(f"- {_clean(card.get('title'), 60)}: {_clean(card.get('value'), 40)}. {_clean(card.get('text'), 160)}")
        look = story.get("outlook") or {}
        price, ma20 = look.get("price"), look.get("ma20")
        if price is not None and ma20 is not None:
            lines.append(f"- VN-Index {_vn(price, 2)} {'dưới' if price < ma20 else 'trên'} MA20 {_vn(ma20, 2)}")
        for sc in look.get("scenarios") or []:
            lines.append(f"- Kịch bản {_clean(sc.get('name'), 20)} ({_clean(sc.get('range'), 40)}): {_clean(sc.get('text'), 140)}")
    if mood:
        names = mood.get("zone_names") or {}
        for key, frame in (mood.get("frames") or {}).items():
            parts = [f"{g.get('label')} {_vn(g.get('score'), 1)} ({names.get(g.get('zone'), g.get('zone'))})"
                     for g in frame.get("gauges") or [] if g.get("score") is not None]
            if parts:
                lines.append(f"- Đồng hồ tâm lý {_clean(frame.get('name') or key, 30)} (0 sợ hãi – 100 hưng phấn): {'; '.join(parts)}")
    for n in notes:
        lines.append(f"- Thiếu: {_clean(n)}")
    return lines


def _limits_line(lim):
    if not lim:
        return "Khung hạn mức rủi ro: chưa có dữ liệu."
    return (f"Khung hạn mức rủi ro (người dùng đặt, % NAV): rủi ro mỗi lệnh {_pct(lim.get('risk_pct'))}, trần Heat "
            f"{_pct(lim.get('heat_pct'))}, trần một mã {_pct(lim.get('symbol_pct'))}, trần một ngành {_pct(lim.get('sector_pct'))}.")


def _regime_line(reg):
    if not reg:
        return "Chế độ thị trường: chưa có dữ liệu."
    text = f"Chế độ thị trường (phần mềm chấm theo tín hiệu VNINDEX): {reg.get('name')}"
    if reg.get("code"):
        text += f", rủi ro mỗi lệnh áp dụng {_pct(reg.get('risk_pct'))} NAV" + (" (khóa mua mới)" if reg.get("lock_buy") else "")
    return text + f". {_clean(reg.get('reason'), 200)}"


def build_context(board, scope=None, story=None, mood=None, market_notes=(), now=None):
    """Ngữ cảnh gửi mô hình. scope: id khách hoặc None (toàn bộ danh mục). Chỉ đọc các trường cho phép từ clients.board()."""
    now = now or datetime.now(VN_TZ)
    clients = board["clients"]
    symbols = sorted({p["symbol"] for c in clients for p in c["positions"]})
    sectors = _sectors(symbols)
    data_date = board.get("data_date")
    head = [f"Thời điểm hỏi: {now:%d/%m/%Y %H:%M} (giờ Việt Nam)",
            f"Giá: đóng cửa phiên {date.fromisoformat(data_date):%d/%m/%Y} (nến ngày trong kho)" if data_date
            else "Giá: chưa có nến của mã nào trong kho",
            "Tỷ trọng: % trên NAV của khách (tiền + cổ phiếu − dư nợ margin); khách chưa nhập tiền thì NAV chỉ gồm cổ phiếu.",
            "Cách giá cắt lỗ, khoảng cách tới mốc hỗ trợ: (mốc − giá đóng cửa) ÷ giá đóng cửa; âm là mốc còn ở dưới giá, "
            "dương là giá đã xuống dưới mốc.",
            _limits_line(board.get("limits")), _regime_line(board.get("regime")),
            "Chưa có dữ liệu: hồ sơ rủi ro, giới hạn lỗ, tỷ trọng mục tiêu của khách.", ""]
    if scope is None:
        body = _all_block(board, sectors)
    else:
        c = next((x for x in clients if x["id"] == scope), None)
        if c is None:
            raise ValueError("Không có khách này")
        body = _client_block(c, board.get("signals") or {}, sectors, detail=True, metrics=board.get("metrics"))
    return "\n".join(head + market_lines(story, mood, market_notes) + [""] + body)


def scope_of(raw, board):
    """Phạm vi từ trang: "all" hoặc id khách (số). Trả (scope, ticker, nhãn)."""
    if raw in (None, "", "all", ALL):
        return None, PREFIX + ALL, "Toàn bộ danh mục"
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError('scope phải là "all" hoặc mã số khách')
    c = next((x for x in board["clients"] if x["id"] == raw), None)
    if c is None:
        raise ValueError("Không có khách này")
    return raw, f"{PREFIX}{raw}", f"Khách {c['code']}"


# ---------- Dò số trong câu trả lời ----------

_DATE = re.compile(r"(?<![\w/])\d{1,2}/\d{1,2}(?:/\d{2,4})?(?![\w/])")
# Số kiểu Việt Nam (1.573,14; 47.100; 60,8) hoặc số thập phân dấu chấm (60.8). Không lấy số dính chữ (13546Q, VN30, MA20, T+2 vẫn lấy 2).
_NUM = re.compile(r"(?<![\w])(?<!\d[.,])[−+-]?(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)(?![\w])(?![.,]\d)(\s*%)?")


def _parse(token):
    """'1.573,14' -> (1573.14, 2); '60.8' -> (60.8, 1); '47.100' -> (47100.0, 0)."""
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", token):
        token = token.replace(".", "").replace(",", ".")
    else:
        token = token.replace(",", ".")
    decimals = len(token.split(".", 1)[1]) if "." in token else 0
    return float(token), decimals


_RANGE_PCT = re.compile(r"(\d[\d.,]*)\s*[–-]\s*(\d[\d.,]*)\s*%")


def _numbers(text):
    """[(chuỗi gốc, giá trị tuyệt đối, số chữ số lẻ, có %)] trong text, bỏ qua ngày tháng. "0,5–1%" tính cả hai số là %."""
    text = _RANGE_PCT.sub(r"\1% – \2%", _DATE.sub(" ", text or ""))
    out = []
    for m in _NUM.finditer(text):
        try:
            value, decimals = _parse(m.group(1))
        except ValueError:
            continue
        out.append((m.group(0).strip(), abs(value), decimals, bool(m.group(2))))
    return out


def _dmy(text):
    """'25/12/26' -> (25, 12, 2026); '25/12' -> (25, 12, None)."""
    parts = [int(x) for x in text.split("/")]
    year = parts[2] if len(parts) > 2 else None
    if year is not None and year < 100:
        year += 2000
    return parts[0], parts[1], year


def unverified(answer, sources):
    """Số trong câu trả lời không khớp số nào trong dữ liệu đã gửi (sources: ngữ cảnh, lời dặn, câu hỏi).

    Khớp khi số trong câu trả lời là bản làm tròn của một số đã gửi (61 khớp 60,8; 60,8 khớp 60,8). Số kèm % chỉ khớp số kèm %
    (20% không khớp "20 phiên"). Ngày tháng so ngày, tháng (và năm nếu có).
    Số nguyên nhỏ không kèm % (thứ tự mục, "2 câu", T+2) bỏ qua. Trả danh sách chuỗi gốc, không trùng, theo thứ tự xuất hiện.
    """
    found = [x for s in sources for x in _numbers(s)]
    known = [v for _, v, _, _ in found]
    known_pct = [v for _, v, _, pct in found if pct]
    dates = [_dmy(d) for s in sources for d in _DATE.findall(s or "")]
    out = []
    for d in _DATE.findall(answer or ""):
        day, month, year = _dmy(d)  # "25/12" khớp "25/12/2026"; có năm thì năm cũng phải khớp
        ok = any(x[:2] == (day, month) and (year is None or x[2] is None or x[2] == year) for x in dates)
        if not ok and d not in out:
            out.append(d)
    for raw, v, decimals, percent in _numbers(answer):
        if decimals == 0 and v <= R.AI_SMALL_INT and not percent:
            continue
        tol = 0.5 * 10 ** -decimals + 1e-9
        if not any(abs(v - k) <= tol for k in (known_pct if percent else known)) and raw not in out:
            out.append(raw)
    return out


def check_message(message_id):
    """Số chưa kiểm chứng của một câu trả lời đã xong (None nếu không phải tin của ô này hoặc chưa xong)."""
    msg = db.session.get(AssistantMessage, message_id)
    if msg is None or msg.role != "assistant" or msg.status != "done":
        return None
    chat = db.session.get(AssistantChat, msg.chat_id)
    if chat is None or not chat.ticker.startswith(PREFIX):
        return None
    asked = db.session.scalars(select(AssistantMessage.content).where(
        AssistantMessage.chat_id == chat.id, AssistantMessage.role == "user", AssistantMessage.id < msg.id)).all()
    return unverified(msg.content, [chat.context or "", PORTFOLIO_PROMPT, *asked])
