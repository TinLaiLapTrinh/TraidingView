"""Máy chủ thử cho test giao diện: app thật chạy trên cổng trống, SQLite tạm, nguồn giá giả, trang mở bằng Chrome (Playwright).

Để ngoài thư mục tests/ vì hai lý do: `pytest -q` hằng ngày không phải mở trình duyệt, và Playwright giữ một vòng lặp asyncio
suốt phiên test nên các test DNSE, VPS (dùng asyncio.run) chạy chung sẽ lỗi.

Không gọi mạng ở cả hai phía: server chỉ tra được địa chỉ của chính máy này, trình duyệt bị chặn mọi địa chỉ ngoài. Nguồn nào
không có bản giả thì coi như đang sập, trang phải báo lỗi gọn chứ không được vỡ.
"""

import functools
import logging
import re
import socket
import threading
from datetime import date, datetime, timedelta, timezone

import pytest
from flask import Flask
from playwright.sync_api import expect
from werkzeug.serving import make_server

from app import create_app, db
from app.config import Config
from app.models import Candle, Fundamental, Symbol
from app.services import board, commodities, home, rates, ssi
from app.services.tradingview import QuoteStream, TradingViewClient
from tests import test_commodities, test_home, test_news

DAY = 86400
BARS = 300  # đủ cho MA200 và mây Ichimoku
LOCAL_HOSTS = (None, "127.0.0.1", "localhost", "::1")
EXTERNAL = re.compile(r"^https?://(?!127\.0\.0\.1[:/])")
SESSION_CLOCK = datetime(2026, 12, 24, 16, 0, tzinfo=home.VN_TZ)  # sau giờ đóng cửa của phiên trong dữ liệu giả ở test_home.py

# mã: (sàn, tên, nhóm, tham chiếu, giá, vốn hóa tỷ đồng); giá theo nghìn đồng như VNDirect trả
STOCKS = {
    "FPT": ("HOSE", "FPT Corp", "Công nghệ & Viễn thông", 100.0, 102.0, 170_000),
    "VIC": ("HOSE", "Vingroup", "Họ Vin", 10.0, 9.7, 900_000),
    "HPG": ("HOSE", "Hòa Phát", "Thép", 25.0, 25.0, 190_000),
    "SHS": ("HOSE", "Chứng khoán SHS", "Chứng khoán", 10.0, 10.2, 10_000),
    # Thêm mã cho đủ hai trang của Bảng giá (25 mã một trang)
    **{f"T{i:02d}": ("UPCOM", f"Công ty thử {i}", "Khác", 10.0, 10.0 + i / 100, 100 + i) for i in range(26)},
}


def closes(symbol):
    """Giá đóng cửa (đồng) của BARS phiên: FPT tăng đều, VIC giảm đều, mã khác đi ngang; phiên cuối bằng giá trong STOCKS."""
    last = STOCKS[symbol][4] * 1000
    step = {"FPT": 200, "VIC": -20}.get(symbol, 0)
    return [last - step * (BARS - 1 - i) for i in range(BARS)]


def weekdays():
    """BARS ngày giao dịch gần nhất, tới hôm qua: tính theo hôm nay để biểu đồ và bộ lọc không coi là dữ liệu cũ."""
    out, day = [], date.today()
    while len(out) < BARS:
        day -= timedelta(days=1)
        if day.weekday() < 5:
            out.append(day)
    return out[::-1]


class FakeHistory(test_home.FakeHistory):
    """Nguồn VNDirect giả của trang chủ và Bảng giá: chỉ số như test_home.py, cổ phiếu lấy từ STOCKS."""

    def session_prices(self, day, fields=None):
        return [{"type": "STOCK", "code": code, "floor": floor, "basicPrice": ref, "open": ref, "high": max(ref, price),
                 "low": min(ref, price), "close": price, "ceilingPrice": ref * 1.07, "floorPrice": ref * 0.93,
                 "nmVolume": 1e6, "nmValue": 5e10, "ptValue": 0}
                for code, (floor, _, _, ref, price, _) in STOCKS.items()]


class FakeSsi:
    """Bảng giá SSI giả từ STOCKS. Đường dẫn khác coi như SSI lỗi."""

    def rows(self, path):
        floors = {"/stock/group/VN30": ("HOSE",), "/stock/exchange/hose": ("HOSE",), "/stock/exchange/upcom": ("UPCOM",)}.get(path)
        if not floors:
            raise ssi.SsiError("SSI giả không có bảng này")
        out = []
        for code, (floor, name, _, ref, price, _) in STOCKS.items():
            if floor in floors:
                out.append(ssi.row_fields({
                    "stockSymbol": code, "exchange": floor.lower(), "stockType": "s", "companyNameVi": name, "tradingDate": "20261224",
                    "refPrice": ref * 1000, "ceiling": ref * 1070, "floor": ref * 930, "matchedPrice": round(price * 1000), "matchedVolume": 100,
                    "nmTotalTradedQty": 1_000_000, "nmTotalTradedValue": 5e10, "highest": max(ref, price) * 1000, "lowest": min(ref, price) * 1000,
                    "best1Bid": round(price * 1000) - 100, "best1BidVol": 2500, "best1Offer": round(price * 1000), "best1OfferVol": 1200}))
        return out


class FakeTV(test_home.FakeTV, TradingViewClient):
    """TradingView giả. Hàm không thay ở đây (lãi suất, thị trường nước ngoài...) là của client thật: mạng bị chặn nên báo lỗi nguồn."""

    def symbol(self, ticker):
        code = ticker.split(":")[1]
        if code not in STOCKS:
            return None
        _, name, _, ref, price, cap = STOCKS[code]
        return {"ticker": ticker, "symbol": code, "exchange": ticker.split(":")[0], "description": name, "type": "stock", "currency": "VND",
                "price": price * 1000, "change": round((price - ref) * 1000), "change_pct": (price / ref - 1) * 100, "volume": 1_000_000,
                "market_cap": cap * 10**9, "pe": 20.0, "rsi": 60.0, "recommend": 0.3}

    def quotes(self, tickers):
        return [q for q in map(self.symbol, tickers) if q]

    def search(self, text):
        return [{"ticker": f"{v[0]}:{k}", "symbol": k, "exchange": v[0], "description": v[1]} for k, v in STOCKS.items() if text.upper() in k]


def finfo_rows(symbol, from_date, to_date):
    """Nến ngày dạng finfo của VNDirect (nghìn đồng)."""
    if symbol not in STOCKS:
        return []
    rows = []
    for day, close in zip(weekdays(), closes(symbol)):
        c = close / 1000
        prices = {"open": c, "high": c * 1.01, "low": c * 0.99, "close": c}
        rows.append({"date": day.isoformat(), **prices, **{f"ad{k.title()}": v for k, v in prices.items()}, "nmVolume": 1e6, "ptVolume": 0.0})
    return rows


def dchart_rows(symbol, resolution, start, end):
    """Nến phút, giờ dạng dchart của VNDirect (nghìn đồng)."""
    if symbol not in STOCKS:
        return {"s": "no_data"}
    c = STOCKS[symbol][4]
    times = [int(end) - 900 * (200 - i) for i in range(200)]
    return {"s": "ok", "t": times, **{k: [c] * 200 for k in ("o", "h", "l", "c")}, "v": [1000] * 200}


def seed():
    for code, (floor, name, group, _, _, cap) in STOCKS.items():
        db.session.add(Symbol(ticker=f"{floor}:{code}", symbol=code, exchange=floor, type="stock", name=name, group_name=group, active=True))
        db.session.add(Fundamental(ticker=f"{floor}:{code}", market_cap=cap * 10**9, pe=20.0))
    for code in ("FPT", "VIC", "HPG", "SHS"):
        for day, c in zip(weekdays(), closes(code)):
            t = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())
            db.session.add(Candle(symbol=code, time=t, open=c, high=c * 1.01, low=c * 0.99, close=c, volume=1_000_000))
    db.session.commit()


@pytest.fixture(scope="session")
def server_app(tmp_path_factory):
    """App cho test giao diện. Mọi khóa, mật khẩu để trống dù .env của máy có đặt; thư mục instance/ thật không bị đụng tới."""
    folder = tmp_path_factory.mktemp("ui")
    cfg = type("UiConfig", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(folder / "ui.db"), "SECRET_KEY": "test", "VPS_ENABLED": False,
        "DNSE_API_KEY": "", "DNSE_API_SECRET": "", "NVIDIA_API_KEY": "", "GEMINI_API_KEY": "", "PORTFOLIO_PASSWORD": "",
        "DEFAULT_MARKET": "vietnam", "HISTORY_EXCHANGES": {"HOSE", "HNX", "UPCOM"},
        "REFRESH_INTERVAL": 0,  # trang không tự tải lại giữa lúc test đang bấm
        "AUTH_ENABLED": False,  # các test trang viết cho app một người dùng; đăng nhập có test riêng (test_auth_ui.py)
    })
    real_getaddrinfo = socket.getaddrinfo

    def local_only(host, *args, **kwargs):
        if host not in LOCAL_HOSTS:
            raise socket.gaierror(socket.EAI_NONAME, f"test giao diện không gọi mạng ({host})")
        return real_getaddrinfo(host, *args, **kwargs)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(socket, "getaddrinfo", local_only)
        mp.setattr("app.Flask", functools.partial(Flask, instance_path=str(folder / "instance")))
        app = create_app(cfg)
        tv = FakeTV()
        app.extensions["tradingview"] = tv
        app.extensions["home"] = home.HomeService(tv, FakeHistory(), app.instance_path, now=lambda: SESSION_CLOCK)
        app.extensions["board"] = board.BoardService(FakeSsi(), None, app.extensions["home"], now=lambda: SESSION_CLOCK)
        app.extensions["history"]._fetch_finfo = finfo_rows
        app.extensions["history"]._fetch = dchart_rows
        app.extensions["news"] = test_news.service(test_news.PAGES)
        app.extensions["rate_quotes"] = QuoteStream(rates.TICKERS)
        # Trang Hàng hóa: giá thế giới, trong nước, SJC giả (client thật sẽ gọi mạng và bị chặn)
        app.extensions["commodities"] = commodities.CommodityService(
            test_commodities.FakeTV(), test_commodities.FakeSimplize(), test_commodities.FakeSjc())
        with app.app_context():
            db.create_all()
            seed()
        yield app


@pytest.fixture(scope="session")
def base_url(server_app):
    """Địa chỉ máy chủ thử; pytest-playwright ghép vào page.goto("/...")."""
    logging.getLogger("werkzeug").setLevel(logging.WARNING)  # khỏi in từng lượt tải trang khi test hỏng
    server = make_server("127.0.0.1", 0, server_app, threaded=True)
    threading.Thread(target=server.serve_forever, name="ui-server", daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    # Dùng Chrome có sẵn (máy người dùng và máy ảo của GitHub đều có), khỏi tải thêm trình duyệt; đổi bằng --browser-channel.
    return {"channel": "chrome", **browser_type_launch_args}


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "locale": "vi-VN", "timezone_id": "Asia/Ho_Chi_Minh", "viewport": {"width": 1440, "height": 900}}


@pytest.fixture(autouse=True)
def no_page_errors(context):
    """Chặn trình duyệt ra ngoài; hết mỗi test, trang nào (kể cả tab mới mở) có lỗi JavaScript hoặc server lỗi 500 thì test hỏng."""
    expect.set_options(timeout=10_000)  # máy GitHub chậm hơn máy thật
    context.set_default_timeout(15_000)
    context.route(EXTERNAL, lambda route: route.abort())
    errors = []
    context.on("weberror", lambda e: errors.append(str(e.error)))
    # 502, 503 là nguồn không có bản giả báo lỗi đúng cách; 500 là code Python hỏng mà không ai bắt
    context.on("response", lambda r: errors.append(f"Server lỗi 500: {r.url}") if r.status == 500 else None)
    context.on("console", lambda m: errors.append(m.text) if m.type == "error" and not m.text.startswith("Failed to load resource") else None)
    yield
    assert not errors, "Trang có lỗi:\n" + "\n".join(errors)
