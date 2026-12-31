"""Bảng giá hàng hóa (trang /hang-hoa): danh sách mặt hàng, nhóm, đơn vị, cổ phiếu liên quan; dựng bảng từ giá TradingView.

File này không gọi mạng. Giá lấy qua ``TradingViewClient.futures`` (thị trường "futures" của scanner), mã nhận trực
tiếp từ route ``/api/commodities``.

- Giá là hợp đồng gần nhất liên tục (mã ``1!``) của sàn gốc, có thể khác kỳ hạn mà MXV đang lấy làm hợp đồng chính.
- Nguồn miễn phí nên trễ, mỗi sàn một mức (đọc từ ``update_mode``, đối chiếu ngày 25/12/2026): CME, ICE, SGX 10 phút,
  Bursa Malaysia, SHFE, ZCE 15 phút, TOCOM (cao su RSS3) 20 phút. Đó là mức thấp nhất của nguồn miễn phí; giá realtime thật cần
  trả phí (xem report research ngày 25/12/2026). Vì vậy mỗi dòng ghi giờ thị trường của giá (``price_time``), độ trễ và
  phiên của sàn, không gọi là realtime.
- Danh sách theo các nhóm hàng MXV liên thông quốc tế, thêm hàng gắn với cổ phiếu Việt Nam (vàng, kẽm, than, urê, gạo, xăng: rà lại
  31/12/2026). Hợp đồng gần như không giao dịch thì không dùng: nhôm và HRC của COMEX khớp 1 hợp đồng/phiên nên chuyển sang SHFE.
  Heo hơi, nhựa PVC, cước container: sàn Trung Quốc có nhưng nguồn miễn phí không trả (DCE, INE); heo nạc Mỹ không đi cùng giá heo Việt Nam.
- Cổ phiếu liên quan chia hai phía: ``sells`` bán ra mặt hàng này (hoặc sống nhờ giá nó: dịch vụ dầu khí), giá tăng thường có lợi;
  ``buys`` mua làm nguyên liệu, giá tăng là chi phí tăng. Phân theo hoạt động chính của công ty, KHÔNG đo tương quan giá, chỉ để
  tham khảo. Ví dụ quặng sắt chỉ có HPG (lò cao); HSG, NKG mua HRC về cán, mạ nên nằm ở dòng HRC và kẽm.
- Giá liên tục (``1!``) nhảy khi chuyển sang kỳ hạn mới: % ngày hôm đó gồm cả chênh lệch hai kỳ hạn, không phải giá đi thật.
"""

import math
from collections import namedtuple

GROUPS = (
    ("nong-san", "Nông sản"),
    ("kim-loai", "Kim loại"),
    ("nguyen-lieu", "Nguyên liệu công nghiệp"),
    ("nang-luong", "Năng lượng"),
)

Item = namedtuple("Item", "key name group ticker exchange unit sells buys")

# Mã TradingView đã gọi thử, tất cả đều trả giá (25/12/2026; các mã SHFE, ZCE, GC, RB, ZR, NCF, ULS ngày 31/12/2026). Đơn vị đối chiếu
# với trường currency (USX = cent, CNY, MYR, JPY) và khoảng giá thật. Cao su RSS3 của sàn OSE nằm dưới tên TOCOM trên TradingView (TOCOM
# đã nhập vào OSE). "giạ" = bushel, "tấn ngắn" = short ton (907 kg), "tạ Mỹ" = cwt (45,36 kg).
ITEMS = (
    Item("ngo", "Ngô", "nong-san", "CBOT:ZC1!", "CBOT", "cent/giạ", (), ("DBC", "BAF", "HAG", "MML")),
    Item("dau-tuong", "Đậu tương", "nong-san", "CBOT:ZS1!", "CBOT", "cent/giạ", (), ()),
    Item("kho-dau-tuong", "Khô đậu tương", "nong-san", "CBOT:ZM1!", "CBOT", "USD/tấn ngắn", (), ("DBC", "BAF", "HAG", "MML")),
    Item("dau-dau-tuong", "Dầu đậu tương", "nong-san", "CBOT:ZL1!", "CBOT", "cent/pound", (), ("KDC",)),
    Item("dau-co", "Dầu cọ thô", "nong-san", "MYX:FCPO1!", "Bursa", "MYR/tấn", (), ("KDC",)),
    Item("lua-mi", "Lúa mì", "nong-san", "CBOT:ZW1!", "CBOT", "cent/giạ", (), ()),
    Item("lua-mi-kansas", "Lúa mì Kansas", "nong-san", "CBOT:KE1!", "CBOT", "cent/giạ", (), ()),
    Item("gao", "Gạo thô (Mỹ)", "nong-san", "CBOT:ZR1!", "CBOT", "USD/tạ Mỹ", ("PAN", "AFX", "VSF", "TAR"), ()),
    Item("vang", "Vàng", "kim-loai", "COMEX:GC1!", "COMEX", "USD/ounce", (), ("PNJ",)),
    Item("bac", "Bạc", "kim-loai", "COMEX:SI1!", "COMEX", "USD/ounce", (), ()),
    Item("bach-kim", "Bạch kim", "kim-loai", "NYMEX:PL1!", "NYMEX", "USD/ounce", (), ()),
    Item("dong", "Đồng", "kim-loai", "COMEX:HG1!", "COMEX", "USD/pound", ("KSV", "MSR"), ("GEE",)),
    Item("nhom", "Nhôm (TQ)", "kim-loai", "SHFE:AL1!", "SHFE", "CNY/tấn", (), ()),
    Item("kem", "Kẽm (TQ)", "kim-loai", "SHFE:ZN1!", "SHFE", "CNY/tấn", ("KSV",), ("HSG", "NKG", "GDA")),
    Item("quang-sat", "Quặng sắt", "kim-loai", "SGX:FEF1!", "SGX", "USD/tấn", (), ("HPG",)),
    Item("thep-hrc", "Thép cuộn HRC (TQ)", "kim-loai", "SHFE:HC1!", "SHFE", "CNY/tấn", ("HPG",), ("HSG", "NKG", "GDA", "VGS")),
    Item("thep-thanh", "Thép thanh (TQ)", "kim-loai", "SHFE:RB1!", "SHFE", "CNY/tấn", ("HPG", "TVN", "TIS"), ()),
    Item("robusta", "Cà phê Robusta", "nguyen-lieu", "ICEEUR:RC1!", "ICE EU", "USD/tấn", (), ("VCF",)),
    Item("arabica", "Cà phê Arabica", "nguyen-lieu", "ICEUS:KC1!", "ICE US", "cent/pound", (), ()),
    Item("ca-cao", "Ca cao", "nguyen-lieu", "ICEUS:CC1!", "ICE US", "USD/tấn", (), ()),
    Item("duong-11", "Đường thô số 11", "nguyen-lieu", "ICEUS:SB1!", "ICE US", "cent/pound", ("SBT", "QNS", "LSS", "SLS"), ()),
    Item("duong-trang", "Đường trắng", "nguyen-lieu", "ICEEUR:W1!", "ICE EU", "USD/tấn", ("SBT", "QNS", "LSS", "SLS"), ()),
    Item("bong", "Bông", "nguyen-lieu", "ICEUS:CT1!", "ICE US", "cent/pound", (), ("TCM", "ADS", "HTG")),
    Item("cao-su-rss3", "Cao su RSS3", "nguyen-lieu", "TOCOM:TRB1!", "OSE", "JPY/kg", ("GVR", "PHR", "DPR", "DRI", "TRC"), ("DRC", "CSM")),
    Item("cao-su-tsr20", "Cao su TSR20", "nguyen-lieu", "SGX:TF1!", "SGX", "cent/kg", ("GVR", "PHR", "DPR", "DRI", "TRC"), ("DRC", "CSM")),
    Item("ure", "Urê (TQ)", "nguyen-lieu", "ZCE:UR1!", "ZCE", "CNY/tấn", ("DPM", "DCM", "DHB"), ("BFC",)),
    Item("wti", "Dầu thô WTI", "nang-luong", "NYMEX:CL1!", "NYMEX", "USD/thùng", ("PVD", "PVS", "GAS"), ("BSR",)),
    Item("brent", "Dầu Brent", "nang-luong", "ICEEUR:BRN1!", "ICE EU", "USD/thùng", ("PVD", "PVS", "GAS"), ("BSR",)),
    Item("xang", "Xăng RBOB", "nang-luong", "NYMEX:RB1!", "NYMEX", "USD/gallon", ("BSR",), ("PLX", "OIL")),
    Item("diesel", "Dầu diesel (gasoil)", "nang-luong", "ICEEUR:ULS1!", "ICE EU", "USD/tấn", ("BSR",), ("PLX", "OIL", "HVN", "VJC")),
    Item("khi-tu-nhien", "Khí tự nhiên (Mỹ)", "nang-luong", "NYMEX:NG1!", "NYMEX", "USD/MMBtu", ("GAS",), ()),
    Item("than", "Than Newcastle", "nang-luong", "ICEEUR:NCF1!", "ICE EU", "USD/tấn", ("TVD", "NBC"), ("QTP", "PPC", "HND")),
)

TICKERS = tuple(it.ticker for it in ITEMS)
RELATED_SYMBOLS = tuple(sorted({s for it in ITEMS for s in it.sells + it.buys}))

# Một mã có ở nhiều sàn (hiếm) thì lấy sàn đứng trước.
EXCHANGE_ORDER = ("HOSE", "HNX", "UPCOM")

DELAY_PREFIX = "delayed_streaming_"
DEFAULT_DIGITS = 2  # pricescale không phải lũy thừa 10 (nông sản CBOT tính theo 1/8 cent)

# Trang tự làm mới mỗi chừng này giây (khi tab đang hiện). Nguồn trễ sẵn 10–20 phút, làm mới nhanh để không cộng thêm;
# TradingViewClient giữ kết quả futures FUTURES_CACHE_TTL giây nên nhiều người xem vẫn chỉ một lần gọi.
REFRESH_SECONDS = 5

# Trạng thái phiên TradingView trả (current_session). Đã gặp ngày 25/12/2026: market, out_of_session, holiday.
SESSIONS = ("market", "pre_market", "post_market", "out_of_session", "holiday")


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def delay_minutes(update_mode):
    """Độ trễ (phút) từ update_mode của TradingView: 'delayed_streaming_600' -> 10, 'streaming' -> 0, khác -> None."""
    if update_mode == "streaming":
        return 0
    if isinstance(update_mode, str) and update_mode.startswith(DELAY_PREFIX):
        seconds = update_mode[len(DELAY_PREFIX):]
        if seconds.isdigit():
            return int(seconds) // 60
    return None


def price_digits(pricescale):
    """Số chữ số thập phân để hiện giá: pricescale 1000 -> 3; không phải lũy thừa 10 -> 2."""
    scale = _num(pricescale)
    if scale and scale >= 1:
        digits = round(math.log10(scale))
        if 10 ** digits == scale:
            return digits
    return DEFAULT_DIGITS


def position_52w(price, low, high):
    """Vị trí của giá trong khoảng thấp - cao 52 tuần, tính bằng % (0 = đáy, 100 = đỉnh). Thiếu số -> None."""
    price, low, high = _num(price), _num(low), _num(high)
    if price is None or low is None or high is None or high <= low:
        return None
    return round(min(max((price - low) / (high - low), 0.0), 1.0) * 100, 1)


def resolve_related(rows):
    """[(symbol, ticker)] từ bảng symbols -> {symbol: ticker}, ưu tiên sàn theo EXCHANGE_ORDER."""
    rank = {ex: i for i, ex in enumerate(EXCHANGE_ORDER)}
    out = {}
    for symbol, ticker in rows:
        exchange = ticker.split(":", 1)[0]
        old = out.get(symbol)
        if old is None or rank.get(exchange, 99) < rank.get(old.split(":", 1)[0], 99):
            out[symbol] = ticker
    return out


def _row(item, quote, tickers, changes):
    price = _num(quote.get("price"))
    high, low = _num(quote.get("high_52w")), _num(quote.get("low_52w"))
    price_time = _num(quote.get("price_time"))
    session = quote.get("session")
    return {
        "key": item.key,
        "name": item.name,
        "ticker": item.ticker,
        "exchange": item.exchange,
        "unit": item.unit,
        "price": price,
        "change": _num(quote.get("change")),
        "change_pct": _num(quote.get("change_pct")),
        "perf_w": _num(quote.get("perf_w")),
        "perf_1m": _num(quote.get("perf_1m")),
        "high_52w": high,
        "low_52w": low,
        "pos_52w": position_52w(price, low, high),
        "volume": _num(quote.get("volume")),
        "open_interest": _num(quote.get("open_interest")),
        "delay_min": delay_minutes(quote.get("update_mode")),
        # Unix mili giây (như quote.time của DNSE): giờ thị trường của giá đang hiện, đã trễ delay_min phút.
        "price_time": round(price_time * 1000) if price_time else None,
        "session": session if session in SESSIONS else None,
        "digits": price_digits(quote.get("pricescale")),
        # Mã không có trong bảng symbols (chưa nạp, hủy niêm yết) thì bỏ, không đoán sàn.
        "related": [{"symbol": s, "ticker": tickers[s], "role": role, "change_pct": changes.get(s)}
                    for role in ("sells", "buys") for s in getattr(item, role) if s in tickers],
    }


def board(quotes, related_tickers=None, changes=None):
    """Dựng bảng theo nhóm từ dòng giá TradingView (``TradingViewClient.futures``).

    related_tickers: {symbol: ticker} của cổ phiếu liên quan (``resolve_related``). changes: {symbol: % phiên này}, thiếu thì None. Mặt hàng TradingView không trả giá
    vẫn có dòng, các số là None, và mã được liệt kê trong ``missing``.
    """
    by_ticker = {q.get("ticker"): q for q in quotes}
    tickers = related_tickers or {}
    groups = []
    for key, name in GROUPS:
        items = [_row(it, by_ticker.get(it.ticker, {}), tickers, changes or {}) for it in ITEMS if it.group == key]
        groups.append({"key": key, "name": name, "items": items})
    missing = [it.ticker for it in ITEMS if it.ticker not in by_ticker]
    return {"groups": groups, "missing": missing}
