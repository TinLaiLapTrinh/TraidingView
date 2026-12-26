"""Số liệu cho skill du-doan-gia: Dự đoán AI (dự phóng cung cầu) của một mã ở khung Ngày, cùng công thức trang backtest (ai_of).

Chạy từ thư mục gốc dự án:  .venv\\Scripts\\python.exe .claude\\skills\\du-doan-gia\\scripts\\du_doan.py HPG [--json]
Nến ngày lấy từ VNDirect qua HistoryClient của app (như ichimoku_forecast/mo_phong_backtest.py): không đọc, không ghi database,
không đụng DNSE/VPS. Đang trong phiên thì bỏ nến hôm nay (chưa đóng). Mây tuần chỉ lấy tuần đã đóng, như trang backtest.

In ra: hướng và nguồn của hướng (quy luật cung cầu đã qua kiểm tra, hoặc học máy Kaizen tin cao cùng mây tuần), mức tin kèm % đúng
hướng đo trên quá khứ, các điều kiện cung cầu đang đúng ở phiên cuối, cấu trúc SMC (lần phá gần nhất, phiên đột biến, FVG/OB, vùng
thanh khoản, tốc độ nhịp của mã), mốc cung cầu và mục tiêu Ichimoku Trịnh Phát kèm % chạm, lộ trình của đường và T+5/10/15/20/26:
giá, dải 75%. Đây là số đo trên quá khứ, không phải khuyến nghị.
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("mo_phong_backtest", ROOT / "ichimoku_forecast" / "mo_phong_backtest.py")
mp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mp)

from app.services import price_action  # noqa: E402
from app.services.history import HistoryClient, HistoryError  # noqa: E402
from app.services.wyckoff import atr as wyckoff_atr  # noqa: E402

cc = mp.cung_cau
MIN_BARS = 260  # quy luật cung cầu cần từ nến 130, mây tuần cần 78 tuần đã đóng: ít hơn chừng này thì hầu như luôn "cân bằng"
KIND = {"BOS (tiếp diễn)": "BOS", "đảo chiều cấu trúc": "CHoCH", "phá cấu trúc đầu tiên": "BOS"}  # tên như nhãn trên biểu đồ
# Chữ như ô giải thích của trang backtest (AI_TIER trong TEMPLATE của mo_phong_backtest.py)
TIER = {0: "cân bằng, không báo hướng", 1: "một quy luật cung cầu, hoặc học máy Kaizen tin cao cùng mây tuần",
        2: "từ hai quy luật cung cầu cùng chiều"}


def money(v, index):
    return f"{v:,.2f}" if index else f"{round(v):,}".replace(",", ".")


def dmy(day):
    y, m, d = day.split("-")
    return f"{d}/{m}/{y}"


def ml_on(name, day):
    """Học máy Kaizen ở phiên `day` (mp.ML_FILE, số đoán ngoài mẫu) -> (1 | −1 khi tin cao, 0 khi không; ngày cuối có số, hoặc None)."""
    if not mp.ML_FILE.exists():
        return 0, None
    rows = json.loads(mp.ML_FILE.read_text(encoding="utf-8"))["rows"].get(name) or []
    way = next((1 if p > 0.5 else -1 for d, p, strong in rows if d == day and strong), 0)
    return way, rows[-1][0] if rows else None


def facts(name):
    """Mọi số của mã `name` ở phiên đã đóng gần nhất -> dict (giá như nến: đồng, chỉ số là điểm)."""
    index = name in mp.INDEXES
    try:
        candles = HistoryClient(timeout=30).candles(name, "D", is_index=index)["candles"]
    except HistoryError as exc:
        raise SystemExit(f"{name}: không lấy được nến ngày ({exc})")
    now = mp.vn_now()
    if candles and now.hour < 15 and mp.utc_day(candles[-1]["time"]) == now.date():
        candles = candles[:-1]
    if len(candles) < MIN_BARS:
        raise SystemExit(f"{name}: chỉ có {len(candles)} phiên, cần từ {MIN_BARS}")
    weeks = mp.calendar_frame("W", candles, now)
    s = mp.Series(name, candles, mp.START, {}, [mp.closed_at("D", c) for c in candles], "D", {"W": mp.cloud_rows("W", weeks)})
    i = len(s.close) - 1
    c, atr = s.close[i], s.atr[i]
    if not atr:
        raise SystemExit(f"{name}: chưa đủ nến để tính ATR")
    ml, ml_last = ml_on(name, s.day[i])
    ai = mp.ai_of(s, i, ml)

    # Chi tiết SMC trên đúng cửa sổ ai_of dùng (smc_of): lần phá gần nhất, phiên đột biến, vùng, thanh khoản
    lo = max(0, i - mp.SMC_BARS + 1)
    window = [[0, s.open[k], s.high[k], s.low[k], s.close[k], s.volume[k]] for k in range(lo, i + 1)]
    atrs, swings = wyckoff_atr(window), price_action.pivots(window)
    struct = price_action.structure(window, swings)
    day = lambda k: s.day[lo + k]  # noqa: E731
    last = struct["breaks"][-1] if struct["breaks"] else None
    # Phiên cuối dịch chuyển mạnh (mục 6 của price-action-knowledge-base.md), cùng định nghĩa với SMC trên biểu đồ.
    spike = next((way for way in (1, -1) if price_action._displaced(window, atrs, len(window) - 1, way)), 0)
    future = mp.future_days(s.day[i], max(mp.CURVES))
    price = lambda v: max(0.0, c + atr * v)  # noqa: E731
    pace = mp.smc_of(s, i)["pace"]
    mark = lambda z: z and {"gia": z[0], "loai": z[1]}  # noqa: E731
    return {
        "ma": name, "chi_so": index, "ngay": s.day[i], "gia": c, "atr": atr,
        "huong": ai["way"], "nguon": ai["src"], "muc_tin": ai["tier"], "may_tuan": ai["gate"], "smc_xu_huong": ai["smc"],
        "quy_luat": [{"loi": cc.rule_text(k), "chieu": cc.RULES[k][0], "do": [list(x) for x in cc.RULES[k][3:]]} for k in ai["rules"]],
        "dieu_kien": sorted(cc.SAY[x] for x in s.book.conditions(i)),
        "hoc_may": {"tin_cao": ml, "co_file": mp.ML_FILE.exists(), "ngay_cuoi": ml_last},
        "smc": {
            "lan_pha_gan_nhat": last and {"loai": KIND[last["kind"]], "chieu": last["way"], "ngay": day(last["i"]), "muc": last["level"],
                                          "dinh_day_ngay": day(last["pivot"])},
            "dot_bien": spike,
            "vung": [{"loai": "OB" if z["kind"] == "order block" else z["kind"], "chieu": z["way"], "thap": z["low"], "cao": z["high"],
                      "ngay": day(z["i"])} for z in price_action.zones(window, atrs, struct)],
            "thanh_khoan": [{"gia": x["price"], "phia": x["side"], "loai": x["kind"], "uu_tien": x["priority"]}
                            for x in price_action.levels(window, swings, atrs)],
        },
        "lo_trinh": {"muc_tieu": mark(ai["goal"]), "tiep": mark(ai["next"]), "ben_kia": mark(ai["other"]),
                     "cham_truoc": ai["first"], "cham_muc_tieu": ai["reach"]},
        "nhip": {"day": pace["push"], "quang_day": pace["size"]},
        "tam": [{"n": n, "ngay": future[n - 1], "gia": price(ai["path"][n - 1]), "pct": price(ai["path"][n - 1]) / c - 1,
                 "dung_phia": ai["way"] and mp.AI_SIDE[ai["tier"]][mp.CURVES.index(n)] / 100,
                 "dai": [price(v) for v in ai["edges"][n - 1]], "trong_dai": mp.AI_INSIDE[mp.CURVES.index(n)] / 100}
                for n in mp.CURVES],
    }


def report(f):
    m = lambda v: money(v, f["chi_so"])  # noqa: E731
    arrow = lambda way: "↑" if way > 0 else "↓"  # noqa: E731
    pct = lambda x: f"{x * 100:.0f}%"  # noqa: E731
    side = lambda way: {1: "lên", -1: "xuống", 0: "cân bằng", None: "chưa đủ dữ liệu"}[way]  # noqa: E731
    sm, ml, r, out = f["smc"], f["hoc_may"], f["lo_trinh"], []
    out.append(f"{f['ma']}: dữ liệu tới {dmy(f['ngay'])} (giá điều chỉnh, VNDirect), đóng cửa {m(f['gia'])}, ATR14 {m(f['atr'])}")
    src = {"rules": "quy luật cung cầu đã qua kiểm tra", "ml": "học máy Kaizen tin cao, cùng chiều mây tuần"}.get(f["nguon"])
    out.append(f"Hướng: {side(f['huong'])}" + (f" ({src})" if f["huong"] else " (không có quy luật cung cầu nào đang đúng: đường đứng yên)"))
    out.append(f"  Mây tuần (tuần đã đóng): {side(f['may_tuan'])}; xu hướng cấu trúc SMC: {side(f['smc_xu_huong'])} (chỉ để tham khảo,"
               " một mình chưa cho lợi thế)")
    if f["huong"]:
        t10, t26 = f["tam"][1]["dung_phia"], f["tam"][4]["dung_phia"]
        out.append(f"Độ tin: mức {f['muc_tin']} ({TIER[f['muc_tin']]}); trên quá khứ giá nằm đúng phía này {pct(t10)} số lần sau 10 phiên,"
                   f" {pct(t26)} sau 26 phiên")
    for q in f["quy_luat"]:
        (a, na), (b, nb), (cc_, nc) = q["do"]
        out.append(f"  Quy luật {arrow(q['chieu'])}: {q['loi']}. Đúng sau 10 phiên: {a:.1f}% ({na} lần) 2014–19, {b:.1f}% ({nb}) 2020–22,"
                   f" {cc_:.1f}% ({nc}) 2023–26".replace(".", ","))
    out.append("Điều kiện cung cầu ở phiên cuối: " + ("; ".join(f["dieu_kien"]) if f["dieu_kien"] else "không có"))
    if not ml["co_file"]:
        out.append("  Học máy Kaizen: chưa có hoc_may/du_lieu/du_doan.json (node hoc_may/huan_luyen.js --chi-du-doan)")
    elif not ml["ngay_cuoi"]:
        out.append("  Học máy Kaizen: không có số cho mã này")
    elif ml["ngay_cuoi"] < f["ngay"]:
        out.append(f"  Học máy Kaizen: số đoán chỉ tới {dmy(ml['ngay_cuoi'])}, chưa có phiên này")
    else:
        out.append("  Học máy Kaizen: " + (f"tin cao {side(ml['tin_cao'])}" if ml["tin_cao"] else "không tin cao ở phiên này"))
    last = sm["lan_pha_gan_nhat"]
    if last:
        out.append(f"SMC: gần nhất {last['loai']} {arrow(last['chieu'])} ngày {dmy(last['ngay'])} qua {'đỉnh' if last['chieu'] > 0 else 'đáy'}"
                   f" xoay {m(last['muc'])} ({dmy(last['dinh_day_ngay'])})")
    if sm["dot_bien"]:
        out.append(f"  Phiên cuối là dịch chuyển mạnh {'tăng' if sm['dot_bien'] > 0 else 'giảm'} (thân ≥ 1,5 ATR hoặc 3 nến ≥ 2 ATR, đóng cửa sát cực trị)")
    for z in sm["vung"]:
        out.append(f"  {z['loai']} {arrow(z['chieu'])} {m(z['thap'])} – {m(z['cao'])} (sinh {dmy(z['ngay'])}, còn hiệu lực)")
    for way, label in ((1, "phía trên"), (-1, "phía dưới")):
        rows = [f"{m(x['gia'])} {x['loai']} (ưu tiên {x['uu_tien']})" for x in sm["thanh_khoan"] if x["phia"] == way]
        out.append(f"  Thanh khoản {label}: " + ("; ".join(rows) if rows else "không có"))
    nh = f["nhip"]
    out.append(f"Nhịp SMC của mã (300 phiên): đẩy {nh['day']:.2f} ATR/phiên, quãng nhịp đẩy {nh['quang_day']:.1f} ATR".replace(".", ","))
    odds = lambda p, say: f" ({p:.0f}% số lần {say})".replace(".", ",") if p is not None else ""  # noqa: E731
    goal, nxt, other = r["muc_tieu"], r["tiep"], r["ben_kia"]
    where = lambda z: f"{z['loai']} {m(z['gia'])}"  # noqa: E731
    if f["huong"]:
        legs = f"đi thẳng tới mục tiêu {where(goal)}" if goal else "đi một nhịp đẩy thường gặp (chưa thấy mục tiêu Ichimoku Trịnh Phát)"
        legs += odds(r["cham_muc_tieu"], "giá chạm mục tiêu trong 26 phiên") if goal else ""
        legs += odds(r["cham_truoc"], f"chạm mục tiêu trước {where(other)}") if goal and other else ""
        legs += f", mây tuần cùng chiều nên đi tiếp tới {where(nxt)}" if nxt else ", tới nơi thì đứng"
        out.append(f"Lộ trình: {legs}")
        if other:
            out.append(f"  Mốc cung cầu gần nhất phía bên kia: {where(other)}")
    elif goal:
        out.append(f"Cân bằng, đường đứng yên. Mốc cung cầu gần nhất: {where(goal)}"
                   + (odds(r["cham_truoc"], f"chạm mốc này trước {where(other)}") if other else ""))
    for t in f["tam"]:
        out.append(f"  T+{t['n']:<2} {dmy(t['ngay'])}: {m(t['gia'])} ({f"{t['pct'] * 100:+.2f}".replace(".", ",")}%);"
                   f" dải 75%: {m(t['dai'][0])} – {m(t['dai'][1])} (quá khứ giá thật trong dải {t['trong_dai'] * 100:.0f}%)")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Dự đoán AI (dự phóng cung cầu) của một mã (khung Ngày), cùng công thức trang backtest.")
    ap.add_argument("symbol", help="mã, ví dụ HPG hoặc VNINDEX")
    ap.add_argument("--json", action="store_true", help="in JSON thay cho bản tóm tắt")
    args = ap.parse_args()
    f = facts(args.symbol.upper())
    print(json.dumps(f, ensure_ascii=False, indent=1) if args.json else report(f))


if __name__ == "__main__":
    main()
