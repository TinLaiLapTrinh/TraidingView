"""Bước 1 của học máy dự phóng: xuất nến ngày từ kho ra JSON cho bộ huấn luyện (Node).

Chỉ ĐỌC database. Gọi mạng đúng một lần: lấy nến ngày VNINDEX từ VNDirect qua service history (kho không lưu chỉ số), như trợ lý
AI vẫn làm khi phân tích.

Chạy từ thư mục gốc dự án:

    .venv\\Scripts\\python.exe hoc_may\\xuat_nen.py                 # 120 mã, ra hoc_may\\du_lieu\\
    .venv\\Scripts\\python.exe hoc_may\\xuat_nen.py --ma 150 --ra D:\\nen
    .venv\\Scripts\\python.exe hoc_may\\xuat_nen.py --vnindex D:\\VNINDEX.json   # VNDirect lỗi: dùng file nến VNINDEX có sẵn

Chọn mã: cổ phiếu HOSE/HNX/UPCOM có từ MIN_BARS phiên trong kho, xếp theo giá trị giao dịch trung bình (đóng cửa × khối lượng)
từ VALUE_SINCE, lấy N mã đầu. Kèm VNINDEX (_VNINDEX.json, điểm) vì mô hình dùng xu hướng thị trường chung.
Giá là đồng, nến đã điều chỉnh, như trong kho. Lệch chọn mẫu: chỉ có mã còn niêm yết và đang thanh khoản.
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["AUTO_UPDATE_AT"] = "off"  # chỉ đọc: không để app tự chạy cập nhật hằng ngày

from flask import current_app  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import create_app, db  # noqa: E402
from app.services.history import HistoryError  # noqa: E402

MIN_BARS = 1500  # khoảng 6 năm: đủ cho MA200, một năm Wyckoff và vài năm để học
VALUE_SINCE = int(datetime(2019, 1, 1, tzinfo=timezone.utc).timestamp())
MARKET = "VNINDEX"
MARKET_FROM = int(datetime(2013, 1, 1, tzinfo=timezone.utc).timestamp())  # dữ liệu học bắt đầu 2014, cộng một năm cho MA50


def bars_of(symbol):
    rows = db.session.execute(
        text("SELECT time, open, high, low, close, volume FROM candles WHERE symbol = :s ORDER BY time"), {"s": symbol}
    ).all()
    return [
        {"time": r.time, "open": r.open, "high": r.high, "low": r.low, "close": r.close, "volume": int(r.volume or 0)}
        for r in rows
    ]


def fetch_market():
    """Nến ngày VNINDEX từ VNDirect. Chỉ số giữ nguyên điểm (không nhân 1000), tăng dần theo thời gian."""
    rows = current_app.extensions["history"].candles(
        MARKET, "D", start=MARKET_FROM, end=int(datetime.now(timezone.utc).timestamp()), is_index=True
    )["candles"]
    return [
        {"time": c["time"], "open": c["open"], "high": c["high"], "low": c["low"], "close": c["close"],
         "volume": int(c.get("volume") or 0)}
        for c in rows
    ]


def main():
    ap = argparse.ArgumentParser(description="Xuất nến ngày cho học máy dự phóng (chỉ đọc database).")
    ap.add_argument("--ma", type=int, default=120, help="số mã thanh khoản nhất (mặc định 120)")
    ap.add_argument("--ra", default=os.path.join(ROOT, "hoc_may", "du_lieu"), help="thư mục ra")
    ap.add_argument("--vnindex", help="file JSON nến ngày VNINDEX có sẵn, dùng thay cho việc tải từ VNDirect")
    args = ap.parse_args()
    os.makedirs(args.ra, exist_ok=True)
    app = create_app()
    with app.app_context():
        picked = db.session.execute(
            text("""
                SELECT c.symbol, COUNT(*) AS n, AVG(CASE WHEN c.time >= :since THEN c.close * c.volume END) AS value
                FROM candles c JOIN symbols s ON s.symbol = c.symbol
                WHERE s.type = 'stock' AND s.exchange IN ('HOSE', 'HNX', 'UPCOM')
                GROUP BY c.symbol HAVING COUNT(*) >= :min_bars
                ORDER BY value DESC LIMIT :count
            """),
            {"since": VALUE_SINCE, "min_bars": MIN_BARS, "count": args.ma},
        ).all()
        for r in picked:
            with open(os.path.join(args.ra, f"{r.symbol}.json"), "w", encoding="utf-8") as f:
                json.dump(bars_of(r.symbol), f, separators=(",", ":"))
        market_file = os.path.join(args.ra, f"_{MARKET}.json")
        if args.vnindex:
            shutil.copyfile(args.vnindex, market_file)
            print(f"VNINDEX lấy từ file {args.vnindex}")
        else:
            try:
                market = fetch_market()
            except HistoryError as exc:
                # Không im lặng dùng bản khác: báo rõ, giữ bản đã xuất lần trước nếu có, không có thì dừng.
                if not os.path.exists(market_file):
                    raise SystemExit(f"Không tải được VNINDEX từ VNDirect ({exc}). Thử lại sau, hoặc chạy với --vnindex <file>.")
                print(f"Không tải được VNINDEX từ VNDirect ({exc}); GIỮ bản cũ {market_file}.")
            else:
                with open(market_file, "w", encoding="utf-8") as f:
                    json.dump(market, f, separators=(",", ":"))
        with open(market_file, encoding="utf-8") as f:
            market = json.load(f)
    if not market:
        print("Cảnh báo: không có nến VNINDEX, mô hình sẽ thiếu phần thị trường chung.")
    last = datetime.fromtimestamp(market[-1]["time"], timezone.utc).strftime("%d/%m/%Y") if market else "?"
    print(f"{len(picked)} mã và VNINDEX (tới {last}) → {args.ra}")


if __name__ == "__main__":
    main()
