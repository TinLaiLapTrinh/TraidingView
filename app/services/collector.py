"""Thu thập dữ liệu cổ phiếu TRONG NƯỚC vào kho.

- universe: danh sách mã lấy từ TradingView scanner (đã dùng sẵn trong app).
- nến ngày: lấy từ VNDirect qua HistoryClient (đã dùng sẵn cho biểu đồ).

Không gọi VPS/SSI/TCBS ở đây — đó là nguồn realtime riêng, cần cấp quyền mạng (xem
docs/ke-hoach-thay-nguon-gia.md). Chỉ báo KHÔNG tính ở bước này; chỉ nạp nến thô.
"""

import time

from .. import db
from . import store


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
}


def refresh_fundamentals(tv, market="vietnam", page_limit=100, throttle=0.2):
    """Lấy dữ liệu cơ bản/định giá của cả thị trường (TradingView) -> bảng fundamentals."""
    tv_cols = list(_FUND_COLUMNS)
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


def backfill_candles(
    history, symbols, *, incremental=True, recent_days=15, throttle=0.25, progress=None
):
    """Nạp/cập nhật nến ngày cho danh sách mã.

    incremental=True: chỉ lấy ~recent_days phiên gần nhất tính từ nến mới nhất đã có
        (nạp lại một cửa sổ để bắt thay đổi do giá điều chỉnh). Lần đầu (DB rỗng) thì
        tự lấy toàn bộ lịch sử.
    incremental=False (full): luôn lấy toàn bộ lịch sử.

    Một mã lỗi không chặn cả mẻ. Trả {ok, fail, rows}.
    """
    ok = fail = rows = 0
    n = len(symbols)
    for i, sym in enumerate(symbols, 1):
        try:
            start = None
            if incremental:
                last = store.latest_candle_time(sym)
                if last:
                    start = last - recent_days * 86400
            res = history.candles(sym, "D", start=start, is_index=False, adjusted=True)
            candles = res.get("candles") or []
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

    return {"ok": ok, "fail": fail, "rows": rows}
