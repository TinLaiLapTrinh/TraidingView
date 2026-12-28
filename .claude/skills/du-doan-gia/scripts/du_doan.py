"""Số liệu cho skill du-doan-gia: Dự đoán AI (một đường giá theo cung cầu) của một mã ở khung Ngày, cùng công thức trang backtest (ai_of).

Chạy từ thư mục gốc dự án:  .venv\\Scripts\\python.exe .claude\\skills\\du-doan-gia\\scripts\\du_doan.py HPG [--json]
Nến ngày lấy từ VNDirect qua HistoryClient của app (như ichimoku_forecast/mo_phong_backtest.py): không đọc, không ghi database,
không đụng DNSE/VPS. Đang trong phiên thì bỏ nến hôm nay (chưa đóng).

In ra: xu hướng SMC (lần phá cấu trúc gần nhất), các vùng hợp lưu gần giá (từ 2 điểm: vùng cung cầu còn mới cổ điển RBR/DBR/DBD/RBD,
OB, FVG; 5 đỉnh, 5 đáy cấu trúc SMC, cản cứng; VPVR; khung tuần thêm 1 điểm), dấu hiệu động lượng yếu (RSI, MACD), các nhịp của đường
(tới vùng, phản ứng, giữ, phá, tự do, yếu; không ra ngoài vùng vận động 80%), giá T+5/10/20/26 kèm dải ±0,67σ (AI_SIGMA_K) và số đo trên quá khứ
(MEASURED). Đây là số đo trên quá khứ, không phải khuyến nghị.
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

MIN_BARS = 260  # vùng khung ngày nhìn lại 250 nến, SMC 300 nến: ít hơn chừng này thì thiếu vùng
KIND = {"BOS (tiếp diễn)": "BOS", "đảo chiều cấu trúc": "CHoCH", "phá cấu trúc đầu tiên": "BOS"}  # tên như nhãn trên biểu đồ
ACT = {"tới": "tới, chậm dần khi tới gần", "ngang vượt": "đi ngang rồi vượt", "ngang giữ": "đi ngang rồi quay đầu", "quay đầu": "quay đầu",
       "tự do": "không còn vùng phía trước, đi một nhịp đẩy", "yếu": "động lượng yếu, chỉ đi một nhịp ngắn", "hồi": "hồi"}
WHY = ("xu hướng SMC", "vùng", "đã thử", "thanh khoản", "nến")  # thứ tự phần điểm của cung_cau.verdict
# Đo ngày 28/12/2026 bản v8 (gặp vùng thì đi ngang 3–5 phiên rồi vượt / quay đầu theo cung_cau.verdict; đỉnh/đáy SMC, chặn trong vùng
# vận động, động lượng chỉ để xem; trang backtest thêm nhịp đầu theo học máy ở mốc học máy tin cao, khoảng 2% số mốc, script này không có
# học máy): 120 mã khung Ngày 2016–2026, mỗi 3 phiên một mốc, 98.573 mốc; 2023–2026: 38.520 mốc. Sai lệch: trung bình |đường − giá đóng
# cửa thật| ở nến 1…n, % giá lúc dự báo; "đứng yên": đường nằm ngang ở giá hiện tại. v7 (cùng mốc): 3,37 / 5,00 / 7,55 / 8,67%.
MEASURED = {
    "err": {5: (3.31, 3.03, 38), 10: (4.82, 4.15, 37), 20: (7.51, 5.89, 33), 26: (8.83, 6.76, 32)},  # n: (đường, đứng yên, % mốc sát hơn)
    "err_2023": {10: (4.33, 3.65)},
    # % nhịp đầu đúng hướng (nhịp có đi lên / xuống đầu tiên; giá đóng cửa cuối nhịp, cắt ở nến 10, nằm về phía nhịp đi)
    "first_leg": 48.4, "first_leg_2023": 47.5,
    # Luật vượt / quay đầu (cung_cau.verdict) trên các lần giá thật chạm vùng gần nhất mỗi phía: % đúng 2016–2024, 2025–2026; luôn đoán
    # quay đầu; riêng lúc giá đang ở vùng
    "verdict": (51.5, 52.1), "verdict_hold": (50.9, 50.4), "verdict_at_zone": (50.7, 52.5), "verdict_at_zone_hold": (52.9, 52.8),
    "trend_only": 48.9,  # % giá sau 10 phiên nằm theo chiều xu hướng SMC
    # Vùng hợp lưu chạm lần đầu trong 26 nến rồi lùi 1 ATR trước khi bị vượt 1 ATR (15 nến), theo khoảng cách tới giá: vùng, mức ngẫu nhiên
    "zone_back": {"≤ 1 ATR": (52.7, 54.4), "1–2 ATR": (66.5, 65.3), "2–4 ATR": (69.7, 67.8), "4–6 ATR": (70.1, 70.1)},
    "span": (8.3, 7.1),  # khoảng cách trung vị tới giá hiện tại ở T+26 (% giá): đường, giá thật
    # % mốc mà sau 10 phiên giá còn đi tiếp theo xu hướng, theo số dấu hiệu động lượng yếu 0…3 của chiều đó: xu hướng tăng, xu hướng giảm
    "tired_go_on": {1: (49, 51, 53, 55), -1: (49, 46, 46, 45)},
    "band_in": {5: 45, 10: 38, 20: 33, 26: 33},  # % giá đóng cửa thật nằm trong dải ±0,67σ ở T+n (mp.AI_BAND_IN, 28/12/2026)
}


def money(v, index):
    return f"{v:,.2f}" if index else f"{round(v):,}".replace(",", ".")


def dmy(day):
    y, m, d = day.split("-")
    return f"{d}/{m}/{y}"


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
    scene = mp.forecast_at(s, i, None)[-1]  # vùng vận động 80% của mô phỏng: đường AI không ra ngoài, như trang backtest
    ai = mp.ai_of(s, i, scene["plan"]["band"] if scene.get("plan") else None)
    pace = mp.smc_of(s, i)["pace"]

    # Lần phá cấu trúc gần nhất trên đúng cửa sổ ai_of dùng (smc_of)
    lo = max(0, i - mp.SMC_BARS + 1)
    window = [[0, s.open[k], s.high[k], s.low[k], s.close[k], s.volume[k]] for k in range(lo, i + 1)]
    struct = price_action.structure(window, price_action.pivots(window))
    last = struct["breaks"][-1] if struct["breaks"] else None
    future = mp.future_days(s.day[i], mp.H)
    price = lambda v: max(0.0, c + atr * v)  # noqa: E731
    day_at = lambda h: future[min(mp.H, max(1, round(h))) - 1]  # noqa: E731
    sigma = ai["sigma"]
    zones = [{"chieu": z["way"], "gan": z["prox"], "xa": z["dist"], "tuan": z["week"], "loai": z["kind"], "sinh": s.day[z["i"]],
              "diem": z["points"], "nguon": sorted(z["src"]), "cach_atr": round((z["prox"] - c) / atr, 2)} for z in ai["zones"]]
    return {
        "ma": name, "chi_so": index, "ngay": s.day[i], "gia": c, "atr": atr, "xu_huong": ai["trend"],
        "lan_pha_gan_nhat": last and {"loai": KIND[last["kind"]], "chieu": last["way"], "ngay": s.day[lo + last["i"]], "muc": last["level"]},
        "vung": zones,
        "nhip": [{"lam": leg["act"], "chieu": leg["way"], "den_gia": price(leg["v1"]), "den_ngay": day_at(leg["h1"]),
                  "vung": None if leg["zone"] is None else leg["zone"], "pha": leg["through"], "qua_tam": leg["h1"] > mp.H,
                  "cham_mep": leg["capped"], "diem": leg.get("why"), "dich": leg.get("aim"), "so_nen": round(leg["h1"] - leg["h0"])}
                 for leg in ai["legs"]],
        "luc": ai.get("force"),
        "dong_luong_yeu": {"tang": ai["tired"][1], "giam": ai["tired"][-1]},
        "toc_do": {"day": pace["push"], "hoi": pace["pull"], "quang_day": pace["size"], "quang_hoi": pace["back"]},
        "tam": [{"n": n, "ngay": future[n - 1], "gia": price(ai["path"][n - 1]), "pct": price(ai["path"][n - 1]) / c - 1,
                 "dai": None if sigma is None else [price(ai["path"][n - 1] - mp.AI_SIGMA_K * sigma * n ** 0.5),
                                                    price(ai["path"][n - 1] + mp.AI_SIGMA_K * sigma * n ** 0.5)]} for n in mp.CURVES],
        "do_qua_khu": MEASURED,
    }


def report(f):
    m = lambda v: money(v, f["chi_so"])  # noqa: E731
    arrow = lambda way: "↑" if way > 0 else "↓"  # noqa: E731
    vn = lambda x: f"{x}".replace(".", ",")  # noqa: E731
    out = [f"{f['ma']}: dữ liệu tới {dmy(f['ngay'])} (giá điều chỉnh, VNDirect), đóng cửa {m(f['gia'])}, ATR14 {m(f['atr'])}"]
    trend = {1: "tăng", -1: "giảm", 0: "chưa rõ"}[f["xu_huong"]]
    last = f["lan_pha_gan_nhat"]
    out.append(f"Xu hướng SMC: {trend}" + (f" (gần nhất {last['loai']} {arrow(last['chieu'])} ngày {dmy(last['ngay'])} qua {m(last['muc'])})"
                                           if last else ""))
    name = lambda z: f"{'cung' if z['chieu'] < 0 else 'cầu'} {z['loai']}{' (tuần)' if z['tuan'] else ''} {m(min(z['gan'], z['xa']))}–{m(max(z['gan'], z['xa']))}"  # noqa: E731,E501
    if f["vung"]:
        out.append("Vùng hợp lưu gần giá (từ 2 điểm):")
        for z in f["vung"]:
            out.append(f"  {name(z)}, {z['diem']} điểm, cách {vn(z['cach_atr'])} ATR, từ {dmy(z['sinh'])}")
    else:
        out.append("Không có vùng hợp lưu từ 2 điểm trong 10 ATR quanh giá: đường đi theo xu hướng bằng nhịp đẩy, nhịp hồi của mã")
    luc = f.get("luc")
    if luc:
        side = {1: "bên mua mạnh hơn", -1: "bên bán mạnh hơn", 0: "chưa bên nào trội"}
        out.append(f"Thanh khoản {mp.cung_cau.FLOW_N} phiên: phiên tăng chiếm {luc['share'] * 100:.0f}% khối lượng ({side[luc['flow']]});"
                   f" nến {mp.cung_cau.CANDLE_N} phiên: giá đóng cửa ở {'nửa trên' if luc['clv'] >= 0 else 'nửa dưới'} biên độ nến"
                   f" ({ {1: 'nến của bên mua', -1: 'nến của bên bán', 0: 'chưa rõ'}[luc['candle']] }); chỉ tính cho lần gặp vùng trong"
                   f" {mp.cung_cau.FRESH} phiên tới")
    weak = f["dong_luong_yeu"]
    for key, label, way in (("tang", "Đà tăng yếu (RSI quá mua, MACD cắt xuống, cột MACD nhỏ dần)", "lên"),
                           ("giam", "Đà giảm yếu (RSI quá bán, MACD cắt lên, cột MACD nhỏ dần)", "xuống")):
        if weak[key]:
            out.append(f"{label}: {weak[key]}/3 dấu hiệu (chỉ để xem, không rút ngắn nhịp; đo trên 120 mã: giá còn đi tiếp {way} sau 10"
                       f" phiên ở {f['do_qua_khu']['tired_go_on'][1 if key == 'tang' else -1][weak[key]]}% số mốc, không dấu hiệu 49%)")
    if not f["nhip"]:
        out.append("Đường: đứng yên (không có xu hướng, không có vùng)")
    for k, leg in enumerate(f["nhip"], 1):
        through = f", phá qua {', '.join(name(f['vung'][x]) for x in leg['pha'])}" if leg["pha"] else ""
        where = f" {name(f['vung'][leg['vung']])}" if leg["vung"] is not None else ""
        tail = (" (sau tầm 26 phiên)" if leg["qua_tam"] else "") + (" (dừng ở mép vùng vận động)" if leg["cham_mep"] else "")
        if leg["chieu"] == 0:  # đi ngang ở vùng rồi vượt / quay đầu (cung_cau.verdict)
            parts = ", ".join(f"{n} {v:+d}" for n, v in zip(WHY, leg["diem"]) if v)
            stay = f"đi ngang {leg['so_nen']} phiên" if leg["so_nen"] else "đã đi ngang đủ lâu"
            out.append(f"  {k}. {stay}{where} tới khoảng {dmy(leg['den_ngay'])}, rồi {'vượt' if leg['lam'] == 'ngang vượt' else 'quay đầu'}"
                       f" (điểm {sum(leg['diem']):+d}: {parts})")
            continue
        aim = f" về {leg['dich']}" if leg["dich"] else ""
        out.append(f"  {k}. {'lên' if leg['chieu'] > 0 else 'xuống'} {ACT[leg['lam']]}{aim}{where}{through}: {m(leg['den_gia'])} khoảng"
                   f" {dmy(leg['den_ngay'])}{tail}")
    t = f["toc_do"]
    out.append(f"Tốc độ nhịp của mã (300 phiên): đẩy {t['day']:.2f}, hồi {t['hoi']:.2f} ATR/phiên; quãng đẩy {t['quang_day']:.1f},"
               f" quãng hồi {t['quang_hoi']:.1f} ATR".replace(".", ","))
    for x in f["tam"]:
        band = f", dải ±{str(mp.AI_SIGMA_K).replace('.', ',')}σ {m(x['dai'][0])}–{m(x['dai'][1])}" if x["dai"] else ""
        out.append(f"  T+{x['n']:<2} {dmy(x['ngay'])}: {m(x['gia'])} ({f'{x["pct"] * 100:+.2f}'.replace('.', ',')}%){band}")
    d = f["do_qua_khu"]
    e5, e10, e26 = (d["err"][n] for n in (5, 10, 26))
    near, mid = d["zone_back"]["≤ 1 ATR"], d["zone_back"]["1–2 ATR"]
    ver, hold = d["verdict"], d["verdict_hold"]
    out.append("Đo trên quá khứ (120 mã, 2016–2026): đường CHƯA hơn đường đứng yên. Sai lệch trung bình T+5 / T+10 / T+26:"
               f" {vn(e5[0])} / {vn(e10[0])} / {vn(e26[0])}% (đứng yên {vn(e5[1])} / {vn(e10[1])} / {vn(e26[1])}%);"
               f" đường sát hơn ở {e10[2]}% số mốc; nhịp đầu đúng hướng {vn(d['first_leg'])}%; xu hướng SMC một mình {vn(d['trend_only'])}%;"
               f" vùng hợp lưu chạm rồi lùi 1 ATR trước khi bị vượt: cách giá 1–2 ATR {vn(mid[0])}% (mức ngẫu nhiên {vn(mid[1])}%), sát giá"
               f" {vn(near[0])}% ({vn(near[1])}%); luật vượt / quay đầu đúng {vn(ver[0])}% (2016–2024), {vn(ver[1])}% (2025–2026),"
               f" luôn đoán quay đầu {vn(hold[0])} / {vn(hold[1])}%. Chỉ xem như lộ trình minh họa theo cung cầu, không phải dự báo có lợi thế.")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Dự đoán AI (một đường giá theo cung cầu) của một mã (khung Ngày), cùng công thức trang backtest.")
    ap.add_argument("symbol", help="mã, ví dụ HPG hoặc VNINDEX")
    ap.add_argument("--json", action="store_true", help="in JSON thay cho bản tóm tắt")
    args = ap.parse_args()
    f = facts(args.symbol.upper())
    print(json.dumps(f, ensure_ascii=False, indent=1) if args.json else report(f))


if __name__ == "__main__":
    main()
