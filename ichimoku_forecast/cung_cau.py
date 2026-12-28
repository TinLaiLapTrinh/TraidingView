"""Vùng cung cầu và đường giá dự phóng theo cung cầu cho Dự đoán AI của trang backtest (mo_phong_backtest.ai_of). Chỉ đọc nến,
không gọi mạng.

Người dùng chọn ngày 26/12/2026 (bỏ bản dải rộng trước đó: "đo vùng rộng thế thì lại chả trúng", muốn MỘT đường giá theo cung cầu):
- Vùng: cung cầu cổ điển, tức nền giá 1–6 nến nhỏ ngay trước cú dịch chuyển mạnh (nến lớn, khối lượng lớn). Nền trước cú tăng là cầu
  (RBR: tăng – nền – tăng, DBR: giảm – nền – tăng), nền trước cú giảm là cung (DBD, RBD). Cộng order block và FVG của SMC
  (price_action.zones). Chỉ dùng vùng còn mới (giá chưa quay lại chạm mép gần). Vùng khung tuần mạnh hơn vùng khung ngày.
- Đường: theo vị trí giá và xu hướng. Giá đang ở (hoặc sát) vùng cung thì phản ứng xuống vùng cầu trước; đang ở (hoặc vừa rời) vùng
  cầu thì lên vùng cung trước; ở khoảng giữa thì theo xu hướng. Xu hướng (lần phá cấu trúc BOS/CHoCH gần nhất của SMC) quyết định vùng
  nào bị phá: xu hướng tăng thì vùng cung khung ngày phản ứng một lần rồi bị phá, giá đi tiếp tới vùng cung kế tiếp; xu hướng giảm thì
  vùng cầu bị thủng như vậy. Vùng thuận xu hướng giữ (giá bật lại). Vùng khung tuần ngược xu hướng giữ trong cả tầm dự phóng. Không có
  xu hướng thì mọi vùng giữ, giá dao động giữa cung và cầu. Mỗi nhịp đi với tốc độ nhịp quá khứ của mã (mo_phong_backtest.leg_pace).
- Đo: sai lệch trung bình giữa đường và giá thật so với đường đứng yên, đúng hướng nhịp đầu, chạm vùng rồi đảo (score_ai).

Người dùng thêm ngày 27/12/2026: tôn trọng cả vùng đỉnh cũ, vùng giao dịch nhiều của VPVR và các chỉ báo kỹ thuật (Ichimoku, Bollinger
20, hỗ trợ/cản cứng); đường SMC đúng hướng nhưng bước quá ngắn: nhịp đi xa hơn và chậm hơn. Đo trên 120 mã khung Ngày 2016–2026 (giá chạm
một mức lần đầu trong 26 nến thì lùi 1 ATR trước hay vượt 1 ATR trước, so với mức giá ngẫu nhiên cùng khoảng cách):
- Giữ: đỉnh/đáy cũ (đỉnh, đáy xoay 10 nến mỗi bên trong 250 nến) hơn mức ngẫu nhiên 1,6–3,4 điểm ở mọi khoảng cách; hỗ trợ/cản cứng
  (đỉnh đáy xoay 3 nến gom trong 0,5 ATR, từ 2 lần chạm) và VPVR (POC, vùng giao dịch nhiều của 120 nến) hơn 1,8–3,3 điểm khi mức cách giá
  từ 2 ATR, gần hơn thì ngang mức ngẫu nhiên.
- Bỏ: Bollinger 20 kém mức ngẫu nhiên 1,0–3,2 điểm; Kijun, mây, dao găm 65 và 129 hơn từ 1,5 điểm ở nhiều nhất một khoảng cách; VAH,
  VAL; đỉnh/đáy 52 tuần kém ở 3 trên 4 khoảng cách.
- Mỗi nguồn là một điểm: vùng cung cầu cổ điển hoặc SMC; đỉnh/đáy (đỉnh/đáy cũ hoặc cản cứng: cùng sinh ra từ đỉnh đáy xoay nên chỉ một
  điểm); VPVR. Vùng khung tuần thêm một điểm. Các mức cách nhau không quá JOIN ATR gộp thành một vùng hợp lưu. Đường chỉ dừng ở vùng từ
  STRONG điểm cách điểm đang đứng từ MIN_LEG ATR (nhịp xa hơn); vùng một nguồn, vùng quá gần bị bỏ qua.
- Thời gian một nhịp: số nến trung vị giá thật cần để chạm lần đầu một mức cách d ATR (TRAVEL), nhân hệ số tốc độ của mã; trước đây
  dùng tốc độ đỉnh–đáy của nhịp SMC, nhanh gấp khoảng 2,5 lần.
- Đo bản này (27/12/2026, cùng 120 mã, mỗi 3 phiên, 98.573 mốc): sai lệch trung bình T+10 4,96% (bản trước 9,32%), đường đứng yên
  4,15%: vẫn chưa hơn; nhịp đầu đúng hướng 49%. Vùng hợp lưu lùi 1 ATR trước khi bị vượt nhiều hơn mức ngẫu nhiên 1,7–1,9 điểm khi cách
  giá 1–4 ATR; sát giá (dưới 1 ATR) thì kém 1,7 điểm; vùng 3 điểm trở lên không hơn vùng 2 điểm.

Người dùng thêm tối 27/12/2026 (xem một mốc RSI quá mua, MACD cắt xuống mà đường vẫn lên rất dài): đường phải thận trọng, tôn trọng vùng
cản, nhất là đỉnh đáy lịch sử, không vượt vùng vận động. Người dùng chọn:
- Đỉnh/đáy: "khoảng 5 đỉnh 5 đáy gần nhất, theo chuẩn SMC" (swing_levels) thay cho mọi đỉnh/đáy xoay trong 250 nến. Đỉnh đáy cấu trúc
  (xoay PEAK_N nến mỗi bên, xen kẽ đỉnh – đáy) từ đầu dữ liệu, mỗi mức tự nó đã là vùng dừng (thêm 1 điểm). Đỉnh mạnh (strong high của
  SMC: từ đỉnh đó giá đã đóng cửa thủng đáy trước nó) và đáy mạnh thêm 1 điểm nữa, nên giữ giá cả khi ngược xu hướng.
- Động lượng yếu "áp theo lý thuyết": mỗi dấu hiệu (RSI quá mua, MACD cắt xuống đường tín hiệu, cột MACD nhỏ dần; chiều giảm
  ngược lại) làm nhịp cùng chiều ngắn đi TIRED_CUT / 3; từ TIRED_HOLD dấu hiệu thì vùng cản phía trước giữ, không phá.
- Đường không vượt vùng vận động 80% của mô phỏng (bound): điểm đổi nhịp nằm ngoài thì kéo về mép vùng.
- Đo bản này (cùng 120 mã, 98.573 mốc): sai lệch T+5 / T+10 / T+26 3,39 / 5,04 / 8,49% (bản sáng 3,24 / 4,96 / 9,96%, đứng yên
  3,03 / 4,15 / 6,76%): vẫn chưa hơn đứng yên. Động lượng yếu ngược lý thuyết ở xu hướng tăng: có 3 dấu hiệu thì sau 10 phiên giá còn
  ở trên ở 55% số mốc (không dấu hiệu 49%); ở xu hướng giảm thì đúng (45% so với 49%). Vùng có đỉnh/đáy SMC mạnh lùi 1 ATR trước khi
  bị vượt nhiều hơn mức ngẫu nhiên 1,0–2,4 điểm khi cách giá 1–6 ATR, sát giá thì kém 1,8 điểm.

Sau đó (v7, người dùng: "để học máy quyết", "vẫn đi theo lý thuyết nhưng khi đã huấn luyện xong có thể tin 1 phần dự đoán từ AI"):
trang backtest không truyền tired nữa (động lượng chỉ ghi để xem); mốc học máy tin cao thì truyền lead, nhịp đầu theo chiều học máy
(xem ML_FILE trong mo_phong_backtest.py). Ở các mốc đó nhịp đầu chạm ±1 ATR đúng chiều trước 67,9% (2018–2024) và 63,8%
(2025–2026), theo cung cầu 54,4% và 50,9%.

Người dùng thêm 28/12/2026 (v8, chọn "áp theo lý thuyết, có đo", vẫn ưu tiên SMC): gặp kháng cự thì yếu lại, đi ngang ngắn 3–5 phiên rồi
vượt thì kéo, không vượt thì giảm lại, đo bằng thanh khoản, nến và cung cầu; gặp hỗ trợ cũng vậy, bật lại theo Kijun, mây mỏng, cung cầu,
SMC hoặc mẫu hình, không bật thì rớt về vùng hỗ trợ dưới. Dựng: verdict (điểm: xu hướng SMC ±2, vùng −1 / −2, lần thử +1, thanh khoản
và nến ±1 qua force_of), side_bars, đích quay đầu (vùng bên kia, Kijun, mây mỏng hoặc mẫu hình hai đỉnh / hai đáy). Đo trên 120 mã khung
Ngày 2016–2026, đúng 98.573 mốc của bản v7, mỗi 3 phiên (mốc liền nhau chồng lên nhau nên số mẫu độc lập ít hơn nhiều):
- Đường: sai lệch T+5 / T+10 / T+20 / T+26 3,31 / 4,82 / 7,51 / 8,83% (v7 3,37 / 5,00 / 7,55 / 8,67%, đứng yên 3,03 / 4,15 / 5,89 /
  6,76%): sát hơn v7 tới T+20, kém hơn ở T+26, vẫn kém đường đứng yên. 2025–2026: T+10 4,51% (v7 4,69%, đứng yên 3,84%). Bỏ phần đi ngang
  thì đường lệch hơn (T+10 2018–2024 5,34% so với 5,17%). Nhịp đầu đúng hướng 48,4%.
- Luật vượt / quay đầu, chấm trên các lần giá thật chạm vùng gần nhất mỗi phía trong 26 nến (vượt: đóng cửa qua mép gần 1 ATR trước khi
  lùi 1 ATR, trong 15 nến sau nến chạm): đúng 51,5% (2016–2024) và 52,1% (2025–2026); luật v7 51,5 / 51,7%, chỉ xu hướng SMC 51,3 /
  51,7%, luôn đoán quay đầu 50,9 / 50,4%. Lúc giá đang ở vùng: 50,7 / 52,5%, không hơn luôn đoán quay đầu (52,9 / 52,8%). Từng yếu tố
  đúng chiều lý thuyết nhưng nhỏ: thuận xu hướng vượt 50,4% so với ngược 47,9%; vùng mạnh 48,6% so với vùng thường 49,5%; bên bán chiếm
  ưu thế lúc dự báo 46,8% so với bên mua 50,1%. Nến và thanh khoản ngay lúc chạm vùng mới rõ (nến của bên mua vượt 56%, của bên bán 41%),
  nhưng lúc dự báo chưa biết nến đó.

Mép gần (prox) là mép vùng phía giá đang đứng: vùng cầu là đỉnh thân nến cao nhất của nền, vùng cung là đáy thân nến thấp nhất của nền;
mép xa (dist) là đáy (đỉnh) thấp (cao) nhất của nền. Order block, FVG dùng cả biên độ của vùng.
"""
import math

from app.services import price_action as pa
from app.services import trade_levels as tl
from app.services.wyckoff import atr as wyckoff_atr

BASE_MAX = 6  # nền giá dài tối đa 6 nến (cung cầu cổ điển: 1–6 nến)
BASE_BODY = 0.5  # nến nền: thân ≤ 50% biên độ nến (nến nhỏ, cân bằng cung cầu)
OUT_VOL = 1.5  # nến bứt phá khỏi nền: khối lượng ≥ 1,5 lần trung bình 20 nến trước (như price_action.RUN_VOL)
VOL_N = 20
LOOK = 250  # vùng khung ngày sinh trong 250 nến gần nhất (52 tuần)
LOOK_WEEK = 104  # vùng khung tuần sinh trong 104 tuần gần nhất
FAR = 10.0  # chỉ xét vùng cách giá trong 10 ATR (26 nến với tốc độ nhịp thường gặp 0,4–0,6 ATR/nến không đi xa hơn)
TOUCH = 0.25  # giá cách mép gần ≤ 0,25 ATR coi như đã ở vùng (trade_levels.TOUCH_ATR)
MAX_LEGS = 24  # chặn vòng lặp: 26 nến không có quá chừng này nhịp (mỗi lần gặp vùng là hai nhịp: tới và đi ngang)
PEAK_N = 10  # đỉnh/đáy cũ: cao (thấp) nhất so với 10 nến mỗi bên, chỉ biết chắc sau 10 nến
HARD_N, HARD_ZONE, HARD_MIN = 3, 0.5, 2  # hỗ trợ/cản cứng như trade_levels.hard_supports: đỉnh đáy xoay 3 nến gom trong 0,5 ATR, ≥ 2 lần
VP_BARS = 120  # VPVR như trade_levels.volume_profile (120 nến, 50 hàng giá)
JOIN = 0.25  # các mức, vùng cách nhau ≤ 0,25 ATR gộp thành một vùng hợp lưu (trade_levels.TOUCH_ATR)
STRONG = 2  # vùng từ 2 điểm mới là chỗ đường dừng lại
MIN_LEG = 1.0  # mỗi nhịp đi ít nhất 1 ATR: vùng gần hơn thì đi qua (người dùng 27/12/2026: bước quá ngắn)
# Số nến trung vị để giá chạm lần đầu một mức cách d ATR (khi chạm trong 60 nến): 120 mã khung Ngày 2016–2026, mỗi 3 phiên một mốc, đo
# 27/12/2026. Tứ phân vị 25–75%: 1 ATR là 2–11 nến, 2 ATR là 5–23 nến, 4 ATR là 11–36 nến. Xa hơn 6 ATR thì thêm 3 nến mỗi ATR.
TRAVEL = ((0.0, 0.0), (0.5, 2.0), (1.0, 4.0), (1.5, 7.0), (2.0, 11.0), (3.0, 17.0), (4.0, 22.0), (6.0, 28.0))
PACE_CLIP = (0.7, 1.4)  # hệ số tốc độ của mã (tốc độ nhịp chung / tốc độ nhịp SMC của mã) chỉ trong khoảng này
SWING_MOST = 5  # người dùng 27/12/2026: "khoảng 5 đỉnh 5 đáy gần nhất, theo chuẩn SMC"
TIRED_CUT = 0.5  # đủ 3 dấu hiệu động lượng yếu: nhịp cùng chiều còn một nửa (người dùng chọn "áp theo lý thuyết", ví dụ còn một nửa)
TIRED_HOLD = 2  # từ 2 dấu hiệu: vùng cản phía trước giữ thay vì bị phá
# Gặp vùng thì đi ngang rồi mới vượt hoặc quay đầu (người dùng 28/12/2026: "gặp kháng cự, yếu lại, sideway ngắn 3–5 phiên => vượt thì
# kéo, không vượt thì giảm lại, đo bằng thanh khoản, nến và cung cầu"; chiều xuống gặp hỗ trợ cũng vậy). Người dùng chọn áp theo lý
# thuyết rồi đo, không chỉnh ngưỡng theo số đo: các số dưới đây đặt trước khi đo.
SIDE_BARS = (3, 5)  # đi ngang 3–5 nến: hai bên càng cân (điểm của verdict càng gần 0) càng lâu
SIDE_DEPTH = 0.5  # lúc đi ngang giá lùi khỏi mép vùng nửa ATR rồi thử lại (biên độ thường gặp của nền giá 3–5 nến)
TREND_W = 2  # xu hướng SMC là ưu tiên (người dùng: "vẫn ưu tiên về SMC"): nặng gấp đôi mỗi yếu tố khác
FRESH = 10  # thanh khoản và nến đo ở hiện tại chỉ dùng cho lần gặp vùng trong 10 nến tới; xa hơn chỉ còn xu hướng SMC và độ mạnh vùng
FLOW_N, FLOW_EDGE = 14, 0.6  # thanh khoản: khối lượng của phiên tăng chiếm từ 60% tổng khối lượng phiên tăng, giảm trong 14 phiên (như MFI 60/40)
CANDLE_N, CANDLE_EDGE = 5, 0.25  # nến: giá đóng cửa trung bình nằm ở 1/4 trên (dưới) biên độ nến trong 5 phiên, cân theo khối lượng


def _avg(values):
    return sum(values) / len(values) if values else 0.0


def base_zones(candles, atrs):
    """Vùng cung cầu cổ điển trên cả chuỗi nến [(time, open, high, low, close, volume)], chỉ nhìn nến ≤ nến bứt phá nên dùng được ở mọi
    nến sau đó. atrs: ATR từng nến (wyckoff.atr). -> [{way: 1 cầu | −1 cung, prox, dist, i: nến đầu của nền, out: nến bứt phá, kind}]."""
    out, seen = [], set()
    for k in range(1, len(candles)):
        for way in (1, -1):
            if not pa._displaced(candles, atrs, k, way):
                continue
            avg = _avg([c[5] for c in candles[max(0, k - VOL_N):k]])
            if avg and candles[k][5] < OUT_VOL * avg:
                continue
            # Cú bứt phá có thể gồm vài nến cùng chiều (price_action cho phép 3 nến cộng lại): nền nằm trước nến đầu của cú đó.
            start = k
            while start - 1 > 0 and (candles[start - 1][4] - candles[start - 1][1]) * way > 0 and not _small(candles[start - 1]) \
                    and k - start < 2:
                start -= 1
            base = []
            j = start - 1
            while j >= 0 and len(base) < BASE_MAX and _small(candles[j]):
                base.append(j)
                j -= 1
            if not base:
                continue
            first, last = base[-1], base[0]
            if (first, way) in seen:
                continue
            seen.add((first, way))
            bodies = [(min(candles[x][1], candles[x][4]), max(candles[x][1], candles[x][4])) for x in base]
            if way > 0:
                prox, dist = max(b[1] for b in bodies), min(candles[x][3] for x in base)
            else:
                prox, dist = min(b[0] for b in bodies), max(candles[x][2] for x in base)
            before = candles[max(0, first - 3)][4] if first > 0 else candles[first][1]
            leg_in = "R" if candles[first][1] >= before else "D"  # trước nền là nhịp tăng (rally) hay giảm (drop)
            kind = f"{leg_in}B{'R' if way > 0 else 'D'}"
            out.append({"way": way, "prox": prox, "dist": dist, "i": first, "end": last, "out": k, "kind": kind})
    return out


def _small(c):
    _t, o, h, l, cl, _v = c
    return h > l and abs(cl - o) <= BASE_BODY * (h - l)


def first_touch(zone, bars, start, end=None):
    """Nến đầu tiên từ `start` tới `end` (gồm cả end; mặc định hết chuỗi) mà giá chạm mép gần của vùng (bars: [(high, low)]), None nếu
    chưa."""
    for k in range(start, len(bars) if end is None else min(len(bars), end + 1)):
        h, l = bars[k]
        if (l <= zone["prox"]) if zone["way"] > 0 else (h >= zone["prox"]):
            return k
    return None


def week_zones(rows):
    """Vùng cung cầu khung tuần từ nến ngày rows [(time, open, high, low, close, volume)]; tuần bắt đầu thứ Hai (như học máy Kaizen).
    Chỉ dùng được khi tuần bứt phá đã đóng. -> như base_zones nhưng i là nến ngày đầu của nền, thêm from: nến ngày đầu tiên được dùng
    (đầu tuần sau tuần bứt phá), touch: nến ngày đầu tiên chạm mép gần từ đó, week: True."""
    weeks, first_day = [], []
    for k, (t, o, h, l, c, v) in enumerate(rows):
        key = math.floor((t / 86400 + 3) / 7)
        if weeks and weeks[-1][0] == key:
            w = weeks[-1]
            w[3], w[4], w[5], w[6] = max(w[3], h), min(w[4], l), c, w[6] + v
        else:
            weeks.append([key, t, o, h, l, c, v])
            first_day.append(k)
    wrows = [tuple(w[1:]) for w in weeks]
    bars = [(r[2], r[3]) for r in rows]
    out = []
    for z in base_zones(wrows, wyckoff_atr(wrows)):
        if z["out"] + 1 >= len(weeks):
            continue  # tuần bứt phá là tuần cuối: có thể chưa đóng
        start = first_day[z["out"] + 1]
        z.update({"i": first_day[z["i"]], "from": start, "touch": first_touch(z, bars, start), "week": True})
        out.append(z)
    return out


def merge(zones, gap=0.0):
    """Gộp các vùng cùng loại (cung hoặc cầu) chồng lên nhau hoặc cách nhau không quá `gap` (giá): mép gần là mép gần giá hơn, mép xa là
    mép xa hơn, khung tuần nếu có một vùng tuần, tên và nguồn nối lại, points tính lại. zones: [{way, prox, dist, i, kind, week, src?,
    major?, strong?}] (src: tập nguồn, mặc định {"cung cầu"}; major, strong: đỉnh/đáy SMC, đỉnh/đáy mạnh) -> cùng dạng, thêm src,
    points (points_of)."""
    out = []
    for z in sorted(zones, key=lambda z: (z["way"], -z["prox"] * z["way"])):
        lo, hi = sorted((z["prox"], z["dist"]))
        for m in out:
            mlo, mhi = sorted((m["prox"], m["dist"]))
            if m["way"] == z["way"] and lo <= mhi + gap and hi >= mlo - gap:
                if z["way"] > 0:
                    m["prox"], m["dist"] = max(m["prox"], z["prox"]), min(m["dist"], z["dist"])
                else:
                    m["prox"], m["dist"] = min(m["prox"], z["prox"]), max(m["dist"], z["dist"])
                m["week"] = m["week"] or z["week"]
                m["major"] = m.get("major", False) or z.get("major", False)
                m["strong"] = m.get("strong", False) or z.get("strong", False)
                m["i"] = min(m["i"], z["i"])
                m["src"] = m["src"] | z.get("src", {"cung cầu"})
                if z["kind"] not in m["kind"].split(" + "):
                    m["kind"] += " + " + z["kind"]
                break
        else:
            out.append(dict(z, src=set(z.get("src", {"cung cầu"}))))
    for m in out:
        m["points"] = points_of(m)
    return out


def points_of(zone):
    """Điểm của vùng: mỗi nguồn (cung cầu, đỉnh/đáy, VPVR) một điểm, vùng khung tuần thêm một điểm, có đỉnh/đáy SMC thêm một điểm,
    đỉnh/đáy SMC mạnh thêm một điểm nữa."""
    return len(zone["src"]) + bool(zone["week"]) + bool(zone.get("major")) + bool(zone.get("strong"))


def swing_levels(peaks, close, i, most=SWING_MOST):
    """most đỉnh và most đáy cấu trúc gần nhất theo SMC ở nến i (chỉ nhìn nến ≤ i). peaks: price_action.pivots(rows, PEAK_N) cả chuỗi,
    mỗi điểm chỉ dùng sau PEAK_N nến; đỉnh, đáy xen kẽ (hai đỉnh liền nhau thì giữ đỉnh cao hơn, như leg_pace). Đỉnh mạnh (strong high):
    sau đỉnh đó, tới nến i, giá đã đóng cửa dưới đáy cấu trúc ngay trước nó, tức nhịp giảm từ đỉnh này đã phá cấu trúc; đáy mạnh ngược
    lại. -> [{price, kind, src, i, major, strong}]."""
    alt = []
    for p in sorted(peaks, key=lambda p: p["i"]):
        if p["i"] + PEAK_N > i:
            break
        if alt and alt[-1]["kind"] == p["kind"]:
            if (p["price"] - alt[-1]["price"]) * (1 if p["kind"] == "H" else -1) > 0:
                alt[-1] = p
        elif not alt or alt[-1]["i"] != p["i"]:
            alt.append(p)
    out = []
    for kind in ("H", "L"):
        picks = [k for k, p in enumerate(alt) if p["kind"] == kind][-most:]
        for k in picks:
            p, before = alt[k], alt[k - 1] if k else None
            after = close[p["i"] + 1:i + 1]
            strong = bool(before and after) and (min(after) < before["price"] if kind == "H" else max(after) > before["price"])
            name = ("đỉnh" if kind == "H" else "đáy") + " SMC" + (" mạnh" if strong else "")
            out.append({"price": p["price"], "kind": name, "src": "đỉnh/đáy", "i": p["i"], "major": True, "strong": strong})
    return out


def levels(peaks, hard, rows, i, atr, close=None):
    """Các mức ở nến i (chỉ nhìn nến ≤ i), giá như nến: đỉnh/đáy SMC (swing_levels), hỗ trợ/cản cứng, VPVR. peaks: price_action.pivots(rows,
    PEAK_N); hard: price_action.pivots(rows, HARD_N), cả chuỗi (mỗi điểm chỉ dùng sau khi đủ nến bên phải); rows: [(time, open, high, low,
    close, volume)]; close: giá đóng cửa cả chuỗi (mặc định lấy từ rows). -> [{price, kind, src, i: nến bắt đầu để vẽ, major?, strong?}]."""
    out = swing_levels(peaks, close if close is not None else [r[4] for r in rows], i)
    group = []
    for p in sorted((p for p in hard if i - LOOK <= p["i"] and p["i"] + HARD_N <= i), key=lambda p: p["price"]) + [None]:
        if p is not None and (not group or p["price"] - group[0]["price"] <= HARD_ZONE * atr):
            group.append(p)
            continue
        if len(group) >= HARD_MIN:
            out.append({"price": sum(x["price"] for x in group) / len(group), "kind": f"cản cứng {len(group)} lần", "src": "đỉnh/đáy",
                        "i": min(x["i"] for x in group)})
        group = [p] if p is not None else []
    vp = tl.volume_profile([tuple(r) for r in rows[max(0, i - VP_BARS + 1):i + 1]]) if i >= VP_BARS - 1 else None
    if vp:
        start = i - VP_BARS + 1
        out.append({"price": vp["poc"], "kind": "VPVR POC", "src": "VPVR", "i": start})
        out += [{"price": v, "kind": "VPVR", "src": "VPVR", "i": start} for v in vp["nodes"] if abs(v - vp["poc"]) > 1e-9]
    return out


def travel(d, scale=1.0):
    """Số nến giá cần để đi d ATR (TRAVEL, nội suy tuyến tính, quá mốc cuối thì 3 nến mỗi ATR), nhân scale; ít nhất 1 nến."""
    d = abs(d)
    for (d0, t0), (d1, t1) in zip(TRAVEL, TRAVEL[1:]):
        if d <= d1:
            return max(1.0, (t0 + (t1 - t0) * (d - d0) / (d1 - d0)) * scale)
    return max(1.0, (TRAVEL[-1][1] + 3.0 * (d - TRAVEL[-1][0])) * scale)


def force_of(high, low, close, volume, i):
    """Thanh khoản và nến ở nến i (chỉ nhìn nến ≤ i), áp theo lý thuyết (người dùng 28/12/2026: vượt hay không "đo bằng thanh khoản,
    nến và cung cầu"). Thanh khoản: phần khối lượng của các phiên tăng giá trong tổng khối lượng phiên tăng, giảm của FLOW_N phiên gần
    nhất; từ FLOW_EDGE là bên mua chiếm ưu thế (1), từ FLOW_EDGE phía phiên giảm là bên bán (−1). Nến: vị trí giá đóng cửa trong biên độ
    nến ((đóng − thấp) − (cao − đóng)) / (cao − thấp), từ −1 (đóng ở giá thấp nhất) tới 1, trung bình CANDLE_N phiên cân theo khối
    lượng; từ CANDLE_EDGE là nến của bên mua (đóng gần đỉnh, nến có khối lượng lớn nặng hơn), từ −CANDLE_EDGE là nến của bên bán (bóng
    trên dài, đóng gần đáy). -> {flow: 1 | 0 | −1, candle: 1 | 0 | −1, share: phần khối lượng phiên tăng (0–1), clv: vị trí giá đóng
    cửa trung bình (−1…1)}."""
    up = down = 0.0
    for k in range(max(1, i - FLOW_N + 1), i + 1):
        if close[k] > close[k - 1]:
            up += volume[k]
        elif close[k] < close[k - 1]:
            down += volume[k]
    share = up / (up + down) if up + down else 0.5
    weighted = weight = 0.0
    for k in range(max(0, i - CANDLE_N + 1), i + 1):
        span = high[k] - low[k]
        if span <= 0:
            continue
        w = volume[k] or 1.0
        weighted += w * (2 * close[k] - high[k] - low[k]) / span
        weight += w
    clv = weighted / weight if weight else 0.0
    sign = lambda v, edge: 1 if v >= edge else -1 if v <= -edge else 0  # noqa: E731
    return {"flow": sign(share - 0.5, FLOW_EDGE - 0.5), "candle": sign(clv, CANDLE_EDGE), "share": share, "clv": clv}


def verdict(zone, way, trend, force=None, h=0.0, tests=0, tired=None):
    """Giá đi theo chiều way (1: lên gặp vùng cung, −1: xuống gặp vùng cầu) tới vùng `zone` sau h nến: vượt hay quay đầu (người dùng
    28/12/2026, áp theo lý thuyết; điểm đặt trước khi đo). Cộng điểm, dương thì vượt, bằng 0 hoặc âm thì quay đầu:
    - xu hướng SMC, là ưu tiên: đi thuận xu hướng (vùng ngược xu hướng) +TREND_W, đi ngược xu hướng (vùng thuận xu hướng) −TREND_W, chưa
      có xu hướng 0;
    - cung cầu: vùng giữ giá −1, vùng mạnh (hợp lưu từ 3 điểm hoặc vùng khung tuần) −2; mỗi lần đường đã thử vùng này trước đó +1 (vùng
      bị thử nhiều lần thì yếu đi);
    - thanh khoản, nến (force, xem force_of): cùng chiều way +1 mỗi yếu tố, ngược chiều −1; đo ở hiện tại nên chỉ tính khi gặp vùng trong
      FRESH nến tới.
    Không có tin gì thêm thì vùng ngược xu hướng bị vượt, vùng thuận xu hướng giữ, như bản trước; vùng mạnh ngược xu hướng giữ. tired: từ
    TIRED_HOLD dấu hiệu động lượng yếu theo chiều way thì quay đầu.
    -> (vượt?, điểm, [xu hướng, cung cầu, lần thử, thanh khoản, nến])."""
    force = force or {}
    t = TREND_W * way * trend
    z = -2 if zone.get("points", STRONG) >= 3 or zone.get("week") else -1
    f, c = (way * force.get(k, 0) if h <= FRESH else 0 for k in ("flow", "candle"))
    parts = [t, z, tests, f, c]
    score = sum(parts)
    return score > 0 and (tired or {}).get(way, 0) < TIRED_HOLD, score, parts


def side_bars(score):
    """Số nến đi ngang: SIDE_BARS[1] khi hai bên cân (điểm 0), bớt một nến mỗi điểm chênh, ít nhất SIDE_BARS[0]."""
    return max(SIDE_BARS[0], SIDE_BARS[1] - abs(score))


def project(trend, zones, pace, horizon, tired=None, bound=None, lead=None, force=None, aims=None):
    """Đường giá `horizon` nến theo cung cầu (xem docstring đầu file). Mọi giá tính bằng ATR quanh giá hiện tại (giá hiện tại là 0).

    trend: 1 | −1 | 0 (lần phá cấu trúc gần nhất của SMC); zones: [{way, prox, dist, week, kind, points?, stay?}] (prox, dist theo ATR
    quanh giá; stay: số nến gần nhất giá đã nằm ở vùng này, với vùng giá đang đứng); pace: {push, pull: tốc độ nhịp đẩy, nhịp hồi
    (ATR/nến), size: quãng nhịp đẩy, back: quãng nhịp hồi (ATR), push_ref, pull_ref: tốc độ chung để so} (leg_pace). Thời gian mỗi nhịp
    theo TRAVEL nhân tốc độ chung / tốc độ của mã (trong PACE_CLIP).
    tired: {1: số dấu hiệu đà tăng yếu, −1: đà giảm yếu} (0–3): nhịp cùng chiều dài tối đa quãng nhịp đẩy × (1 − TIRED_CUT × số dấu hiệu
    / 3), từ TIRED_HOLD dấu hiệu thì vùng phía trước giữ. bound: [(thấp, cao)] vùng vận động ở nến 1…horizon (ATR quanh giá): điểm đổi
    nhịp và đường không ra ngoài (nhịp bị kéo về thì capped). lead: 1 | −1 | None, chiều học máy tin cao (người dùng 27/12/2026: "vẫn
    đi theo lý thuyết nhưng tin 1 phần dự đoán từ AI"): nhịp đầu đi theo chiều này (giá đang ở vùng thì học máy quyết vượt hay quay đầu),
    các nhịp sau vẫn theo cung cầu. force: thanh khoản và nến ở hiện tại (force_of). aims: [{price, kind}] mức Kijun, mây mỏng (ATR quanh
    giá): đích của nhịp quay đầu (người dùng 28/12/2026: "bật lại theo Kijun hoặc mây mỏng hoặc cung cầu, SMC hoặc mẫu hình").

    Cách đi (người dùng 28/12/2026): nhịp tới vùng chậm dần ("yếu lại": đường uốn mềm, tới mép vùng thì gần như dừng), đi ngang 3–5 nến ở
    mép vùng (side_bars), rồi verdict quyết vượt
    (đi tiếp tới vùng kế tiếp hoặc một nhịp thường gặp) hay quay đầu (về đích gần nhất cách từ MIN_LEG ATR: vùng phía bên kia, Kijun hoặc
    mây mỏng; không có thì một quãng mẫu hình hai đỉnh / hai đáy, tức hai lần độ sâu nhịp đi ngang). Quay đầu về Kijun, mây mỏng hay theo
    mẫu hình xong thì đi tiếp theo xu hướng SMC (chưa có xu hướng thì đi tiếp chiều đó). Giá đang ở vùng thì quyết ngay bằng nến, thanh
    khoản hiện tại, phần đi ngang bớt đi số nến đã nằm ở vùng; không ở vùng thì nhịp đầu theo xu hướng SMC, chưa có xu hướng thì về vùng
    gần hơn. Nhịp đầu dừng ở cả vùng gần dưới MIN_LEG (giá sắp gặp cản thật); các nhịp sau đi xuyên vùng gần hơn MIN_LEG.

    -> {path: giá ở nến 1…horizon, legs: [{h0, h1, v0, v1, way, act, zone, through, capped, why, aim}], lead: "cùng" (học máy cùng chiều
    nhịp đầu của cung cầu) | "đổi" | None}. act: "tới" (tới vùng), "ngang vượt" / "ngang giữ" (đi ngang ở vùng, way = 0, why:
    các phần điểm của verdict; nhịp dài 0 khi giá đã đi ngang đủ ở vùng đang đứng), "quay đầu" (sau vùng giữ, về đích aim: "Kijun", "mây
    mỏng", "khe mây", "mẫu hình"; quay đầu về vùng thì là nhịp "tới" vùng đó), "tự do" (không còn vùng phía trước: đi một quãng nhịp đẩy),
    "yếu" (động lượng yếu: vùng phía trước xa hơn quãng được đi), "hồi" (lùi sau nhịp tự do, nhịp yếu, hoặc nhịp ngược xu hướng hết vùng);
    zone: chỉ số vùng ở cuối nhịp hoặc None; through: chỉ số các vùng nhịp này phá qua.
    """
    supply = [k for k, z in enumerate(zones) if z["way"] < 0]
    demand = [k for k, z in enumerate(zones) if z["way"] > 0]
    broken, tests = set(), [0] * len(zones)
    tired, aims = tired or {}, aims or []

    def at_zone(p, ks):
        """Vùng giá đang ở (giữa hai mép, hoặc cách mép gần ≤ TOUCH)."""
        for k in ks:
            z = zones[k]
            lo, hi = sorted((z["prox"], z["dist"]))
            if lo - TOUCH <= p <= hi + TOUCH and k not in broken:
                return k
        return None

    def ahead(p, way, least=MIN_LEG):
        """Vùng gần nhất phía trước theo chiều way (chiều lên: vùng cung có mép gần trên giá), cách từ `least` ATR, bỏ vùng đã phá."""
        ks = [k for k in (supply if way > 0 else demand) if k not in broken and (zones[k]["prox"] - p) * way >= least]
        return min(ks, key=lambda k: abs(zones[k]["prox"] - p)) if ks else None

    cut = {w: 1 - TIRED_CUT * min(3, tired.get(w, 0)) / 3 for w in (1, -1)}  # phần quãng nhịp đẩy còn được đi theo từng chiều
    marks, legs, h, leg_len, through, p = [(0.0, 0.0)], [], 0.0, None, [], 0.0
    # Hệ số tốc độ của mã: nhịp SMC của mã nhanh hơn số chung thì đi ít nến hơn (nhịp thuận xu hướng theo nhịp đẩy, ngược theo nhịp hồi)
    scale = [min(PACE_CLIP[1], max(PACE_CLIP[0], pace.get(f"{k}_ref", pace[k]) / pace[k])) if pace[k] else 1.0 for k in ("push", "pull")]

    def go(to, act, zone, way, aim=None):
        nonlocal p, h, through
        h1 = h + travel(to - p, scale[0] if way == trend else scale[1])
        capped = False
        if bound:  # điểm đổi nhịp ngoài vùng vận động: kéo về mép vùng ở đúng nến đó (không kéo ngược ra sau điểm đang đứng)
            lo, hi = bound[min(len(bound), max(1, round(h1))) - 1]
            inside = min(max(to, lo), hi)
            if inside != to and (inside - p) * way > 0:
                to, capped = inside, True
        # Vùng cùng phía nằm giữa đường (gần hơn MIN_LEG nên không dừng, hoặc vừa bị vượt): nhịp này phá qua
        passed = sorted((k for k in (supply if way > 0 else demand)
                         if k not in broken and k != zone and 0 < (zones[k]["prox"] - p) * way < (to - p) * way),
                        key=lambda k: abs(zones[k]["prox"] - p))
        broken.update(passed)
        through = through + [k for k in passed if k not in through]
        legs.append({"h0": h, "h1": h1, "v0": p, "v1": to, "way": way, "act": act, "zone": zone, "through": through, "capped": capped,
                     "why": None, "aim": aim})
        marks.append((h1, to))
        p, h, through = to, h1, []

    def side(k, way, brk, score, why, done=0):
        """Đi ngang ở vùng k (chiều way là chiều giá đi tới vùng): lùi SIDE_DEPTH ATR rồi thử lại chỗ đang đứng, side_bars(score) nến
        trừ `done` nến đã nằm ở vùng."""
        nonlocal h
        n = max(0, side_bars(score) - done)
        if n:
            marks.extend(((h + n / 2, p - way * SIDE_DEPTH), (h + n, p)))
        legs.append({"h0": h, "h1": h + n, "v0": p, "v1": p, "way": 0, "act": "ngang vượt" if brk else "ngang giữ", "zone": k,
                     "through": [], "capped": False, "why": why, "aim": None})
        h += n
        tests[k] += 1

    def turn(way):
        """Vùng vừa gặp (chiều way) giữ: quay đầu về đích gần nhất cách từ MIN_LEG. Đích là vùng phía bên kia thì để vòng lặp đi tới
        (gặp vùng đó lại đi ngang, quyết); là Kijun, mây mỏng hoặc không có đích (mẫu hình) thì đi luôn. -> chiều đi tiếp."""
        back = -way
        k = ahead(p, back)
        near = [a for a in aims if (a["price"] - p) * back >= MIN_LEG]
        aim = min(near, key=lambda a: abs(a["price"] - p)) if near else None
        if k is not None and (aim is None or abs(zones[k]["prox"] - p) <= abs(aim["price"] - p)):
            return back
        if aim is not None:
            go(aim["price"], "quay đầu", None, back, aim=aim["kind"])
        else:  # mẫu hình hai đỉnh (hai đáy): chạm vùng rồi thử lại khi đi ngang, quãng đi bằng hai lần độ sâu nhịp đi ngang
            go(p + back * max(MIN_LEG, 2 * SIDE_DEPTH), "quay đầu", None, back, aim="mẫu hình")
        return trend or back

    # Nhịp đầu: giá đang ở vùng thì quyết ngay; không thì theo xu hướng SMC, chưa có xu hướng thì về vùng gần hơn.
    s_at, d_at = at_zone(p, supply), at_zone(p, demand)
    here, way_in = (s_at, 1) if s_at is not None else (d_at, -1) if d_at is not None else (None, 0)
    led = None
    if here is not None:
        brk, score, why = verdict(zones[here], way_in, trend, force, 0.0, 0, tired)
        if lead:  # học máy tin cao quyết vượt hay quay đầu ở vùng đang đứng
            led = "cùng" if (way_in if brk else -way_in) == lead else "đổi"
            brk = lead == way_in
        side(here, way_in, brk, score, why, min(zones[here].get("stay", 0), SIDE_BARS[1]))
        if brk:
            broken.add(here)
            through, way = [here], way_in
        else:
            way = turn(way_in)
    else:
        s_next, d_next = ahead(p, 1, TOUCH), ahead(p, -1, TOUCH)
        if s_next is not None and d_next is not None:
            way = trend or (1 if zones[s_next]["prox"] < -zones[d_next]["prox"] else -1)
        elif s_next is not None or d_next is not None:
            way = trend or (1 if s_next is not None else -1)
        else:
            way = trend
        if lead:
            led = "cùng" if way == lead else "đổi"
            way = lead
    if not way:
        return {"path": [0.0] * horizon, "legs": [], "lead": led}

    while h < horizon and len(legs) < MAX_LEGS:
        k = ahead(p, way, MIN_LEG if legs else TOUCH)
        reach = pace["size"] * cut[way]  # quãng đi được khi động lượng chiều này yếu
        weak = cut[way] < 1 and k is not None and abs(zones[k]["prox"] - p) > reach
        if k is None or weak:  # không còn vùng phía trước, hoặc động lượng yếu không tới được vùng
            if k is None and way != trend:  # nhịp ngược xu hướng (hoặc không có xu hướng) mà hết vùng: lùi nửa nhịp vừa đi
                go(p + way * min(pace["back"], (leg_len or 2 * pace["back"]) / 2), "hồi", None, way)
                if not trend:
                    break  # không có xu hướng: đứng
                way = trend
                continue
            go(p + way * reach, "tự do" if cut[way] == 1 else "yếu", None, way)
            leg_len = abs(legs[-1]["v1"] - legs[-1]["v0"])
            go(p - way * min(pace["back"], leg_len / 2), "hồi", None, -way)
            continue
        start = p
        # Tới vùng: uốn mềm như mọi nhịp, tới gần mép vùng thì chậm lại. Đã thử cho nhịp này đi nhanh ở đầu rồi chậm hẳn ở cuối: đo trên
        # 120 mã (chọn trên 2018–2024), đường lệch giá thật hơn (T+10 5,58% so với 5,07%), 2025–2026 cũng vậy (4,96% so với 4,51%), nên bỏ.
        go(zones[k]["prox"], "tới", k, way)
        leg_len = abs(p - start)
        brk, score, why = verdict(zones[k], way, trend, force, h, tests[k], tired)
        side(k, way, brk, score, why)
        if brk:  # vượt: đi tiếp chiều cũ, nhịp sau ghi là phá qua vùng này
            broken.add(k)
            through = [k]
            continue
        way = turn(way)
    path = []
    for step in range(1, horizon + 1):
        for (h1, v1), (h2, v2) in zip(marks, marks[1:]):
            if step <= h2:
                t = (step - h1) / (h2 - h1)
                path.append(v1 + (v2 - v1) * t * t * (3 - 2 * t))
                break
        else:
            path.append(marks[-1][1])
    if bound:  # đoạn uốn giữa hai điểm đổi nhịp cũng không ra ngoài vùng vận động
        path = [min(max(v, lo), hi) for v, (lo, hi) in zip(path, bound)]
    return {"path": path, "legs": [x for x in legs if x["h0"] < horizon], "lead": led}
