"""Thu thập dữ liệu cổ phiếu TRONG NƯỚC vào kho.

- universe: danh sách mã lấy từ TradingView scanner (đã dùng sẵn trong app).
- nến ngày: lấy từ VNDirect qua HistoryClient (đã dùng sẵn cho biểu đồ).

Không gọi VPS/SSI/TCBS ở đây — đó là nguồn realtime riêng, cần cấp quyền mạng (xem
docs/ke-hoach-thay-nguon-gia.md). Chỉ báo KHÔNG tính ở bước này; chỉ nạp nến thô.
"""

import time
from datetime import datetime, timedelta, timezone

from .. import db
from . import store

# Giá điều chỉnh: khi mã chia cổ tức, thưởng cổ phiếu, VNDirect điều chỉnh lại TOÀN BỘ lịch sử. Nạp tăng dần chỉ lấy vài tuần
# gần nhất nên phần cũ hơn trong kho giữ hệ số cũ, tạo một bước nhảy giả (kiểm 23/12/2026: TMB, CLM giá cũ trong kho gấp 3,9 lần
# giá đúng, VNM cao hơn 2,9%). Nến cũ trong cửa sổ vừa lấy lệch kho quá chừng này thì nạp lại cả lịch sử của mã đó.
ADJUST_TOLERANCE = 0.001  # 0,1%: giá điều chỉnh làm tròn tới đồng nên cùng hệ số thì gần như trùng khít

# Nến ngày của hôm nay còn đổi tới khi phiên đóng cửa (giờ VN, sau giờ giao dịch thỏa thuận). Nạp trong phiên mà lưu nến dở
# thì lần nạp sau thấy nến đó lệch kho và nạp lại cả lịch sử của gần như mọi mã (xem ADJUST_TOLERANCE).
SESSION_CLOSE = (15, 0)
# Một phiên khối ngoại có ~1.600 cổ phiếu + ETF (đo 25/12/2026); ít hơn mức này là phiên nạp dở, nạp lại.
FOREIGN_MIN_ROWS = 500
VN_TZ = timezone(timedelta(hours=7))


def _vn_now():
    """Giờ Việt Nam (tách hàm để test thay được)."""
    return datetime.now(VN_TZ)


def settled(candles):
    """Bỏ nến của phiên hôm nay khi phiên chưa đóng cửa (nến ngày đặt lúc 00:00 UTC của ngày giao dịch)."""
    now = _vn_now()
    if (now.hour, now.minute) >= SESSION_CLOSE:
        return candles
    today = int(datetime(now.year, now.month, now.day, tzinfo=timezone.utc).timestamp())
    return [c for c in candles if c["time"] < today]


def refresh_universe(tv, market="vietnam", page_limit=100, throttle=0.2):
    """Lấy danh sách mã của một thị trường -> bảng symbols. Trả số mã thu được.

    Sắp xếp theo mã (name) tăng dần: cột này luôn có giá trị và duy nhất nên phân
    trang phủ kín, không bỏ sót như khi sắp theo market_cap (nhiều mã UPCOM null).
    """
    collected = {}
    page = 1
    while True:
        res = tv.screener(
            market=market, sort="symbol", order="asc", page=page, limit=page_limit
        )
        items = res.get("items") or []
        if not items:
            break
        for it in items:
            ticker = it.get("ticker")
            if not ticker or ":" not in ticker:
                continue
            exchange, sym = ticker.split(":", 1)
            collected[ticker] = {
                "ticker": ticker,
                "symbol": it.get("symbol") or sym,
                "exchange": exchange,
                "type": "stock",
                "name": it.get("description"),
                "active": True,
            }
        total = res.get("total") or 0
        if page * page_limit >= total:
            break
        page += 1
        if throttle:
            time.sleep(throttle)

    store.upsert_symbols(list(collected.values()))
    db.session.commit()
    return len(collected)


_VN_FLOORS = {"HOSE", "HNX", "UPCOM"}


def refresh_universe_vn(history):
    """TOÀN BỘ cổ phiếu niêm yết 3 sàn VN từ VNDirect finfo -> bảng symbols.

    Đầy đủ hơn TradingView (gồm cả UPCOM nhỏ). ticker dạng 'SÀN:MÃ' trùng quy ước
    TradingView nên vẫn join được với bảng fundamentals. Trả số mã thu được.
    """
    rows = history.list_stocks(floors=tuple(_VN_FLOORS))
    collected = {}
    for r in rows:
        code = (r.get("code") or "").strip().upper()
        floor = r.get("floor")
        if not code or floor not in _VN_FLOORS:
            continue
        ticker = f"{floor}:{code}"
        collected[ticker] = {
            "ticker": ticker,
            "symbol": code,
            "exchange": floor,
            "type": "etf" if (r.get("type") or "").upper() == "ETF" else "stock",
            "name": r.get("companyName") or r.get("shortName"),
            "active": True,
        }
    store.upsert_symbols(list(collected.values()))
    # Mã đổi sàn (HNX -> HOSE): tắt dòng ở sàn cũ. list_stocks báo lỗi nếu nguồn trả thiếu, nên tới đây danh sách là đủ.
    store.move_listings({it["symbol"]: t for t, it in collected.items()})
    db.session.commit()
    return len(collected)


# Cột TradingView -> field bảng fundamentals (đã dò là trả dữ liệu cho mã VN).
_FUND_COLUMNS = {
    "price_earnings_ttm": "pe",
    "price_book_fq": "pb",
    "price_sales_ratio": "ps",
    "enterprise_value_ebitda_ttm": "ev_ebitda",
    "price_earnings_growth_ttm": "peg",
    "dividends_yield": "dividend_yield",
    "market_cap_basic": "market_cap",
    "sector": "sector",
    "industry": "industry",
    "return_on_equity": "roe",
    "return_on_assets": "roa",
    "earnings_per_share_basic_ttm": "eps",
    "earnings_per_share_diluted_yoy_growth_ttm": "eps_growth",
    "total_revenue_yoy_growth_ttm": "revenue_growth",
    "net_margin": "net_margin",
    "debt_to_equity": "debt_to_equity",
    # Thêm 26/12/2026 cho bộ lọc kiểu Vietstock / FireAnt. Đã dò trên FPT, VCB, HPG, SHS, ACV, VNM: đều có số (ngân hàng
    # thiếu gross_margin, quick_ratio, ebitda; ACV thiếu beta). debt_to_assets, interest_coverage trả trống nên không lấy.
    "gross_margin": "gross_margin",
    "operating_margin": "operating_margin",
    "return_on_invested_capital": "roic",
    "current_ratio": "current_ratio",
    "quick_ratio": "quick_ratio",
    "beta_1_year": "beta",
    "book_value_per_share_fq": "bvps",
    "price_free_cash_flow_ttm": "p_fcf",
    "dividend_payout_ratio_ttm": "payout_ratio",
    "net_income_yoy_growth_ttm": "net_income_growth",
    "net_income_yoy_growth_fq": "net_income_growth_q",
    "total_revenue_yoy_growth_fq": "revenue_growth_q",
    "earnings_per_share_diluted_yoy_growth_fq": "eps_growth_q",
    "total_revenue": "revenue",
    "net_income": "net_income",
    "total_assets": "total_assets",
    "total_equity_fq": "total_equity",
    "total_debt": "total_debt",
    "free_cash_flow": "free_cash_flow",
    "total_shares_outstanding": "shares_outstanding",
    "float_shares_outstanding": "float_shares",
}


def refresh_fundamentals(tv, market="vietnam", page_limit=100, throttle=0.2):
    """Lấy dữ liệu cơ bản/định giá của cả thị trường (TradingView) -> bảng fundamentals.

    Thị trường Việt Nam: ghi theo sàn đang niêm yết trong kho (VNDirect), không theo sàn TradingView ghi. Ngày 28/12/2026 có
    299 mã HNX sang HOSE mà TradingView vẫn ghi HNX:SHS: ghi theo đó thì dòng HOSE:SHS (bảng giá, bộ lọc đọc) đứng yên ở số cũ.
    Mã chứng khoán VN không trùng giữa các sàn nên khớp theo mã trần là đúng công ty; dòng đúng sàn (nếu TradingView có cả
    hai) được ưu tiên."""
    tv_cols = list(_FUND_COLUMNS)
    listed = store.listed_tickers() if market == "vietnam" else {}
    collected = {}
    page = 1
    while True:
        total, rows = tv.scan(market, tv_cols, page=page, limit=page_limit)
        if not rows:
            break
        for r in rows:
            ticker = r.get("ticker")
            if not ticker or ":" not in ticker:
                continue
            target = listed.get(ticker.split(":", 1)[1], ticker)
            if target != ticker and target in collected:
                continue  # đã có dòng đúng sàn (hoặc một dòng sàn cũ khác) của mã này
            ticker = target
            rec = {"ticker": ticker}
            for tv_name, our in _FUND_COLUMNS.items():
                rec[our] = r.get(tv_name)
            if rec.get("market_cap") is not None:
                rec["market_cap"] = int(rec["market_cap"])
            collected[ticker] = rec
        if page * page_limit >= (total or 0):
            break
        page += 1
        if throttle:
            time.sleep(throttle)

    store.upsert_fundamentals(list(collected.values()))
    db.session.commit()
    return len(collected)


# VNDirect ratioCode -> (field bảng fundamentals, hệ số quy đổi về cùng thang TradingView).
# dividend_yield & net_margin TradingView lưu dạng %, VNDirect trả phân số -> x100.
_VND_RATIOS = {
    "PRICE_TO_EARNINGS": ("pe", 1.0),
    "PRICE_TO_BOOK": ("pb", 1.0),
    "PRICE_TO_SALES": ("ps", 1.0),
    "MARKETCAP": ("market_cap", 1.0),
    "DIVIDEND_YIELD": ("dividend_yield", 100.0),
    "NET_MARGIN_TR": ("net_margin", 100.0),
    "DEBT_TO_EQUITY_AQ": ("debt_to_equity", 1.0),
    "EPS_TR": ("eps", 1.0),
}


def refresh_fundamentals_vnd(history, tickers, *, throttle=0.2, progress=None):
    """Lấp fundamentals còn thiếu từ VNDirect cho danh sách ticker ('SÀN:MÃ').

    Nguồn phụ cho nhóm mã TradingView không phủ (UPCOM nhỏ/thanh khoản thấp). Chỉ các
    trường VNDirect có (P/E, P/B, P/S, vốn hóa, cổ tức, EPS, biên LN ròng, D/E); ngành,
    EV/EBITDA, PEG để trống (chỉ TradingView có). Một mã lỗi không chặn cả mẻ.

    CHỈ truyền vào ticker đang THIẾU fundamentals — vì upsert ghi đè mọi field, nếu chạy
    cho mã TradingView đã lấp sẽ xóa mất ngành/EV-EBITDA. Trả {ok, fail}.
    """
    ratio_codes = list(_VND_RATIOS)
    ok = fail = 0
    n = len(tickers)
    batch = []
    for i, ticker in enumerate(tickers, 1):
        code = ticker.split(":", 1)[-1]
        try:
            latest = history.ratios_latest(code, ratio_codes)
            rec = {"ticker": ticker}
            has = False
            for rc, (field, scale) in _VND_RATIOS.items():
                v = latest.get(rc)
                if v is not None:
                    rec[field] = v * scale
                    has = True
            if rec.get("market_cap") is not None:
                rec["market_cap"] = int(rec["market_cap"])
            if has:
                batch.append(rec)
                ok += 1
            else:
                fail += 1  # VNDirect cũng không có số liệu
        except Exception as ex:  # noqa: BLE001 — bỏ qua mã lỗi, chạy tiếp
            fail += 1
            if progress:
                progress(f"  [LỖI] {ticker}: {type(ex).__name__}: {str(ex)[:80]}")
        if throttle:
            time.sleep(throttle)
        if progress and (i % 20 == 0 or i == n):
            progress(f"  ...{i}/{n} (ok={ok} fail={fail})")

    if batch:
        store.upsert_fundamentals(batch)
        db.session.commit()
    return {"ok": ok, "fail": fail}


def fill_market_caps(history, tickers, *, throttle=0.2, progress=None):
    """Lấp vốn hóa còn trống (VNDirect MARKETCAP, đồng) cho ticker đã có fundamentals, chỉ ghi cột market_cap.

    TradingView không trả vốn hóa cho một số mã (kiểm 23/12/2026: 73 mã thanh khoản từ 0,2 tỷ/phiên trống, có
    VGI, OIL, BVB), nên RRG không xếp được chúng theo vốn hóa. Một mã lỗi không chặn cả mẻ. Trả {ok, fail}."""
    caps, fail = {}, 0
    for i, ticker in enumerate(tickers, 1):
        try:
            cap = history.ratios_latest(ticker.split(":", 1)[-1], ["MARKETCAP"]).get("MARKETCAP")
            if cap:
                caps[ticker] = cap
            else:
                fail += 1  # VNDirect cũng không có
        except Exception as ex:  # noqa: BLE001 — bỏ qua mã lỗi, chạy tiếp
            fail += 1
            if progress:
                progress(f"  [LỖI] {ticker}: {type(ex).__name__}: {str(ex)[:80]}")
        if throttle:
            time.sleep(throttle)
        if progress and (i % 20 == 0 or i == len(tickers)):
            progress(f"  ...{i}/{len(tickers)} (ok={len(caps)} fail={fail})")
    if caps:
        store.set_market_caps(caps)
        db.session.commit()
    return {"ok": len(caps), "fail": fail}


def backfill_candles(
    history, symbols, *, incremental=True, recent_days=15, throttle=0.25, progress=None
):
    """Nạp/cập nhật nến ngày cho danh sách mã.

    incremental=True: chỉ lấy ~recent_days phiên gần nhất tính từ nến mới nhất đã có. Nến cũ trong
        cửa sổ đó khác kho (giá điều chỉnh đã đổi, xem ADJUST_TOLERANCE) thì nạp lại toàn bộ lịch sử
        của mã. Lần đầu (DB rỗng) thì tự lấy toàn bộ lịch sử.
    incremental=False (full): luôn lấy toàn bộ lịch sử.
    Chạy trong phiên thì không lưu nến dở của hôm nay (xem SESSION_CLOSE).

    Một mã lỗi không chặn cả mẻ. Trả {ok, fail, rows, reloaded: số mã nạp lại vì giá điều chỉnh đổi}.
    """
    ok = fail = rows = reloaded = 0
    n = len(symbols)
    for i, sym in enumerate(symbols, 1):
        try:
            start = None
            if incremental:
                last = store.latest_candle_time(sym)
                if last:
                    start = last - recent_days * 86400
            res = history.candles(sym, "D", start=start, is_index=False, adjusted=True)
            candles = settled(res.get("candles") or [])
            if start is not None and adjustment_changed(sym, candles):
                res = history.candles(sym, "D", start=None, is_index=False, adjusted=True)
                candles = settled(res.get("candles") or [])
                store.replace_candles(sym, candles)
                reloaded += 1
                if progress:
                    progress(f"  {sym}: giá điều chỉnh đã đổi, nạp lại toàn bộ lịch sử")
            else:
                store.upsert_candles(sym, candles)
            db.session.commit()
            rows += len(candles)
            ok += 1
        except Exception as ex:  # noqa: BLE001 — bỏ qua mã lỗi, chạy tiếp
            db.session.rollback()
            fail += 1
            if progress:
                progress(f"  [LỖI] {sym}: {type(ex).__name__}: {str(ex)[:80]}")
        if throttle:
            time.sleep(throttle)
        if progress and (i % 20 == 0 or i == n):
            progress(f"  ...{i}/{n} (ok={ok} fail={fail} rows~{rows})")

    return {"ok": ok, "fail": fail, "rows": rows, "reloaded": reloaded}


def adjustment_changed(symbol, candles):
    """True nếu nến đã có trong kho của cửa sổ vừa lấy có giá đóng cửa khác kho quá ADJUST_TOLERANCE.

    Bỏ nến cuối: có thể là phiên đang chạy, giá còn đổi."""
    if len(candles) < 2:
        return False
    stored = store.candle_closes(symbol, candles[0]["time"])
    for c in candles[:-1]:
        before, now = stored.get(c["time"]), c.get("close")
        if before and now and abs(before / now - 1) > ADJUST_TOLERANCE:
            return True
    return False


def refresh_foreign(history, sessions=60, force=False, progress=None, throttle=0.3):
    """Nạp khối ngoại (VNDirect, cả thị trường mỗi phiên một lần gọi) cho `sessions` phiên gần nhất của kho nến -> foreign_flows.

    Phiên lấy từ kho nến (store.trading_days), nên phiên hôm nay chưa đóng cửa (backfill_candles chưa ghi nến) không bị nạp dở.
    Phiên đã có đủ dòng thì bỏ qua, trừ khi force. Một phiên lỗi không chặn các phiên khác. Trả {ok, skip, fail}."""
    days = store.trading_days(0)[-sessions:] if sessions > 0 else []
    have = store.foreign_day_counts(days[0]) if days else {}
    ok = skip = fail = 0
    for i, t in enumerate(days, 1):
        if not force and have.get(t, 0) >= FOREIGN_MIN_ROWS:
            skip += 1
            continue
        date = datetime.fromtimestamp(t, timezone.utc).date().isoformat()
        try:
            rows = history.foreign_day(date)
            if rows:
                store.upsert_foreign(t, rows)
                db.session.commit()
                ok += 1
            else:
                fail += 1
                if progress:
                    progress(f"  {date}: nguồn không có dữ liệu")
        except Exception as ex:  # noqa: BLE001 — bỏ qua phiên lỗi, chạy tiếp
            db.session.rollback()
            fail += 1
            if progress:
                progress(f"  [LỖI] {date}: {type(ex).__name__}: {str(ex)[:80]}")
        if progress and (i % 10 == 0 or i == len(days)):
            progress(f"  ...{i}/{len(days)} phiên (nạp {ok}, có sẵn {skip}, lỗi {fail})")
        if throttle:
            time.sleep(throttle)
    return {"ok": ok, "skip": skip, "fail": fail}
