"""Mô phỏng đường dự phóng Ichimoku (Mẫu 1 Trịnh Phát) và chạy lại từng thời điểm quá khứ.

Chạy (từ thư mục gốc dự án, không cần cài thêm gói):

    .venv\\Scripts\\python.exe ichimoku_forecast\\mo_phong_backtest.py
    .venv\\Scripts\\python.exe ichimoku_forecast\\mo_phong_backtest.py HPG SSI VCB --phien 500
    .venv\\Scripts\\python.exe ichimoku_forecast\\mo_phong_backtest.py --manh

--manh tự chọn mã mạnh, được đánh giá cao TẠI HÔM NAY (xem pick_strong) và xếp hạng chúng ở đầu trang.

Kết quả: một trang HTML tự chứa (mở bằng trình duyệt, không cần mạng) có thanh kéo chọn "ngày dự báo".
Tại mỗi ngày, trang vẽ đường dự phóng 26 phiên tính bằng dữ liệu TỚI NGÀY ĐÓ, đặt cạnh giá và các
đường Ichimoku đã thực sự diễn ra sau đó.

Nút "Thử đoán 10 phiên": lùi về 10 nến trước, che hết những gì xảy ra sau mốc, người xem đoán tăng hay giảm
rồi kéo thanh tiến độ để mở từng nến và so với đường dự phóng.

Sáu khung: 15 phút, 1 giờ, 4 giờ, ngày, tuần, tháng. Mỗi khung tính riêng, "26 phiên" ở khung nào là
26 nến của khung đó.

Tầm dự báo chung là H = 26 nến: 10 nến đầu (BOLD) vẽ đậm, nến 11 – 26 vẽ nhạt, vì càng xa đường Ichimoku càng sai nhanh (Kijun
khung ngày trúng trong 1 ATR 79% số lần ở nến 10, còn 34% ở nến 26). Mây vẽ dịch tới SHIFT = 26 nến như luật Ichimoku, nên 26 nến
mây đầu đã biết sẵn; phần dự phóng của mây nối tiếp 26 nến sau đó.

Bộ số 17 – 26 – 52, dài hơn bộ 9 – 17 – 26 của Trịnh Phát: đường chậm hơn vài nến nhưng dễ đoán hơn, và mây đủ dày để phân
biệt mây dày với mây mỏng.

Giá không được đoán bằng một đường mà bằng các kịch bản có xác suất (plan_of): mỗi phía của giá chọn một vùng đích, rồi đếm xem
trong 200 đoạn giá mô phỏng có bao nhiêu đoạn chạm vùng đó trước. Kijun, khe mây, mây mỏng của năm khung nặng điểm nhất (người
dùng chọn), kế đó mới tới dao găm, Senkou B mây dày, đỉnh/đáy cũ, vùng phân phối giá và hai dải Bollinger. Xác suất báo ra khớp
với quá khứ, nhưng chủ yếu vì vùng gần hơn thường được chạm trước: sau 26 nến giá lên hay xuống vẫn gần như tung đồng xu.

Mũi tên giá (từ 25/12/2026, cùng công thức với web): mức giá mà giá đóng cửa nến thứ H dễ nằm trong ±3% nhất (destinations), tối
đa 3 mũi tên không trùng phần trúng. Mũi tên chính hiệu chỉnh % theo số đo khung Ngày (CALIB), mũi tên dự phòng không ghi % cao
hơn nó (arrows_of). Từ 27/12/2026 trang chỉ vẽ mũi tên đáng tin (RELY: trúng hơn đoán giá đứng yên); đo trên 120 mã chưa tầm nào
đạt nên chưa vẽ. Từ 28/12/2026 mũi tên trắng nét đứt đậm trên trang là dự đoán uy tín (TRUST_MIN: loại đã đo đúng từ 60/100, tới nay
chỉ học máy tin cao: ±1 ATR sau 10 nến); vùng vận động trắng không vẽ nữa, dải tím quanh đường AI là ±0,67σ (bóp hẹp 2/3 cùng ngày).
Đường giá chính đi thẳng tới mũi tên chính ở nến H; trước đó nó đi tới đích của kịch bản chạm vùng rồi dừng.
Kịch bản vẫn ghi mức đích (vùng có Kijun của khung đang xem thì đúng trên Kijun dự phóng) và nến tới đích: vùng thời gian Ichimoku
(turns_of), tức nến có nhiều số đếm COUNTS từ các đỉnh, đáy gần nhất rơi vào nhất. Mức
Fibonacci giữa đáy và đỉnh gần nhất là một mốc phụ. Đo trên 100 mã khung ngày: nến trùng số đếm có đỉnh hoặc đáy 33,2% số lần, nến
bất kỳ 33,9%; lúc giá chạm đích lệch nến đếm được 3 nến (trung vị), lệch nến lấy thẳng từ mô phỏng 2 nến. Số đếm chưa giúp đoán lúc
nào chính xác hơn, dùng vì người dùng chọn.

Mây phía trước (cloud_ahead) cản giá: mây dày đẩy Tenkan, Kijun dự phóng ra xa mây, mây mỏng gần như không. Kèm khả năng
giá xuyên hẳn qua mây hoặc vượt dao găm trong H nến, và trang kết quả đối chiếu số báo ra với số đã xảy ra.

Kèm những thứ KHÔNG dùng để vẽ đường dự phóng, chỉ hiện ra:
    khe mây     giá vừa vượt mây, mây phía trước xoắn ở chỗ mỏng: hướng từ giá tới khe đó (cloud_gap)
    xu hướng    2 đỉnh và 2 đáy gần nhất cao dần / thấp dần (trend)
    cảnh báo BB dải Bollinger của khung nhỏ hơn vừa mở hoặc vừa đóng (band_events)
    chỉ báo     khối lượng và 6 nhóm chỉ báo, bảng tương quan với mã, ngành, chỉ số khác; công thức lấy từ chỉ báo của web (PAGE_JS)

Trang chia được thành nhiều khung theo 6 kiểu của web (chart-layout.js): khung chính như trên, khung phụ là biểu đồ gọn của cùng mã ở
khung Tuần, Tháng (kiểu 4 ô có thêm một khung tự chọn), chỉ để xem: nến, Ichimoku, dải Bollinger, khối lượng.

Thanh công cụ vẽ trên trang kết quả là của web (chart-drawings.js, DRAW_BAR, DRAW_CSS), hình vẽ nhớ trên trình duyệt theo từng mã.
Trendline là "Đường xu hướng" người xem tự vẽ; script này không tìm và không tính trendline. Vẽ xong, trang mới tính lại kịch bản
giá, Tenkan, Kijun với trendline là một mốc có thể chạm. Phép tính lại đó dùng bản JavaScript cùng công thức (PAGE_JS), chạy ngay
trên trình duyệt. Mọi số đo trên quá khứ (độ tin cậy, xác suất báo ra so với đã xảy ra) là khi chưa có trendline.
Từ 28/12/2026 (người dùng: "khi tôi sử dụng fibonanci và các công cụ vẽ thì thực hiện tính toán lại dự phóng") đường tím Dự đoán AI
cũng tính lại theo hình vẽ: hình chữ nhật là vùng, Fibonacci thoái lui là các mức có thể chững lại, đường xu hướng (cả tia, đường kéo
dài) và cạnh kênh song song là cản / hỗ trợ đi theo đường; mỗi hình là vùng mạnh (người dùng chọn). Trang dựng lại đường bằng
cung_cau.js, bản JavaScript của cung_cau.project (tests/test_cung_cau_js.py so hai bản), với đầu vào script gói sẵn (khóa ai của pack).

Dữ liệu: giá điều chỉnh, lấy từ VNDirect qua HistoryClient của app (cùng nguồn biểu đồ web).
Kho của app chỉ được đọc, cho bảng tương quan: chỉ số từng ngành và giá các mã ngoài trang (read_store). Không có kho thì chỉ
thiếu hai phần đó.
Chỉ lấy hai loại nến rồi tự gộp:
    nến ngày    → ngày, tuần, tháng
    nến 15 phút → 15 phút, 1 giờ, 4 giờ (mỗi phiên hai nến: sáng, chiều). Không dùng nến 1 giờ của nguồn
                  vì có phiên nó thiếu đợt ATC nên sai giá đóng cửa.

Công thức (CONTEXT_CLAUDE_CODE.md mục 5), cho mỗi đường chu kỳ N, dự báo h = 1…26 phiên tới:
    A  giá đi ngang    [max(HHV(N−h), close) + min(LLV(N−h), close)] / 2 ; h ≥ N thì bằng close
    T  xu hướng        Giá(t+k) = Giá(t) + a·(φ + φ² + … + φᵏ), a = độ dốc hồi quy 20 phiên, φ = 0,9;
                       rồi tính lại đường Ichimoku trên đoạn giá đó
    C  mô hình học     A + ATR·λ·(b + Σ w·z), hồi quy Ridge, λ thuộc [0, 1] đo trên 30% dữ liệu gần nhất
    B  kết hợp         (C + T) / 2
    N  nới đỉnh/đáy    như A, nhưng tính cả việc giá sẽ dao động ra hai phía: đỉnh (đáy) cao nhất của h nến tới
                       cách giá một đoạn nửa chuẩn bề rộng 0,4·ATR·√h; Senkou B và dao găm cộng thêm nửa phần T − A
    M  mô phỏng        chỉ Tenkan, Kijun: đặt 100 đoạn giá cũ của chính mã này và bản lật ngược của chúng vào giá hiện tại,
                       tính đường trên từng đoạn rồi lấy trung vị; đoạn đi sâu vào mây d ATR chỉ nặng e^(−0,2·d),
                       đoạn đi tới vùng đích v điểm nặng thêm e^(0,1·v) (xem plan_of)
Tenkan, Kijun luôn dùng cách M như trên web (mã quá ít nến thì dùng N). Đường khác dùng cách có sai số thấp nhất
TÍNH TỚI LÚC ĐÓ.

Khác bản cuối mô tả trong CONTEXT: mô hình C ở đây dùng bộ tín hiệu rút gọn tính từ nến ngày
(xem FEATURE_NAMES), chưa có nến 1h/4h, trendline, Wyckoff, số thời gian và N/V/E/NT.

Không nhìn trước tương lai: dự báo tại phiên t chỉ dùng nến ≤ t. Mẫu học chỉ được dùng khi cả 26 phiên
kết quả của nó đã nằm trước t. Đoạn giá cũ của cách M cũng phải kết thúc trước t. Kijun và mây mỏng của khung khác chỉ lấy từ nến
khung đó đã đóng trước t. Việc chọn cách A/T/C/B/N cũng chỉ dựa trên các dự báo đã có kết quả trước t.
"""

import argparse
import base64
import datetime as dt
import gzip
import json
import math
import os
import statistics
import sys
import time
from bisect import bisect_left, bisect_right
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import accumulate
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.services import indicators as ta  # noqa: E402
from app.services import price_action  # noqa: E402
from app.services.history import HistoryClient, HistoryError  # noqa: E402
from app.services.rrg import capped_weights, composite_index, forward_fill, quadrant, rrg_series  # noqa: E402
from app.services.tradingview import TradingViewClient  # noqa: E402
from app.services.wyckoff import atr as wyckoff_atr  # noqa: E402
from ichimoku_forecast import cung_cau  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent / "ket_qua"
CHART_LIB = ROOT / "app" / "static" / "vendor" / "lightweight-charts.standalone.production.js"
# Nhúng vào trang, đúng thứ tự phải nạp: bốn file đầu cùng công thức với file này, để tính lại khi có trendline vẽ tay; kế đó là
# các chỉ báo của 6 nhóm và SMC (CHoCH, BOS, OB), chỉ để xem; kế đó là bộ công cụ vẽ (chart-drawings.js), các kiểu chia khung (chart-layout.js) của web
# và những file chúng cần; cuối cùng là cung_cau.js (đường Dự đoán AI dựng lại khi có hình vẽ tay, cùng số với cung_cau.project).
PAGE_JS = [ROOT / "app" / "static" / "js" / f"{name}.js" for name in (
    *(f"indicators/{name}" for name in (
        "core", "ichimoku", "bollinger", "ichimoku-forecast",
        "volume", "ma", "rsi", "mfi", "macd", "dmi", "aroon", "rvgi", "vortex", "supertrend", "vpvr", "correlation",
        "psy", "ulcer", "bachtuoc", "smc", "groups")),  # groups: chart-indicators.js cần IndicatorGroups lúc nạp
    "common", "chart-tabs", "chart-indicators", "chart-drawings", "chart-layout")] + [ROOT / "ichimoku_forecast" / "cung_cau.js"]
# Hằng số của cung_cau.py mà cung_cau.js cần (đường AI dựng lại khi có hình vẽ tay): truyền qua meta "cc", không chép số vào file JS.
CC_JS = ("TOUCH", "MIN_LEG", "MAX_LEGS", "SIDE_BARS", "SIDE_DEPTH", "TREND_W", "FRESH", "STRONG", "TRAVEL", "PACE_CLIP", "TIRED_CUT",
         "TIRED_HOLD", "JOIN", "FAR")
# Thanh công cụ vẽ và kiểu dáng của nó: lấy nguyên từ web để hai nơi luôn giống nhau. (file, chữ bắt đầu, chữ ngay sau đoạn cần lấy)
DRAW_BAR = (ROOT / "app" / "templates" / "symbol.html", '<div class="draw-bar"', '<div class="hist-grid"')
DRAW_CSS = (ROOT / "app" / "static" / "css" / "style.css", "/* ---------- Thanh công cụ vẽ", "/* Hộp tìm chỉ báo")
SNAP_CSS = (DRAW_CSS[0], "/* Bảng kiểu chia màn hình", "/* Kéo tab */")
# style.css viết mỗi thuộc tính một dòng từ 26/12/2026 (commit 0293885): mốc là tên lớp và @media đầu tiên sau nó, không gồm thuộc tính
SPLIT_CSS = (DRAW_CSS[0], ".split-bar {", "@media (max-width: 720px) {")

DEFAULT_SYMBOLS = ("HPG", "FPT", "VNM", "MWG", "VNINDEX")
INDEX_LIST = ("VNINDEX", "VN30", "HNX", "UPCOM")  # tên theo VNDirect: hỏi HNXINDEX, UPCOMINDEX thì nguồn trả rỗng
INDEXES = set(INDEX_LIST)

H = 26  # tầm dự báo chung: mọi đường, kịch bản giá và xác suất đều nói về 26 nến tới
BOLD = 10  # 10 nến đầu vẽ đậm, nến 11 – 26 vẽ nhạt (người dùng chọn)
SHIFT = 26  # mây vẽ dịch tới 26 nến
PHI = 0.9
SLOPE_N = 20
# Mẫu 1 của Trịnh Phát là 9, 17, 26. Ở đây dùng bộ dài hơn (xem đầu file), giữ hai "dao găm" 65 và 129.
LINES = (("tenkan", 17), ("kijun", 26), ("spanB", 52), ("dg65", 65), ("dg129", 129))
PERIOD = dict(LINES)
METHODS = "ATCBN"
# Cách N, chọn trên nến ngày trước 2023 của 99 mã rồi kiểm từ 2023: ít sai hơn cách cũ ở mọi năm 2014-2026.
WIDE = 0.4  # đỉnh/đáy của h nến tới nới ra WIDE·ATR·√h
LEAN = {"tenkan": 0, "kijun": 0, "spanB": 0.5, "dg65": 0.5, "dg129": 0.5}  # phần đà cộng thêm
# Cách M: SAMPLES đoạn dài H nến, bắt đầu cách nhau EVERY nến (200 đoạn sát nhau cho cùng sai số mà chạy lâu gấp đôi).
SIMULATED = ("tenkan", "kijun")
SAMPLES, EVERY = 100, 2
MIN_SAMPLES = 30  # ít đoạn hơn thì trung vị nhảy lung tung: dùng cách N
RESIST = 0.2  # mức cản của mây, mạnh nhất mà sai số 10 nến đầu chưa tăng
# Kịch bản giá (xem plan_of), khoảng cách tính bằng ATR; chọn trên nến ngày của khoảng 100 mã, kiểm lại trên đủ 6 khung.
# Vùng đích: gần hơn AWAY thì một hai nến đã chạm, xa hơn FAR thì ngoài tầm. Với 26 nến là 1 – 8 ATR; quãng giá đi được tỉ lệ với
# căn bậc hai của số nến.
AWAY, FAR = math.sqrt(H / 26), 8 * math.sqrt(H / 26)
OTHER = 0.25  # điểm của mốc không thuộc nhóm ưu tiên (Kijun, khe mây, mây mỏng = 1 điểm)
# Chọn đích (người dùng chọn ngày 22/12/2026, cùng luật với web): vùng có khe mây / mây mỏng đứng trước mọi vùng khác, xếp theo điểm
# phần mây × sức nặng các đoạn chạm vùng; Kijun cùng chỗ làm vùng nặng điểm hơn. Ba khung quanh khung đang xem được ưu tiên (favored),
# khung khác AWAY_FRAME điểm. Giá đã ở bên kia Kijun của khung ưu tiên so với đích thì vùng mây phía đó cộng BEYOND điểm mỗi khung.
# Phía nào không có vùng mây thì chọn theo điểm như cũ. Đo trên 60 mã khung ngày (2014-2026): BEYOND làm xác suất kém đi 0,1%, giữ
# vì là cách đọc người dùng chọn.
ORDER = ("1h", "4h", "D", "W", "M")
LONG_FROM = 18  # tầm từ 18 nến là dài hạn (web: nút 5, 10, 15 là tầm ngắn, nút 20, 26 là tầm dài); ở đây H = 26 nên luôn là dài hạn
AWAY_FRAME = 0.5
BEYOND = 0.5
ZONE = 0.5  # các mốc cách nhau tối đa chừng này thì gom thành một vùng
PULL, MOST = 0.1, 3  # kịch bản tới vùng v điểm nặng thêm e^(PULL·v), tính tối đa MOST điểm
BLEND = 0.5  # phần của mô phỏng trong xác suất, còn lại là tỉ lệ khoảng cách
# Mũi tên giá (như web, ichimoku-forecast.js destinations, người dùng chọn 25/12/2026): mỗi mũi tên chỉ một mức giá ở nến thứ H,
# % là khả năng giá đóng cửa nến đó cách đầu mũi tên trong ±TOL. Mức trúng nhiều nhất là mũi tên chính; mũi tên dự phòng không chồng
# khoảng trúng của mũi tên trước, từ LEAST mới vẽ, tối đa ARROWS mũi tên, không bao giờ ghi % cao hơn mũi tên chính.
TOL = 0.03  # web p.tol mặc định 3%
ARROWS = 3  # web p.arrows
LEAST = 0.10  # web p.least: 10%
# Hiệu chỉnh % mũi tên chính, như CALIB của web: chỉ khung Ngày, ±3%; % thật ≈ a + b × % mô phỏng, nội suy theo tầm, ngoài 5 – 20 thì
# lấy hệ số của mốc gần nhất. Web đo trên bộ 9 – 17 – 26, tầm 5 – 20 nến; tầm 26 với bộ 17 – 26 – 52 ở đây chưa đo riêng.
CALIB = {5: (0.0, 1.0), 10: (0.0397, 0.7634), 15: (0.0569, 0.6741), 20: (0.0449, 0.6184)}
# Mũi tên đáng tin (người dùng 27/12/2026: "giảm bớt các đường màu trắng, chỉ đưa ra khi tín hiệu đáng tin cậy", chọn ngưỡng theo số đo):
# tầm -> (% hiện ra tối thiểu của mũi tên chính, của mũi tên dự phòng); None: không vẽ. Ngưỡng là mức % mà từ đó mũi tên chính trúng hơn
# hẳn đoán giá đứng yên ở cả 2016–2022 lẫn 2023–2026. Đo 27/12/2026 trên 120 mã khung ngày 2016–2026, mỗi 3 phiên (98.573 mốc), ±3%:
# ở mọi tầm và mọi mức %, mũi tên chính trúng kém đoán giá đứng yên 0,5–2 điểm (T+10 từ 40%: 50,1% so với 50,7% ở 2016–2022, 51,4% so
# với 51,9% ở 2023–2026); mũi tên chỉ xa giá 1–2 ATR kém 4–7 điểm; đúng phía 48–53%. % báo ra vẫn khớp % trúng, nhưng chỉ vì mũi tên %
# cao nằm sát giá hiện tại. Chưa tầm nào đạt nên không vẽ mũi tên nào; đổi công thức mũi tên thì đo lại.
RELY = {5: (None, None), 10: (None, None), 20: (None, None), 26: (None, None)}
COVER = (0.1, 0.9)  # vùng vận động: khoảng chứa 80% kịch bản ở từng nến (web p.cover = 80)
# Dự đoán AI (người dùng yêu cầu 26/12/2026, xem ai_of): MỘT đường giá T+N theo cung cầu, không có dải. Tầm chọn ở hàng nút Dự phóng
# của trang, một trong CURVES, mặc định CURVE; mũi tên giá và vùng vận động dùng chung tầm này (người dùng 27/12/2026).
CURVES = (5, 10, 20, 26)  # người dùng 27/12/2026: tầm 5 · 10 · 20 · 26 như nút Dự phóng của web, bỏ 15
CURVE = 26  # người dùng 26/12/2026: "dự phóng 26 phiên"
SMC_BARS = 300  # SMC tính trên 300 nến gần nhất; trang vẽ CHoCH, BOS, OB trên đúng cửa sổ đó để lộ trình khớp hình vẽ
AI_CLOUD = (9, 17, 26, 26)  # mây Trịnh Phát như biểu đồ web người dùng đang đọc: Tenkan, Kijun, Senkou B, số nến dịch
AI_UP = {"15m": "1h", "1h": "4h", "4h": "D", "D": "W", "W": "M"}  # khung lớn hơn kế tiếp: mây cùng chiều thì tin hơn
# Nhịp SMC quá khứ (đỉnh, đáy xoay xen kẽ của price_action.pivots; đo 26/12/2026 trên 120 mã khung ngày 2013–2026, 57.269 nhịp):
# nhịp đẩy (có lần phá cấu trúc cùng chiều) trung vị 8 nến, 4,34 ATR, 0,58 ATR/nến; nhịp hồi (không phá) trung vị 4 nến, 2,22 ATR,
# 0,55 ATR/nến. Dự đoán AI lấy tốc độ của chính mã trên SMC_BARS nến (leg_pace); loại nhịp nào ít hơn MIN_LEGS nhịp thì dùng số chung.
LEG_SPEED = {"push": 0.58, "pull": 0.55}
LEG_SIZE = 4.34  # quãng nhịp đẩy trung vị (ATR): không còn vùng phía trước thì nhịp tự do đi chừng này
LEG_BACK = 2.22  # quãng nhịp hồi trung vị (ATR): nhịp hồi sau nhịp tự do, nhịp phản ứng không có vùng gần (nhiều nhất nửa nhịp vừa đi)
MIN_LEGS = 3
AI_ZONES = 3  # Dự đoán AI giữ tối đa 3 vùng cung, 3 vùng cầu gần giá nhất (sau khi gộp vùng chồng nhau)
# Động lượng yếu cho Dự đoán AI (người dùng 27/12/2026: "RSI đã quá mua, MACD bắt đầu cắt xuống tín hiệu và cột MACD nhỏ dần: có thể còn
# tăng nhưng không quá mạnh"): RSI14 quá mua từ 70, quá bán từ 30 (docs/cong-thuc-chi-bao-ky-thuat.md), trong TIRED_BARS nến gần nhất;
# MACD cắt đường tín hiệu trong TIRED_BARS nến; cột MACD nhỏ dần 3 nến liền (tired_of). Từ tối 27/12/2026 chỉ ghi để xem, không rút ngắn
# nhịp: đo 120 mã thấy ngược ở xu hướng tăng (đủ 3 dấu hiệu giá vẫn lên tiếp 55%, không dấu hiệu 49%), người dùng chọn "để học máy quyết".
RSI_HIGH, RSI_LOW = 70, 30
TIRED_BARS = 5
# Dải quanh đường Dự đoán AI: đường ± AI_SIGMA_K × σ × √h, σ là độ lệch chuẩn của AI_SIGMA_N thay đổi giá đóng cửa gần nhất (như
# Bollinger 20). Người dùng 27/12/2026 chọn ±2σ; 28/12/2026 chọn ±1σ cho "hẹp hơn, fit với đường giá hơn", rồi cùng ngày ±0,67σ ("bóp
# hẹp lại 2/3"). Đo 28/12/2026 trên 120 mã (98.573 mốc), ở T+5/10/20/26: ±0,67σ chứa giá đóng cửa thật 45/38/33/33% số mốc, rộng trung vị
# 6,0/8,5/12,0/13,7% giá (±1σ: 62/55/48/48%, rộng 9,0/12,7/17,9/20,5%; ±2σ: 89/85/80/80%, rộng 17,9/25,4/35,9/40,9%). Nghĩa là khoảng
# 2/3 số lần giá ra ngoài dải tím: dải là độ dao động quen thuộc quanh đường, không phải vùng giá chắc chắn nằm trong.
AI_SIGMA_N, AI_SIGMA_K = 20, 0.67
AI_BAND_IN = {5: 45, 10: 38, 20: 33, 26: 33}  # % giá đóng cửa thật nằm trong dải ± AI_SIGMA_K σ ở T+n, số đo trên; đổi K thì đo lại
# Mũi tên trắng (người dùng 28/12/2026: "mũi tên đứt màu trắng, đậm đối với các dự đoán uy tín", "đo từ 60%"): chỉ vẽ loại dự đoán đã đo
# đúng từ TRUST_MIN % trở lên trên cả hai giai đoạn. Đo tới 28/12/2026 chỉ học máy tin cao đạt (ML_RIGHT); mũi tên đi tới ±TRUST_ATR ATR
# sau TRUST_BARS phiên, đúng nhãn học máy (chạm +1 ATR trước −1 ATR trong 10 phiên). Cung cầu, dòng tiền, hỗ trợ tự chúng chưa tới 60%.
TRUST_MIN, TRUST_BARS, TRUST_ATR = 60, 10, 1
# Học máy trong Dự đoán AI (người dùng 27/12/2026: "đưa học máy vào backtest", "vẫn đi theo lý thuyết nhưng khi đã huấn luyện xong có thể
# tin 1 phần dự đoán từ AI"): số đoán ngoài mẫu từng phiên của hoc_may/huan_luyen.js (chạm +1 ATR trước −1 ATR trong 10 phiên; học lại
# mỗi quý, chỉ học các phiên trước đầu quý − 30 ngày; 120 mã thanh khoản, khung Ngày, từ 2018). Mốc học máy tin cao (|p − 0,5| ≥ ngưỡng
# của file, qua bộ lọc khung lớn) thì nhịp đầu đi theo chiều học máy; các nhịp sau vẫn theo cung cầu. Đo 27/12/2026 trên 120 mã, mỗi 3
# phiên: ở mốc tin cao (1,7% số mốc 2018–2024, 2,5% số mốc 2025–2026) nhịp đầu chạm ±1 ATR đúng chiều trước 67,9% (1.161 mốc) và 63,8%
# (456 mốc; 2025–2026 đã dùng kiểm hai lần khi chọn mô hình nên đây là lần thứ ba), nhịp đầu theo cung cầu ở cùng mốc 54,4% và 50,9%. Tính
# chung mọi mốc học máy đúng 52,6% và 50,9%. Sau T+10 đường không sát hơn: học máy chỉ biết bên nào bị chạm trước.
# Cột cung cầu, động lượng, Ichimoku mô phỏng của Dự đoán AI đưa thử vào học máy: một mình chúng đúng 50,8% (AUC 0,53), không thêm gì.
ML_FILE = Path(__file__).resolve().parent.parent / "hoc_may" / "du_lieu" / "du_doan.json"
ML_RIGHT = {"2018–2024": 67.9, "2025–2026": 63.8}  # % nhịp đầu chạm ±1 ATR đúng chiều trước ở mốc tin cao, số đo trên
# Vùng thời gian Ichimoku (xem turns_of): đếm nến từ đỉnh, đáy cũ để biết giá dễ tới đích ở nến nào. Số lấy từ
# docs/ky-thuat-ve-duong-du-doan.md mục 3, không dò theo kết quả.
COUNTS = (9, 17, 26, 33, 42, 65, 76, 129, 172, 226, 257)
COUNTED = 3  # đếm từ 3 đỉnh và 3 đáy gần nhất
SLIP = 1  # số đếm rơi lệch 1 nến vẫn tính
TURNS, APART, SOONEST = 3, 4, 3  # tối đa 3 nến hội tụ nhất, cách nhau từ 4 nến, từ nến thứ 3 trở đi
FIB = (0.236, 0.382, 0.5, 0.618, 0.786)  # mức Fibonacci giữa đáy và đỉnh gần nhất, là mốc OTHER điểm
ROWS, CROWDED = 24, 1.5  # vùng phân phối giá: bậc giá có khối lượng từ 1,5 lần trung bình của 24 bậc
BAND_N, BAND_K = 20, 2  # Bollinger Bands mặc định (20, 2)
# Cảnh báo dải Bollinger của khung nhỏ vừa mở / vừa đóng (xem band_events); đặt trước, chưa đo trên quá khứ.
BAND_BACK, BAND_MOVE, BAND_NEW = 5, 1.25, 3  # bề rộng gấp 1,25 lần (hay còn 1/1,25) so với 5 nến trước; báo trong 3 nến

START = 200  # phiên đầu tiên đủ dữ liệu cho mọi đường và tín hiệu
WARM = 250  # số mốc chạy trước đoạn backtest, chỉ để việc chọn cách tính có cơ sở
REFIT = 20  # học lại và chọn lại cách tính mỗi 20 phiên
RIDGE = 0.3  # độ co của Ridge, đặt cố định từ đầu (không dò theo kết quả backtest)
# Số nến đưa thêm vào trang trước mốc backtest đầu tiên: đủ cho trang tự cắt lại các đoạn giá của cách M, dư 90 nến cho ATR ổn định.
CONTEXT_BARS = H + EVERY * SAMPLES + 90
TRY = BOLD  # số nến của một lượt "Thử đoán" trên trang kết quả

# Khung: (khóa, tên, đơn vị của một nến, H nến dài bao lâu)
FRAMES = (
    ("15m", "15 phút", "nến", "khoảng 1 phiên rưỡi"),
    ("1h", "1 giờ", "nến", "khoảng 5 phiên"),
    ("4h", "4 giờ", "nến", "13 phiên"),
    ("D", "1 ngày", "phiên", "hơn 5 tuần"),
    ("W", "1 tuần", "tuần", "6 tháng"),
    ("M", "1 tháng", "tháng", "hơn 2 năm"),
)
INTRADAY = ("15m", "1h", "4h")
# Khung khác ngày có ít nến hơn nhiều, nên dự phóng ngay từ nến thứ LOW; đường nào chưa đủ nến thì để trống.
LOW = 40
MIN_BARS = 60
# Cách tính lúc đầu (Tenkan, Kijun, Senkou B, DG65, DG129), lấy từ backtest khung ngày. Chữ M không đổi về sau.
DEFAULT_PICK = "MMNNN"
ZONE_FRAMES = {"1h": "1 giờ", "4h": "4 giờ", "D": "Ngày", "W": "Tuần", "M": "Tháng"}  # các khung được xét Kijun và mây mỏng
# Quy tắc khe mây (xem cloud_gap) và đỉnh, đáy.
THIN = 1.0  # mây mỏng: dày dưới 1 ATR
NEAR = 0.25  # khe cách giá dưới chừng này ATR thì coi như đã tới nơi, không còn hướng
SWING = 5  # đỉnh/đáy: cao/thấp nhất trong 5 nến mỗi bên, nên chỉ biết chắc sau 5 nến
MAX_GAP = 3  # nến 15 phút thiếu quá chừng này phiên liên tiếp là hết đoạn liền mạch

# Chỉ số từng ngành cho bảng tương quan (sector_rows), tính từ kho nến ngày như trang RRG.
SECTOR_MIN = 1e9  # chỉ lấy mã giao dịch từ 1 tỷ đồng mỗi phiên, cùng ngưỡng với trang RRG
PEER_MIN = 1e8  # ô gõ mã ở bảng tương quan nhận mọi mã giao dịch từ 100 triệu đồng mỗi phiên (khoảng 540 mã); ít hơn thì giá nhảy bậc, hệ số vô nghĩa
SECTOR_TOP = 15  # mỗi ngành tối đa 15 mã vốn hóa lớn nhất: trọng số theo vốn hóa nên mã nhỏ hơn gần như không đổi chỉ số

# --manh: ngưỡng chọn mã, đặt trước khi xem kết quả backtest.
MIN_VALUE = 20e9  # giá trị giao dịch trung bình một phiên (đồng); thấp hơn thì khó mua bán, nến dễ méo
MIN_RATING = 0.1  # điểm kỹ thuật TradingView từ mức "Mua" (cùng ngưỡng với trang chi tiết mã)
STRENGTH = (63, 126)  # so sức mạnh với VNINDEX qua 3 và 6 tháng
RRG_WINDOW = 22  # như nút "1 tháng" ở trang RRG

# Ngày nghỉ để đặt ngày cho các phiên tương lai (chỉ ảnh hưởng nhãn ngày, không ảnh hưởng con số).
FIXED_HOLIDAYS = {(1, 1), (4, 30), (5, 1), (9, 2)}
# Tết Đinh Mùi 2027: lịch nghỉ hành chính dự kiến, HOSE CHƯA công bố lịch giao dịch. Giỗ Tổ: 16/04/2027.
VN_HOLIDAYS = {"2027-02-04", "2027-02-05", "2027-02-08", "2027-02-09", "2027-02-10", "2027-04-16"}

FEATURE_NAMES = (
    "giá so với 5 phiên trước", "giá so với 20 phiên trước", "giá so với 60 phiên trước", "độ dốc 20 phiên",
    "giá − Tenkan", "giá − Kijun", "giá − Senkou B", "giá − DG65", "giá − DG129",
    "Tenkan − Kijun", "DG65 − DG129", "độ dốc DG65", "độ dốc DG129",
    "giá − giữa mây", "độ dày mây", "RSI 14", "MACD histogram", "vị trí Bollinger",
    "ATR so với trung bình", "vị trí trong biên 20 phiên", "cách hỗ trợ dao găm", "cách kháng cự dao găm",
    "giá − Tenkan khung ×5", "giá − Kijun khung ×5",
)
K = len(FEATURE_NAMES)


# ---------- Chỉ báo ----------
def midline(high, low, n):
    """(Đỉnh cao nhất n phiên + đáy thấp nhất n phiên) / 2; None khi chưa đủ n phiên."""
    return [
        None if i < n - 1 else (max(high[i - n + 1 : i + 1]) + min(low[i - n + 1 : i + 1])) / 2
        for i in range(len(high))
    ]


def smooth(values, n, alpha):
    """Trung bình mũ, giá trị đầu là trung bình n phần tử đầu (như TA.ema / TA.rma của app)."""
    out = [None] * len(values)
    prev = sum(values[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(values)):
        prev += alpha * (values[i] - prev)
        out[i] = prev
    return out


def true_range(high, low, close):
    """Từ nến thứ hai: nến đầu chưa có giá đóng cửa hôm trước (như TA.trueRange của app)."""
    return [max(h - l, abs(h - prev), abs(l - prev)) for h, l, prev in zip(high[1:], low[1:], close)]


def rsi(close, n=14):
    gains = [0.0] + [max(b - a, 0) for a, b in zip(close, close[1:])]
    losses = [0.0] + [max(a - b, 0) for a, b in zip(close, close[1:])]
    up, down = smooth(gains, n, 1 / n), smooth(losses, n, 1 / n)
    return [None if u is None else 100.0 if d == 0 else 100 - 100 / (1 + u / d) for u, d in zip(up, down)]


def bollinger(close):
    """(dải trên, dải dưới) = SMA ± BAND_K độ lệch chuẩn của BAND_N giá đóng cửa; None khi chưa đủ nến."""
    upper, lower = [None] * len(close), [None] * len(close)
    for i in range(BAND_N - 1, len(close)):
        window = close[i - BAND_N + 1 : i + 1]
        mean = sum(window) / BAND_N
        size = BAND_K * math.sqrt(sum((v - mean) ** 2 for v in window) / BAND_N)
        upper[i], lower[i] = mean + size, mean - size
    return upper, lower


# ---------- Dự phóng cách A và T ----------
def project_flat(high, low, close, i, n):
    """Cách A: giá đứng yên ở close[i]. Đường vẫn đổi vì đỉnh/đáy cũ rơi dần khỏi cửa sổ n phiên."""
    c = close[i]
    top = list(accumulate(reversed(high[i - n + 1 : i + 1]), max))  # top[m-1] = HHV(m)
    bot = list(accumulate(reversed(low[i - n + 1 : i + 1]), min))
    out = []
    for h in range(1, H + 1):
        m = n - h  # số phiên cũ còn nằm trong cửa sổ
        out.append((max(top[m - 1], c) + min(bot[m - 1], c)) / 2 if m > 0 else c)
    return out


_DAMP = list(accumulate(PHI**k for k in range(1, H + 1)))
_XMEAN = (SLOPE_N - 1) / 2
_XVAR = sum((k - _XMEAN) ** 2 for k in range(SLOPE_N))


def slope(close, i):
    """Độ dốc hồi quy tuyến tính của SLOPE_N giá đóng cửa gần nhất (đồng / phiên)."""
    window = close[i - SLOPE_N + 1 : i + 1]
    return sum((k - _XMEAN) * v for k, v in enumerate(window)) / _XVAR


def project_price(close, i):
    """Đường giá của cách T: đi tiếp theo độ dốc hiện tại nhưng yếu dần (φ = 0,9)."""
    a = slope(close, i)
    return [close[i] + a * d for d in _DAMP]


def project_trend(high, low, close, i, n, path):
    """Cách T: tính lại đường chu kỳ n trên chuỗi giá cũ nối với `path`."""
    top = list(accumulate(reversed(high[i - n + 1 : i + 1]), max))
    bot = list(accumulate(reversed(low[i - n + 1 : i + 1]), min))
    out = []
    for h in range(1, H + 1):
        m = n - h
        future = path[max(0, h - n) : h]
        hi, lo = max(future), min(future)
        if m > 0:
            hi, lo = max(hi, top[m - 1]), min(lo, bot[m - 1])
        out.append((hi + lo) / 2)
    return out


def expected_max(a, s):
    """Trung bình của max(a, s·|Z|), Z chuẩn tắc: đỉnh cũ cách giá a, đỉnh mới cách giá một đoạn ngẫu nhiên cỡ s."""
    if s <= 0:
        return a
    return a * math.erf(a / (s * math.sqrt(2))) + s * math.sqrt(2 / math.pi) * math.exp(-((a / s) ** 2) / 2)


def project_wide(high, low, close, i, n, atr):
    """Cách N khi không có đà: không đoán giá lên hay xuống, chỉ tính việc nó sẽ lập đỉnh, đáy mới ở cả hai phía.

    Nhờ vậy bên nào đỉnh/đáy cũ đang nằm sát giá thì bên đó bị đẩy ra nhiều hơn. Cách A bỏ qua việc này.
    """
    c = close[i]
    top = list(accumulate(reversed(high[i - n + 1 : i + 1]), max))
    bot = list(accumulate(reversed(low[i - n + 1 : i + 1]), min))
    out = []
    for h in range(1, H + 1):
        m = n - h
        s = WIDE * atr * math.sqrt(h)
        out.append(c + (expected_max(max(top[m - 1] - c, 0), s) - expected_max(max(c - bot[m - 1], 0), s)) / 2 if m > 0 else c)
    return out


# ---------- Cách M: mô phỏng từ giá cũ, có mây cản ----------
def cloud_ahead(s, i):
    """Mây từ nến i (k = 0) tới H nến sau, tính bằng ATR quanh giá; biết trước vì lấy từ nến ≤ i. None = chưa đủ nến.

    side: 1 giá trên mây, -1 dưới mây, 0 trong mây. thick: bề dày trung bình.
    """
    a, b, c, atr = s.line["spanA"], s.line["spanB"], s.close[i], s.atr[i]
    now = i - SHIFT  # mây tại nến i tính từ nến này
    if now < 0 or a[now] is None or b[now] is None or not atr:
        return None
    span_b = [(v - c) / atr for v in b[now : now + H + 1]]
    edges = [((u - c) / atr, v) for u, v in zip(a[now : now + H + 1], span_b)]
    top, bottom = [max(e) for e in edges], [min(e) for e in edges]
    thick = sum(t - u for t, u in zip(top[1:], bottom[1:])) / H
    return {"top": top, "bottom": bottom, "spanB": span_b, "thick": thick, "side": 1 if top[0] < 0 else -1 if bottom[0] > 0 else 0}


def weigh(s, rows, cloud):
    """(trọng số của từng đoạn theo độ sâu phải đi vào mây, tỉ lệ đoạn xuyên hẳn qua mây).

    rows: các đoạn được dùng. Thứ tự kết quả: các đoạn gốc, rồi các đoạn lật ngược.
    """
    count = 2 * len(s.past_close[0][rows])
    if not cloud or not cloud["side"]:
        return [1.0] * count, None
    depth, out = [0.0] * count, [False] * count
    for column, top, bottom in zip(s.past_close, cloud["top"][1:], cloud["bottom"][1:]):
        close, width = column[rows], top - bottom
        if cloud["side"] > 0:
            into = [top - v for v in close] + [top + v for v in close]
        else:
            into = [v - bottom for v in close] + [-v - bottom for v in close]
        depth = [max(d, min(v, width)) for d, v in zip(depth, into)]
        out = [o or v > width for o, v in zip(out, into)]
    weights = [math.exp(-RESIST * d) for d in depth]
    return weights, sum(w for w, o in zip(weights, out) if o) / sum(weights)


def weighted_median(values, weights, half):
    """Mức mà hai bên nặng bằng nhau. half: nửa tổng trọng số.

    Đoạn gốc và đoạn lật ngược nặng như nhau nên hay chia đôi đúng bằng nhau; cộng số thực thì lệch ở chữ số cuối,
    coi là bằng để kết quả không phụ thuộc thứ tự cộng.
    """
    rows, tiny = sorted(zip(values, weights)), 1e-9 * half
    for k, total in enumerate(accumulate(w for _, w in rows)):
        if total >= half - tiny:
            return rows[k][0] if total > half + tiny else (rows[k][0] + rows[k + 1][0]) / 2


def quantile(values, weights, part):
    """Mức mà phần `part` của tổng trọng số nằm từ đó trở xuống."""
    rows, need = sorted(zip(values, weights)), part * sum(weights) - 1e-9
    return next((v for (v, _), total in zip(rows, accumulate(w for _, w in rows)) if total >= need), rows[-1][0])


def scenarios(s, i):
    """Các đoạn giá cũ cách M dùng tại nến i, tính bằng ATR quanh giá; None = chưa đủ đoạn.

    high, low, close: [h-1][đoạn], các đoạn gốc rồi các đoạn lật ngược. weights, through: xem weigh. cloud: mây phía trước.
    """
    count = min(SAMPLES, (i - H - s.live) // EVERY + 1)
    if count < MIN_SAMPLES:
        return None
    rows = slice(i - H - EVERY * (count - 1), i - H + 1, EVERY)  # đoạn mới nhất kết thúc đúng ở nến i
    cloud = cloud_ahead(s, i)
    weights, through = weigh(s, rows, cloud)
    both = lambda a, b: a[rows] + [-v for v in b[rows]]  # noqa: E731 — lật ngược thì đáy thành đỉnh
    return {"weights": weights, "through": through, "cloud": cloud,
            "high": [both(high, low) for high, low in s.past_range], "low": [both(low, high) for high, low in s.past_range],
            "close": [both(close, close) for close in s.past_close]}


def lines_of(s, i, scene, key):
    """Đường `key` ở H nến sau nến i trên từng đoạn giá, ATR quanh giá: [h-1][đoạn]."""
    c, atr, n, highs, lows = s.close[i], s.atr[i], PERIOD[key], scene["high"], scene["low"]
    top = [(v - c) / atr for v in accumulate(reversed(s.high[i - n + 2 : i + 1]), max)]  # top[m-1]: đỉnh m nến gần nhất
    bot = [(v - c) / atr for v in accumulate(reversed(s.low[i - n + 2 : i + 1]), min)]
    hi, lo, out = highs[0], lows[0], []
    for h in range(1, H + 1):
        if h > n:  # nến đầu của đoạn cũng đã rơi khỏi cửa sổ
            hi, lo = list(map(max, *highs[h - n : h])), list(map(min, *lows[h - n : h]))
        elif h > 1:
            hi, lo = list(map(max, hi, highs[h - 1])), list(map(min, lo, lows[h - 1]))
        t, b = (top[n - h - 1], bot[n - h - 1]) if h < n else (-math.inf, math.inf)
        out.append([((u if u > t else t) + (v if v < b else b)) / 2 for u, v in zip(hi, lo)])
    return out


def chance_of(scene, level):
    """Khả năng giá đóng cửa vượt qua mức cách giá `level` ATR trong H nến: tỉ lệ đoạn giá qua được, theo trọng số."""
    weights, best = scene["weights"], map(max if level > 0 else min, *scene["close"])
    return sum(w for w, v in zip(weights, best) if (v > level if level > 0 else v < level)) / sum(weights)


# ---------- Kịch bản giá: chạm vùng nào trước ----------
def favored(frame, ahead=H):
    """Ba khung được ưu tiên khi chọn đích: tầm ngắn lấy các khung nhỏ quanh khung đang xem, tầm dài lấy các khung lớn. 15 phút như 1 giờ."""
    at = ORDER.index(frame) if frame in ORDER else 0
    start = min(at, 2) if ahead >= LONG_FROM else max(at, 2) - 2
    return ORDER[start : start + 3]


def marks_of(s, i, cloud):
    """Các mốc có thể làm đích -> ([(cách giá bao nhiêu ATR, tên, điểm, là khe mây / mây mỏng?)], các mốc cản có thể gặp giữa đường).

    Điểm: Kijun, mây của khung ưu tiên 1, khung khác AWAY_FRAME; mốc khác OTHER.

    Kijun của khung đang xem không nằm ở đây: nó di chuyển theo từng đoạn giá, xem meet_kijun.
    """
    start, c, atr = max(0, i + 1 - PERIOD["dg129"]), s.close[i], s.atr[i]
    off = lambda v: (v - c) / atr  # noqa: E731
    out, walls = [], []

    def nearest(name, levels, least=AWAY, to=out):
        """Mốc gần giá nhất ở mỗi phía, cách giá từ `least` ATR. levels: [giá] hoặc [(giá, tên)]."""
        levels = [v if isinstance(v, tuple) else (v, name) for v in levels]
        for way in (1, -1):
            side = [m for m in levels if way * off(m[0]) >= least]
            if side:
                level, label = min(side, key=lambda m: way * m[0])
                to.append((off(level), label, OTHER, False))

    top = favored(s.frame)
    for frame, kijun, spot in s.frames_at(i):
        pts = 1 if frame in top else AWAY_FRAME
        if frame != s.frame:
            out.append((off(kijun), f"Kijun {ZONE_FRAMES[frame]}", pts, False))
        if spot:
            out.append((off((spot["from"] + spot["to"]) / 2), f"{'khe mây' if spot['twist'] else 'mây mỏng'} {ZONE_FRAMES[frame]}", pts, True))
    for key in ("dg65", "dg129"):
        if s.line[key][i] is not None:
            out.append((off(s.line[key][i]), f"DG{PERIOD[key]}", OTHER, False))
            walls.append(out[-1])
    if cloud:
        edge = [c + atr * b for t, u, b in zip(cloud["top"][1:], cloud["bottom"][1:], cloud["spanB"][1:]) if t - u >= THIN]
        nearest("Senkou B mây dày", edge)
        nearest("Senkou B mây dày", edge, NEAR, walls)

    known = lambda idx: idx[bisect_left(idx, start) : bisect_right(idx, i - SWING)]  # noqa: E731 — đỉnh chỉ chắc sau SWING nến
    tops, bottoms = s.swings
    old_tops, old_bottoms = known(tops), known(bottoms)
    nearest("", [(s.high[j], "đỉnh cũ") for j in old_tops] + [(s.low[j], "đáy cũ") for j in old_bottoms])
    if old_tops and old_bottoms and s.high[old_tops[-1]] > s.low[old_bottoms[-1]]:
        top, bottom = s.high[old_tops[-1]], s.low[old_bottoms[-1]]
        nearest("", [(bottom + r * (top - bottom), f"Fibonacci {r}".replace(".", ",")) for r in FIB])

    high, low = s.high[start : i + 1], s.low[start : i + 1]
    floor = min(low)
    step, rows = (max(high) - floor) / ROWS, [0.0] * ROWS
    if step:
        for h, l, close, volume in zip(high, low, s.close[start : i + 1], s.volume[start : i + 1]):
            rows[min(ROWS - 1, int(((h + l + close) / 3 - floor) / step))] += volume
    enough = CROWDED * sum(rows) / ROWS
    nearest("vùng phân phối giá", [floor + (r + 0.5) * step for r, v in enumerate(rows) if v and v >= enough])

    # Dải trên nằm dưới giá (giá đã vượt dải) thì không còn là đích.
    for way, name, band in ((1, "dải trên Bollinger", s.bands[0][i]), (-1, "dải dưới Bollinger", s.bands[1][i])):
        if band is not None and way * off(band) > 0:
            out.append((off(band), name, OTHER, False))
    return out, walls


def touch_of(runs, away):
    """Nến đầu tiên từng đoạn chạm mức cách giá `away` ATR, H + 1 = không chạm. runs: chỗ xa nhất từng đoạn đã tới ở mỗi nến."""
    return [bisect_left(run, away) + 1 for run in runs]


def meet_kijun(way, edges, kijun):
    """Như touch_of nhưng đích là Kijun của chính đoạn đó: giá đi thì Kijun cũng đi, thường hai bên gặp nhau giữa đường.

    Chỉ tính khi chỗ gặp vẫn ở phía `way` của giá hiện tại. -> (nến gặp, chỗ gặp; None = không gặp).
    edges: đỉnh (way = 1) hoặc đáy đổi dấu (way = -1), [h-1][đoạn].
    """
    touch, level, left = [H + 1] * len(kijun[0]), [None] * len(kijun[0]), range(len(kijun[0]))
    for h, (edge, line) in enumerate(zip(edges, kijun), 1):
        still = []
        for m in left:
            at = way * line[m]
            if at >= NEAR and edge[m] >= at:
                touch[m], level[m] = h, at
            else:
                still.append(m)
        left = still
    return touch, level


def aim_of(way, scene, kijun, now, marks, half, own_name="Kijun", beyond=0):
    """Vùng đích ở phía `way`: vùng có khe mây / mây mỏng trước, rồi điểm phần mây × khả năng chạm lớn nhất; không vùng nào có mây
    thì điểm × khả năng chạm lớn nhất.

    now: Kijun hiện tại của khung đang xem, ATR quanh giá. half: nửa bề rộng dải Bollinger, dùng khi phía này không có mốc nào.
    beyond: điểm cộng cho vùng có mây (BEYOND, xem plan_of).
    away: mép vùng gần giá nhất, fixed: mốc đứng yên gần nhất trong vùng, own: vùng có Kijun của khung đang xem, cloud: điểm phần mây.
    """
    edges = scene["high"] if way > 0 else [[-v for v in row] for row in scene["low"]]
    runs, weights = [tuple(accumulate(run, max)) for run in zip(*edges)], scene["weights"]
    side, meet = [(way * off, name, pts, cloud, False) for off, name, pts, cloud in marks if AWAY <= way * off <= FAR], None
    if way * now >= AWAY:
        meet, level = meet_kijun(way, edges, kijun)
        met = [(v, w) for v, w in zip(level, weights) if v is not None]
        if met:
            side.append((quantile(*zip(*met), 0.5), own_name, 1, False, True))
    side.sort(key=lambda m: m[0])
    best = None
    while side:
        group = [m for m in side if m[0] - side[0][0] <= ZONE]
        side = side[len(group) :]
        fixed, own = next((m[0] for m in group if not m[4]), None), any(m[4] for m in group)
        touch = meet if fixed is None else touch_of(runs, fixed)
        if own and fixed is not None:
            touch = list(map(min, touch, meet))
        cloud = sum(m[2] for m in group if m[3])
        score = sum(m[2] for m in group) + (beyond if cloud else 0)
        worth = (cloud or score) * sum(w for w, k in zip(weights, touch) if k <= H)
        if not best or (cloud and not best["cloud"]) or (bool(cloud) == bool(best["cloud"]) and worth > best["worth"]):
            names = [name for _, name, *_ in sorted(group, key=lambda m: m[2] <= OTHER)]  # Kijun, mây đứng trước
            best = {"way": way, "away": group[0][0], "names": names, "score": score, "cloud": cloud, "fixed": fixed, "own": own, "touch": touch, "worth": worth}
    if not best:
        away = max(AWAY, half)
        best = {"way": way, "away": away, "names": [], "score": 0, "cloud": 0, "fixed": away, "own": False, "touch": touch_of(runs, away)}
    return best


def turns_of(s, i, spot):
    """Vùng thời gian Ichimoku nhìn từ nến i: tối đa TURNS nến tới có nhiều số đếm hội tụ nhất, điểm cao đứng trước.

    Đếm từ 3 đỉnh và 3 đáy gần nhất đã xác nhận theo COUNTS, nến đỉnh/đáy là nến số 1. spot: thin_cloud của nến i.
    -> [{h: số nến nữa, score, cloud: khe mây hoặc mây mỏng cũng ở đó, from: [(nến đỉnh/đáy, số đếm, là đỉnh?)]}]
    """
    hits = []
    for top, idx in zip((True, False), s.swings):
        end = bisect_right(idx, i - SWING)
        hits += [(j + n - 1 - i, j, n, top) for j in reversed(idx[max(0, end - COUNTED) : end]) for n in COUNTS if 1 <= j + n - 1 - i <= H]
    found = []
    for h in range(SOONEST, H + 1):
        near, cloud = [hit[1:] for hit in hits if abs(hit[0] - h) <= SLIP], bool(spot) and abs(spot["k"] - h) <= SLIP
        if near or cloud:
            found.append({"h": h, "score": len(near) + cloud, "cloud": cloud, "from": near})
    out = []
    for turn in sorted(found, key=lambda t: (-t["score"], t["h"])):
        if len(out) < TURNS and all(abs(t["h"] - turn["h"]) >= APART for t in out):
            out.append(turn)
    return out


def arrive_at(turns, at, away):
    """Nến tới đích: nến của turns_of gần nhất với lúc mô phỏng chạm đích (at). away: đích cách giá bao nhiêu ATR.

    Ưu tiên nến mà tới đó giá không phải đi quá 1 ATR mỗi nến. None = không có nến nào trùng số đếm.
    """
    fit = [t for t in turns if t["h"] >= away] or turns
    return min(fit, key=lambda t: (abs(t["h"] - at), -t["score"]), default=None)


def landing(aim, kijun, weights, turns):
    """Chỗ mũi tên giá dừng: nến arrive và mức goal (ATR quanh giá, có dấu).

    Đích có Kijun của khung đang xem thì dừng đúng trên Kijun dự phóng ở nến ấy, miễn là nó còn nằm về phía đó của giá;
    không thì ở mép vùng gần giá.
    """
    turn = arrive_at(turns, aim["at"], aim["away"])
    arrive = turn["h"] if turn else aim["at"]
    level = aim["way"] * weighted_median(kijun[arrive - 1], weights, sum(weights) / 2) if aim["own"] else 0
    return {"arrive": arrive, "goal": aim["way"] * (level if level >= NEAR else aim["away"])}


def plan_of(s, i, scene, kijun):
    """Các kịch bản tại nến i -> ({aims: [vùng trên, vùng dưới], still, range, band, dest, turns}, trọng số cuối).

    Mỗi vùng thêm chance: xác suất được chạm trước, at: nến mà một nửa số đoạn của phía đó đã chạm, walls: mốc cản giữa đường,
    arrive, goal: chỗ kịch bản chạm vùng tới đích (landing). still: xác suất không chạm vùng nào. band: vùng vận động (80% đoạn giá) ở
    từng nến, range = band ở nến H, ATR quanh giá. dest: mũi tên giá (arrows_of). turns: turns_of.
    kijun: lines_of của Kijun. Trọng số cuối dùng chung cho Tenkan, Kijun.
    """
    weights, half = scene["weights"], (s.bands[0][i] - s.bands[1][i]) / 2 / s.atr[i]
    marks, walls = marks_of(s, i, scene["cloud"])
    now, own_name = (s.line["kijun"][i] - s.close[i]) / s.atr[i], f"Kijun {ZONE_FRAMES.get(s.frame, 'khung này')}"
    top, offs = favored(s.frame), [(frame, (k - s.close[i]) / s.atr[i]) for frame, k, _ in s.frames_at(i)]
    # Kijun của khung ưu tiên nằm sau giá so với phía đó (cách giá NEAR – FAR ATR, như web): giá đi về phía đó là đi tiếp sau khi đã vượt Kijun.
    behind = lambda way: BEYOND * sum(frame in top and NEAR <= abs(v) <= FAR and way * v < 0 for frame, v in offs)  # noqa: E731
    aims = [aim_of(way, scene, kijun, now, marks, half, own_name, behind(way)) for way in (1, -1)]
    side = []
    for m, (up, down) in enumerate(zip(*(a["touch"] for a in aims))):
        if up == down:  # chạm cả hai trong một nến: theo giá đóng cửa
            side.append(None if up > H else 0 if scene["close"][up - 1][m] > 0 else 1)
        else:
            side.append(0 if up < down else 1)
    pull = [math.exp(PULL * min(MOST, a["score"])) for a in aims]
    final = [w if q is None else w * pull[q] for w, q in zip(weights, side)]
    share = [sum(w for w, q in zip(final, side) if q == k) for k in (0, 1)]
    moved = (share[0] + share[1]) / sum(final)
    out, turns, c, atr = [], turns_of(s, i, thin_cloud(s, i)), s.close[i], s.atr[i]
    for q, a in enumerate(aims):
        near = aims[1 - q]["away"] / (a["away"] + aims[1 - q]["away"])
        mine = [(k, w) for k, w, p in zip(a["touch"], final, side) if p == q]
        between = [name for off, name, *_ in walls if NEAR <= a["way"] * off < a["away"] and name not in a["names"]]
        out.append({**{k: a[k] for k in ("way", "away", "names", "fixed", "own")},
                    "chance": moved and moved * (BLEND * share[q] / (share[0] + share[1]) + (1 - BLEND) * near),
                    "at": quantile(*zip(*mine), 0.5) if mine else H, "walls": list(dict.fromkeys(between))})
        out[q].update(landing(out[q], kijun, final, turns))
    band = [[quantile(row, final, part) for part in COVER] for row in scene["close"]]  # vùng vận động ở từng nến, ATR quanh giá
    # Mũi tên giá ở mỗi tầm của nút Dự phóng (người dùng 27/12/2026: đường tím, mũi tên trắng dùng chung một tầm), cùng các đoạn mô phỏng
    dests = {}
    for n in CURVES:
        zone = (max(0.0, c + atr * band[n - 1][0]), c + atr * band[n - 1][1])
        dests[n] = arrows_of(s.frame, destinations(scene["close"][n - 1], final, c, atr, zone), c, atr, n)
    return {"aims": out, "still": 1 - moved, "turns": turns, "range": band[-1], "band": band, "dest": dests[H], "dests": dests}, final


def destinations(close, weights, price, atr, zone, tol=TOL, most=ARROWS):
    """Như destinations của web: các mức giá mà giá đóng cửa nến thứ H dễ nằm trong ±tol nhất, mức trúng nhiều nhất đứng đầu.

    close: giá đóng cửa nến H của từng đoạn (ATR quanh giá); weights: trọng số cuối; zone: (thấp, cao) của vùng vận động, tính bằng giá.
    Mức x trúng đoạn giá c khi |x − c| ≤ tol·c. Chỉ cần thử điểm giữa các mốc c·(1 ± tol) liền nhau nên tìm được đúng cực đại; nhiều mức
    bằng nhau thì lấy mức giữa; mức sau không chồng khoảng trúng [x/(1+tol), x/(1−tol)] của mức trước. -> [{price, chance}], số thô.
    Web thử từng đoạn ở từng mức; ở đây xếp đoạn theo giá rồi cộng dồn trọng số (nhanh hơn hàng trăm lần, cùng kết quả: tập đoạn trúng
    một mức luôn liền nhau theo giá, hai mép xét lại bằng đúng phép so của web).
    """
    total = sum(weights)
    if not total > 0:
        return []
    rows = sorted(zip((max(0.0, price + atr * x) for x in close), weights))
    real = [c for c, _ in rows]
    sums = list(accumulate((w for _, w in rows), initial=0.0))
    cuts = sorted([zone[0], zone[1], *(x for c in real for x in (c * (1 - tol), c * (1 + tol)) if zone[0] < x < zone[1])])
    grid = [(a + b) / 2 for a, b in zip(cuts, cuts[1:])] if len(cuts) > 1 else [zone[0]]
    meets = lambda x, k: abs(x - real[k]) <= tol * real[k]  # noqa: E731 — đúng phép so của web
    hit = []
    for x in grid:
        lo, hi = bisect_left(real, x / (1 + tol)), bisect_right(real, x / (1 - tol))
        while lo > 0 and meets(x, lo - 1):
            lo -= 1
        while lo < hi and not meets(x, lo):
            lo += 1
        while hi < len(real) and meets(x, hi):
            hi += 1
        while hi > lo and not meets(x, hi - 1):
            hi -= 1
        hit.append((sums[hi] - sums[lo]) / total)
    free, out = [True] * len(grid), []
    while len(out) < most:
        best = -1
        for k, h in enumerate(hit):
            if free[k] and (best < 0 or h > hit[best] + 1e-12):
                best = k
        if best < 0:
            break
        end = best
        while end + 1 < len(grid) and free[end + 1] and abs(hit[end + 1] - hit[best]) < 1e-12:
            end += 1
        k = (best + end) // 2
        out.append({"price": grid[k], "chance": hit[k]})
        lo, hi = grid[k] / (1 + tol), grid[k] / (1 - tol)
        for j, x in enumerate(grid):
            if x / (1 + tol) <= hi and x / (1 - tol) >= lo:
                free[j] = False
    return out


def calibrated(frame, chance, ahead=H, tol=TOL):
    """% hiện ra của mũi tên chính, như calibrationOf của web: chỉ khung Ngày với sai số 3%; khung khác giữ số thô."""
    if frame != "D" or tol != 0.03:
        return chance
    spans = sorted(CALIB)
    n = min(spans[-1], max(spans[0], ahead))
    hi, lo = next(x for x in spans if x >= n), next(x for x in reversed(spans) if x <= n)
    w = 0 if hi == lo else (n - lo) / (hi - lo)
    a, b = (u + w * (v - u) for u, v in zip(CALIB[lo], CALIB[hi]))
    return min(0.99, max(0.01, a + b * chance))


def arrows_of(frame, found, price, atr, ahead=H):
    """Mũi tên giá từ destinations, như web: hiệu chỉnh mũi tên chính (theo tầm ahead), mũi tên dự phòng không ghi % cao hơn nó, từ
    LEAST mới giữ. -> [{price, off: ATR quanh giá, chance: % hiện ra, raw: số thô}]."""
    out = []
    for k, d in enumerate(found):
        chance = calibrated(frame, d["chance"], ahead) if not k else min(d["chance"], out[0]["chance"])
        if k and chance < LEAST:
            continue
        out.append({"price": d["price"], "off": (d["price"] - price) / atr, "chance": chance, "raw": d["chance"]})
    return out


def reliable(n, arrows):
    """Mũi tên được vẽ ở tầm n (RELY): mũi tên chính khi % hiện ra từ ngưỡng của nó, mũi tên dự phòng chỉ khi mũi tên chính được vẽ và
    % của nó từ ngưỡng dự phòng. arrows: arrows_of, mũi tên chính đứng đầu."""
    main, side = RELY.get(n, (None, None))
    if not arrows or main is None or arrows[0]["chance"] < main:
        return []
    return arrows[:1] + ([] if side is None else [a for a in arrows[1:] if a["chance"] >= side])


# ---------- Dự đoán AI: một đường giá theo vùng cung cầu và xu hướng SMC (người dùng chọn 26/12/2026, xem cung_cau.py) ----------
def smc_of(s, i):
    """SMC ở nến i, chỉ từ SMC_BARS nến gần nhất (price_action.py; trang vẽ bằng indicators/smc.js trên cùng cửa sổ):
    {trend, zones, levels}, giá như nến."""
    lo = max(0, i - SMC_BARS + 1)
    candles = [[0, s.open[k], s.high[k], s.low[k], s.close[k], s.volume[k]] for k in range(lo, i + 1)]
    swings_, atrs = price_action.pivots(candles), wyckoff_atr(candles)
    struct = price_action.structure(candles, swings_)
    pace = {**leg_pace(swings_, struct, s.atr[lo:i + 1]), "push_ref": LEG_SPEED["push"], "pull_ref": LEG_SPEED["pull"]}
    return {"trend": struct["trend"], "zones": price_action.zones(candles, atrs, struct), "levels": price_action.levels(candles, swings_, atrs),
            "pace": pace}


def leg_pace(swings_, struct, atr):
    """Nhịp SMC trong cửa sổ: đỉnh, đáy xoay xen kẽ (cùng loại liền nhau thì giữ điểm xa hơn); nhịp đẩy là nhịp có lần phá cấu trúc cùng
    chiều, còn lại là nhịp hồi. atr: ATR từng nến của cửa sổ. -> {push, pull: tốc độ trung vị (ATR/nến), size, back: quãng trung vị
    của nhịp đẩy, nhịp hồi (ATR)}; loại nào ít hơn MIN_LEGS nhịp thì lấy số chung LEG_SPEED, LEG_SIZE, LEG_BACK."""
    alt = []
    for p in swings_:
        if alt and alt[-1]["kind"] == p["kind"]:
            if (p["price"] - alt[-1]["price"]) * (1 if p["kind"] == "H" else -1) > 0:
                alt[-1] = p
        elif not alt or alt[-1]["i"] != p["i"]:
            alt.append(p)
    speeds, sizes = {"push": [], "pull": []}, {"push": [], "pull": []}
    for a, b in zip(alt, alt[1:]):
        if not atr[a["i"]]:
            continue
        way, move = (1 if b["price"] > a["price"] else -1), abs(b["price"] - a["price"]) / atr[a["i"]]
        kind = "push" if any(a["i"] < x["i"] <= b["i"] and x["way"] == way for x in struct["breaks"]) else "pull"
        speeds[kind].append(move / (b["i"] - a["i"]))
        sizes[kind].append(move)
    out = {k: statistics.median(v) if len(v) >= MIN_LEGS else LEG_SPEED[k] for k, v in speeds.items()}
    out["size"] = statistics.median(sizes["push"]) if len(sizes["push"]) >= MIN_LEGS else LEG_SIZE
    out["back"] = statistics.median(sizes["pull"]) if len(sizes["pull"]) >= MIN_LEGS else LEG_BACK
    return out


def ai_zones(s, i, smc):
    """Vùng cung cầu ở nến i (giá như nến): vùng cổ điển còn mới tính sẵn (s.sd: khung ngày sinh trong cung_cau.LOOK nến, khung tuần
    trong cung_cau.LOOK_WEEK tuần), cộng order block, FVG của SMC (smc_of) mà giá đã rời đi và chưa quay lại chạm mép gần (vùng đang
    được chạm lần đầu ở chính nến i vẫn tính), cộng các mức (cung_cau.levels: 5 đỉnh, 5 đáy cấu trúc SMC, cản cứng, VPVR; trên giá là
    cản, dưới giá là đỡ). Bỏ vùng giá đã đóng cửa qua mép xa. Gộp các vùng, mức cùng phía cách nhau ≤ cung_cau.JOIN ATR (người dùng
    27/12/2026: tôn trọng đỉnh cũ, VPVR, chỉ báo). -> [{way, prox, dist, week, kind, i, src, points}]."""
    c, lo, found = s.close[i], max(0, i - SMC_BARS + 1), []
    for z in s.sd:
        age = i - z["from"]
        if 0 <= age <= (cung_cau.LOOK_WEEK * 5 if z["week"] else cung_cau.LOOK) and (z["touch"] is None or z["touch"] >= i):
            found.append({k: z[k] for k in ("way", "prox", "dist", "week", "kind", "i")})
    for lv in cung_cau.levels(s.peaks, s.hard_piv, s.rows, i, s.atr[i], s.close):
        way = -1 if lv["price"] > c else 1
        found.append({"way": way, "prox": lv["price"], "dist": lv["price"], "week": False, "kind": lv["kind"], "i": lv["i"], "src": {lv["src"]},
                      "major": lv.get("major", False), "strong": lv.get("strong", False)})
    for z in smc["zones"]:
        j, way = lo + z["i"], z["way"]
        prox, dist = (z["high"], z["low"]) if way > 0 else (z["low"], z["high"])
        zone = {"way": way, "prox": prox, "dist": dist, "week": False, "kind": "OB" if z["kind"] == "order block" else "FVG", "i": j}
        if z["kind"] == "FVG":
            left = j + 1  # nến sau nến dịch chuyển là mép của FVG
        else:
            left = next((k for k in range(j + 1, i + 1) if (s.low[k] > prox if way > 0 else s.high[k] < prox)), None)
        if left is None or left >= i:
            continue
        touch = cung_cau.first_touch(zone, s.hl, left + 1, i)
        if touch is None or touch == i:
            found.append(zone)
    found = [z for z in found if (c - z["dist"]) * z["way"] >= 0]
    return cung_cau.merge(found, cung_cau.JOIN * s.atr[i])


def tired_of(s, i):
    """Dấu hiệu động lượng yếu ở nến i, chỉ từ nến ≤ i (người dùng 27/12/2026, áp theo lý thuyết; số đo trong docs). Đà tăng yếu: RSI14 từ
    RSI_HIGH trong TIRED_BARS nến gần nhất; MACD cắt xuống đường tín hiệu (cột MACD từ dương về ≤ 0) trong TIRED_BARS nến; cột MACD dương
    nhỏ dần 3 nến liền. Đà giảm yếu ngược lại. -> {1: số dấu hiệu đà tăng yếu, −1: số dấu hiệu đà giảm yếu}."""
    lo, hist = max(1, i - TIRED_BARS + 1), s._hist
    rsis = [v for v in s._rsi[lo:i + 1] if v is not None]

    def count(way):
        n = int(bool(rsis) and (max(rsis) >= RSI_HIGH if way > 0 else min(rsis) <= RSI_LOW))
        n += any(hist[k - 1] is not None and hist[k] is not None and hist[k - 1] * way > 0 >= hist[k] * way for k in range(lo, i + 1))
        last = hist[max(0, i - 2):i + 1]
        if len(last) == 3 and None not in last:
            a, b, c = (v * way for v in last)
            n += a > b > c and a > 0  # cột cùng chiều nhỏ dần (nến cuối có thể đã đổi dấu)
        return n

    return {1: count(1), -1: count(-1)}


def sigma_of(s, i):
    """σ của dải quanh đường AI: độ lệch chuẩn của AI_SIGMA_N thay đổi giá đóng cửa gần nhất, ATR; None khi chưa đủ nến."""
    if i < AI_SIGMA_N or not s.atr[i]:
        return None
    return statistics.pstdev([b - a for a, b in zip(s.close[i - AI_SIGMA_N:i], s.close[i - AI_SIGMA_N + 1:i + 1])]) / s.atr[i]


def ai_of(s, i, band=None, lead=None):
    """Dự đoán AI ở nến i: MỘT đường giá H nến theo cung cầu, người dùng chọn 26/12/2026 (xem cung_cau.py): vùng cung cầu cổ điển +
    SMC còn mới, đa khung, hợp lưu với 5 đỉnh, 5 đáy cấu trúc SMC gần nhất, cản cứng, VPVR (ai_zones); chỉ vùng từ cung_cau.STRONG điểm;
    xu hướng là lần phá cấu trúc gần nhất của SMC trên SMC_BARS nến; thời gian nhịp theo cung_cau.TRAVEL và tốc độ nhịp SMC của mã
    (leg_pace); đường do cung_cau.project vẽ, không ra ngoài band. Động lượng yếu (tired_of) chỉ ghi để xem, không rút ngắn nhịp nữa
    (người dùng tối 27/12/2026: "để học máy quyết"; đo trên 120 mã luật này ngược ở xu hướng tăng). Chỉ giữ AI_ZONES vùng gần giá nhất
    mỗi phía, cách giá trong cung_cau.FAR ATR.
    band: vùng vận động [[thấp, cao]] ở nến 1…H (plan_of, ATR quanh giá) hoặc None. lead: chiều học máy tin cao (ml_at) hoặc None:
    nhịp đầu đi theo chiều này.
    Từ 28/12/2026 (người dùng: gặp cản / hỗ trợ thì yếu lại, đi ngang 3–5 phiên rồi vượt hoặc quay đầu, đo bằng thanh khoản, nến, cung
    cầu; quay đầu về Kijun, mây mỏng, cung cầu, SMC hoặc theo mẫu hình): truyền thêm thanh khoản và nến hiện tại (cung_cau.force_of), Kijun
    và mây mỏng (ai_aims), số nến giá đã nằm ở vùng đang đứng (stay).
    -> {trend, zones: [{way, prox, dist, week, kind, i, ...}] (giá như nến), legs (cung_cau.project; zone là chỉ số trong zones), path: giá
    ở nến 1…H, ATR quanh giá; tired: tired_of; sigma: sigma_of (dải ± AI_SIGMA_K × sigma × √h quanh đường); lead: cung_cau.project;
    force: cung_cau.force_of; aims: ai_aims (giá như nến); pace: tốc độ, quãng nhịp SMC (leg_pace)}. Mỗi vùng có thêm stay (stay_of).
    Trang dùng zones, pace, aims, force, lead để dựng lại đường bằng cung_cau.js khi người dùng vẽ hình (28/12/2026)."""
    c, atr = s.close[i], s.atr[i]
    smc, tired = smc_of(s, i), tired_of(s, i)
    near = [z for z in ai_zones(s, i, smc) if z["points"] >= cung_cau.STRONG and abs(z["prox"] - c) <= cung_cau.FAR * atr]
    zones = []
    for way in (-1, 1):
        zones += sorted((z for z in near if z["way"] == way), key=lambda z: abs(z["prox"] - c))[:AI_ZONES]
    zones = [dict(z, stay=stay_of(s, i, z)) for z in zones]
    offs = [dict(z, prox=(z["prox"] - c) / atr, dist=(z["dist"] - c) / atr) for z in zones]
    force, aims = cung_cau.force_of(s.high, s.low, s.close, s.volume, i), ai_aims(s, i)
    out = cung_cau.project(smc["trend"], offs, smc["pace"], H, bound=band, lead=lead, force=force,
                           aims=[dict(a, price=(a["price"] - c) / atr) for a in aims])
    return {"trend": smc["trend"], "zones": zones, "legs": out["legs"], "path": out["path"], "tired": tired, "sigma": sigma_of(s, i),
            "lead": out["lead"], "force": force, "aims": aims, "pace": smc["pace"]}


def stay_of(s, i, zone):
    """Số nến liền nhau tính tới nến i (nhiều nhất cung_cau.SIDE_BARS[1]) giá đóng cửa nằm ở vùng (giữa hai mép, hoặc cách mép gần ≤
    cung_cau.TOUCH ATR): giá đã đi ngang ở vùng chừng ấy nến thì phần đi ngang của đường ngắn đi."""
    lo, hi = sorted((zone["prox"], zone["dist"]))
    pad, n = cung_cau.TOUCH * s.atr[i], 0
    while n < cung_cau.SIDE_BARS[1] and i - n >= 0 and lo - pad <= s.close[i - n] <= hi + pad:
        n += 1
    return n


def ai_aims(s, i):
    """Đích của nhịp quay đầu ngoài vùng cung cầu (người dùng 28/12/2026: "bật lại theo Kijun hoặc mây mỏng"): Kijun ở nến i (đường
    Kijun của trang này) và giữa chỗ mây mỏng hoặc khe mây trong H nến tới (thin_cloud). -> [{price (giá như nến), kind}]."""
    out = []
    kijun = s.line["kijun"][i]
    if kijun is not None:
        out.append({"price": kijun, "kind": "Kijun"})
    cloud = thin_cloud(s, i)
    if cloud:
        out.append({"price": (cloud["from"] + cloud["to"]) / 2, "kind": "khe mây" if cloud["twist"] else "mây mỏng"})
    return out


def main_aim(plan):
    """Kịch bản dễ xảy ra nhất: 0 vùng trên, 1 vùng dưới, 2 không chạm vùng nào; kèm xác suất của nó."""
    told = [a["chance"] for a in plan["aims"]] + [plan["still"]]
    best = max(range(3), key=told.__getitem__)
    return best, told[best]


def path_of(plan):
    """Đường giá chính, ATR quanh giá: mũi tên giá chính đi thẳng từ giá hiện tại tới mức của nó ở nến H, như web (từ 25/12/2026;
    trước đó là đường tới đích của kịch bản chạm vùng). Không có mũi tên nào thì đứng yên."""
    if not plan["dest"]:
        return [0.0] * H
    goal = plan["dest"][0]["off"]
    return [goal * h / H for h in range(1, H + 1)]


# ---------- Dữ liệu một mã ----------
def utc_day(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).date()


class Series:
    """Nến của một mã ở một khung cùng mọi thứ tính sẵn. Giá trị tại i chỉ phụ thuộc nến ≤ i.

    begin: nến đầu tiên cần dự phóng. Trước START thì chưa đủ nến cho bộ tín hiệu của cách C.
    zones: Kijun và mây mỏng của năm khung (zone_rows), ends: lúc từng nến ở đây đóng cửa. frame: khung của mã này.
    """

    def __init__(self, name, candles, begin=START, zones=None, ends=None, frame="", clouds=None):
        self.name, self.frame, self.zones, self.ends, self.clouds = name, frame, zones or {}, ends, clouds or {}
        self.day = [c["key"] if "key" in c else utc_day(c["time"]).isoformat() for c in candles]
        self.index = {d: i for i, d in enumerate(self.day)}
        self.open = [float(c["open"]) for c in candles]
        self.high = [float(c["high"]) for c in candles]
        self.low = [float(c["low"]) for c in candles]
        self.close = [float(c["close"]) for c in candles]
        self.volume = [float(c.get("volume") or 0) for c in candles]
        high, low, close = self.high, self.low, self.close

        self.line = {key: midline(high, low, n) for key, n in LINES}
        self.line["spanA"] = [
            None if t is None or k is None else (t + k) / 2 for t, k in zip(self.line["tenkan"], self.line["kijun"])
        ]
        self.line["price"] = close
        self.atr = [None] + smooth(true_range(high, low, close), 14, 1 / 14)

        fast, slow = smooth(close, 12, 2 / 13), smooth(close, 26, 2 / 27)
        macd = [f - s for f, s in zip(fast[25:], slow[25:])]
        signal = smooth(macd, 9, 2 / 10)
        self._hist = [None] * 25 + [None if s is None else m - s for m, s in zip(macd, signal)]
        self._rsi = rsi(close)
        self._week_tenkan = midline(high, low, 85)  # với nến ngày: 17 tuần
        self._week_kijun = midline(high, low, 130)  # với nến ngày: 26 tuần
        self._cut_segments()
        self.swings = swings(self)
        self.bands = bollinger(close)
        # Dự đoán AI (ai_of): vùng cung cầu cổ điển tính sẵn trên cả chuỗi (cung_cau.base_zones chỉ nhìn nến tới nến bứt phá), kèm nến
        # đầu tiên giá quay lại chạm mép gần (vùng còn mới khi chưa chạm). Khung Ngày thêm vùng khung tuần, chỉ từ tuần đã đóng.
        rows = [(c.get("time", 0), o, h, l, cl, v) for c, o, h, l, cl, v in zip(candles, self.open, high, low, close, self.volume)]
        self.hl = list(zip(high, low))
        self.sd = cung_cau.base_zones(rows, wyckoff_atr(rows))
        for z in self.sd:
            z.update({"from": z["out"], "touch": cung_cau.first_touch(z, self.hl, z["out"] + 1), "week": False})
        if frame == "D":
            self.sd += cung_cau.week_zones(rows)
        # Mức đã qua đo (cung_cau.levels): đỉnh/đáy cũ, đỉnh đáy xoay cho hỗ trợ/cản cứng tính một lần trên cả chuỗi, mỗi điểm chỉ dùng sau
        # khi đủ nến bên phải; VPVR tính lúc cần trên rows
        self.rows = rows
        self.peaks = price_action.pivots(rows, cung_cau.PEAK_N)
        self.hard_piv = price_action.pivots(rows, cung_cau.HARD_N)

        self.flat = [None] * len(close)  # cách A tại mỗi phiên: [đường][h-1]
        self.x = [None] * len(close)  # tín hiệu tại mỗi phiên
        for i in range(begin, len(close)):
            self.flat[i] = [project_flat(high, low, close, i, n) if i >= n - 1 else None for _, n in LINES]
            if i >= START:
                self.x[i] = self._features(i)

    def frames_at(self, i):
        """Kijun và mây mỏng của năm khung, chỉ từ nến đã đóng lúc nến i đóng -> [(khung, Kijun, thin_cloud hoặc None)]."""
        at = [(frame, rows, bisect_right(closed, self.ends[i])) for frame, (closed, rows) in self.zones.items()]
        return [(frame, *rows[k - 1]) for frame, rows, k in at if k]

    def up_cloud(self, i):
        """Điểm mây (cloud_score) của khung lớn hơn kế tiếp lúc nến i đóng, chỉ từ nến đã đóng của khung đó; None khi không có khung đó."""
        up = AI_UP.get(self.frame)
        if up not in self.clouds:
            return None
        closed, rows = self.clouds[up]
        k = bisect_right(closed, self.ends[i])
        return cloud_score(rows[k - 1], self.close[i]) if k else 0

    def _cut_segments(self):
        """Mọi đoạn giá H nến cho cách M, tính bằng ATR quanh giá ở nến j ngay trước đoạn. Đoạn j cần nến tới j + H.

        past_close[h-1][j]: giá đóng cửa nến thứ h của đoạn. past_range[h-1]: (đỉnh, đáy) theo j của riêng nến đó.
        live: nến đầu tiên có ATR dùng được (giá đóng băng thì ATR bằng 0).
        """
        close, atr, size = self.close, self.atr, max(0, len(self.close) - H)
        self.live = next((j for j, v in enumerate(atr) if v), len(atr))
        scale = [(c, 1 / a if a else 0.0) for c, a in zip(close[:size], atr)]
        near = lambda values, h: [(v - c) * k for v, (c, k) in zip(values[h : h + size], scale)]  # noqa: E731
        self.past_close = [near(close, h) for h in range(1, H + 1)]
        self.past_range = [(near(self.high, h), near(self.low, h)) for h in range(1, H + 1)]

    def _features(self, i):
        c, atr, close, line = self.close[i], self.atr[i], self.close, self.line
        tenkan, kijun, span_b = line["tenkan"][i], line["kijun"][i], line["spanB"][i]
        dg65, dg129 = line["dg65"][i], line["dg129"][i]
        cloud_a, cloud_b = line["spanA"][i - SHIFT], line["spanB"][i - SHIFT]  # mây đang nằm ở phiên i
        last20 = close[i - 19 : i + 1]
        mean = sum(last20) / 20
        sd = math.sqrt(sum((v - mean) ** 2 for v in last20) / 20) or atr
        hi, lo = max(self.high[i - 19 : i + 1]), min(self.low[i - 19 : i + 1])
        daggers = (dg65, dg129)
        raw = (
            (c - close[i - 5]) / atr, (c - close[i - 20]) / atr, (c - close[i - 60]) / atr, slope(close, i) / atr,
            (c - tenkan) / atr, (c - kijun) / atr, (c - span_b) / atr, (c - dg65) / atr, (c - dg129) / atr,
            (tenkan - kijun) / atr, (dg65 - dg129) / atr,
            (dg65 - line["dg65"][i - 10]) / atr, (dg129 - line["dg129"][i - 10]) / atr,
            (c - (cloud_a + cloud_b) / 2) / atr, (cloud_a - cloud_b) / atr,
            (self._rsi[i] - 50) / 10, self._hist[i] / atr, (c - mean) / sd,
            atr / (sum(self.atr[i - 59 : i + 1]) / 60) - 1, (c - lo) / ((hi - lo) or atr) - 0.5,
            min([(c - d) / atr for d in daggers if d <= c], default=5.0),
            min([(d - c) / atr for d in daggers if d > c], default=5.0),
            (c - self._week_tenkan[i]) / atr, (c - self._week_kijun[i]) / atr,
        )
        return [max(-10.0, min(10.0, v)) for v in raw]


# ---------- Cách C: Ridge cộng dồn ----------
class Sums:
    """Tổng cộng dồn đủ để giải hồi quy, nên học lại ở mỗi mốc không phải duyệt lại mọi mẫu."""

    def __init__(self):
        self.n = 0
        self.x = [0.0] * K
        self.y = [0.0] * (len(LINES) * H)
        self.xx = [[0.0] * K for _ in range(K)]
        self.xy = [[0.0] * (len(LINES) * H) for _ in range(K)]

    def add(self, x, y):
        self.n += 1
        self.x = [a + b for a, b in zip(self.x, x)]
        self.y = [a + b for a, b in zip(self.y, y)]
        for j, v in enumerate(x):
            self.xx[j] = [a + v * b for a, b in zip(self.xx[j], x)]
            self.xy[j] = [a + v * b for a, b in zip(self.xy[j], y)]

    def copy(self):
        out = Sums.__new__(Sums)
        out.n, out.x, out.y = self.n, self.x, self.y  # add() tạo list mới nên dùng chung được
        out.xx, out.xy = list(self.xx), list(self.xy)
        return out


def invert(matrix):
    """Nghịch đảo ma trận đối xứng xác định dương (Gauss–Jordan)."""
    n = len(matrix)
    a = [list(row) + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(matrix)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[piv] = a[piv], a[col]
        p = a[col][col]
        a[col] = [v / p for v in a[col]]
        for r in range(n):
            f = a[r][col]
            if r != col and f:
                a[r] = [v - f * w for v, w in zip(a[r], a[col])]
    return [row[n:] for row in a]


def solve_ridge(s):
    """Sums -> [(b, [w…])] cho từng (đường, h). Tín hiệu được chuẩn hóa trước khi co."""
    n = s.n
    mu = [v / n for v in s.x]
    sd = [math.sqrt(max(s.xx[j][j] / n - mu[j] ** 2, 1e-12)) for j in range(K)]
    corr = [[(s.xx[i][j] / n - mu[i] * mu[j]) / (sd[i] * sd[j]) + (RIDGE if i == j else 0) for j in range(K)] for i in range(K)]
    inv = invert(corr)
    out = []
    for q in range(len(s.y)):
        my = s.y[q] / n
        r = [(s.xy[j][q] / n - mu[j] * my) / sd[j] for j in range(K)]
        w = [sum(a * b for a, b in zip(row, r)) / sd[j] for j, row in enumerate(inv)]
        out.append((my - sum(a * b for a, b in zip(w, mu)), w))
    return out


def fit(now, snapshots):
    """Học trên toàn bộ mẫu tới lúc này; λ đo bằng mô hình học trên ~70% đầu, thử trên phần còn lại."""
    past = min(snapshots, key=lambda s: abs(s.n - 0.7 * now.n))
    n = now.n - past.n
    if past.n < 500 or n < 200:
        return None
    dx = [a - b for a, b in zip(now.x, past.x)]
    dxx = [[a - b for a, b in zip(r1, r2)] for r1, r2 in zip(now.xx, past.xx)]
    lam = []
    for q, (b, w) in enumerate(solve_ridge(past)):
        dy = now.y[q] - past.y[q]
        hit = b * dy + sum(w[j] * (now.xy[j][q] - past.xy[j][q]) for j in range(K))
        size = b * b * n + 2 * b * sum(u * v for u, v in zip(w, dx))
        size += sum(w[j] * sum(u * v for u, v in zip(w, dxx[j])) for j in range(K))
        lam.append(max(0.0, min(1.0, hit / size)) if size > 0 else 0.0)
    return [(la * b, [la * v for v in w]) for la, (b, w) in zip(lam, solve_ridge(now))]


# ---------- Chạy tiến theo thời gian ----------
def forecast_at(s, i, model):
    """Mọi cách dự phóng tại phiên i: ({cách: [đường][h-1]}, đường của kịch bản giá chính, mây phía trước, kịch bản).

    Đường chưa đủ nến là None. Cách M chỉ có Tenkan, Kijun; nó, đường giá và kịch bản vắng mặt khi mã chưa đủ đoạn giá cũ.
    Phần tử cuối: {plan: plan_of hoặc None, pass: khả năng vượt DG65, DG129}.
    """
    path = project_price(s.close, i)
    flat = s.flat[i]
    trend = [project_trend(s.high, s.low, s.close, i, n, path) if f else None for f, (_, n) in zip(flat, LINES)]
    learned = flat
    if model and s.x[i]:
        x, atr = s.x[i], s.atr[i]
        learned = []
        for li in range(len(LINES)):
            row = model[li * H : (li + 1) * H]
            learned.append([f + atr * (b + sum(u * v for u, v in zip(w, x))) for f, (b, w) in zip(flat[li], row)])
    both = [[(c + t) / 2 for c, t in zip(cr, tr)] if cr else None for cr, tr in zip(learned, trend)]
    wide = []
    for (key, n), f, t in zip(LINES, flat, trend):
        w = project_wide(s.high, s.low, s.close, i, n, s.atr[i]) if f else None
        wide.append([v + LEAN[key] * (b - a) for v, a, b in zip(w, f, t)] if f else None)
    ways = {"A": flat, "T": trend, "C": learned, "B": both, "N": wide}

    scene, path, plan, passed = scenarios(s, i), None, None, [None, None]
    if scene:
        c, atr = s.close[i], s.atr[i]
        lines = [lines_of(s, i, scene, key) for key in SIMULATED]
        plan, weights = plan_of(s, i, scene, lines[1])
        half = sum(weights) / 2
        ways["M"] = [[c + atr * weighted_median(row, weights, half) for row in line] for line in lines]
        path = [c + atr * v for v in path_of(plan)]
        daggers = [s.line[key][i] for key in ("dg65", "dg129")]
        passed = [None if d is None else chance_of(scene, (d - c) / atr) for d in daggers]
    cloud = scene and scene["cloud"]
    return ways, path, cloud and {**cloud, "through": scene["through"]}, {"plan": plan, "pass": passed}


def walk_forward(series, first_day, begin=START):
    """Đi từng phiên từ cũ tới mới. Trả {mã: {i: (dự phóng đã chọn, đường giá, chữ cái cách đã chọn, mây, kịch bản)}}, xem forecast_at.

    first_day: ngày đầu tiên cần dự phóng (đã gồm đoạn chạy trước WARM). begin: như của Series.
    """
    days = sorted({d for s in series for d in s.day})
    sums, snapshots, model = Sums(), [], None
    miss = [dict.fromkeys(METHODS, 0.0) for _ in LINES]  # sai số cộng dồn của từng cách, từng đường
    pick = list(DEFAULT_PICK)
    waiting = {s.name: {} for s in series}  # dự phóng chờ đủ H phiên để chấm điểm
    out = {s.name: {} for s in series}

    for count, day in enumerate(days):
        today = [(s, s.index[day]) for s in series if day in s.index]
        for s, i in today:
            j = i - H  # phiên mà H phiên sau nó vừa có đủ kết quả
            if j >= START:
                atr = s.atr[j]
                sums.add(s.x[j], [
                    (s.line[key][j + h] - s.flat[j][li][h - 1]) / atr
                    for li, (key, _) in enumerate(LINES) for h in range(1, H + 1)
                ])
            done = waiting[s.name].pop(j, None)
            if done:
                for li, (key, _) in enumerate(LINES):
                    if key in SIMULATED or not done["A"][li]:
                        continue
                    real = s.line[key][j + 1 : i + 1]
                    for m in METHODS:
                        miss[li][m] += sum(abs(f - r) for f, r in zip(done[m][li], real)) / s.atr[j]
        if count % REFIT == 0:
            pick = [min(METHODS, key=row.get) if any(row.values()) else pick[li] for li, row in enumerate(miss)]
            if sums.n:
                if day >= first_day or model is None:
                    model = fit(sums, snapshots) if snapshots else None
                snapshots.append(sums.copy())
        if day < first_day:
            continue
        for s, i in today:
            if i < begin:
                continue
            ways, path, cloud, scene = forecast_at(s, i, model)
            waiting[s.name][i] = ways
            used = [m if m in ways else "N" for m in pick]
            out[s.name][i] = ([ways[m][li] for li, m in enumerate(used)], path, "".join(used), cloud, scene)
    return out


# ---------- Khe mây, xu hướng ----------
def cloud_gap(s, i):
    """Giá vừa vượt mây và mây trong H nến tới xoắn đổi màu ở chỗ mỏng -> khe mây gần nhất, nếu có.

    Trả {"k": số nến nữa tới khe, "level": giá ở khe, "dir": 1 khe nằm trên giá / -1 nằm dưới}, hoặc None.
    Mây tới là Senkou A, B đã tính từ các nến ≤ i nên không phải dự phóng.
    "Vừa vượt": đang đóng cửa ngoài mây, và trong 26 nến qua từng đóng cửa trong mây hoặc ở phía bên kia.
    """
    a, b, close, atr = s.line["spanA"], s.line["spanB"], s.close, s.atr[i]
    if i < 2 * SHIFT or b[i - 2 * SHIFT] is None:
        return None
    side = lambda j: (close[j] > max(a[j - SHIFT], b[j - SHIFT])) - (close[j] < min(a[j - SHIFT], b[j - SHIFT]))  # noqa: E731
    here = side(i)
    if not here or all(side(j) == here for j in range(i - SHIFT, i)):
        return None
    width = [a[j] - b[j] for j in range(i - SHIFT, i - SHIFT + H + 1)]  # bề dày có dấu của mây tại nến i, i+1, … i+H
    color = width[0]
    for k in range(1, H + 1):
        if width[k] * color < 0:
            if min(abs(width[k]), abs(width[k - 1])) >= THIN * atr:
                return None  # đổi màu bằng một bước nhảy: không có chỗ mây mỏng
            j = i - SHIFT + k
            level = (a[j] + b[j] + a[j - 1] + b[j - 1]) / 4
            if abs(level - close[i]) < NEAR * atr:
                return None
            return {"k": k, "level": level, "dir": 1 if level > close[i] else -1}
        color = width[k] or color
    return None


def thin_cloud(s, i):
    """Chỗ mây mỏng trong H nến tới, nhìn từ nến i: khe đổi màu gần nhất, không có thì chỗ mỏng nhất.

    Trả {"k": số nến nữa, "from", "to": hai mép mây ở đó, "twist": có đổi màu không}, hoặc None.
    Khác cloud_gap: không đòi giá vừa vượt mây, nên khung nào có mây mỏng phía trước đều thấy.
    """
    a, b, atr = s.line["spanA"], s.line["spanB"], s.atr[i]
    now = i - SHIFT
    if now < 0 or a[now] is None or b[now] is None or not atr:
        return None
    width = [a[j] - b[j] for j in range(now, now + H + 1)]
    spot, twist, color = min(range(1, H + 1), key=lambda k: abs(width[k])), False, width[0]
    for k in range(1, H + 1):
        if width[k] * color < 0:
            near = k if abs(width[k]) <= abs(width[k - 1]) or k == 1 else k - 1
            if abs(width[near]) < THIN * atr:
                spot, twist = near, True
                break
        color = width[k] or color
    if abs(width[spot]) >= THIN * atr:
        return None
    edges = a[now + spot], b[now + spot]
    return {"k": spot, "from": min(edges), "to": max(edges), "twist": twist}


def zone_rows(frame, candles):
    """Nhìn từ từng nến đã đóng của một khung -> ([lúc nến đóng], [(Kijun, thin_cloud hoặc None)]). Bỏ các nến chưa đủ dữ liệu."""
    high, low, close = ([float(c[k]) for c in candles] for k in ("high", "low", "close"))
    tenkan, kijun, span_b = (midline(high, low, PERIOD[key]) for key in ("tenkan", "kijun", "spanB"))
    s = SimpleNamespace(atr=[None] + smooth(true_range(high, low, close), 14, 1 / 14),
                        line={"spanA": [None if k is None else (t + k) / 2 for t, k in zip(tenkan, kijun)], "spanB": span_b})
    ready = range(PERIOD["kijun"] - 1, len(candles))
    return [closed_at(frame, candles[i]) for i in ready], [(kijun[i], thin_cloud(s, i)) for i in ready]


def cloud_lines(high, low, close):
    """Mây Trịnh Phát (AI_CLOUD) ở từng nến -> [(đỉnh mây, đáy mây, Tenkan so Kijun, màu mây tương lai, giá đóng cửa 26 nến trước)
    hoặc None khi chưa đủ nến]. Mây ở nến k là Senkou tính từ 26 nến trước, như trên biểu đồ; màu tương lai là Senkou tính ở nến k."""
    tenkan, kijun, span_a, span_b = ta.ichimoku(high, low, *AI_CLOUD)
    b_now, back = ta.midpoint(high, low, AI_CLOUD[2]), AI_CLOUD[3]
    side = lambda v: (v > 0) - (v < 0)  # noqa: E731
    out = []
    for k in range(len(close)):
        if k < back or None in (tenkan[k], kijun[k], span_a[k], span_b[k], b_now[k]):
            out.append(None)
            continue
        out.append((max(span_a[k], span_b[k]), min(span_a[k], span_b[k]), side(tenkan[k] - kijun[k]),
                    side((tenkan[k] + kijun[k]) / 2 - b_now[k]), close[k - back]))
    return out


def cloud_rows(frame, candles):
    """cloud_lines của một khung kèm lúc từng nến đóng: ([lúc nến đóng], [hàng của cloud_lines])."""
    high, low, close = ([float(c[k]) for c in candles] for k in ("high", "low", "close"))
    return [closed_at(frame, c) for c in candles], cloud_lines(high, low, close)


def cloud_score(row, price):
    """Hướng của mây so với giá price: cộng bốn phần, mỗi phần 1 / −1 / 0 (giá trên / dưới / trong mây, Tenkan so Kijun, màu mây
    tương lai, Chikou: giá so giá 26 nến trước); từ ±2 mới tính là có hướng -> 1 / −1 / 0."""
    if not row:
        return 0
    top, bottom, tk, ahead, past = row
    total = (price > top) - (price < bottom) + tk + ahead + (price > past) - (price < past)
    return 0 if abs(total) < 2 else 1 if total > 0 else -1


def band_events(frame, candles):
    """Các lúc dải Bollinger của một khung vừa mở hoặc vừa đóng -> [(từ lúc nào, tới lúc nào, 1 mở / -1 đóng)].

    Mở: dải rộng gấp từ BAND_MOVE lần so với BAND_BACK nến trước; đóng: hẹp lại từng ấy lần. "Vừa" là trong BAND_NEW nến của khung đó.
    Chỉ để cảnh báo sớm trên trang, không đổi đường dự phóng.
    """
    upper, lower = bollinger([float(c["close"]) for c in candles])
    width = [None if u is None else u - v for u, v in zip(upper, lower)]
    out, before = [], 0
    for i in range(BAND_N - 1 + BAND_BACK, len(candles)):
        now, old = width[i], width[i - BAND_BACK]
        way = 0 if not old or not now else 1 if now >= BAND_MOVE * old else -1 if now * BAND_MOVE <= old else 0
        if way and way != before:
            until = closed_at(frame, candles[i + BAND_NEW]) if i + BAND_NEW < len(candles) else math.inf
            out.append((closed_at(frame, candles[i]), until, way))
        before = way
    return out


def pack_bands(frame, candles):
    """band_events cho trang, kèm lúc khung này bắt đầu có dải để so (trước đó thì không biết, không phải là "không mở")."""
    rows = [[start, None if until == math.inf else until, way] for start, until, way in band_events(frame, candles)]
    return {"from": closed_at(frame, candles[BAND_N - 1 + BAND_BACK]), "rows": rows}


def swings(s):
    """(các đỉnh, các đáy): chỉ số nến cao/thấp nhất trong SWING nến mỗi bên. Đỉnh j chỉ được dùng từ nến j + SWING."""
    high, low, w = s.high, s.low, SWING
    tops, bottoms = [], []
    for j in range(w, len(high) - w):
        if high[j] > max(high[j - w : j]) and high[j] >= max(high[j + 1 : j + w + 1]):
            tops.append(j)
        if low[j] < min(low[j - w : j]) and low[j] <= min(low[j + 1 : j + w + 1]):
            bottoms.append(j)
    return tops, bottoms


def trend(s, i, tops, bottoms):
    """Xu hướng nhìn từ nến i: 1 hai đỉnh và hai đáy gần nhất đều cao dần, -1 đều thấp dần, 0 lẫn lộn, None chưa đủ đỉnh, đáy."""
    last2 = lambda idx: idx[max(0, bisect_right(idx, i - SWING) - 2) : bisect_right(idx, i - SWING)]  # noqa: E731
    t, b = last2(tops), last2(bottoms)
    if len(t) < 2 or len(b) < 2:
        return None
    rise = (s.high[t[1]] > s.high[t[0]]) + (s.low[b[1]] > s.low[b[0]])
    fall = (s.high[t[1]] < s.high[t[0]]) + (s.low[b[1]] < s.low[b[0]])
    return 1 if rise == 2 else -1 if fall == 2 else 0


def scan(s):
    """Khe mây của mọi nến: None nếu chưa đủ nến để xét, {} nếu không có."""
    ready = next((i for i, v in enumerate(s.line["spanB"]) if v is not None), len(s.close)) + 2 * SHIFT
    return [None if i < ready else cloud_gap(s, i) or {} for i in range(len(s.close))]


def score_gaps(total, s, gaps, first):
    """Cộng vào total: [khe nằm trên, khe nằm dưới, chạm khe, chạm mức đối xứng, đúng hướng, số mốc giá tăng, số mốc, số mốc của mã nhiều nhất].

    Xét trong H nến sau. Mức đối xứng nằm cách giá đúng bằng khe nhưng ở phía ngược lại: khe mây chỉ thật sự
    hút giá khi được chạm nhiều hơn hẳn mức này. Giá đứng yên tính là không tăng, ở cả "đúng hướng" lẫn mức đoán bừa.
    """
    count = 0
    for i in range(first, len(s.close) - H):
        if gaps[i] is None:
            continue
        c, later = s.close[i], s.close[i + H]
        count += 1
        total[5] += later > c
        total[6] += 1
        if gaps[i]:
            level, way = gaps[i]["level"], gaps[i]["dir"]
            high, low = max(s.high[i + 1 : i + H + 1]), min(s.low[i + 1 : i + H + 1])
            total[0 if way > 0 else 1] += 1
            total[2] += high >= level if way > 0 else low <= level
            total[3] += low <= 2 * c - level if way > 0 else high >= 2 * c - level
            total[4] += (later > c) == (way > 0)
    total[7] = max(total[7], count)


def score_cross(total, s, cuts, first):
    """Đối chiếu khả năng xuyên mây báo ra với kết quả sau H nến. total: các ô chia đều 0–100% [số mốc, Σ báo ra, số lần xuyên thật]."""
    a, b = s.line["spanA"], s.line["spanB"]
    for i, (_, _, _, cloud, *_) in cuts.items():
        if i < first or i + H >= len(s.close) or not cloud or cloud["through"] is None:
            continue
        bars = range(i + 1, i + H + 1)
        if cloud["side"] > 0:
            real = any(s.close[j] < min(a[j - SHIFT], b[j - SHIFT]) for j in bars)
        else:
            real = any(s.close[j] > max(a[j - SHIFT], b[j - SHIFT]) for j in bars)
        tally(total, cloud["through"], real)


def tally(total, told, real):
    cell = total[min(len(total) - 1, int(told * len(total)))]
    cell[0] += 1
    cell[1] += told
    cell[2] += real


def score_pass(total, s, cuts, first):
    """Như score_cross, cho khả năng giá đóng cửa vượt mức hiện tại của dao găm 65 và 129."""
    for i, (*_, scene) in cuts.items():
        if i < first or i + H >= len(s.close):
            continue
        later = s.close[i + 1 : i + H + 1]
        for key, told in zip(("dg65", "dg129"), scene["pass"]):
            if told is not None:
                level = s.line[key][i]
                tally(total, told, max(later) > level if level > s.close[i] else min(later) < level)


def first_touch(s, i, plan):
    """Kịch bản đã xảy ra: (0 chạm vùng trên trước / 1 vùng dưới trước / 2 không chạm vùng nào, sau mấy nến).

    (None, None) = chưa chạm vùng nào và chưa đủ H nến để kết luận.
    """
    c, atr, last = s.close[i], s.atr[i], len(s.close) - 1
    for j in range(i + 1, min(i + H, last) + 1):
        hit = []
        for aim in plan["aims"]:
            way = aim["way"]
            edge, kijun = way * ((s.high if way > 0 else s.low)[j] - c) / atr, way * (s.line["kijun"][j] - c) / atr
            hit.append((aim["fixed"] is not None and edge >= aim["fixed"]) or (aim["own"] and NEAR <= kijun <= edge))
        if any(hit):
            return (0 if s.close[j] > c else 1) if all(hit) else hit.index(True), j - i
    return (2, H) if i + H <= last else (None, None)


def score_scene(total, s, cuts, first):
    """Đối chiếu kịch bản chính với chuyện đã xảy ra. total: {main: các ô như score_cross, range: [số lần giá nằm trong khoảng 80%, số mốc]}."""
    for i, (*_, scene) in cuts.items():
        plan = scene["plan"]
        if i < first or i + H >= len(s.close) or not plan:
            continue
        best, told = main_aim(plan)
        tally(total["main"], told, best == first_touch(s, i, plan)[0])
        low, high = plan["range"]
        total["range"][0] += low <= (s.close[i + H] - s.close[i]) / s.atr[i] <= high
        total["range"][1] += 1


def score_dest(total, s, cuts, first):
    """Đối chiếu mũi tên giá được vẽ (reliable) với giá đóng cửa thật ở nến n của từng tầm; trúng: |mức − giá thật| ≤ TOL × giá thật,
    như web.

    total: {tầm n: [số mốc, số mốc có mũi tên, mũi tên chính trúng, đoán giá đứng yên trúng ở các mốc có mũi tên, tổng % mũi tên chính
    báo ra, số mũi tên dự phòng, số lần chúng trúng]}.
    """
    for i, (*_, scene) in cuts.items():
        plan = scene["plan"]
        for n in CURVES:
            if i < first or i + n >= len(s.close) or not plan:
                continue
            row, real, dest = total[n], s.close[i + n], reliable(n, plan["dests"][n])
            row[0] += 1
            if not dest:
                continue
            hits = [abs(d["price"] - real) <= TOL * real for d in dest]
            row[1] += 1
            row[2] += hits[0]
            row[3] += abs(s.close[i] - real) <= TOL * real
            row[4] += dest[0]["chance"]
            row[5] += len(dest) - 1
            row[6] += sum(hits[1:])


def score_ai(total, s, ais, first):
    """Đối chiếu đường Dự đoán AI với giá đóng cửa thật (người dùng chọn 26/12/2026: sai lệch trung bình và đúng nhịp, không dùng dải).

    total: {tầm n: [số mốc, tổng sai lệch của đường, tổng sai lệch của đường đứng yên, số mốc đường sát giá thật hơn đường đứng yên, số
    mốc có nhịp đầu, số mốc nhịp đầu đúng hướng]}; sai lệch: trung bình |đường − giá đóng cửa thật| ở nến 1…n, % giá lúc dự báo; nhịp đầu
    đúng hướng: giá đóng cửa ở cuối nhịp đầu (nhịp dài hơn n thì ở nến n) nằm về phía nhịp đó đi. Nhịp đầu là nhịp có đi lên hoặc xuống
    đầu tiên: bỏ qua nhịp đi ngang ở vùng giá đang đứng.
    """
    for i, ai in ais.items():
        c, atr = s.close[i], s.atr[i]
        for n in CURVES:
            if i < first or i + n >= len(s.close):
                continue
            row, real = total[n], s.close[i + 1: i + n + 1]
            err = sum(abs(c + atr * v - x) for v, x in zip(ai["path"], real)) / n / c * 100
            still = sum(abs(c - x) for x in real) / n / c * 100
            row[0] += 1
            row[1] += err
            row[2] += still
            row[3] += err < still
            leg = next((x for x in ai["legs"] if x["way"]), None)
            if leg:
                end = min(n, max(1, round(leg["h1"])))
                row[4] += 1
                row[5] += (s.close[i + end] - c) * leg["way"] > 0


# ---------- Chấm điểm ----------
KEYS = ("tenkan", "kijun", "spanA", "spanB", "dg65", "dg129", "price")


def by_key(lines, path):
    """Dự phóng của walk_forward -> {khóa: H giá trị}, thêm Senkou A = (Tenkan + Kijun) / 2."""
    out = {key: lines[li] for li, (key, _) in enumerate(LINES)}  # đường chưa đủ nến: None
    out["spanA"] = [(a + b) / 2 for a, b in zip(out["tenkan"], out["kijun"])]
    out["price"] = path
    return out


def new_score():
    return {k: [[0, 0.0, 0, 0, 0, 0, 0.0, 0] for _ in range(H)] for k in KEYS}


def add_scores(score, s, cuts, first):
    """Cộng kết quả các mốc i ≥ first.

    Ô: [số mốc, Σ|lệch|/ATR, trúng ≤0,5, trúng ≤1, số mốc có đi, đúng hướng, Σ|lệch| nếu giữ nguyên, số mốc của mã nhiều nhất].
    """
    last = len(s.close) - 1
    mine = {k: [0] * H for k in KEYS}
    for i, (lines, path, *_) in cuts.items():
        if i < first:
            continue
        atr = s.atr[i]
        for key, values in by_key(lines, path).items():
            if not values:
                continue
            real, now = s.line[key], s.line[key][i]
            for h in range(1, min(H, last - i) + 1):
                cell = score[key][h - 1]
                err = abs(values[h - 1] - real[i + h]) / atr
                move = (real[i + h] - now) / atr
                cell[0] += 1
                cell[1] += err
                cell[2] += err <= 0.5
                cell[3] += err <= 1
                if abs(move) >= 0.1:  # đường gần như đứng yên thì không có hướng để chấm
                    cell[4] += 1
                    cell[5] += (values[h - 1] - now) * move > 0
                cell[6] += abs(move)
                mine[key][h - 1] += 1
    for key, counts in mine.items():
        for cell, n in zip(score[key], counts):
            cell[7] = max(cell[7], n)


def summarize(score):
    """-> {khóa: [[số mốc, MAE, %≤0,5, %≤1, %đúng hướng, MAE nếu giữ nguyên, số giai đoạn tách rời] theo h]}.

    Các mã chạy cùng nhịp thị trường, nên số giai đoạn tách rời tính theo thời gian (một mã), không cộng các mã.
    Ô chưa có mốc nào đủ kết quả là None.
    """
    out = {}
    for key, cells in score.items():
        out[key] = [
            [n, round(e / n, 3), round(100 * a / n, 1), round(100 * b / n, 1),
             round(100 * ok / moved, 1) if moved else None, round(naive / n, 3), round(most / h, 1)] if n else None
            for h, (n, e, a, b, moved, ok, naive, most) in enumerate(cells, 1)
        ]
    return out


# ---------- Đóng gói cho trang HTML ----------
def future_days(last_day, count):
    day, out = dt.date.fromisoformat(last_day), []
    while len(out) < count:
        day += dt.timedelta(days=1)
        if day.weekday() < 5 and (day.month, day.day) not in FIXED_HOLIDAYS and day.isoformat() not in VN_HOLIDAYS:
            out.append(day.isoformat())
    return out


def future_keys(frame, keys, count):
    """Mốc thời gian của `count` nến tiếp theo, cùng kiểu với `keys` của khung."""
    if frame == "D":
        return future_days(keys[-1], count)
    if frame == "W":
        friday = dt.date.fromisoformat(keys[-1])
        return [(friday + dt.timedelta(weeks=k)).isoformat() for k in range(1, count + 1)]
    if frame == "M":
        year, month, _ = map(int, keys[-1].split("-"))
        return [dt.date(year + (month - 1 + k) // 12, (month - 1 + k) % 12 + 1, 1).isoformat() for k in range(1, count + 1)]
    # Trong phiên: lặp lại các giờ có nến ở ít nhất nửa số phiên gần đây.
    today = keys[-1] // 86400
    recent = [k for k in keys if k // 86400 > today - 30]
    sessions = len({k // 86400 for k in recent})
    slots = sorted(t for t, n in Counter(k % 86400 for k in recent).items() if 2 * n >= sessions)
    out = [today * 86400 + t for t in slots if today * 86400 + t > keys[-1]]
    for day in future_days(utc_day(keys[-1]).isoformat(), count):
        start = int(dt.datetime.fromisoformat(day).replace(tzinfo=dt.timezone.utc).timestamp())
        out += [start + t for t in slots]
    return out[:count]


def closed_at(frame, candle):
    """Lúc nến đóng cửa (unix giây), để biết ở một mốc của khung này thì khung kia đã có những nến nào."""
    return candle["time"] + (900 if frame in INTRADAY else 8 * 3600)  # nến ngày ghi 0 giờ UTC, đóng lúc 15 giờ VN


def exact(v):
    """Giữ phần lẻ (giá điều chỉnh có thể là 43498,75) cho các số trang đem tính lại: làm tròn tới đồng là đủ để đổi vùng đích."""
    v = round(v, 3)
    return int(v) if v == int(v) else v


def pack_zones(name, rows):
    """zone_rows của một khung cho trang: [lúc nến đóng, Kijun] và khi có mây mỏng: [số nến nữa, giá dưới, giá trên, đổi màu]."""
    scale = 100 if name in INDEXES else 1
    spot = lambda z: [z["k"], exact(z["from"] * scale), exact(z["to"] * scale), int(z["twist"])] if z else []  # noqa: E731
    return [[end, exact(kijun * scale), *spot(z)] for end, (kijun, z) in zip(*rows)]


def pack(frame, s, cuts, first, score, gaps, ends, ais):
    """Dữ liệu một mã cho trang: số nguyên (giá × scale), dự phóng lưu dạng chênh lệch so với giá đóng cửa.

    Riêng giá cao, thấp, đóng cửa và Kijun giữ phần lẻ, xem exact.
    """
    scale = 100 if s.name in INDEXES else 1
    start = max(0, first - CONTEXT_BARS)
    r = lambda v: None if v is None else round(v * scale)  # noqa: E731
    full = lambda v: None if v is None else exact(v * scale)  # noqa: E731
    fc, picks, clouds, scenes, passes, turns, dests, bands, ai_rows = [], [], [], [], [], [], [], [], []
    percent = lambda v: None if v is None else round(100 * v)  # noqa: E731
    for i in range(first, len(s.close)):
        lines, path, pick, cloud, scene = cuts[i]
        # [1 mây dưới giá / -1 trên giá / 0 giá trong mây, dày mấy phần mười ATR, khả năng xuyên qua (%)]
        clouds.append([cloud["side"], round(10 * cloud["thick"]), percent(cloud["through"])] if cloud else None)
        # [% không chạm vùng nào, chuyện đã xảy ra, sau mấy nến, rồi vùng trên và vùng dưới: mức giá mũi tên dừng, %, nến mô phỏng chạm,
        #  tên các mốc, mốc cản giữa đường, nến mũi tên dừng]
        plan = scene["plan"]
        scenes.append(plan and [percent(plan["still"]), *first_touch(s, i, plan),
                                *([r(s.close[i] + a["goal"] * s.atr[i]), percent(a["chance"]), a["at"], " + ".join(a["names"]), ", ".join(a["walls"]), a["arrive"]]
                                  for a in plan["aims"])])
        # Vùng thời gian: [số nến nữa, mây mỏng cũng ở đó?, rồi từng số đếm: đỉnh/đáy cách đây mấy nến (âm = đáy), đếm tới số mấy]
        turns.append(plan and [[t["h"], int(t["cloud"]), *(v for j, n, top in t["from"] for v in ((i - j) * (1 if top else -1), n))] for t in plan["turns"]])
        passes.append([percent(v) for v in scene["pass"]])
        # Mũi tên giá đáng tin (reliable) ở từng tầm của CURVES: [[giá ở nến n, % hiện ra, % mô phỏng] (phần nghìn)], chính đứng đầu.
        # Vùng vận động: thấp, cao ở từng nến, so với giá.
        dests.append(plan and [[[r(d["price"]), round(1000 * d["chance"]), round(1000 * d["raw"])] for d in reliable(n, plan["dests"][n])]
                               for n in CURVES])
        bands.append(plan and [r(max(0.0, s.close[i] + v * s.atr[i])) - r(s.close[i]) for row in plan["band"] for v in row])
        # Dự đoán AI (ai_of): [xu hướng, vùng [[chiều, mép gần, mép xa, khung tuần?, tên, nến đầu so với mốc, điểm]], nhịp [[nến đầu, nến
        # cuối, chiều (0: đi ngang), việc, vùng ở cuối nhịp (−1 nếu không có), các vùng phá qua, giá cuối nhịp, bị kéo về mép vùng vận
        # động?, phần điểm vượt / quay đầu ([] nếu không phải nhịp đi ngang: xu hướng, cung cầu, lần thử, thanh khoản, nến), đích của nhịp
        # quay đầu ("" nếu không có)]], [σ của dải (phần nghìn ATR, −1 nếu chưa có), dấu hiệu đà tăng yếu, đà giảm yếu, p học máy (phần
        # nghìn, −1 nếu không có), học máy tin cao?, nhịp đầu theo học máy (0 không, 1 cùng chiều cung cầu, 2 đổi chiều), thanh khoản,
        # nến (1 / 0 / −1, cung_cau.force_of), phần khối lượng phiên tăng (phần nghìn), vị trí giá đóng cửa trong nến (phần nghìn)], rồi
        # đầu vào để trang dựng lại đường bằng cung_cau.js khi có hình vẽ tay ([tốc độ nhịp đẩy, nhịp hồi (ATR/nến), quãng nhịp đẩy, nhịp
        # hồi (ATR)], đích quay đầu [[giá, tên]]), rồi giá ở nến 1…H so với giá. Mỗi vùng có thêm số nến giá đã nằm ở vùng (stay_of).
        a = ais.get(i)
        force = a and a.get("force", {})
        pace = a and a.get("pace")
        ai_rows.append(a and [a["trend"], [[z["way"], r(z["prox"]), r(z["dist"]), int(z["week"]), z["kind"], z["i"] - i, z["points"], z.get("stay", 0)]
                                           for z in a["zones"]],
                              [[round(x["h0"], 2), round(x["h1"], 2), x["way"], x["act"], -1 if x["zone"] is None else x["zone"], x["through"],
                                r(max(0.0, s.close[i] + s.atr[i] * x["v1"])), int(x["capped"]), x.get("why") or [], x.get("aim") or ""]
                               for x in a["legs"]],
                              [-1 if a["sigma"] is None else round(1000 * a["sigma"]), a["tired"][1], a["tired"][-1],
                               -1 if not a.get("ml") else round(1000 * a["ml"][0]), int(bool(a.get("ml") and a["ml"][1])),
                               {None: 0, "cùng": 1, "đổi": 2}[a.get("lead")], force.get("flow", 0), force.get("candle", 0),
                               round(1000 * force.get("share", 0.5)), round(1000 * force.get("clv", 0.0))],
                              [[round(pace[k], 4) for k in ("push", "pull", "size", "back")] if pace else [],
                               [[r(x["price"]), x["kind"]] for x in a.get("aims", [])]],
                              *(r(max(0.0, s.close[i] + s.atr[i] * v)) - r(s.close[i]) for v in a["path"])])
        fc.append([None if v is None else r(v) - r(s.close[i]) for row in (*lines, path) for v in (row or [None] * H)])
        picks.append(pick)
    return {
        "scale": scale,
        "from": s.day[0], "bars": len(s.day),
        "days": s.day[start:] + future_keys(frame, s.day, SHIFT + H),
        "first": first - start, "end": ends[start:],
        "o": [full(v) for v in s.open[start:]], "h": [full(v) for v in s.high[start:]],
        "l": [full(v) for v in s.low[start:]], "c": [full(v) for v in s.close[start:]],
        "v": [round(v) for v in s.volume[start:]], "atr": [r(v) for v in s.atr[start:]],
        "line": {k: [(full if k == "kijun" else r)(v) for v in s.line[k][start:]] for k in KEYS if k != "price"},
        "fc": fc, "pick": picks, "cloud": clouds, "scene": scenes, "turn": turns, "pass": passes, "dest": dests, "band": bands, "ai": ai_rows,
        "stats": summarize(score),
        "gap": [[g["k"], r(g["level"])] if g else None for g in gaps[first:]],
    }


def snapshot(s, cuts, gap):
    """Tình trạng ở nến cuối cho bảng đa khung: giá, mây, dao găm lúc này và sau H nến, khe mây, xu hướng."""
    scale = 100 if s.name in INDEXES else 1
    i = len(s.close) - 1
    r = lambda v: None if v is None else round(v * scale)  # noqa: E731
    lines = by_key(*cuts[i][:2])
    return {
        "at": s.day[i], "scale": scale, "c": r(s.close[i]),
        "cloud": [r(s.line["spanA"][i - SHIFT]), r(s.line["spanB"][i - SHIFT])],
        "dagger": {k: [r(s.line[k][i]), r(lines[k][-1])] if lines[k] else None for k in ("dg65", "dg129")},
        "gap": {**gap, "level": r(gap["level"])} if gap else None,
        "trend": trend(s, i, *s.swings),
    }


# ---------- Lấy nến và gộp khung ----------
def vn_now():
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=7)


def merge(candles, key_of):
    """Gộp các nến liền nhau có cùng key_of(nến) thành một nến. `time` là của nến nhỏ cuối cùng trong đó."""
    out = []
    for c in candles:
        key = key_of(c)
        if out and out[-1]["key"] == key:
            bar = out[-1]
            bar["high"], bar["low"], bar["close"] = max(bar["high"], c["high"]), min(bar["low"], c["low"]), c["close"]
            bar["time"] = c["time"]
            bar["volume"] += c["volume"]
        else:
            out.append({"key": key, **{k: c[k] for k in ("time", "open", "high", "low", "close", "volume")}})
    return out


def unbroken(candles, sessions):
    """Giữ đoạn nến 15 phút liền mạch cuối cùng.

    Trước đoạn đó nguồn chỉ còn vài phiên lẻ (cuối quý) và giá CHƯA điều chỉnh: dùng sẽ ra đường sai.
    sessions: các phiên có nến ngày, tăng dần.
    """
    have = {utc_day(c["time"] + 7 * 3600).isoformat() for c in candles}
    start, gap = None, 0
    for day in reversed(sessions):
        if day in have:
            start, gap = day, 0
        else:
            gap += 1
            if gap > MAX_GAP:
                break
    return [c for c in candles if start and utc_day(c["time"] + 7 * 3600).isoformat() >= start]


def intraday_frame(frame, candles, now):
    """Nến 15 phút -> nến của khung trong phiên, chỉ gồm nến đã đóng. key = giờ VN dạng unix giây."""
    def span(c):
        t = c["time"] + 7 * 3600
        day, hour = t - t % 86400, t % 86400 // 3600
        if frame == "15m":
            return t, t + 900
        if frame == "1h":
            hour = 13 if hour == 12 else hour  # VNINDEX có phiên mở nến chiều lúc 12:45
            return day + hour * 3600, day + (hour + 1) * 3600
        return (day + 9 * 3600, day + 12 * 3600) if hour < 12 else (day + 13 * 3600, day + 15 * 3600)

    clock = int(now.replace(tzinfo=dt.timezone.utc).timestamp())
    return merge([c for c in candles if span(c)[1] <= clock], lambda c: span(c)[0])


def calendar_frame(frame, candles, now):
    """Nến ngày -> nến tuần (key = thứ Sáu) hoặc tháng (key = mùng 1), bỏ tuần/tháng chưa kết thúc."""
    def key_of(day):
        return (day + dt.timedelta(days=4 - day.weekday()) if frame == "W" else day.replace(day=1)).isoformat()

    bars = merge(candles, lambda c: key_of(utc_day(c["time"])))
    closed = now.date() if now.hour >= 15 else now.date() - dt.timedelta(days=1)
    closed = max(closed, utc_day(candles[-1]["time"]))
    if key_of(dt.date.fromisoformat(future_days(closed.isoformat(), 1)[0])) == bars[-1]["key"]:
        bars.pop()
    return bars


def load(client, symbols):
    """-> {mã: nến ngày đã đóng}; mã thiếu dữ liệu thì báo và bỏ."""
    now, out = vn_now(), {}
    for name in symbols:
        try:
            candles = client.candles(name, "D", is_index=name in INDEXES)["candles"]
        except HistoryError as exc:
            print(f"  {name}: bỏ qua, {exc}")
            continue
        # Đang trong phiên thì nến hôm nay chưa đóng: bỏ, chỉ tính trên nến đã đóng.
        if candles and now.hour < 15 and utc_day(candles[-1]["time"]) == now.date():
            candles = candles[:-1]
        if len(candles) < START + WARM + CONTEXT_BARS + 4 * H:
            print(f"  {name}: bỏ qua, chỉ có {len(candles)} phiên")
            continue
        out[name] = candles
        print(f"  {name}: {len(candles)} phiên, {utc_day(candles[0]['time'])} → {utc_day(candles[-1]['time'])}")
    return out


def all_frames(client, daily):
    """{mã: nến ngày} -> {khung: {mã: nến}}. Mã nào quá ít nến ở một khung thì vắng ở khung đó."""
    now = vn_now()
    out = {frame: {} for frame, *_ in FRAMES}
    for name, candles in daily.items():
        out["D"][name] = candles
        for frame in ("W", "M"):
            out[frame][name] = calendar_frame(frame, candles, now)
        end = int(time.time())
        try:
            small = client.candles(name, "15", start=end - 365 * 86400, end=end, is_index=name in INDEXES)["candles"]
        except HistoryError as exc:
            print(f"  {name}: không có khung trong phiên, {exc}")
            continue
        small = [c for c in small if c["volume"]]  # chỉ số có nến rỗng lúc 9:00 và 15:00
        small = unbroken(small, [utc_day(c["time"]).isoformat() for c in candles])
        for frame in INTRADAY:
            out[frame][name] = intraday_frame(frame, small, now)
    return {frame: {n: c for n, c in group.items() if len(c) >= MIN_BARS} for frame, group in out.items()}


# ---------- Chuỗi giá để so tương quan ----------
def sector_rows(universe, candles):
    """Chỉ số từng ngành: lợi suất ngày bình quân theo vốn hóa (composite_index của trang RRG), nối từ 100 -> {ngành: {time: giá trị}}.

    universe: [(mã, ngành, vốn hóa)], candles: {mã: {time: giá đóng cửa}}.
    """
    members = {}
    for symbol, sector, cap in universe:
        if sector and symbol in candles:
            members.setdefault(sector, []).append((cap or 0, symbol))
    out = {}
    for sector, rows in members.items():
        if len(rows) < 2:
            continue  # một mã thì không phải chỉ số ngành
        top = sorted(rows, reverse=True)[:SECTOR_TOP]
        days = sorted({t for _, symbol in top for t in candles[symbol]})
        weights = capped_weights({symbol: float(cap) or 1.0 for cap, symbol in top})
        out[sector] = dict(zip(days, composite_index({symbol: forward_fill(days, candles[symbol]) for _, symbol in top}, weights)))
    return out


def read_store():
    """Đọc kho (chỉ đọc) -> (sector_rows, {mã: {time: giá đóng cửa}} của các mã giao dịch từ PEER_MIN mỗi phiên).

    Ngành không có mã đủ thanh khoản thì vắng.
    """
    from sqlalchemy import func, select

    from app import create_app, db
    from app.models import Candle, Fundamental, Symbol

    with create_app().app_context():
        newest = db.session.scalar(select(func.max(Candle.time)))
        if not newest:
            raise RuntimeError("kho nến trống")
        value = func.avg(Candle.close * Candle.volume)
        traded = dict(db.session.execute(
            select(Candle.symbol, value).where(Candle.time > newest - 30 * 86400).group_by(Candle.symbol).having(value >= PEER_MIN)).all())
        stocks = db.session.execute(
            select(Symbol.symbol, Symbol.group_name, Fundamental.market_cap).outerjoin(Fundamental, Fundamental.ticker == Symbol.ticker)
            .where(Symbol.active.is_(True), Symbol.type != "etf", Symbol.group_name.is_not(None), Symbol.symbol.in_(list(traded)))
        ).all()
        closes = {}
        for symbol, t, close in db.session.execute(select(Candle.symbol, Candle.time, Candle.close).where(Candle.symbol.in_([s for s, *_ in stocks]))):
            closes.setdefault(symbol, {})[t] = close
    return sector_rows([row for row in stocks if traded[row[0]] >= SECTOR_MIN], closes), closes


def key_closes(frame, candles):
    """{mốc thời gian của nến: giá đóng cửa}, cùng kiểu mốc với Series.day."""
    return {c["key"] if "key" in c else utc_day(c["time"]).isoformat(): c["close"] for c in candles}


def compare_rows(frames, indexes, sectors, stocks, now, keep):
    """Chuỗi giá so sánh của từng khung cho trang -> {khung: {days: mốc thời gian, index, sector, stock: {tên: giá}}}.

    indexes: {khung: {chỉ số: nến}}; sectors, stocks: {tên: {time: giá trị}}, chỉ có nến ngày nên chỉ vào khung Ngày, Tuần, Tháng.
    keep: chỉ giữ chừng này mốc cuối, trang không vẽ xa hơn.
    """
    flat = {kind: {name: [{"time": t, **dict.fromkeys(("open", "high", "low", "close"), v), "volume": 0} for t, v in sorted(rows.items())]
                   for name, rows in group.items()} for kind, group in (("sector", sectors), ("stock", stocks))}
    out = {}
    for frame in frames:
        rows = {"index": {n: key_closes(frame, c) for n, c in indexes.get(frame, {}).items()}, "sector": {}, "stock": {}}
        if frame not in INTRADAY:
            rows.update({kind: {n: key_closes(frame, c if frame == "D" else calendar_frame(frame, c, now)) for n, c in group.items()} for kind, group in flat.items()})
        days = sorted({d for group in rows.values() for closes in group.values() for d in closes})[-keep:]
        short = lambda v: None if v is None else float(f"{v:.6g}")  # noqa: E731 — tương quan không cần hơn 6 chữ số
        out[frame] = {"days": days, **{kind: {n: [short(closes.get(d)) for d in days] for n, closes in group.items()} for kind, group in rows.items()}}
    return out


def comparables(client, daily, frames, keep):
    """compare_rows cho 4 chỉ số (nguồn VNDirect), các ngành và các mã ngoài trang (kho của app). Thiếu nguồn nào thì báo rõ và bỏ nguồn đó."""
    missing = [n for n in INDEX_LIST if n not in daily]
    extra = load(client, missing) if missing else {}
    more = all_frames(client, extra) if extra else {}
    indexes = {frame: {n: {**more.get(frame, {}), **group}[n] for n in INDEX_LIST if n in {**more.get(frame, {}), **group}} for frame, group in frames.items()}
    try:
        sectors, stocks = read_store()
        print(f"  {len(sectors)} ngành và {len(stocks)} mã, lấy từ kho nến ngày")
    except Exception as exc:  # noqa: BLE001 — không có kho thì trang vẫn chạy, chỉ thiếu phần so với ngành
        print(f"  Không đọc được kho nến ({type(exc).__name__}): bảng tương quan sẽ không có nhóm ngành và các mã ngoài trang.")
        sectors, stocks = {}, {}
    return compare_rows(frames, indexes, sectors, stocks, vn_now(), keep)


# ---------- Chọn mã mạnh (--manh) ----------
def rated_high():
    """Mã HOSE/HNX đủ thanh khoản mà TradingView chấm từ "Mua" trở lên -> {mã: thông tin}."""
    columns = ["name", "description", "exchange", "close", "average_volume_30d_calc", "Recommend.All",
               "recommendation_mark", "recommendation_total"]
    client, rows, page, total = TradingViewClient(timeout=30), [], 1, 1
    while len(rows) < total:
        total, part = client.scan("vietnam", columns, page=page, limit=500)
        if not part:
            break
        rows += part
        page += 1
    out, liquid = {}, 0
    for r in rows:
        value = (r["close"] or 0) * (r["average_volume_30d_calc"] or 0)
        if r["exchange"] not in ("HOSE", "HNX") or value < MIN_VALUE:
            continue
        liquid += 1
        if (r["Recommend.All"] or 0) >= MIN_RATING:
            out[r["name"]] = {
                "name": r["description"], "value": round(value / 1e9), "rating": round(r["Recommend.All"], 2),
                # Chuyên gia: 1 = mua mạnh … 5 = bán mạnh; phần lớn mã không có ai theo dõi.
                "mark": r["recommendation_mark"], "experts": r["recommendation_total"],
            }
    print(f"  {liquid} mã từ {MIN_VALUE / 1e9:.0f} tỷ đồng/phiên, {len(out)} mã được chấm từ Mua trở lên")
    return out, liquid


def strength(candles, index):
    """Giá mã / VNINDEX thay đổi bao nhiêu % qua từng khoảng STRENGTH, và góc RRG lúc này. Nhận nến ngày."""
    close, base = ({c["time"]: c["close"] for c in rows} for rows in (candles, index))
    days = [d for d in base if d <= candles[-1]["time"]][-STRENGTH[-1] - 1 :]
    bench = [base[d] for d in days]
    price, last = [], None
    for d in days:  # phiên mã không giao dịch thì giữ giá trước
        last = close.get(d, last)
        price.append(last)
    if price[0] is None:
        return None
    ratio = [a / b for a, b in zip(price, bench)]
    point = rrg_series(price, bench, RRG_WINDOW)[-1]
    return {"rs": [round((ratio[-1] / ratio[-1 - n] - 1) * 100, 1) for n in STRENGTH], "quad": quadrant(*point) if point else None}


def pick_strong(client):
    """Mã được chấm từ Mua trở lên VÀ mạnh hơn VNINDEX ở cả 3 lẫn 6 tháng, mạnh nhất đứng đầu.

    Trả ({mã: nến ngày}, thông tin xếp hạng cho trang).
    """
    print("Lọc theo điểm kỹ thuật TradingView...")
    rated, liquid = rated_high()
    print("Lấy nến ngày từ VNDirect...")
    index = load(client, ["VNINDEX"])
    if not index:
        raise SystemExit("Không lấy được VNINDEX để so sức mạnh.")
    found = []
    for name, candles in load(client, rated).items():
        power = strength(candles, index["VNINDEX"])
        if power and min(power["rs"]) > 0:
            found.append((name, candles, {**rated[name], **power}))
        else:
            print(f"  {name}: loại, chưa mạnh hơn VNINDEX ở cả 3 lẫn 6 tháng")
    found.sort(key=lambda item: -sum(item[2]["rs"]))
    rank = {"liquid": liquid, "rated": len(rated), "minValue": round(MIN_VALUE / 1e9), "rows": {n: info for n, _, info in found}}
    return {n: candles for n, candles, _ in found}, rank


def print_rank(rank):
    print(f"\n{'Mã':<6}{'so VNINDEX 3 tháng':>20}{'6 tháng':>10}{'điểm kỹ thuật':>16}{'tỷ/phiên':>10}  góc RRG")
    for name, r in rank["rows"].items():
        print(f"{name:<6}{r['rs'][0]:>+19.1f}%{r['rs'][1]:>+9.1f}%{r['rating']:>16.2f}{r['value']:>10}  {r['quad']}")


def reach(cells):
    """Số nến liên tiếp giữ được tỉ lệ lệch ≤ 1 ATR từ 75% trở lên."""
    for h, cell in enumerate(cells):
        if cell is None or cell[3] < 75:
            return h
    return len(cells)


def print_summary(results):
    print("\nDự phóng đáng tin tới nến thứ mấy (từ 75% số lần lệch ≤ 1 ATR).")
    lines = [k for k in KEYS if k != "price"]
    print(f"{'Khung':<10}{'số mốc':>8}" + "".join(f"{k:>9}" for k in lines))
    for frame, name, *_ in FRAMES:
        if frame in results:
            stats = results[frame]["all"]
            print(f"{name:<10}{stats['tenkan'][0][0]:>8}" + "".join(f"{reach(stats[k]):>9}" for k in lines))


def print_gaps(gaps):
    print(f"\nKhe mây, trong {H} nến sau: giá chạm khe so với chạm mức đối xứng ở phía ngược lại.")
    for frame, name, *_ in FRAMES:
        if frame in gaps and sum(gaps[frame][:2]):
            up, down, hit, mirror, right, *_ = gaps[frame]
            print(f"{name:<10}{up + down:>7} lần   chạm khe {hit / (up + down):.0%}   mức đối xứng {mirror / (up + down):.0%}   đúng hướng {right / (up + down):.0%}")


def print_odds(what, odds):
    print(f"\n{what} trong {H} nến: khả năng báo ra → tỉ lệ đã xảy ra (số mốc).")
    for frame, name, *_ in FRAMES:
        if frame in odds:
            print(f"{name:<10}" + "   ".join(f"{told / n:.0%} → {real / n:.0%} ({n})" for n, told, real in odds[frame] if n))


def print_scenes(scenes, results):
    print_odds("Kịch bản giá chính: giá chạm vùng đó trước", {frame: scene["main"] for frame, scene in scenes.items()})
    print(f"\nGiá sau {H} nến: nằm trong vùng vận động 80% bao nhiêu lần, và cùng phía với mũi tên giá chính bao nhiêu lần.")
    for frame, name, *_ in FRAMES:
        if frame in scenes and scenes[frame]["range"][1]:
            inside, count = scenes[frame]["range"]
            last = results[frame]["all"]["price"][-1]
            print(f"{name:<10}trong khoảng {inside / count:.0%}   cùng phía {last[4] or 0:.0f}%   ({count} mốc)")


def print_dest(dest):
    print(f"\nMũi tên giá được vẽ (RELY): giá đóng cửa nến thứ n trong ±{TOL:.0%} quanh đầu mũi tên, so với đoán giá đứng yên ở cùng mốc.")
    for frame, name, *_ in FRAMES:
        if frame not in dest:
            continue
        cells = [f"T+{n}: có mũi tên {shown / cuts:.0%}, báo {told / shown:.0%} → trúng {main / shown:.0%} (đứng yên {still / shown:.0%})"
                 if shown else f"T+{n}: không vẽ" for n, (cuts, shown, main, still, told, sides, side_hit) in dest[frame].items() if cuts]
        if cells:
            print(f"{name:<10}" + "   ".join(cells))


def print_ai(ai):
    print("\nDự đoán AI: sai lệch trung bình của đường so với giá thật (đường đứng yên), số mốc đường sát hơn, nhịp đầu đúng hướng.")
    for frame, name, *_ in FRAMES:
        if frame not in ai:
            continue
        cells = [f"T+{n}: {err / count:.2f}% ({still / count:.2f}%), sát hơn {closer / count:.0%}, nhịp đầu {right / legs if legs else 0:.0%}"
                 for n, (count, err, still, closer, legs, right) in ai[frame].items() if count]
        if cells:
            print(f"{name:<10}" + "   ".join(cells))


def run_frame(frame, group, bars, zones, clouds, ml=None):
    """Backtest một khung. Chạy trong tiến trình riêng nên nhận và trả dữ liệu thuần. zones: {mã: {khung: zone_rows}},
    clouds: {mã: {khung: cloud_rows}}, ml: ml_rows (chỉ khung Ngày) hoặc None."""
    begin = START if frame == "D" else LOW
    ends = {name: [closed_at(frame, c) for c in candles] for name, candles in group.items()}
    series = [Series(name, candles, begin, zones[name], ends[name], frame, clouds[name]) for name, candles in group.items()]
    # Mốc đầu của từng mã: lùi `bars` nến từ nến cuối. Khung ngày đủ nến nên chừa thêm đoạn chạy trước.
    first = {s.name: max(START + WARM if frame == "D" else LOW, len(s.close) - bars) for s in series}
    first_day = min(s.day[max(begin, first[s.name] - WARM)] for s in series)
    cuts = walk_forward(series, first_day, begin)
    total, packed, now, gap_total = new_score(), {}, {}, [0] * 8
    cross, passed, told = ([[0, 0.0, 0] for _ in range(size)] for size in (5, 5, 10))
    scene, dest, ai = {"main": told, "range": [0, 0]}, {n: [0, 0, 0, 0, 0.0, 0, 0] for n in CURVES}, {n: [0, 0.0, 0.0, 0, 0, 0] for n in CURVES}
    for s in series:
        score = new_score()
        add_scores(score, s, cuts[s.name], first[s.name])
        add_scores(total, s, cuts[s.name], first[s.name])
        gaps = scan(s)
        score_gaps(gap_total, s, gaps, first[s.name])
        score_cross(cross, s, cuts[s.name], first[s.name])
        score_pass(passed, s, cuts[s.name], first[s.name])
        score_scene(scene, s, cuts[s.name], first[s.name])
        score_dest(dest, s, cuts[s.name], first[s.name])
        mine = (ml or {}).get(s.name, {})
        ais = {}
        for i in range(first[s.name], len(s.close)):
            if s.atr[i]:
                guess = mine.get(s.day[i])
                ais[i] = dict(ai_of(s, i, band_at(cuts[s.name], i), ml_lead(guess)), ml=guess)
        score_ai(ai, s, ais, first[s.name])
        packed[s.name] = pack(frame, s, cuts[s.name], first[s.name], score, gaps, ends[s.name], ais)
        now[s.name] = snapshot(s, cuts[s.name], gaps[-1])
    return {"all": summarize(total), "now": now, "gap": gap_total, "cross": cross, "pass": passed, "scene": scene, "dest": dest, "ai": ai, "data": squeeze(packed)}


def ml_rows(names, path=ML_FILE):
    """Số đoán ngoài mẫu của học máy cho các mã -> ({mã: {ngày: [p, tin cao 0/1]}}, ngưỡng |p − 0,5|). Thiếu file thì ({}, None):
    trang vẫn chạy, Dự đoán AI chỉ theo cung cầu."""
    if not path.exists():
        print(f"Không có {path}: Dự đoán AI chạy không có học máy (tạo bằng node hoc_may/huan_luyen.js --chi-du-doan).")
        return {}, None
    saved = json.loads(path.read_text(encoding="utf-8"))
    return {n: {day: [p, sure] for day, p, sure in saved["rows"][n]} for n in names if n in saved["rows"]}, saved["edge"]


def ml_lead(guess):
    """Chiều học máy tin cao (1 lên, −1 xuống) của một mốc [p, tin cao], hoặc None."""
    return (1 if guess[0] >= 0.5 else -1) if guess and guess[1] else None


def band_at(cuts, i):
    """Vùng vận động của mốc i (plan_of, ATR quanh giá) để chặn đường Dự đoán AI, hoặc None khi mốc đó không có kịch bản."""
    plan = cuts.get(i) and cuts[i][-1]["plan"]
    return plan and plan["band"]


def cut_out(path, start, end):
    """Đoạn của file từ chữ `start` tới ngay trước chữ `end`; web đổi chữ thì báo lỗi ngay thay vì ra trang thiếu phần."""
    text = path.read_text(encoding="utf-8")
    if text.count(start) != 1 or end not in text.split(start)[1]:
        raise RuntimeError(f"{path.name}: không thấy đoạn từ {start!r} tới {end!r}")
    return start + text.split(start)[1].split(end)[0].rstrip()


def squeeze(data):
    """Nén vì sáu khung cộng lại hàng chục MB; trang chỉ giải nén khung đang xem."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return base64.b64encode(gzip.compress(text.encode(), 6)).decode()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Mô phỏng và backtest đường dự phóng Ichimoku ở sáu khung thời gian.")
    ap.add_argument("symbols", nargs="*", help="mã cần chạy (mặc định: " + " ".join(DEFAULT_SYMBOLS) + ")")
    ap.add_argument("--manh", action="store_true", help="tự chọn mã mạnh hơn VNINDEX và được chấm từ Mua trở lên")
    ap.add_argument("--phien", type=int, default=1000, help="số nến quá khứ tối đa đem ra chạy lại ở mỗi khung (mặc định 1000)")
    ap.add_argument("--out", type=Path, help="file HTML kết quả")
    args = ap.parse_args()
    if args.manh and args.symbols:
        ap.error("--manh tự chọn mã, đừng ghi kèm mã")
    args.out = args.out or OUT_DIR / ("ma_manh.html" if args.manh else "mo_phong_backtest.html")
    began = time.time()

    client, rank = HistoryClient(timeout=30), None
    if args.manh:
        daily, rank = pick_strong(client)
    else:
        print("Lấy nến ngày từ VNDirect...")
        daily = load(client, dict.fromkeys(s.upper() for s in args.symbols or DEFAULT_SYMBOLS))
    if not daily:
        raise SystemExit("Không có mã nào đạt điều kiện hoặc đủ dữ liệu.")
    print("Lấy nến 15 phút và gộp khung...")
    frames = {frame: group for frame, group in all_frames(client, daily).items() if group}

    zones = {name: {frame: zone_rows(frame, frames[frame][name]) for frame in ZONE_FRAMES if name in frames.get(frame, {})} for name in daily}
    clouds = {name: {frame: cloud_rows(frame, frames[frame][name]) for frame in ZONE_FRAMES if name in frames.get(frame, {})} for name in daily}

    print("Lấy chỉ số và ngành để so tương quan...")
    compare = comparables(client, daily, frames, args.phien + CONTEXT_BARS + 100)  # dư 100 mốc cho chu kỳ tương quan dài
    bands = {name: {frame: pack_bands(frame, frames[frame][name]) for frame, *_ in FRAMES if name in frames.get(frame, {})} for name in daily}

    ml, ml_edge = ml_rows(daily)
    print("Chạy lại từng nến của mỗi khung...")
    with ProcessPoolExecutor(max_workers=max(1, min(len(frames), (os.cpu_count() or 2) // 2))) as pool:
        jobs = {frame: pool.submit(run_frame, frame, group, args.phien, zones, clouds, ml if frame == "D" else None) for frame, group in frames.items()}
        results = {frame: job.result() for frame, job in jobs.items()}

    meta = {
        "H": H, "bold": BOLD, "shift": SHIFT, "try": TRY, "names": list(daily), "rank": rank, "tol": TOL, "near": NEAR, "away": AWAY, "zones": ZONE_FRAMES,
        "bands": {"back": BAND_BACK, "fresh": BAND_NEW}, "indexes": list(INDEX_LIST), "sectors": sorted({n for c in compare.values() for n in c["sector"]}),
        "peers": sorted({n for c in compare.values() for n in c["stock"]} - set(daily)),
        "frames": {k: {"name": name, "unit": unit, "long": long} for k, name, unit, long in FRAMES if k in results},
        "all": {k: r["all"] for k, r in results.items()}, "now": {k: r["now"] for k, r in results.items()},
        **{what: {k: r[what] for k, r in results.items()} for what in ("gap", "cross", "pass", "scene", "dest", "ai")}, "lines": PERIOD,
        "curves": list(CURVES), "curve_n": CURVE, "smc_bars": SMC_BARS, "rely": {n: list(v) for n, v in RELY.items()},
        "ai_k": AI_SIGMA_K, "ai_band_in": AI_BAND_IN, "ml_right": ML_RIGHT, "ml_edge": ml_edge,
        "trust": {"min": TRUST_MIN, "bars": TRUST_BARS, "atr": TRUST_ATR},
        "side": {"flow_n": cung_cau.FLOW_N, "candle_n": cung_cau.CANDLE_N, "fresh": cung_cau.FRESH, "bars": list(cung_cau.SIDE_BARS)},
        "cc": {**{k: getattr(cung_cau, k) for k in CC_JS}, "leg_speed": LEG_SPEED},
    }
    html = TEMPLATE
    for mark, files in (("__LIB__", [CHART_LIB]), ("__INDICATORS__", PAGE_JS)):
        html = html.replace(mark, "\n".join(f.read_text(encoding="utf-8") for f in files).replace("</script", "<\\/script"))
    html = html.replace("__DRAW_BAR__", cut_out(*DRAW_BAR)).replace("__DRAW_CSS__", "".join(cut_out(*part) for part in (DRAW_CSS, SNAP_CSS, SPLIT_CSS)))
    html = html.replace("__META__", json.dumps(meta, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
    blocks = {k: r["data"] for k, r in results.items()}
    blocks["zones"] = squeeze({n: {k: pack_zones(n, rows) for k, rows in group.items()} for n, group in zones.items()})
    blocks["bands"] = squeeze(bands)
    blocks.update({f"compare-{k}": squeeze(rows) for k, rows in compare.items()})
    html = html.replace("__FRAMES__", "\n".join(f'<script type="text/plain" id="data-{k}">{text}</script>' for k, text in blocks.items()))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")

    if rank:
        print_rank(rank)
    print_summary(results)
    print_gaps(meta["gap"])
    print_scenes(meta["scene"], results)
    print_dest(meta["dest"])
    print_ai(meta["ai"])
    print_odds("Giá xuyên hẳn qua mây", meta["cross"])
    print_odds("Giá vượt dao găm 65, 129", meta["pass"])
    print(f"\nXong sau {time.time() - began:.0f} giây. Mở file này bằng trình duyệt:\n  {args.out} ({len(html) / 1e6:.1f} MB)")


# ---------- Trang HTML ----------
TEMPLATE = r"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dự phóng Ichimoku: chạy lại quá khứ</title>
<style>
  :root {
    --bg: #131722; --panel: #1e222d; --panel-2: #262b38; --border: #2a2e39; --grid: #2a2e39;
    --text: #d1d4dc; --muted: #9598a1; --accent: #2962ff; --up: #26a69a; --down: #ef5350;
    --good: #0aac23; --warn: #fbb315; --bad: #dc3c3d;
    --tenkan: #3d8bff; --kijun: #e5544f; --spanA: #8a93a6; --spanB: #d28e05; --dg65: #ffd600; --dg129: #ff8f00; --price: #d1d4dc; --curve: #8b7cf6; --choch: #d946ef; --gap: #ffe566; --trend: #9fb4d8; --thin: #9ccc65; --flat: #f5a623;
    --pressed: #8fb4ff; --shadow: rgba(0, 0, 0, .4); --snap: #4a4e5a; --accent-rgb: 41, 98, 255;
    /* CSS thanh vẽ, bảng chia khung chép từ style.css dùng bốn biến này; --accent-rgb = --accent viết dạng số cho rgba() */
    color-scheme: dark;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.5 -apple-system, "Segoe UI", Roboto, Arial, sans-serif; }
  main { max-width: 1440px; margin: 0 auto; padding: 6px 16px 48px; }
  header { display: flex; flex-wrap: wrap; gap: 0 14px; align-items: baseline; }
  header p { font-size: 13px; }
  h1 { font-size: 16px; margin: 0; }
  h2 { font-size: 16px; margin: 0 0 2px; }
  p { margin: 0; }
  .muted { color: var(--muted); }
  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 16px; margin-top: 16px; }
  .row { display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; }
  button { font: inherit; color: var(--text); background: var(--panel-2); border: 1px solid var(--border); border-radius: 6px; padding: 5px 12px; cursor: pointer; }
  button:hover { border-color: var(--muted); }
  button:disabled { opacity: .4; cursor: not-allowed; }
  button:focus-visible, input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  button[aria-pressed="true"] { background: var(--accent); border-color: var(--accent); color: #fff; }
  .seg { display: inline-flex; flex-wrap: wrap; gap: 4px; }
  .time { flex: 1 1 340px; min-width: 0; display: flex; align-items: center; gap: 8px; }
  .time span { white-space: nowrap; }
  .time input { flex: 1; min-width: 60px; accent-color: var(--accent); }
  .time output { min-width: 92px; font-weight: 600; font-variant-numeric: tabular-nums; }
  /* Thẻ biểu đồ: các hàng nút phía trên gọn lại để cả biểu đồ lẫn chỉ báo nằm vừa một màn hình (fitHeight đặt chiều cao). */
  #board { position: relative; margin-top: 6px; padding: 8px 12px 12px; }
  .bar { gap: 6px 10px; margin-bottom: 6px; }
  .bar button { padding: 4px 10px; font-size: 13px; }
  .bar .push { flex: 1; }
  #draw-toggle.active { color: #fff; border-color: var(--accent); background: rgba(41, 98, 255, .25); }
  #board.full { position: fixed; inset: 0; z-index: 100; margin: 0; border: 0; border-radius: 0; overflow: auto; }
  body.board-full { overflow: hidden; }
  .hist-body { position: relative; display: flex; }
  /* Khung chính (#wrap) và các khung phụ (.side) đặt trong #grid; placeCells đặt vị trí và cỡ từng khung. */
  #grid { position: relative; flex: 1; min-width: 0; height: 560px; }
  #wrap, .side { position: absolute; overflow: hidden; }
  #grid.split #wrap, .side { border: 1px solid var(--border); }
  .side-head { position: absolute; z-index: 3; top: 3px; left: 5px; max-width: calc(100% - 76px); display: flex; flex-wrap: wrap; gap: 0 10px; align-items: center; padding: 1px 5px; font-size: 12px; line-height: 18px; font-variant-numeric: tabular-nums; background: rgba(30, 34, 45, .72); border-radius: 6px; pointer-events: none; }
  .side-head .seg { gap: 2px; pointer-events: auto; }
  .side-head button { padding: 0 7px; font-size: 12px; line-height: 18px; }
  .side-say { position: absolute; z-index: 2; inset: 40% 12px auto; text-align: center; color: var(--muted); }
  .snap-box { position: relative; display: inline-flex; }
  #layouts { top: calc(100% + 6px); right: 0; z-index: 10; }
  /* Đang chia khung: thẻ biểu đồ rộng hết cửa sổ, các thẻ chữ bên dưới giữ bề rộng cũ cho dễ đọc. */
  main.wide { max-width: none; }
  main.wide > .card:not(#board) { max-width: 1408px; margin-left: auto; margin-right: auto; }
  #trial output { white-space: nowrap; }
  main.trial .spoil { display: none; }
  .chip { display: inline-flex; align-items: center; gap: 8px; padding: 3px 10px; }
  .chip[aria-pressed="true"] { background: var(--panel-2); border-color: var(--muted); color: var(--text); }
  .chip[aria-pressed="false"] { opacity: .5; }
  .key { width: 18px; height: 0; border-top: 3px solid var(--c); }
  .key.dash { border-top-style: dashed; }
  .hist-chart { position: absolute; inset: 0; }
  #line-tip { position: absolute; z-index: 5; pointer-events: none; width: max-content; max-width: 320px; background: var(--panel-2); border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; font-size: 12px; font-variant-numeric: tabular-nums; box-shadow: 0 6px 18px rgba(0, 0, 0, .45); }
  #line-tip .t { display: flex; align-items: center; gap: 8px; font-size: 13px; font-weight: 600; white-space: nowrap; }
  #line-dot { position: absolute; z-index: 4; width: 9px; height: 9px; border: 2px solid var(--panel); border-radius: 50%; transform: translate(-50%, -50%); pointer-events: none; }
  /* Chú thích nằm trong khung giá. Chuột đi xuyên qua để vẫn kéo được biểu đồ, riêng nút con mắt thì bấm được. */
  #legend { position: absolute; z-index: 3; top: 4px; left: 6px; max-width: calc(100% - 96px); padding: 2px 6px; font-size: 12px; line-height: 19px; font-variant-numeric: tabular-nums; background: rgba(30, 34, 45, .72); border-radius: 6px; pointer-events: none; }
  #legend b { font-weight: 600; }
  .lg-head, #read { display: flex; flex-wrap: wrap; gap: 0 14px; align-items: center; }
  #read[hidden] { display: none; }
  .lg { display: inline-flex; gap: 5px; align-items: center; white-space: nowrap; }
  .lg .key { width: 12px; }
  .lg.off { color: var(--muted); text-decoration: line-through; opacity: .7; }
  #legend .eye { display: inline-flex; padding: 2px; color: var(--muted); background: transparent; border-color: transparent; pointer-events: auto; }
  #legend .eye:hover { color: var(--text); background: var(--panel-2); border-color: var(--border); }
  .how { margin-top: 8px; font-size: 13px; }
  .study { display: inline-flex; }
  .study button:first-child { border-radius: 6px 0 0 6px; }
  .study button:last-child { border-radius: 0 6px 6px 0; border-left: 0; padding: 4px 7px; }
  #study-set, #trial { background: var(--panel-2); border: 1px solid var(--border); border-radius: 6px; padding: 12px; margin-bottom: 10px; }
  #trial button:not([aria-pressed="true"]), #study-set button { background: var(--panel); }
  /* Bảng cài đặt nổi trên biểu đồ, không đẩy biểu đồ xuống. */
  #groups { position: relative; }
  #ahead-set { position: absolute; z-index: 9; top: 100%; left: 0; width: min(640px, 100%); background: var(--panel-2); border: 1px solid var(--border); border-radius: 6px; padding: 12px; box-shadow: 0 12px 32px rgba(0, 0, 0, .5); }
  #ahead-set .set { display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: center; padding: 5px 0; }
  #ahead-set label { display: inline-flex; gap: 6px; align-items: center; font-size: 13px; color: var(--muted); }
  #ahead-set select { font: inherit; color: var(--text); background: var(--panel); border: 1px solid var(--border); border-radius: 4px; padding: 3px 6px; }
  #ahead-set button { background: var(--panel); }
  #study-set { position: absolute; z-index: 9; top: 100%; left: 0; width: min(1040px, 100%); max-height: 65vh; overflow: auto; box-shadow: 0 12px 32px rgba(0, 0, 0, .5); }
  #study-set .set { display: flex; flex-wrap: wrap; gap: 6px 16px; align-items: center; padding: 5px 0; }
  #study-set .set b { min-width: 110px; }
  #study-set label { display: inline-flex; gap: 6px; align-items: center; font-size: 13px; color: var(--muted); }
  #study-set input, #study-set select, #corr input { font: inherit; color: var(--text); background: var(--panel); border: 1px solid var(--border); border-radius: 4px; padding: 3px 6px; }
  #study-set input[type="number"] { width: 72px; }
  #study-set input[type="color"] { width: 34px; height: 28px; padding: 2px; cursor: pointer; }
  #study-set input[aria-invalid="true"] { border-color: var(--bad); }
  #study-set #corr-with { width: 130px; }
  #corr-say { color: var(--warn); }
  #bb-say.hot { color: var(--warn); font-weight: 600; }
  #corr { margin-top: 14px; }
  #corr td button { padding: 2px 10px; }
  .verdict { font-size: 15px; margin-top: 16px; }
  .scroll { overflow-x: auto; margin-top: 10px; }
  table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
  th, td { padding: 6px 10px; text-align: right; white-space: nowrap; border-bottom: 1px solid var(--border); }
  th { font-weight: 500; color: var(--muted); }
  th:first-child, td:first-child { text-align: left; }
  thead tr + tr th:first-child { text-align: right; }
  th.g { text-align: center; color: var(--text); }
  .gs { border-left: 1px solid var(--border); }
  td .key { display: inline-block; vertical-align: middle; margin-right: 8px; }
  #rank button, #frames-table button { padding: 2px 10px; font-weight: 600; }
  .up { color: var(--up); } .down { color: var(--down); }
  .tag { display: inline-flex; gap: 5px; align-items: center; }
  .tag i { font-style: normal; font-weight: 700; }
  #rel { position: relative; margin-top: 12px; }
  #rel svg { display: block; width: 100%; height: 300px; }
  #tip { position: absolute; pointer-events: none; background: var(--panel-2); border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; font-size: 12px; min-width: 170px; }
  #tip div { display: flex; align-items: center; gap: 8px; }
  #tip b { min-width: 42px; text-align: right; font-variant-numeric: tabular-nums; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 10px; font-size: 13px; }
  .legend span { display: inline-flex; gap: 8px; align-items: center; }
  ul { margin: 6px 0 0; padding-left: 20px; }
  li { margin: 3px 0; }
__DRAW_CSS__
</style>
</head>
<body>
<main>
  <header>
    <h1>Dự phóng Ichimoku: chạy lại quá khứ</h1>
    <p class="muted" id="sub"></p>
  </header>

  <section class="card spoil" id="rank-card" hidden>
    <h2>Mã mạnh và được đánh giá cao</h2>
    <p class="muted" id="rank-sub"></p>
    <div class="scroll"><table id="rank"></table></div>
    <p class="how muted">Bấm vào mã để xem biểu đồ. Điểm kỹ thuật: TradingView tổng hợp từ nhiều chỉ báo. Chuyên gia: khuyến nghị của các công ty chứng khoán, trong ngoặc là số người chấm. Góc RRG tính theo chu kỳ 1 tháng; “Suy yếu” nghĩa là vẫn mạnh hơn thị trường nhưng đà đang chậm lại, không phải đang yếu. Số trong ngoặc ở hai cột dao găm: đường đó đổi bao nhiêu so với hôm nay.</p>
  </section>

  <section class="card" id="board">
   <div id="above">
    <div class="row bar">
      <div class="seg" id="syms" role="group" aria-label="Mã"></div>
      <div class="seg" id="tfs" role="group" aria-label="Khung thời gian"></div>
      <span class="push"></span>
      <button type="button" id="draw-toggle" aria-pressed="false" aria-controls="draw-bar" title="Bật hoặc tắt thanh công cụ vẽ bên trái">✎ Công cụ vẽ</button>
      <span class="snap-box"><button type="button" id="layout-btn" aria-expanded="false" aria-controls="layouts" title="Chia thành nhiều khung">◫ Bố cục</button></span>
      <button type="button" id="full" aria-pressed="false" title="Biểu đồ phủ kín cửa sổ trình duyệt; phím Esc để về mặc định"></button>
    </div>
    <div class="row bar" id="groups">
      <div class="seg" id="studies" role="group" aria-label="Bật hoặc tắt khối lượng và từng nhóm chỉ báo"></div>
      <div class="seg" id="horizon" role="group" aria-label="Tầm dự phóng giá"></div>
      <div class="seg" id="chips" role="group" aria-label="Ẩn hoặc hiện đường giá"></div>
      <button type="button" id="ahead-gear" aria-expanded="false" aria-controls="ahead-set" title="Bật hoặc tắt riêng đường Dự đoán AI, hộp vùng cung cầu, mũi tên giá trắng">⚙ Dự đoán</button>
      <div id="study-set" hidden></div>
      <div id="ahead-set" hidden></div>
    </div>
    <div class="row bar" id="when">
      <div class="time">
        <span id="cut-label">Mốc dự báo</span>
        <button type="button" id="prev" aria-label="Lùi một nến">◀</button>
        <input type="range" id="cut" aria-labelledby="cut-label">
        <button type="button" id="next" aria-label="Tới một nến">▶</button>
        <output id="cut-day"></output>
      </div>
      <div class="seg">
        <button type="button" id="play">Chạy lần lượt</button>
        <button type="button" id="back"></button>
        <button type="button" id="today">Mới nhất</button>
        <button type="button" id="try" aria-pressed="false"></button>
      </div>
      <div class="seg" id="hold" role="group" aria-label="Cách di chuyển biểu đồ giá">
        <button type="button" data-v="free" title="Kéo biểu đồ theo cả hai chiều; thang giá đứng yên. Kéo trục giá để co giãn">Kéo tự do</button>
        <button type="button" data-v="auto" title="Thang giá tự co giãn cho vừa các nến đang xem; chỉ kéo ngang. Nhấp đúp trục giá cũng về chế độ này">Khóa tự động</button>
      </div>
    </div>
    <div id="trial" hidden>
      <div class="row">
        <span id="guess-ask"></span>
        <div class="seg" id="guess" role="group" aria-labelledby="guess-ask">
          <button type="button" data-v="1">▲ Tăng</button>
          <button type="button" data-v="-1">▼ Giảm</button>
        </div>
        <div class="time">
          <span id="open-label">Mở giá thật</span>
          <button type="button" id="open-prev" aria-label="Che lại một nến">◀</button>
          <input type="range" id="open" min="0" aria-labelledby="open-label">
          <button type="button" id="open-next" aria-label="Mở thêm một nến">▶</button>
          <output id="open-day"></output>
        </div>
        <button type="button" id="reveal">Mở dần</button>
      </div>
      <p class="verdict" id="trial-say" role="status" style="margin-top:10px"></p>
      <p class="how muted" id="trial-note"></p>
    </div>
   </div>
    <div class="hist-body" id="board-body">
      __DRAW_BAR__
      <div id="grid">
        <div class="hist-wrap" id="wrap">
          <div class="hist-chart" id="chart"></div>
          <div id="legend">
            <div class="lg-head"><span id="lg-fold"></span><span id="lg-day"></span><span class="muted" id="bb-say" role="status"></span></div>
            <p id="draw-say" role="status" hidden></p>
            <div id="read"></div>
          </div>
        </div>
      </div>
    </div>
    <div id="corr" hidden>
      <div class="row">
        <h2>Bảng tương quan</h2>
        <input id="corr-base" list="codes" autocomplete="off" aria-label="Mã, ngành hoặc chỉ số thứ nhất; để trống là mã đang xem">
        <span class="muted">so với</span>
        <input id="corr-pick" list="codes" autocomplete="off" placeholder="Gõ mã, ngành, chỉ số" aria-label="Mã, ngành hoặc chỉ số thứ hai">
        <button type="button" id="corr-add">Thêm vào bảng</button>
        <span id="corr-say" role="status"></span>
        <datalist id="codes"></datalist>
      </div>
      <div class="scroll"><table id="corr-table"></table></div>
      <p class="how muted" id="corr-note"></p>
    </div>
    <p class="how muted">Nút “Bố cục” chọn 1 trong 6 cách chia khung. Khung phụ trên là Tuần, khung phụ dưới là Tháng; kiểu 4 ô có thêm một khung tự chọn. Kéo vạch ngăn để đổi cỡ, bấm đúp vạch để về cỡ ban đầu; trình duyệt này nhớ lại. Khung phụ chạy theo mã và mốc dự báo của khung chính: nến tới mốc đó vẽ đậm, nến sau mốc vẽ mờ. Nến tuần, tháng đang chạy ghép từ các nến ngày đã đóng; Tenkan, Kijun, mây, dao găm chỉ tính tới nến đã đóng. Màu, tham số dải Bollinger và khối lượng dùng chung với khung chính; ẩn bằng con mắt thì khung phụ cũng ẩn.</p>
    <p class="how muted">Chú thích ở góc trên khung giá: số đứng trước là giá trị thật, số sau dấu → là dự phóng. Bấm con mắt để ẩn hoặc hiện từng chỉ báo, con mắt đầu tiên ẩn cả danh sách. Thanh bên trái là công cụ vẽ: “Đường xu hướng” là trendline, vẽ xong thì dự phóng được tính lại theo nó; các hình khác chỉ để xem. Hình vẽ được nhớ theo từng mã trên trình duyệt này.</p>
    <p class="how muted">Nét đứt: dự phóng tính tại mốc dự báo, đậm trong 10 nến đầu, nhạt từ nến 11 tới 26. Hàng nút “Dự phóng 5 · 10 · 20 · 26 · Tắt” chọn tầm dự phóng giá như nút Dự phóng của web: đường tím và hộp vùng cung cầu dùng chung tầm này (mũi tên trắng luôn 10 nến); “Tắt” hoặc nút “Giá” ẩn cả ba. Mũi tên trắng nét đứt đậm chỉ hiện ở dự đoán uy tín: loại dự đoán đã đo đúng từ 60/100 trở lên trên cả hai giai đoạn. Đo tới nay chỉ học máy tin cao đạt (khoảng 2% số mốc, chỉ khung Ngày): mũi tên đi từ giá lúc dự báo tới +1 ATR (hoặc −1 ATR) sau 10 nến, nghĩa là giá dễ chạm mức đó trước mức ngược lại; đo trên 120 mã đúng 68/100 (2018–2024) và 64/100 (2025–2026). Cung cầu, dòng tiền, hỗ trợ tự chúng chưa tới 60/100 nên không có mũi tên. Mũi tên chỉ nói bên nào bị chạm trước, giá không đi thẳng như mũi tên; phần lớn mốc không có mũi tên nào. Đường tím là Dự đoán AI: MỘT đường giá theo cung cầu; dải tím quanh nó là dải ±0,67σ như Bollinger (σ: độ lệch chuẩn thay đổi giá 20 nến gần nhất, mở theo √số nến); đo trên 120 mã dải chứa giá đóng cửa thật 45/100 ở T+5, 38/100 ở T+10, 33/100 ở T+20 và T+26, tức khoảng 2/3 số lần giá ra ngoài dải: dải là độ dao động quen thuộc quanh đường, không phải vùng giá chắc chắn nằm trong. Vẽ hình chữ nhật, Fibonacci thoái lui, đường xu hướng (cả tia, đường kéo dài) hay kênh song song thì đường tím tính lại ngay: hình chữ nhật là vùng, mỗi mức Fibonacci là chỗ giá có thể chững lại, đường xu hướng và cạnh kênh là cản / hỗ trợ đi theo đường; mỗi hình vẽ tay là vùng mạnh. Phần này áp theo lý thuyết, chưa đo được trên quá khứ. Hộp xanh là vùng cầu, hộp đỏ là vùng cung, chỉ vẽ vùng hợp lưu từ 2 điểm: vùng cung cầu còn mới (nền giá 1–6 nến nhỏ trước cú bứt phá mạnh có khối lượng lớn: RBR, DBR là cầu, DBD, RBD là cung; cộng order block và FVG của SMC) 1 điểm; đỉnh hoặc đáy cũ, hỗ trợ/cản cứng 1 điểm; vùng giao dịch nhiều của VPVR 120 nến 1 điểm; vùng khung tuần thêm 1 điểm (viền đậm). Đỉnh, đáy là 5 đỉnh và 5 đáy cấu trúc SMC gần nhất (xoay 10 nến mỗi bên, xen kẽ đỉnh – đáy, từ đầu dữ liệu): mỗi mức tự nó đủ 2 điểm nên đường dừng ở đó; đỉnh, đáy mạnh (từ đó giá đã phá cấu trúc ngược lại) thêm 1 điểm nên giữ giá cả khi ngược xu hướng. Các mức cách nhau trong 0,25 ATR gộp làm một. Kijun, mây, dao găm, Bollinger 20, đỉnh/đáy 52 tuần đo trên 120 mã không giữ giá hơn một mức giá ngẫu nhiên nên không tính. Đường đi (người dùng chọn 28/12/2026, áp theo lý thuyết): gặp vùng cản hay hỗ trợ thì chậm lại, đi ngang 3–5 nến rồi vượt hoặc quay đầu. Vượt hay không tính bằng điểm: xu hướng SMC (lần phá cấu trúc gần nhất, là ưu tiên) +2 khi đi thuận xu hướng, −2 khi đi ngược; vùng −1, vùng mạnh (từ 3 điểm hoặc vùng tuần) −2; mỗi lần vùng đã bị thử +1; thanh khoản (phiên tăng chiếm từ 60% khối lượng 14 nến là bên mua mạnh) và nến (giá đóng cửa ở 1/4 trên biên độ nến 5 nến gần nhất là nến của bên mua) mỗi yếu tố ±1, chỉ tính cho lần gặp vùng trong 10 nến tới. Tổng dương thì vượt, đi tiếp tới vùng kế; còn lại quay đầu về đích gần nhất: vùng phía bên kia (cung cầu, SMC), Kijun hoặc mây mỏng, không có thì theo mẫu hình hai đỉnh / hai đáy; hai bên càng cân thì đi ngang càng lâu. Giá đang ở vùng thì quyết ngay, nhịp đầu không ở vùng thì theo xu hướng SMC. Mỗi nhịp sau nhịp đầu đi ít nhất 1 ATR, vùng gần hơn thì đi xuyên qua; hết vùng phía trước thì đi một nhịp thường gặp của mã. Học máy (hoc_may, khung Ngày, 120 mã thanh khoản): ở mốc nó tin cao (khoảng 2% số mốc), nhịp đầu đi theo chiều học máy; đo trên 120 mã, ở các mốc đó nhịp đầu chạm ±1 ATR đúng chiều trước 68/100 (2018–2024) và 64/100 (2025–2026), nhịp đầu theo cung cầu chỉ 54 và 51; sau 10 nến đường không sát hơn. Tính chung mọi mốc học máy đúng 51–53/100. Động lượng yếu (RSI quá mua, MACD cắt xuống, cột MACD nhỏ dần) chỉ ghi để xem: đo trên 120 mã thấy ở xu hướng tăng lúc đó giá thường vẫn lên tiếp, nên không còn rút ngắn nhịp. Đường không ra ngoài vùng vận động (8 trên 10 kịch bản mô phỏng có giá nằm giữa; không vẽ). Thời gian mỗi nhịp theo số đo trên 120 mã (trung vị): đi 1 ATR mất khoảng 4 nến, 2 ATR khoảng 11 nến, 4 ATR khoảng 22 nến, nhanh chậm hơn theo nhịp SMC quá khứ của chính mã. Chấm trên đường là điểm đảo chiều. Rê chuột vào đường để xem từng nhịp và sai lệch so với giá thật. Dòng kiểm lại dưới biểu đồ so sai lệch trung bình của đường với đường đứng yên. ⚙ Dự đoán bật hoặc tắt riêng đường AI, hộp vùng cung cầu và mũi tên trắng. Nút “SMC: CHoCH, OB”: CHoCH là lần giá đóng cửa phá đỉnh hoặc đáy xoay ngược xu hướng đang có, BOS là phá cùng chiều; OB (order block) là nến ngược màu cuối cùng trước cú dịch chuyển mạnh phá cấu trúc, còn hiệu lực tới khi giá đóng cửa vượt mép xa của nó. Chỉ dùng nến tới mốc dự báo, trên 300 nến gần nhất (như Dự đoán AI); hướng của cấu trúc một mình đo trên quá khứ chưa cho lợi thế. Nét liền mờ và nến mờ bên phải vạch: những gì đã thực sự xảy ra sau đó. Mây trong 26 nến đầu sau vạch đã biết sẵn từ giá cũ nên luôn khớp, không phải dự báo; phần dự báo của mây là 26 nến tiếp theo (nến 27 tới 52). Dải xanh lá: chỗ mây mỏng của từng khung, vẽ ngang theo mức giá. Rê chuột vào một đường để xem tên, số liệu và giải thích. Cuộn để phóng to, kéo để xem vùng khác. “Khóa tự động”: thang giá tự vừa các nến đang xem. “Kéo tự do”: kéo được cả lên xuống, thang giá đứng yên; đổi mã hoặc khung thì vừa lại một lần.</p>
    <p class="how muted">Khối lượng và 6 nhóm chỉ báo chỉ để xem, không đổi đường dự phóng và xác suất. Bấm ⚙ để đổi tham số và màu. Một chỉ báo có ở nhiều nhóm thì dùng chung một cài đặt, ở mọi nhóm và mọi khung; trình duyệt này nhớ lại cho lần sau. Cột MACD: cao nhất trong vùng đang xem thì đậm nhất, càng thấp càng nhạt; ⚙ của nhóm 1 hoặc 4 chọn được kiểu nhạt dần (trong suốt hoặc đổi gam màu). Ichimoku nằm trong nhóm 1, 2 và 3: bấm ⚙ của nhóm để ẩn hoặc hiện từng phần (Tenkan, Kijun, mây, dao găm, mây mỏng đa khung, khe mây); số nến của từng đường cố định vì mọi dự phóng đã tính sẵn theo chúng. VPVR tính trên các nến đang hiện tới mốc dự báo, nên đổi khi bạn cuộn hoặc phóng to.</p>
    <p class="how muted" id="tf-note"></p>
  </section>

  <section class="card">
    <h2 id="balance-title"></h2>
    <p class="verdict" id="balance-say" style="margin-top:8px"></p>
    <p class="muted" id="balance-scene"></p>
    <p class="verdict" id="balance-dest"></p>
    <p class="muted" id="balance-dest-stats"></p>
    <p class="verdict" id="balance-curve"></p>
    <p class="muted" id="balance-curve-stats"></p>
    <p class="verdict" id="balance-cloud"></p>
    <p class="muted" id="balance-cross"></p>
    <p class="verdict" id="balance-pass"></p>
    <p class="muted" id="balance-passed"></p>
    <p class="muted" id="balance-thin"></p>
    <div class="scroll"><table id="balance-table"></table></div>
    <p class="how muted">Mây mỏng: chỗ mây dày dưới 1 ATR trong 26 nến tới của mỗi khung; “đổi màu” là khe mây, nơi hai mép mây cắt nhau. Chỉ dùng nến đã đóng tại mốc dự báo. “Trùng Kijun”: giữa vùng cách Kijun không quá 1 ATR.</p>
    <p class="how"><b>Mây cản giá thế nào:</b> đoạn giá giả định nào phải đi càng sâu vào mây thì càng được tính ít đi, nên mây dày đẩy Tenkan, Kijun dự phóng ra xa mây, còn mây mỏng thì gần như không. Lực đẩy này rất nhỏ trong 10 nến đầu (Kijun khung ngày lệch khoảng 0,04 ATR), rõ hơn ở nến 26 (khoảng 0,5 ATR khi mây dày từ 1 ATR). Đo trên quá khứ, mây dày khó vượt chủ yếu vì quãng phải đi dài hơn, đặt mạnh hơn thì sai số tăng.</p>
    <p class="how"><b>Kịch bản giá tính thế nào:</b> mỗi phía của giá chọn một vùng đích cách giá khoảng 1 – 8 ATR, rồi xem trong 200 đoạn giá mô phỏng có bao nhiêu đoạn chạm vùng đó trước trong 26 nến. Kijun, khe mây, mây mỏng của 5 khung được 1 điểm mỗi mốc; dao găm, Senkou B mây dày, đỉnh hoặc đáy cũ, vùng phân phối giá, hai dải Bollinger, mức Fibonacci giữa đáy và đỉnh gần nhất được 0,25 điểm. Trendline bạn tự vẽ được 3 điểm. Các mốc cách nhau không quá 0,5 ATR gộp thành một vùng, nhiều khung trùng nhau thì điểm cao hơn. Vùng có điểm × khả năng chạm lớn nhất là đích.</p>
    <p class="how"><b>Khi nào giá tới đích:</b> đếm theo bộ số Ichimoku (9, 17, 26, 33, 42, 65, 76, 129, 172, 226, 257) từ 3 đỉnh và 3 đáy gần nhất, nến đỉnh hoặc đáy là nến số 1. Nến được nhiều số đếm rơi vào nhất là vùng thời gian (lệch 1 nến vẫn tính, trùng chỗ mây mỏng thì cộng thêm); giữ tối đa 3 vùng. Kịch bản ghi nến chạm đích theo vùng thời gian gần nhất với lúc các đoạn giá mô phỏng chạm đích. Mũi tên giá trắng chỉ tới nến cuối của tầm đang chọn (5, 10, 20 hoặc 26).</p>
    <p class="how"><b>Đo trên 100 mã giao dịch nhiều, nến ngày 2013 tới 12/2026 (26.574 mốc):</b> báo 54% thì thật 54%, báo 64% thì thật 63%, báo 73% thì thật 70%. Khung Tuần báo hơi cao: báo 64% thì thật 60%, báo 73% thì thật 64%. Khung 15 phút, 1 giờ, 4 giờ chưa đo trên mẫu lớn ở tầm 26 nến, chỉ có dòng “Kiểm lại” ở trên. Xác suất khớp chủ yếu vì vùng gần hơn thường được chạm trước. Nó không cho biết giá lên hay xuống: sau 26 phiên, giá nằm cùng phía với kịch bản chính 50% số lần, như tung đồng xu.</p>
    <p class="how"><b>Kijun, Fibonacci và vùng thời gian chưa cho lợi thế:</b> đích có Kijun hay không, có Fibonacci hay không đều đúng 57% số lần. Nến trùng số đếm có đỉnh hoặc đáy 33,2% số lần, nến bất kỳ 33,9%. Khi giá chạm đích, lúc chạm thật lệch nến kịch bản ghi 3 nến (trung vị), trong ±3 nến 60% số lần; lấy thẳng theo mô phỏng, không đếm số, thì lệch 2 nến và 69%. Ưu tiên các yếu tố này là cách đọc người dùng chọn.</p>
  </section>

  <section class="card spoil">
    <h2 id="frames-title"></h2>
    <p class="muted">Tính tại nến mới nhất đã đóng của từng khung. Bấm vào khung để xem biểu đồ.</p>
    <div class="scroll"><table id="frames-table"></table></div>
    <p class="how muted">Dao găm nằm dưới giá là hỗ trợ, trên giá là kháng cự. “Đáng tin tới”: số nến mà từ 75% số lần dự phóng lệch không quá 1 ATR, đo trên mọi mã. Dấu * là có dưới 5 giai đoạn tách rời để kiểm, chỉ nên tham khảo.</p>
  </section>

  <section class="card spoil">
    <h2 id="gap-title"></h2>
    <p class="verdict" id="gap-say" style="margin-top:8px"></p>
    <div class="scroll"><table id="gap-table"></table></div>
    <p class="how muted">Khe mây: giá vừa vượt mây (trong 26 nến qua) và mây trong 26 nến tới xoắn đổi màu ở chỗ dày dưới 1 ATR; hướng là từ giá tới khe đó. Mây 26 nến tới đã biết trước nên vị trí khe là chắc chắn, chỉ có việc giá tìm tới đó là chưa chắc. “Mức đối xứng” cách giá bằng đúng khe mây nhưng ở phía ngược lại: khe mây có sức hút thật khi cột “chạm khe” cao hơn hẳn cột này. Xu hướng: tăng khi 2 đỉnh và 2 đáy gần nhất đều cao dần, giảm khi đều thấp dần.</p>
    <p class="how"><b>Đo trên mẫu lớn hơn</b> (97 mã giao dịch nhiều, khung ngày, 2013 tới 18/12/2026): trong 26 nến, giá chạm khe mây 43% số lần, chạm mức đối xứng 49%. Tức là quy tắc này chưa cho lợi thế nào.</p>
  </section>

  <section class="card">
    <h2 id="now-title"></h2>
    <p class="verdict" id="verdict"></p>
    <div class="scroll"><table id="now"></table></div>
    <p class="how muted" id="now-note"></p>
  </section>

  <section class="card">
    <h2 id="rel-title"></h2>
    <p class="muted" id="rel-sub"></p>
    <div class="row" style="margin-top:10px">
      <div class="seg" id="scope" role="group" aria-label="Phạm vi thống kê"></div>
      <div class="seg" id="tol" role="group" aria-label="Mức lệch coi là trúng"></div>
    </div>
    <div class="legend" id="rel-legend"></div>
    <div id="rel"><svg role="img" aria-label="Tỉ lệ trúng theo số nến tới"></svg><div id="tip" hidden></div></div>
    <div class="scroll"><table id="stats"></table></div>
    <p class="how muted">Dấu * và chữ mờ: dưới 5 giai đoạn tách rời, quá ít để tin. Gạch ngang: chưa có mốc nào đủ kết quả.</p>
  </section>

  <section class="card">
    <h2>Đọc kết quả thế nào cho đúng</h2>
    <ul>
      <li><b>Đường Ichimoku dễ đoán hơn giá.</b> Mỗi đường là trung điểm đỉnh và đáy của nhiều nến cũ, nên phần lớn giá trị 10 nến tới đã nằm sẵn trong quá khứ. Trúng đường không có nghĩa là trúng giá.</li>
      <li><b>Tenkan, Kijun đã gần hết mức có thể chính xác hơn.</b> Sau 17 nến, cửa sổ của Tenkan không còn nến cũ nào (Kijun là 26 nến), nên đường chỉ còn phụ thuộc giá tương lai. Vì vậy đoạn từ nến 11 vẽ nhạt: ở khung ngày, Kijun lệch dưới 1 ATR 79% số lần ở nến 10 nhưng chỉ 34% ở nến 26; Tenkan là 72% và 29%. Thử một mô hình học máy với 71 tín hiệu (trên bộ số cũ 9 – 17 – 26) cũng không làm tốt hơn công thức.</li>
      <li><b>Các mốc liền nhau chồng lên nhau.</b> <span id="eff"></span> giai đoạn 26 nến tách rời, nên chênh lệch vài % giữa các đường chưa chắc có ý nghĩa.</li>
      <li><b>Đường dự phóng dùng bộ tín hiệu rút gọn:</b> chưa có Wyckoff và mục tiêu N/V/E/NT; số thời gian chỉ dùng để ghi kịch bản chạm đích ở nến thứ mấy. Mây dày phía trước đẩy nhẹ Tenkan, Kijun; Kijun và mây mỏng của 5 khung từ 1 giờ tới 1 tháng quyết định vùng đích của kịch bản giá. Đường khe mây chỉ được vẽ ra, không làm đổi đường dự phóng.</li>
      <li><b>Trendline chỉ được tính khi bạn tự vẽ.</b> Vẽ xong, kịch bản giá, Tenkan và Kijun được tính lại với trendline là một mốc giá có thể chạm. Mọi tỉ lệ đo trên quá khứ ở trang này là khi chưa có trendline, nên chưa biết trendline giúp đoán đúng hơn hay không. Trendline được nhớ trên trình duyệt này; ẩn hoặc xóa đi thì dự phóng trở về như cũ.</li>
      <li><b>Khung nhỏ chỉ kiểm được vài tháng gần đây,</b> vì nguồn VNDirect không còn nến 15 phút liền mạch xa hơn. Kết quả đó chỉ đúng với kiểu thị trường của giai đoạn này.</li>
      <li><b>Khung tháng có rất ít mẫu.</b> Mỗi mã chỉ có khoảng 14 năm dữ liệu, mà riêng dao găm 129 đã cần 129 tháng mới tính được.</li>
      <li><b>Ngày của các nến tương lai là tạm tính:</b> nghỉ Tết 2027 lấy theo lịch hành chính dự kiến (4–10/02), HOSE chưa công bố.</li>
      <li id="bias" hidden><b>Nhóm này được chọn vì đang mạnh hôm nay.</b> Vì vậy quá khứ gần đây của chúng chắc chắn đẹp. Đừng đọc biểu đồ như bằng chứng rằng mua mã mạnh thì sẽ lãi: trang này chưa kiểm tra điều đó.</li>
      <li>Công cụ nghiên cứu, không phải khuyến nghị mua bán.</li>
    </ul>
  </section>
</main>

<script>__LIB__</script>
<script>__INDICATORS__</script>
<script type="application/json" id="meta">__META__</script>
__FRAMES__
<script>
(function () {
  "use strict";
  const M = JSON.parse(document.getElementById("meta").textContent);
  const LW = LightweightCharts;
  const H = M.H; // tầm dự báo
  const SHIFT = M.shift; // mây vẽ dịch tới bấy nhiêu nến
  const BOLD = M.bold; // số nến đầu vẽ đậm, phần còn lại của tầm dự báo vẽ nhạt
  const TRY = M.try;
  const $ = (id) => document.getElementById(id);
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  // Thứ tự 6 đường trong mảng dự phóng của Python (LINES rồi tới giá).
  const FC = ["tenkan", "kijun", "spanB", "dg65", "dg129", "price"];
  const N = M.lines; // số nến của từng đường
  const NAME = { tenkan: `Tenkan ${N.tenkan}`, kijun: `Kijun ${N.kijun}`, spanA: "Senkou A", spanB: `Senkou B ${N.spanB}`, dg65: "Dao găm 65", dg129: "Dao găm 129", price: "Giá" };
  const ROWS = ["tenkan", "kijun", "spanA", "spanB", "dg65", "dg129", "price"];
  const METHOD = { A: "Giá đi ngang", T: "Xu hướng", C: "Mô hình học", B: "Kết hợp", N: "Nới đỉnh/đáy", M: "Mô phỏng, mây cản" };
  const COLOR = Object.fromEntries([...ROWS, "gap", "trend", "thin"].map((k) => [k, css("--" + k)]));
  const shiftOf = (key) => (key === "spanA" || key === "spanB" ? SHIFT : 0);
  const fade = (hex, a) => hex + Math.round(a * 255).toString(16).padStart(2, "0");

  /* Các phần của chỉ báo Ichimoku, nằm trong nhóm 1, 2, 4 (xem GROUPS); ẩn hiện từng phần ở cài đặt của nhóm. */
  const PARTS = [
    { id: "tenkan", label: NAME.tenkan, keys: ["tenkan"] },
    { id: "kijun", label: NAME.kijun, keys: ["kijun"] },
    { id: "cloud", label: "Mây (Senkou A, B)", keys: ["spanA", "spanB"] },
    { id: "dg65", label: "Dao găm 65", keys: ["dg65"] },
    { id: "dg129", label: "Dao găm 129", keys: ["dg129"] },
    { id: "thin", label: "Mây mỏng đa khung", keys: ["thin"] },
    { id: "gap", label: "Khe mây", keys: ["gap"] },
  ];

  const names = M.names;
  const START_TF = M.frames.D ? "D" : Object.keys(M.frames)[0];
  const state = { tf: "", sym: names[0], cut: 0, price: true, old: false, scope: "all", tol: 1, trial: null };
  let F = null; // {mã: dữ liệu} của khung đang xem
  let S = null; // dữ liệu mã đang xem
  const unit = () => M.frames[state.tf].unit;
  const MARKS = [5, BOLD, H]; // các bảng đọc kết quả sau mấy nến

  /* Mỗi khung là một khối gzip riêng, chỉ giải nén khi mở tới. */
  const opened = {};
  async function openFrame(tf) {
    if (!opened[tf]) {
      const bytes = Uint8Array.from(atob($("data-" + tf).textContent), (c) => c.charCodeAt(0));
      const plain = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
      opened[tf] = JSON.parse(await new Response(plain).text());
    }
    return opened[tf];
  }

  /* Bao nhiêu nến đứng đầu `list` (xếp theo thời gian) đã đóng tính tới lúc `now`. */
  function closedBy(list, now, endOf = (end) => end) {
    let from = 0, to = list.length;
    while (from < to) { const mid = (from + to) >> 1; if (endOf(list[mid]) <= now) from = mid + 1; else to = mid; }
    return from;
  }
  /* Kijun và mây mỏng của từng khung tại mốc `cut`: lấy nến cuối mà khung đó đã đóng lúc ấy. Thiếu khung = lúc ấy chưa đủ nến. */
  let Z = {};
  const ZONE_TF = ["1h", "4h", "D", "W", "M"].filter((tf) => M.frames[tf]);
  function zonesAt(cut) {
    const out = [], now = S.end[cut];
    for (const tf of ZONE_TF) {
      const list = (Z[state.sym] || {})[tf] || [], from = closedBy(list, now, (row) => row[0]);
      if (!from) continue;
      const [, kijun, k, low, high, twist] = list[from - 1];
      out.push(k ? { tf, kijun, k, low, high, twist } : { tf, kijun });
    }
    return out;
  }

  const last = () => S.c.length - 1;
  /* Nến cuối được phép hiện. Đang thử đoán thì mọi chỗ vẽ và đọc kết quả phải dừng ở phần đã mở. */
  const seen = () => (state.trial ? state.cut + state.trial.open : last());
  const partOn = (id) => mine.parts.includes(id) && GROUPS.some((g) => g.ichimoku && mine.on[g.id]);
  const shown = (key) => (key === "price" ? state.price : PARTS.some((p) => p.keys.includes(key) && partOn(p.id)));

  const num = (v, d = 0) => v.toLocaleString("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d });
  const price = (v, scale) => num(v / scale, scale > 1 ? 1 : 0);
  const money = (v) => price(v, S.scale);
  const signed = (v, d) => (v > 0 ? "+" : "") + num(v, d);
  /* Mốc thời gian của nến: ngày dạng chữ, hoặc giờ VN dạng unix giây ở khung trong phiên. */
  function dmy(t, tf = state.tf) {
    if (typeof t === "number") {
      const iso = new Date(t * 1000).toISOString();
      return `${iso.slice(11, 16)} ${iso.slice(0, 10).split("-").reverse().join("/")}`;
    }
    const day = t.split("-").reverse().join("/");
    return tf === "M" ? "tháng " + day.slice(3) : tf === "W" ? "tuần " + day : day;
  }

  /* Giá trị dự phóng của đường `key` tại mốc `cut`, sau h nến (1…H); null khi đường chưa đủ nến để tính. */
  function forecast(cut, key, h) {
    const redo = withLines(cut);
    if (redo && redo.fc[key]) return redo.fc[key][h - 1];
    const row = S.fc[cut - S.first];
    const at = (k) => row[FC.indexOf(k) * H + h - 1];
    const v = key === "spanA" ? (at("tenkan") + at("kijun")) / 2 : at(key);
    return v === null ? null : v + S.c[cut];
  }
  const actual = (key, i) => (key === "price" ? S.c[i] : S.line[key][i]);

  function el(tag, attrs, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "class") node.className = v;
      else if (k === "style") node.style.cssText = v;
      else node.setAttribute(k, v);
    }
    node.append(...kids);
    return node;
  }
  /* ---------- Trendline vẽ tay ----------
   * Là "Đường xu hướng" của thanh công cụ vẽ, xem readTrends. Chưa vẽ thì trang chỉ dùng số Python đã tính. Vẽ xong mới tính lại
   * kịch bản giá, Tenkan, Kijun bằng bản JavaScript cùng công thức. */
  let trends = []; // [{ a, b, color }]; a, b là { i: nến, v: giá }, a nằm trước b
  const levelAt = ({ a, b }, i) => a.v + ((b.v - a.v) * (i - a.i)) / (b.i - a.i);
  // Tính được tại mốc `cut`: bắt đầu trước mốc, và không có điểm nằm trên nến sau mốc (lúc đó chưa biết nến ấy).
  const usable = (cut) => trends.filter(({ a, b }) => a.i < cut && (b.i <= cut || b.i > last()));
  const lineName = (line) => (trends.length > 1 ? `trendline ${trends.indexOf(line) + 1}` : "trendline");
  const RES = { "15m": "15", "1h": "60", "4h": "240" }; // tên khung trong công thức dùng chung; khung khác trùng tên
  const PARAMS = { tenkan: N.tenkan, kijun: N.kijun, senkouB: N.spanB, dg1: N.dg65, dg2: N.dg129, shift: SHIFT, ahead: H, kumo: H };
  const BACK = 400; // số nến đem tính lại: quá đủ cho các đoạn mô phỏng, dao găm 129 và ATR ổn định
  const redone = new Map(); // mốc → kết quả tính lại; xóa khi đổi trendline, đổi mã, đổi khung

  /* Kết quả tại mốc `cut` khi có trendline: fc như S.fc (giá đầy đủ), scene như một dòng của S.scene, dest như một dòng của S.dest,
   * band: vùng vận động [thấp, cao] ở từng nến (giá đầy đủ), drawn: vai trò từng trendline. Dự đoán AI tính lại theo hình vẽ riêng (aiRedo).
   * null = không có trendline dùng được, hoặc mã chưa đủ nến để mô phỏng. */
  function withLines(cut) {
    const used = usable(cut);
    if (!used.length) return null;
    if (!redone.has(cut)) redone.set(cut, compute(cut, used));
    return redone.get(cut);
  }

  function compute(cut, used) {
    const from = Math.max(0, cut + 1 - BACK), bars = [], c = S.c[cut];
    for (let i = from; i <= cut; i++) bars.push({ time: i, high: S.h[i], low: S.l[i], close: S.c[i], volume: S.v[i] });
    const frames = zonesAt(cut).map((z) => ({ key: RES[z.tf] || z.tf, label: M.zones[z.tf], kijun: z.kijun, spot: z.k ? { from: z.low, to: z.high, twist: Boolean(z.twist) } : null }));
    const drawn = used.map((l) => ({ name: lineName(l), at: (i) => levelAt(l, from + i) }));
    const { info } = Indicators.compute("ichimoku-forecast", bars, PARAMS, { res: RES[state.tf] || state.tf, frames, drawn, timing: true });
    if (!info || !info.ahead.scene) return null;
    const { tenkan, kijun, scene } = info.ahead, { aims } = scene;
    const named = (m) => (m.own ? `${m.name} ${M.zones[state.tf] || "khung này"}` : m.frame ? `${m.name} ${m.frame}` : m.name);
    const percent = (v) => Math.round(100 * v);
    const rows = aims.map((x) => [c + x.goal * info.atr, percent(x.chance), x.at,
      [...x.marks].sort((a, b) => (b.main ? 1 : 0) - (a.main ? 1 : 0)).map(named).join(" + "), [...new Set(x.walls.map((m) => m.name))].join(", "), x.arrive]);
    // Mũi tên giá như một dòng của S.dest (% tính bằng phần nghìn); đường giá chính đi thẳng tới mũi tên chính ở nến H, như path_of.
    const dest = info.dest.map((d) => [d.price, Math.round(1000 * d.chance), Math.round(1000 * d.raw)]);
    const goal = dest.length ? dest[0][0] : c;
    const price = Array.from({ length: H }, (_, k) => c + ((goal - c) * (k + 1)) / H);
    return {
      fc: { tenkan, kijun, spanA: tenkan.map((v, k) => (v + kijun[k]) / 2), price },
      dest, band: info.ahead.range.map((r) => [r.from, r.to]),
      scene: [percent(scene.still), ...happened(cut, aims, used, info.atr), ...rows],
      drawn: info.ahead.drawn.map((d, k) => ({ ...d, level: levelAt(used[k], cut), aim: aims.findIndex((x) => x.marks.some((m) => m.drawn && m.name === d.name)) })),
    };
  }

  /* Mũi tên giá và vùng vận động ở tầm n (khác H) khi có trendline: chạy lại bản web với ahead = n, chỉ lấy dest, band (giá đầy đủ).
   * Đường Ichimoku và kịch bản vẫn theo H (withLines). */
  const redoneAt = new Map(); // "mốc|tầm" → kết quả; xóa cùng lúc với redone
  function linesAt(cut, n) {
    const used = usable(cut);
    if (!used.length) return null;
    const key = `${cut}|${n}`;
    if (!redoneAt.has(key)) {
      const from = Math.max(0, cut + 1 - BACK), bars = [];
      for (let i = from; i <= cut; i++) bars.push({ time: i, high: S.h[i], low: S.l[i], close: S.c[i], volume: S.v[i] });
      const frames = zonesAt(cut).map((z) => ({ key: RES[z.tf] || z.tf, label: M.zones[z.tf], kijun: z.kijun, spot: z.k ? { from: z.low, to: z.high, twist: Boolean(z.twist) } : null }));
      const drawn = used.map((l) => ({ name: lineName(l), at: (i) => levelAt(l, from + i) }));
      const { info } = Indicators.compute("ichimoku-forecast", bars, { ...PARAMS, ahead: n }, { res: RES[state.tf] || state.tf, frames, drawn, timing: true });
      redoneAt.set(key, info && info.ahead.scene ? { dest: info.dest.map((d) => [d.price, Math.round(1000 * d.chance), Math.round(1000 * d.raw)]), band: info.ahead.range.map((r) => [r.from, r.to]) } : null);
    }
    return redoneAt.get(key);
  }

  /* Như first_touch của Python: [0 chạm vùng trên trước / 1 vùng dưới / 2 không chạm vùng nào, sau mấy nến]; [null, null] = chưa đủ nến. */
  function happened(cut, aims, used, atr) {
    const c = S.c[cut];
    for (let j = cut + 1; j <= Math.min(cut + H, last()); j++) {
      const hit = aims.map(({ way, away, marks }) => {
        const off = (v) => (way * (v - c)) / atr, edge = off((way > 0 ? S.h : S.l)[j]);
        const meets = (v) => off(v) >= M.near && off(v) <= edge;
        return marks.length ? marks.some((m) => (m.own ? meets(S.line.kijun[j]) : m.drawn ? meets(levelAt(used.find((l) => lineName(l) === m.name), j)) : edge >= m.away)) : edge >= away;
      });
      if (hit[0] || hit[1]) return [hit[0] && hit[1] ? (S.c[j] > c ? 0 : 1) : hit[0] ? 0 : 1, j - cut];
    }
    return cut + H <= last() ? [2, H] : [null, null];
  }

  const keyMark = (key, dash) => el("span", { class: "key" + (dash ? " dash" : ""), style: `--c:${COLOR[key]}` });

  /* ---------- Biểu đồ ---------- */
  const LOOK = {
    autoSize: true,
    layout: { background: { type: LW.ColorType.Solid, color: css("--panel") }, textColor: css("--text") },
    grid: { vertLines: { visible: false }, horzLines: { color: css("--grid") } },
    rightPriceScale: { borderColor: css("--border"), scaleMargins: { top: 0.08, bottom: 0.06 } },
    timeScale: { borderColor: css("--border") },
    crosshair: { mode: LW.CrosshairMode.Normal },
    localization: { locale: "vi-VN", dateFormat: "dd/MM/yyyy" },
  };
  const chart = LW.createChart($("chart"), LOOK);
  const priceFormat = { type: "custom", minMove: 1, formatter: (v) => money(v) };
  const CANDLE = { upColor: css("--up"), downColor: css("--down"), borderVisible: false, priceFormat, priceLineVisible: false, lastValueVisible: false };
  const candles = chart.addSeries(LW.CandlestickSeries, CANDLE);
  const quiet = { priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, priceFormat };
  const PALE = 0.45; // độ rõ của đoạn dự phóng sau nến BOLD
  const real = {}, dash = {}, tail = {}; // dash: đoạn dự phóng đậm, tail: đoạn nhạt nối sau
  const realLook = (key) => ({ ...quiet, color: COLOR[key], lineWidth: key.startsWith("span") ? 1 : 2 });
  for (const key of ROWS.slice(0, -1)) { // giá vẽ riêng, xem pathsAt
    real[key] = chart.addSeries(LW.LineSeries, realLook(key));
    dash[key] = chart.addSeries(LW.LineSeries, { ...quiet, color: COLOR[key], lineWidth: 3, lineStyle: LW.LineStyle.Dashed });
    tail[key] = chart.addSeries(LW.LineSeries, { ...quiet, color: fade(COLOR[key], PALE), lineWidth: 2, lineStyle: LW.LineStyle.Dashed });
  }
  // Ba mũi tên giá, theo thứ tự của pathsAt: mũi tên chính dày hơn hẳn, mũi tên dự phòng mảnh và nhạt dần (bản web FADES 1, 1, 0,7).
  // Mỗi mũi tên đậm tới nến BOLD rồi nhạt.
  const PATH = [[4, 1, 0.5], [2, 0.75, 0.35], [2, 0.525, 0.245]].map(([lineWidth, bold, pale]) => ({ lineWidth, bold: fade(COLOR.price, bold), pale: fade(COLOR.price, pale) }));
  const ways = PATH.map(({ lineWidth, ...look }) => Object.fromEntries(["bold", "pale"].map((part) => [part, chart.addSeries(LW.LineSeries, { ...quiet, lineWidth, color: look[part], lineStyle: LW.LineStyle.Dashed })])));

  /* Số liệu để vẽ, dùng chung cho khung chính và khung phụ. Q: dữ liệu một mã ở một khung. Tới nến `cut` là đã biết lúc dự báo, sau đó là
   * kết quả thật, vẽ mờ; dừng ở nến `end`. */
  const candlesOf = (Q, cut, end) => Q.days.map((time, i) => {
    if (i > end) return { time };
    const bar = { time, open: Q.o[i], high: Q.h[i], low: Q.l[i], close: Q.c[i] };
    if (i > cut) bar.color = bar.wickColor = fade(bar.close >= bar.open ? css("--up") : css("--down"), 0.45);
    return bar;
  });
  function lineOf(Q, key, cut, end) { // mây biết trước 26 nến nên dịch tới bấy nhiêu
    const sh = shiftOf(key);
    return Q.line[key].map((value, i) => (value === null || i > end ? { time: Q.days[i + sh] } : { time: Q.days[i + sh], value, color: i > cut ? fade(COLOR[key], 0.55) : COLOR[key] }));
  }
  /* Tô giữa hai mép mây, từ nến `from` tới `to`; at(i) = [Senkou A, Senkou B]. x, y: đổi nến, giá ra tọa độ. */
  function fillCloud(ctx, x, y, from, to, at, alpha) {
    for (let i = from; i < to; i++) {
      const [a0, b0] = at(i), [a1, b1] = at(i + 1), x0 = x(i), x1 = x(i + 1);
      if (x0 === null || x1 === null || [a0, b0, a1, b1].includes(null)) continue;
      ctx.fillStyle = fade(a0 + a1 >= b0 + b1 ? "#43a047" : "#f44336", alpha);
      ctx.beginPath();
      ctx.moveTo(x0, y(a0)); ctx.lineTo(x1, y(a1)); ctx.lineTo(x1, y(b1)); ctx.lineTo(x0, y(b0));
      ctx.fill();
    }
  }
  /* Tô giữa hai dải Bollinger, từ nến `from` tới `to`. */
  function fillBand(ctx, x, y, upper, lower, from, to, color) {
    const spots = [];
    for (let i = from; i <= to; i++) if (isNum(upper[i])) spots.push(i);
    ctx.fillStyle = color;
    ctx.beginPath();
    spots.forEach((i) => ctx.lineTo(x(i), y(upper[i])));
    spots.reverse().forEach((i) => ctx.lineTo(x(i), y(lower[i])));
    ctx.fill();
  }

  /* Lớp vẽ thêm: mây, vạch ngày dự báo, mũi tên, nhãn, các dự phóng cũ. */
  const X = (i) => chart.timeScale().logicalToCoordinate(i);
  const Y = (v) => candles.priceToCoordinate(v);

  const trusted = (key) => reach(M.all[state.tf][key], (cell) => cell[3]);

  /* Vùng thời gian Ichimoku tại mốc `cut`, nến nhiều số đếm hội tụ đứng trước:
   * [{ h: số nến nữa, cloud: mây mỏng cũng ở đó, from: [{ i: nến đỉnh hoặc đáy, top, n: số đếm }] }] */
  const turnsAt = (cut) => (S.turn[cut - S.first] || []).map(([h, cloud, ...v]) => ({ h, cloud, from: v.flatMap((ago, k) => (k % 2 ? [] : [{ i: cut - Math.abs(ago), top: ago > 0, n: v[k + 1] }])) }));

  /* Vì sao giá dễ tới đích ở nến thứ h. */
  function countSay(cut, h) {
    const turn = turnsAt(cut).find((t) => t.h === h);
    if (!turn) return "không có nến nào trùng số đếm Ichimoku, lấy theo mô phỏng";
    const each = turn.from.map((f) => `số ${f.n} từ ${f.top ? "đỉnh" : "đáy"} ${dmy(S.days[f.i])}`);
    return "vùng thời gian: " + [...each, ...(turn.cloud ? ["mây mỏng ở đó"] : [])].join(", ");
  }

  /* Hai kịch bản giá tại mốc `cut`, dễ xảy ra hơn đứng trước; null khi mã chưa đủ nến để mô phỏng.
   * main: kịch bản chính, null khi dễ xảy ra nhất là không chạm vùng nào. still: % không chạm vùng nào. real, when: chuyện đã xảy ra (0 chạm vùng trên trước, 1 vùng dưới, 2 không chạm) và sau mấy nến. */
  function sceneAt(cut) {
    const row = (withLines(cut) || { scene: S.scene[cut - S.first] }).scene;
    if (!row) return null;
    const [still, real, when, ...aims] = row;
    const list = aims.map(([level, chance, at, names, walls, arrive], k) => ({ up: k === 0, k, level, chance, at, names: names || "biên dao động, chưa có mốc nào", walls, arrive }));
    list.sort((a, b) => b.chance - a.chance);
    return { still, real, when, aims: list, main: list[0].chance >= still ? list[0] : null };
  }
  const sign = (aim) => `${aim.up ? "▲" : "▼"} ${aim.chance}%`;

  /* Mũi tên giá tại mốc `cut`, như bản web, từ 1 tới 3 mũi tên, mũi tên chính đứng đầu. Mỗi mũi tên đi thẳng từ giá lúc dự báo tới
   * mức giá ở nến H. k: thứ tự (0: chính), level: giá ở đầu mũi tên, chance: % hiện ra (đã hiệu chỉnh, mũi tên dự phòng không cao hơn
   * mũi tên chính), raw: % mô phỏng, at(h): giá sau h nến (0…H). [] khi lúc đó chưa đủ nến để mô phỏng. */
  function pathsAt(cut, n = mine.ahead.n) {
    const redo = n === H ? withLines(cut) : linesAt(cut, n), c = S.c[cut];
    const rows = (redo ? relied(n, redo.dest) : (S.dest[cut - S.first] || [])[M.curves.indexOf(n)]) || [];
    return rows.map(([level, chance, raw], k) => ({ k, n, level, chance: chance / 10, raw: raw / 10, at: (h) => c + ((level - c) * h) / n }));
  }
  /* Mũi tên đáng tin ở tầm n, như reliable của script (M.rely: tầm -> [% tối thiểu của mũi tên chính, của mũi tên dự phòng], null là
   * không vẽ): mũi tên dự phòng chỉ vẽ khi mũi tên chính được vẽ. rows: [[giá, % phần nghìn, % mô phỏng phần nghìn]]. */
  function relied(n, rows) {
    const [main, side] = M.rely[n] || [null, null];
    if (!rows.length || main === null || rows[0][1] < 1000 * main) return [];
    return [rows[0], ...(side === null ? [] : rows.slice(1).filter((d) => d[1] >= 1000 * side))];
  }
  /* Vùng vận động tại mốc `cut`: [thấp, cao] ở từng nến 1…H, 8 trên 10 kịch bản mô phỏng có giá nằm giữa; null khi chưa đủ nến. */
  function bandAt(cut, n = mine.ahead.n) {
    const redo = n === H ? withLines(cut) : linesAt(cut, n);
    if (redo) return redo.band.slice(0, n);
    const row = S.band[cut - S.first], c = S.c[cut];
    return row && Array.from({ length: n }, (_, k) => [c + row[2 * k], c + row[2 * k + 1]]);
  }
  /* Dự đoán AI tại mốc `cut` (ai_of của script; có hình vẽ tay dùng được thì dựng lại, aiRedo): MỘT đường giá theo cung cầu. trend: xu hướng SMC (1, −1,
   * 0); zones: vùng hợp lưu [{ way: 1 cầu / −1 cung, prox: mép gần, dist: mép xa, week: vùng khung tuần, kind, from: nến đầu của vùng,
   * points, stay: số nến giá đã nằm ở vùng, drawn: 0 của script / 1 hình vẽ đứng yên / 2 đường vẽ tay }]; legs: các nhịp của đường [{ h0, h1, way (0: đi ngang), act, zone, through, end: giá cuối nhịp, capped: bị kéo về mép vùng
   * vận động, why: phần điểm vượt / quay đầu của nhịp đi ngang { trend, zone, tests, flow, candle } hoặc null, aim: đích của nhịp quay
   * đầu }] (cung_cau.project); tired: { 1: dấu hiệu đà tăng yếu, −1: đà giảm yếu }; force: thanh khoản, nến lúc dự báo { flow, candle:
   * 1 / 0 / −1, share: phần khối lượng phiên tăng, clv: vị trí giá đóng cửa trong nến } (cung_cau.force_of); at(h): giá sau h nến
   * (0…H); level: giá ở nến n; half(h): nửa bề rộng dải ± M.ai_k σ ở nến h (giá, null khi chưa đủ nến); redrawn: tên các hình vẽ tay
   * đã dùng, null khi đường là của script. */
  function aiAt(cut, n = mine.ahead.n) {
    const redo = aiRedo(cut), row = redo ? redo.row : S.ai[cut - S.first];
    if (!row) return null;
    const [trend, zs, ls, [sigma, tiredUp, tiredDown, mlP = -1, mlSure = 0, lead = 0, flow = 0, candle = 0, share = 500, clv = 0], , ...rest] = row;
    const c = S.c[cut], at = (h) => (h ? c + rest[h - 1] : c);
    const zones = zs.map(([way, prox, dist, week, kind, from, points, stay = 0, drawn = 0]) => ({ way, prox, dist, week: !!week, kind, from: cut + from, points, stay, drawn }));
    const legs = ls.map(([h0, h1, way, act, zone, through, end, capped, why = [], aim = ""]) => ({
      h0, h1, way, act, end, capped: !!capped, zone: zone < 0 ? null : zones[zone], through: through.map((k) => zones[k]),
      why: why.length ? { trend: why[0], zone: why[1], tests: why[2], flow: why[3], candle: why[4] } : null, aim,
    }));
    const half = (h) => (sigma < 0 ? null : (M.ai_k * sigma / 1000) * S.atr[cut] * Math.sqrt(h));
    const ml = mlP < 0 ? null : { p: mlP / 1000, sure: !!mlSure, lead: ["", "cùng", "đổi"][lead] };
    return { n, trend, zones, legs, at, level: at(n), half, tired: { 1: tiredUp, [-1]: tiredDown }, ml, force: { flow, candle, share: share / 1000, clv: clv / 1000 },
      redrawn: redo ? redo.used : null };
  }

  /* ---------- Hình vẽ tay trong Dự đoán AI ----------
   * Người dùng 28/12/2026: "khi tôi sử dụng fibonanci và các công cụ vẽ thì thực hiện tính toán lại dự phóng", chọn bốn loại hình và
   * "vẽ tay là vùng mạnh". Hình chữ nhật là một vùng (giá đang nằm trong hình thì cạnh trên là cản, cạnh dưới là đỡ); Fibonacci thoái lui
   * là 7 mức giá có thể chững lại (ChartDrawings.FIB); đường xu hướng (cả tia, đường kéo dài) và hai cạnh của kênh song song là cản / hỗ
   * trợ đi theo đường: lấy giá của đường ở nến đường tím gặp nó (đoán nến gặp, dựng đường, lấy nến gặp thật rồi dựng lại, LINE_PASSES
   * lượt). Mỗi hình tự nó là vùng mạnh như vùng hợp lưu từ 3 điểm (cung_cau.verdict: vùng −2, nên đi thuận xu hướng SMC thôi chưa vượt,
   * cần thêm thanh khoản hoặc nến); trùng vùng của script (cách ≤ JOIN ATR) thì gộp, vùng đó thêm 1 điểm như một nguồn mới. Đường dựng
   * lại bằng CungCau.project (cung_cau.js, cùng số với cung_cau.py); xu hướng SMC, tốc độ nhịp, Kijun, mây mỏng, học máy, thanh khoản,
   * nến và vùng vận động giữ như script đã tính. Áp theo lý thuyết, chưa đo trên quá khứ: 120 mã không có hình vẽ tay để đo.
   * Hình dùng được ở mốc khi không có điểm nào nằm trên nến sau mốc mà chưa tới nến cuối (lúc dự báo chưa biết các nến đó), như
   * trendline của Ichimoku; đường thẳng còn phải bắt đầu trước mốc. Chưa vẽ gì thì trang dùng đúng đường Python đã tính sẵn. */
  const DRAWN_TOOLS = { rect: "hình chữ nhật", fib: "Fibonacci", trend: "trendline", ray: "tia", extended: "đường kéo dài", channel: "kênh" };
  const LINE_PASSES = 3;
  let drawnShapes = []; // [{ tool, pts: [{ i, v }] }]: v là giá đã nhân S.scale, điểm theo thứ tự bấm
  const aiRedone = new Map(); // mốc → { row: dòng như S.ai, used: các hình đã dùng } hoặc null; xóa mỗi lần đọc lại hình vẽ
  function readDrawn() {
    drawnShapes = Object.keys(DRAWN_TOOLS).flatMap((tool) => drawings.shapes(tool).map(({ points }) => ({ tool, pts: points.map(({ i, p }) => ({ i, v: p * S.scale })) })));
    aiRedone.clear();
  }
  const fibName = (r) => r.toLocaleString("vi-VN", { maximumFractionDigits: 3 });

  /* Hình dùng được ở mốc `cut` -> { flat: vùng đứng yên [{ lo, hi, kind, from }], lines: đường [{ at(i): giá ở nến i, kind, from }],
   * say: tên từng hình kèm giá }; giá đã nhân S.scale, from là nến đầu của hình. */
  function drawnAt(cut) {
    const known = (pt) => pt.i <= cut || pt.i > last(), flat = [], lines = [], say = [];
    for (const { tool, pts } of drawnShapes) {
      if (!pts.length || !pts.every(known)) continue;
      const from = Math.min(...pts.map((pt) => pt.i)), name = DRAWN_TOOLS[tool];
      if (tool === "rect" && pts.length >= 2) {
        const lo = Math.min(pts[0].v, pts[1].v), hi = Math.max(pts[0].v, pts[1].v);
        flat.push({ lo, hi, kind: name, from });
        say.push(`${name} ${money(lo)}–${money(hi)}`);
      } else if (tool === "fib" && pts.length >= 2) {
        const [a, b] = pts;
        for (const r of ChartDrawings.FIB) flat.push({ lo: b.v - r * (b.v - a.v), hi: b.v - r * (b.v - a.v), kind: `${name} ${fibName(r)}`, from });
        say.push(`${name} ${money(Math.min(a.v, b.v))}–${money(Math.max(a.v, b.v))}`);
      } else if (pts.length >= 2) {
        // Tia đi từ điểm bấm đầu qua điểm thứ hai; các đường khác xét theo thứ tự nến. Kênh: cạnh thứ nhất qua hai điểm đầu.
        const [a, b] = tool === "ray" || tool === "channel" ? pts : [...pts].sort((p, q) => p.i - q.i);
        if (a.i === b.i || Math.min(a.i, b.i) >= cut || (tool === "ray" && b.i < a.i)) continue;
        const slope = (b.v - a.v) / (b.i - a.i), base = (i) => a.v + slope * (i - a.i);
        if (tool === "channel") {
          if (!pts[2]) continue;
          const off = pts[2].v - base(pts[2].i), top = Math.max(0, off), low = Math.min(0, off);
          lines.push({ at: (i) => base(i) + top, kind: `${name} (cạnh trên)`, from }, { at: (i) => base(i) + low, kind: `${name} (cạnh dưới)`, from });
          say.push(`${name} ${money(base(cut) + low)}–${money(base(cut) + top)} ở mốc`);
        } else {
          lines.push({ at: base, kind: name, from });
          say.push(`${name} ở ${money(base(cut))} tại mốc`);
        }
      }
    }
    return { flat, lines, say };
  }

  /* Dự đoán AI tại mốc `cut` dựng lại theo hình vẽ tay (xem đầu phần) -> { row: cùng dạng một dòng S.ai, used: tên các hình }; null khi
   * không có hình dùng được trong cung_cau.FAR ATR quanh giá, hoặc mốc chưa có Dự đoán AI. */
  function aiRedo(cut) {
    if (!drawnShapes.length) return null;
    if (!aiRedone.has(cut)) aiRedone.set(cut, rebuild(cut));
    return aiRedone.get(cut);
  }
  function rebuild(cut) {
    const row = S.ai[cut - S.first], c = S.c[cut], atr = S.atr[cut], K = M.cc;
    if (!row || !atr || !row[4] || !row[4][0].length) return null;
    const drawn = drawnAt(cut);
    if (!drawn.flat.length && !drawn.lines.length) return null;
    const [trend, zs, , extras, [paceRow, aimRows]] = row, off = (v) => (v - c) / atr, pad = K.TOUCH * atr;
    // Số nến liền nhau tới mốc giá đóng cửa nằm ở vùng (như stay_of); lo(i), hi(i): hai mép ở nến i (đường thẳng đổi theo nến)
    const stayOf = (lo, hi) => {
      let n = 0;
      while (n < K.SIDE_BARS[1] && cut - n >= 0 && lo(cut - n) - pad <= S.c[cut - n] && S.c[cut - n] <= hi(cut - n) + pad) n++;
      return n;
    };
    const zones = zs.map(([way, prox, dist, week, kind, from, points, stay = 0]) => ({ way, prox: off(prox), dist: off(dist), week: !!week, kind, from, points, stay, drawn: 0 }));
    const near = (z) => Math.abs(z.prox) <= K.FAR;
    let used = 0;
    for (const d of drawn.flat) {
      const lo = off(d.lo), hi = off(d.hi), kind = `vẽ tay: ${d.kind}`, from = d.from - cut;
      const parts = lo > 0 || (lo === hi && lo >= 0) ? [[-1, lo, hi]] : hi < 0 ? [[1, hi, lo]] : [[-1, hi, hi], [1, lo, lo]]; // giá trong hình: cạnh trên cản, cạnh dưới đỡ
      for (const [way, prox, dist] of parts) {
        const z = { way, prox, dist, week: false, kind, from, points: 3, stay: 0, drawn: 1 };
        if (!near(z)) continue;
        used++;
        const zl = Math.min(prox, dist), zh = Math.max(prox, dist);
        const m = zones.find((x) => !x.line && x.way === way && zl <= Math.max(x.prox, x.dist) + K.JOIN && zh >= Math.min(x.prox, x.dist) - K.JOIN);
        if (!m) { zones.push(z); continue; }
        if (way > 0) { m.prox = Math.max(m.prox, prox); m.dist = Math.min(m.dist, dist); } else { m.prox = Math.min(m.prox, prox); m.dist = Math.max(m.dist, dist); }
        if (!m.drawn) m.points += 1; // như cung_cau.points_of: thêm một nguồn (vẽ tay) là thêm một điểm
        m.drawn = 1;
        m.from = Math.min(m.from, from);
        if (!m.kind.split(" + ").includes(kind)) m.kind += " + " + kind;
      }
    }
    for (const z of zones) if (z.drawn) z.stay = stayOf(() => c + atr * Math.min(z.prox, z.dist), () => c + atr * Math.max(z.prox, z.dist));
    const lines = drawn.lines.map((l) => ({ ...l, h: CungCau.travel(off(l.at(cut)), 1, K), stay: stayOf(l.at, l.at) }));
    const pace = { push: paceRow[0], pull: paceRow[1], size: paceRow[2], back: paceRow[3], push_ref: K.leg_speed.push, pull_ref: K.leg_speed.pull };
    const aims = aimRows.map(([v, kind]) => ({ price: off(v), kind }));
    const band = S.band[cut - S.first], bound = band ? Array.from({ length: H }, (_, k) => [band[2 * k] / atr, band[2 * k + 1] / atr]) : null;
    const lead = extras[4] && extras[3] >= 0 ? (extras[3] >= 500 ? 1 : -1) : null; // như ml_lead: học máy tin cao thì nhịp đầu theo chiều đó
    const force = { flow: extras[6] || 0, candle: extras[7] || 0 };
    let list = [], res = null;
    for (let pass = 0; pass < (lines.length ? LINE_PASSES : 1); pass++) {
      const moving = lines.map((l) => {
        const v = off(l.at(cut + l.h));
        return { way: v >= 0 ? -1 : 1, prox: v, dist: v, week: false, kind: `vẽ tay: ${l.kind}`, from: l.from - cut, points: 3, stay: l.stay, drawn: 2, line: l };
      }).filter(near);
      // Thứ tự như ai_of: vùng cung rồi vùng cầu, mỗi bên từ gần tới xa
      list = [-1, 1].flatMap((way) => [...zones, ...moving].filter((z) => z.way === way).sort((a, b) => Math.abs(a.prox) - Math.abs(b.prox)));
      res = CungCau.project(trend, list, pace, H, { bound, lead, force, aims }, K);
      for (const l of lines) {
        const k = list.findIndex((z) => z.line === l);
        const meet = k < 0 ? null : res.legs.find((g) => g.act === "tới" && g.zone === k) || res.legs.find((g) => g.through.includes(k));
        if (meet) l.h = meet.act === "tới" ? meet.h1 : (meet.h0 + meet.h1) / 2;
      }
      if (!pass) used += moving.length;
    }
    if (!used) return null;
    const round = (v) => Math.round(v), at = (v) => round(Math.max(0, c + atr * v));
    const ext = [...extras];
    ext[5] = res.lead === "cùng" ? 1 : res.lead === "đổi" ? 2 : 0;
    return {
      row: [trend, list.map((z) => [z.way, round(c + atr * z.prox), round(c + atr * z.dist), +z.week, z.kind, z.from, z.points, z.stay, z.drawn]),
        res.legs.map((g) => [g.h0, g.h1, g.way, g.act, g.zone === null ? -1 : g.zone, g.through, at(g.v1), +g.capped, g.why || [], g.aim || ""]),
        ext, row[4], ...res.path.map((v) => at(v) - round(c))],
      used: drawn.say,
    };
  }
  /* Tên vùng, ví dụ "cung DBD (tuần) 24.100–24.640". */
  const zoneName = (z) => `${z.way > 0 ? "cầu" : "cung"} ${z.kind}${z.week ? " (tuần)" : ""} ${money(Math.min(z.prox, z.dist))}–${money(Math.max(z.prox, z.dist))}`;
  /* Sai lệch trung bình (% giá lúc dự báo) của đường và của đường đứng yên so với giá đóng cửa thật ở nến 1…n đã biết, như score_ai. */
  function aiError(d, cut, n) {
    const c = S.c[cut], known = Math.min(n, seen() - cut);
    if (known < 1) return null;
    let line = 0, still = 0;
    for (let h = 1; h <= known; h++) {
      line += Math.abs(d.at(h) - S.c[cut + h]);
      still += Math.abs(c - S.c[cut + h]);
    }
    return { known, line: (100 * line) / known / c, still: (100 * still) / known / c };
  }
  const arrowsOn = () => shown("price") && mine.ahead.arrows; // mũi tên trắng: tắt được ở ⚙ Dự đoán
  const CURVE = css("--curve");
  const SIGMA = `±${num(M.ai_k, M.ai_k % 1 ? 2 : 0)}σ`; // tên dải tím, theo AI_SIGMA_K của script
  /* Mũi tên trắng tại mốc `cut`: dự đoán uy tín, tức loại đã đo đúng từ M.trust.min/100 trên cả hai giai đoạn (TRUST_MIN của script). Tới
   * 28/12/2026 chỉ học máy tin cao đạt: mũi tên đi từ giá lúc dự báo tới ± M.trust.atr ATR sau M.trust.bars nến theo chiều học máy, đúng
   * nhãn học máy (chạm +1 ATR trước −1 ATR). way: 1 lên / −1 xuống; from, to: giá ở gốc, ở đầu mũi tên; lean: % học máy; hit: kết quả thật
   * { h: nến chạm, right: chạm đúng chiều trước } hoặc { h: null } khi hết nến mà chưa chạm bên nào, null khi chưa đủ nến để biết.
   * null khi mốc này không có mũi tên. */
  function trustAt(cut) {
    if (!arrowsOn() || Math.min(...Object.values(M.ml_right)) < M.trust.min) return null;
    const d = aiAt(cut), ml = d && d.ml;
    if (!ml || !ml.sure || !S.atr[cut]) return null;
    const way = ml.p >= 0.5 ? 1 : -1, c = S.c[cut], step = M.trust.atr * S.atr[cut], n = M.trust.bars;
    let hit = null;
    for (let h = 1; h <= n && cut + h <= seen(); h++) {
      const up = S.h[cut + h] >= c + step, down = S.l[cut + h] <= c - step;
      if (up || down) { hit = { h, right: up && down ? null : (up ? 1 : -1) === way }; break; } // cùng một nến chạm cả hai: không biết bên nào trước
      if (h === n) hit = { h: null };
    }
    return { way, n, from: c, to: c + way * step, lean: Math.round(100 * Math.max(ml.p, 1 - ml.p)), hit };
  }
  /* Lời giải thích khi rê chuột vào mũi tên trắng. */
  function trustNotes(t) {
    const up = t.way > 0, r = M.ml_right;
    const real = !t.hit ? "Chưa đủ nến để biết kết quả." : t.hit.h === null ? `Thực tế: sau ${t.n} ${unit()} chưa chạm bên nào.`
      : t.hit.right === null ? `Thực tế: ${unit()} thứ ${t.hit.h} chạm cả hai mức, không biết bên nào trước.`
      : `Thực tế: ${unit()} thứ ${t.hit.h} chạm ${t.hit.right === up ? "+" : "−"}${num(M.trust.atr)} ATR trước: ${t.hit.right ? "đúng" : "sai"}.`;
    return [
      `Học máy tin cao (mô hình cho ${t.lean}%): giá dễ chạm ${money(t.to)} (${up ? "+" : "−"}${num(M.trust.atr)} ATR) trước ${money(2 * t.from - t.to)} (${up ? "−" : "+"}${num(M.trust.atr)} ATR) trong ${t.n} ${unit()}.`,
      `Chỉ vẽ loại dự đoán đã đo đúng từ ${M.trust.min}/100: trên 120 mã, ở mốc học máy tin cao giá chạm đúng chiều trước ${num(r["2018–2024"], 1)}/100 (2018–2024), ${num(r["2025–2026"], 1)}/100 (2025–2026); khoảng 2% số mốc có mũi tên.`,
      "Mũi tên chỉ nói bên nào dễ bị chạm trước, giá không đi thẳng như mũi tên; sau 10 phiên đường không sát hơn.",
      real,
    ];
  }
  /* Tô một dải bắt đầu từ giá lúc dự báo: rows là [thấp, cao] ở nến 1, 2… sau mốc `cut`. line: màu viền chấm, bỏ trống thì không viền. */
  function fillAhead(ctx, cut, rows, fill, line) {
    const c = S.c[cut], edges = [0, 1].map((side) => [[cut, c], ...rows.map((row, k) => [cut + k + 1, row[side]])]);
    const trace = (points) => points.forEach(([i, v], k) => (k ? ctx.lineTo(X(i), Y(v)) : ctx.moveTo(X(i), Y(v))));
    ctx.beginPath();
    trace(edges[1]);
    for (const [i, v] of [...edges[0]].reverse()) ctx.lineTo(X(i), Y(v));
    ctx.closePath();
    ctx.fillStyle = fill;
    ctx.fill();
    if (!line) return;
    ctx.strokeStyle = line;
    ctx.lineWidth = 1;
    ctx.setLineDash([2, 3]);
    for (const edge of edges) { ctx.beginPath(); trace(edge); ctx.stroke(); }
    ctx.setLineDash([]);
  }
  /* SMC tại mốc `cut` (indicators/smc.js) trên M.smc_bars nến tới mốc, như smc_of của script: không nhìn trước tương lai, và cùng
   * cửa sổ với lộ trình của Dự đoán AI. Chỉ số nến đổi về chỉ số của trang. Giữ kết quả của mốc vừa tính. */
  let smcMemo = null;
  function smcAt(cut) {
    const key = `${state.sym}|${state.tf}|${cut}`;
    if (!smcMemo || smcMemo.key !== key) {
      const from = Math.max(0, cut - M.smc_bars + 1), out = SMC.analyze(barsOf(from, cut)), at = (v) => (v === null ? null : v + from);
      smcMemo = { key, out: { ...out, breaks: out.breaks.map((b) => ({ ...b, i: at(b.i), pivot: at(b.pivot) })), zones: out.zones.map((z) => ({ ...z, i: at(z.i) })) } };
    }
    return smcMemo.out;
  }
  const SMC_NAME = { choch: "CHoCH", bos: "BOS", first: "BOS" }; // lần phá đầu tiên chưa có xu hướng trước để "đổi tính chất"
  /* Vẽ SMC: đường ngang từ đỉnh, đáy xoay tới nến phá kèm nhãn; hộp order block còn hiệu lực kéo tới hết tầm dự báo. */
  function drawSmc(ctx, cut) {
    const { breaks, zones } = smcAt(cut);
    const font = ctx.font;
    const tag = (text, x, y, fill, color = "#ffffff") => {
      const w = ctx.measureText(text).width;
      ctx.fillStyle = fill;
      ctx.fillRect(x - w / 2 - 5, y - 8, w + 10, 16);
      ctx.fillStyle = color;
      ctx.fillText(text, x - w / 2, y + 1);
    };
    ctx.font = '600 11px -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
    for (const z of zones) {
      if (z.kind !== "OB") continue;
      const color = css(z.way > 0 ? "--up" : "--down"), x0 = X(z.i), x1 = X(cut + H), y0 = Y(z.high), y1 = Y(z.low);
      if (x0 === null || x1 === null) continue;
      ctx.fillStyle = fade(color, 0.18);
      ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
      ctx.strokeStyle = fade(color, 0.75);
      ctx.lineWidth = 1;
      ctx.strokeRect(x0, y0, x1 - x0, y1 - y0);
      const text = `OB ${z.way > 0 ? "↑" : "↓"}`;
      tag(text, x0 + ctx.measureText(text).width / 2 + 5, y0, color);
      ctx.fillStyle = fade(css("--text"), 0.8);
      ctx.fillText(text, (x0 + x1) / 2 - ctx.measureText(text).width / 2, (y0 + y1) / 2 + 1);
    }
    for (const b of breaks) {
      const x0 = X(b.pivot), x1 = X(b.i), y = Y(b.level);
      if (x0 === null || x1 === null || y === null) continue;
      const main = b.kind !== "bos", color = main ? css("--choch") : fade(css("--muted"), 0.9);
      ctx.strokeStyle = color;
      ctx.lineWidth = main ? 1.5 : 1;
      ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
      tag(`${SMC_NAME[b.kind]} ${b.way > 0 ? "↑" : "↓"}`, (x0 + x1) / 2, y, main ? fade(color, 0.9) : "rgba(60,66,80,.9)");
    }
    ctx.font = font;
  }
  const round5 = (chance) => Math.round(chance / 5) * 5; // chữ ≈% ở đầu mũi tên làm tròn 5 như bản web: số lẻ hơn không có nghĩa
  const hits = (level, real) => Math.abs(level - real) <= M.tol * real; // trúng: giá thật trong ±tol quanh đầu mũi tên, như score_dest

  function drawUnder({ context: ctx, mediaSize }) {
    if (!S) return;
    const { cut } = state;
    drawStudies(ctx, mediaSize);
    if (partOn("thin")) {
      for (const z of zonesAt(cut)) {
        if (!z.k) continue;
        const y0 = Y(z.high), y1 = Y(z.low), h = Math.max(3, y1 - y0);
        ctx.fillStyle = fade(COLOR.thin, 0.16);
        ctx.fillRect(X(cut), (y0 + y1 - h) / 2, mediaSize.width - X(cut), h);
      }
    }
    // Vùng vận động trắng mờ không vẽ nữa (người dùng 28/12/2026: "không cần thiết"); đường AI vẫn bị giữ trong nó.
    const boxes = shown("price") && mine.ahead.cone && aiAt(cut);
    if (boxes) for (const z of boxes.zones.filter((z) => z.drawn !== 2)) { // vùng cung cầu còn mới: hộp từ nến đầu của vùng tới hết tầm dự phóng; vùng tuần đậm hơn; đường vẽ tay đã có sẵn trên biểu đồ
      const x0 = X(z.from), x1 = Math.min(mediaSize.width, X(cut + boxes.n + 4)), y0 = Y(Math.max(z.prox, z.dist));
      const h = Math.max(2, Y(Math.min(z.prox, z.dist)) - y0), rgb = z.way > 0 ? "38,166,154" : "239,83,80";
      ctx.fillStyle = `rgba(${rgb},${z.week ? 0.22 : 0.13})`;
      ctx.fillRect(x0, y0, x1 - x0, h);
      ctx.strokeStyle = `rgba(${rgb},${z.week ? 0.85 : 0.5})`;
      ctx.lineWidth = z.week ? 1.5 : 1;
      ctx.strokeRect(x0, y0, x1 - x0, h);
    }
    if (!partOn("cloud")) return;
    fillCloud(ctx, X, Y, SHIFT, cut + SHIFT, (i) => [S.line.spanA[i - SHIFT], S.line.spanB[i - SHIFT]], 0.2);
    const ahead = (i) => {
      const h = i - cut - SHIFT;
      return h === 0 ? [S.line.spanA[cut], S.line.spanB[cut]] : [forecast(cut, "spanA", h), forecast(cut, "spanB", h)];
    };
    fillCloud(ctx, X, Y, cut + SHIFT, cut + SHIFT + H, ahead, 0.1);
  }

  function drawOver({ context: ctx, mediaSize }) {
    if (!S) return;
    const { cut } = state;

    if (state.old) { // các dự phóng cũ, cách nhau H nến
      ctx.lineWidth = 1.5;
      for (let c = cut % H; c <= seen(); c += H) {
        if (c < S.first || c === cut) continue;
        for (const key of ROWS) {
          const main = key === "price" ? pathsAt(c, H)[0] : null; // giá: chỉ mũi tên chính đủ tin cậy
          if (!shown(key) || (key === "price" && (!mine.ahead.arrows || !main)) || forecast(c, key, H) === null) continue;
          const sh = shiftOf(key);
          ctx.strokeStyle = ctx.fillStyle = COLOR[key];
          ctx.setLineDash([4, 3]);
          ctx.beginPath();
          ctx.moveTo(X(c + sh), Y(actual(key, c)));
          for (let h = 1; h <= H; h++) ctx.lineTo(X(c + sh + h), Y(main ? main.at(h) : forecast(c, key, h)));
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.beginPath();
          ctx.arc(X(c + sh), Y(actual(key, c)), 3, 0, 7);
          ctx.fill();
        }
      }
    }

    // Phần kéo dài của trendline mà dự phóng đang tính theo; chính trendline do công cụ vẽ lo.
    ctx.lineWidth = 2;
    ctx.setLineDash([2, 4]);
    for (const line of usable(cut)) {
      if (line.b.i >= cut + H) continue;
      ctx.strokeStyle = line.color;
      ctx.beginPath(); ctx.moveTo(X(line.b.i), Y(line.b.v)); ctx.lineTo(X(cut + H), Y(levelAt(line, cut + H))); ctx.stroke();
    }
    ctx.setLineDash([]);

    const x = X(cut);
    ctx.strokeStyle = css("--muted");
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, mediaSize.height); ctx.stroke();
    ctx.font = '12px -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
    ctx.textBaseline = "middle";
    ctx.fillStyle = css("--text");
    ctx.fillText("Dự báo tại " + dmy(S.days[cut]), x + 6, mediaSize.height - 12);

    const gap = partOn("gap") && S.gap[cut - S.first];
    if (gap) {
      const gx = X(cut + gap[0]), gy = Y(gap[1]);
      ctx.strokeStyle = COLOR.gap;
      ctx.lineWidth = 1.5;
      ctx.setLineDash([2, 3]);
      ctx.beginPath(); ctx.moveTo(x, Y(S.c[cut])); ctx.lineTo(gx, gy); ctx.stroke();
      ctx.setLineDash([]);
      ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(gx, gy, 7, 0, 7); ctx.stroke();
      const text = `Khe mây ${money(gap[1])}`, w = ctx.measureText(text).width, below = gap[1] < S.c[cut];
      ctx.fillStyle = "rgba(30,34,45,.9)";
      ctx.fillRect(gx - w / 2 - 5, gy + (below ? 12 : -29), w + 10, 17);
      ctx.fillStyle = css("--text");
      ctx.fillText(text, gx - w / 2, gy + (below ? 21 : -20));
    }

    // Chỉ mũi tên giá màu trắng có đầu mũi tên, như bản web; cạnh đầu mũi tên ghi ≈%. Đường Ichimoku dự phóng không có đầu mũi tên,
    // rê chuột vào để xem.
    const arrow = (i, at, size, color, back = 4) => { // back: lấy hướng theo mấy nến cuối của đường
      const x1 = X(i), y1 = Y(at(0));
      ctx.save();
      ctx.translate(x1, y1);
      ctx.rotate(Math.atan2(y1 - Y(at(-back)), x1 - X(i - back)));
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.moveTo(1.7 * size, 0); ctx.lineTo(-0.3 * size, -size); ctx.lineTo(-0.3 * size, size); ctx.fill();
      ctx.restore();
    };
    if (mine.smc) drawSmc(ctx, cut);
    const curve = shown("price") && mine.ahead.curve && aiAt(cut);
    const boxes = shown("price") && mine.ahead.cone && aiAt(cut);
    if (boxes) { // tên vùng ngay sau mốc dự báo, trong hộp; vùng sát nhau thì nhãn sau lùi một dòng
      const plain = ctx.font, taken = [];
      ctx.font = '11px -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
      for (const z of boxes.zones) {
        let ty = (Y(z.prox) + Y(z.dist)) / 2;
        while (taken.some((t) => Math.abs(t - ty) < 14)) ty += 14;
        taken.push(ty);
        const text = zoneName(z);
        ctx.fillStyle = "rgba(19,23,34,.7)";
        ctx.fillRect(X(cut) + 3, ty - 7, ctx.measureText(text).width + 6, 14);
        ctx.fillStyle = z.way > 0 ? "rgba(38,166,154,1)" : "rgba(239,83,80,1)";
        ctx.fillText(text, X(cut) + 6, ty);
      }
      ctx.font = plain;
    }
    if (curve && mine.ahead.band && curve.half(1) !== null) { // dải ± M.ai_k σ quanh đường AI, như Bollinger: mở theo √số nến
      const rows = Array.from({ length: curve.n }, (_, k) => [curve.at(k + 1) - curve.half(k + 1), curve.at(k + 1) + curve.half(k + 1)]);
      fillAhead(ctx, cut, rows, fade(CURVE, 0.1), fade(CURVE, 0.55));
    }
    if (curve) { // đường dự đoán AI: nét đứt, đậm tới nến BOLD rồi nhạt như mũi tên giá; chấm và nhãn T+n ở điểm cuối
      const points = Array.from({ length: curve.n + 1 }, (_, h) => [X(cut + h), Y(curve.at(h))]);
      ctx.lineWidth = 2.5;
      ctx.setLineDash([6, 4]);
      for (const [from, to, alpha] of [[0, Math.min(BOLD, curve.n), 1], [BOLD, curve.n, 0.55]]) {
        if (to <= from) continue;
        ctx.strokeStyle = fade(CURVE, alpha);
        ctx.beginPath();
        points.slice(from, to + 1).forEach(([px, py], k) => (k ? ctx.lineTo(px, py) : ctx.moveTo(px, py)));
        ctx.stroke();
      }
      ctx.setLineDash([]);
      const [ex, ey] = points[curve.n], c = S.c[cut];
      ctx.fillStyle = CURVE;
      ctx.beginPath(); ctx.arc(ex, ey, 4, 0, 7); ctx.fill();
      for (const leg of curve.legs) { // điểm đảo chiều của đường: cuối mỗi nhịp
        const h = Math.round(leg.h1);
        if (h < 1 || h >= curve.n) continue;
        ctx.beginPath(); ctx.arc(X(cut + h), Y(curve.at(h)), 3, 0, 7); ctx.fill();
      }
      const plain = ctx.font, text = `T+${curve.n} ${money(curve.level)} (${signed((curve.level / c - 1) * 100, 2)}%)`;
      ctx.font = '600 12px -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
      const w = ctx.measureText(text).width, left = Math.min(ex - w / 2 - 6, mediaSize.width - w - 16), top = ey + (curve.level >= c ? -28 : 10);
      ctx.fillStyle = fade(CURVE, 0.9);
      ctx.fillRect(left, top, w + 12, 18);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(text, left + 6, top + 10);
      ctx.font = plain;
    }
    const sure = trustAt(cut);
    if (sure) { // mũi tên trắng nét đứt đậm của dự đoán uy tín, đầu mũi tên ở ± 1 ATR sau 10 nến; nhãn ghi số đo
      const along = (d) => sure.from + ((sure.to - sure.from) * (sure.n + d)) / sure.n, hx = X(cut + sure.n), hy = Y(sure.to);
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 3.5;
      ctx.setLineDash([8, 5]);
      ctx.beginPath(); ctx.moveTo(X(cut), Y(sure.from)); ctx.lineTo(hx, hy); ctx.stroke();
      ctx.setLineDash([]);
      arrow(cut + sure.n, along, 11, "#ffffff", sure.n);
      const r = Object.values(M.ml_right).map((v) => Math.round(v)).sort((a, b) => a - b);
      const plain = ctx.font, text = `${sure.way > 0 ? "▲" : "▼"} ${money(sure.to)} · đo đúng ${r[0]}–${r[r.length - 1]}/100`;
      ctx.font = '700 12px -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
      const w = ctx.measureText(text).width, left = Math.min(hx + 16, mediaSize.width - w - 16), top = hy + (sure.way > 0 ? -30 : 12);
      ctx.fillStyle = "rgba(30,34,45,.9)";
      ctx.fillRect(left, top, w + 12, 18);
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 1;
      ctx.strokeRect(left + 0.5, top + 0.5, w + 11, 17);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(text, left + 6, top + 10);
      ctx.font = plain;
    }
    const paths = arrowsOn() ? pathsAt(cut) : [];
    [...paths].reverse().forEach((p) => { // mũi tên chính vẽ sau cùng để nằm trên
      arrow(cut + p.n, (d) => p.at(p.n + d), p.k ? 6 : 9, PATH[p.k].pale);
    });
    const odds = paths.map((p) => ({ x: X(cut + p.n) + 18, y: Y(p.level), text: `≈${round5(p.chance)}%`, main: !p.k })).sort((a, b) => a.y - b.y);
    for (let k = 1; k < odds.length; k++) odds[k].y = Math.max(odds[k].y, odds[k - 1].y + 19); // mũi tên sát nhau thì số vẫn không đè nhau
    const plain = ctx.font;
    for (const { x, y, text, main } of odds) {
      ctx.font = main ? '700 15px -apple-system, "Segoe UI", Roboto, Arial, sans-serif' : plain;
      const w = ctx.measureText(text).width, left = x + w + 8 > mediaSize.width ? x - w - 40 : x;
      ctx.fillStyle = "rgba(30,34,45,.85)";
      ctx.fillRect(left - 4, y - 9, w + 8, 18);
      ctx.fillStyle = main ? "#ffffff" : fade(COLOR.price, 0.8);
      ctx.fillText(text, left, y + 1);
    }
    ctx.font = plain;

    const tags = [];
    // Nhãn mây mỏng: một cột sát mép phải. Màn hình hẹp thì bỏ, đã có bảng bên dưới.
    if (partOn("thin") && mediaSize.width >= 700) {
      for (const z of zonesAt(cut)) {
        const y = z.k ? Y((z.low + z.high) / 2) : -1;
        if (y < 0 || y > mediaSize.height) continue;
        const text = `${M.frames[z.tf].name}: ${z.twist ? "khe" : "mỏng"}`;
        tags.push({ left: mediaSize.width - ctx.measureText(text).width - 26, y, at: y, text });
      }
    }
    tags.sort((a, b) => a.y - b.y);
    for (let pass = 0; pass < 60; pass++) { // gần nhau quá thì giãn ra cho khỏi đè
      for (let k = 1; k < tags.length; k++) {
        const gap = 18 - (tags[k].at - tags[k - 1].at);
        if (gap > 0) { tags[k].at += gap / 2; tags[k - 1].at -= gap / 2; }
      }
    }
    ctx.lineWidth = 1;
    for (const { left, y, at, text } of tags) { // nối về đúng mức giá bằng một nét mảnh
      ctx.strokeStyle = fade(COLOR.thin, 0.7);
      ctx.beginPath(); ctx.moveTo(left - 14, y); ctx.lineTo(left, at); ctx.stroke();
      ctx.fillStyle = "rgba(30,34,45,.9)";
      ctx.fillRect(left, at - 8, ctx.measureText(text).width + 16, 17);
      ctx.fillStyle = COLOR.thin;
      ctx.fillRect(left, at - 8, 3, 17);
      ctx.fillStyle = css("--text");
      ctx.fillText(text, left + 9, at + 1);
    }
  }

  let repaint = () => {};
  const layer = (zOrder, fn, take = (update) => { repaint = update; }) => ({
    attached: ({ requestUpdate }) => take(requestUpdate),
    paneViews: () => [{ zOrder: () => zOrder, renderer: () => ({ draw: (target) => target.useMediaCoordinateSpace(fn) }) }],
    updateAllViews() {},
  });
  candles.attachPrimitive(layer("bottom", drawUnder));
  candles.attachPrimitive(layer("top", drawOver));
  candles.attachPrimitive({ // thang giá tự vừa đường Dự đoán AI; không có thì đường hay bị cắt ở mép khung
    paneViews: () => [],
    updateAllViews() {},
    autoscaleInfo: (from, to) => {
      const ai = S && shown("price") && mine.ahead.curve && aiAt(state.cut);
      if (!ai) return null;
      const values = Array.from({ length: ai.n }, (_, k) => k + 1).filter((h) => state.cut + h >= from && state.cut + h <= to).map((h) => ai.at(h));
      return values.length ? { priceRange: { minValue: Math.min(...values), maxValue: Math.max(...values) } } : null;
    },
  });

  function drawChart() {
    const { cut } = state;
    const t = S.days;
    feedDrawings();
    const view = chart.timeScale().getVisibleLogicalRange(); // thư viện dời vùng đang xem khi phần vẽ ở tương lai dài ra hay ngắn lại: trả về chỗ cũ
    candles.setData(candlesOf(S, cut, seen()));
    syncHorizon();
    const paths = arrowsOn() ? pathsAt(cut) : [];
    ways.forEach(({ bold, pale }, k) => {
      const path = paths[k], points = path ? Array.from({ length: path.n + 1 }, (_, h) => ({ time: t[cut + h], value: path.at(h) })) : [];
      bold.setData(points.slice(0, BOLD + 1));
      pale.setData(points.length > BOLD + 1 ? points.slice(BOLD) : []);
    });
    for (const key of ROWS) {
      if (key === "price") continue;
      const sh = shiftOf(key);
      const visible = shown(key);
      real[key].applyOptions({ visible });
      real[key].setData(visible ? lineOf(S, key, cut, seen()) : []);
      const ready = visible && forecast(cut, key, H) !== null;
      const points = [{ time: t[cut + sh], value: actual(key, cut) }];
      for (let h = 1; h <= H; h++) points.push({ time: t[cut + sh + h], value: forecast(cut, key, h) });
      for (const line of [dash[key], tail[key]]) line.applyOptions({ visible });
      dash[key].setData(ready ? points.slice(0, BOLD + 1) : []);
      tail[key].setData(ready ? points.slice(BOLD) : []);
    }
    fillStudies();
    if (view) chart.timeScale().setVisibleLogicalRange(view);
    repaint();
    showTip(); // đổi mốc dự báo mà con trỏ đứng yên thì nội dung cũng phải đổi
  }

  /* ---------- Ô giải thích khi rê chuột vào một đường ---------- */
  const MIDDLE = (n) => `Giữa đỉnh cao nhất và đáy thấp nhất của ${n} nến gần nhất.`;
  const DAGGER = " Nằm dưới giá là hỗ trợ, nằm trên giá là kháng cự.";
  const ABOUT = {
    tenkan: MIDDLE(N.tenkan), kijun: MIDDLE(N.kijun), dg65: MIDDLE(65) + DAGGER, dg129: MIDDLE(129) + DAGGER,
    spanA: "Trung bình của Tenkan và Kijun. Là một mép của mây, vẽ tới trước 26 nến.",
    spanB: MIDDLE(N.spanB) + " Là một mép của mây, vẽ tới trước 26 nến.",
  };
  const HIT = 6; // px: con trỏ cách đường chừng này trở xuống là đang chỉ vào đường

  /* Đường dự phóng `key` tính tại mốc `cut`: so với kết quả thật (nếu đã có) và cho biết còn đáng tin không. */
  function guessTrace(key, cut) {
    const start = cut + shiftOf(key);
    const sure = trusted(key);
    // Giá: mũi tên chính ở tầm đang chọn (người dùng 27/12/2026: mũi tên trắng theo nút tầm), chỉ khi đủ tin cậy
    const main = key === "price" ? pathsAt(cut)[0] : null, span = main ? main.n : H;
    const at = (i) => (i < start || i > start + span ? null : i === start ? actual(key, cut) : main ? main.at(i - start) : forecast(cut, key, i - start));
    const notes = (i) => {
      const h = i - start, j = cut + h, out = [];
      if (h && j <= seen()) {
        const off = at(i) - actual(key, j);
        out.push(`Thật: ${money(actual(key, j))}` + (off ? `. Dự phóng ${off < 0 ? "thấp" : "cao"} hơn ${money(Math.abs(off))} (${num(Math.abs(off) / S.atr[cut], 1)} ATR).` : ", đúng bằng dự phóng."));
      } else if (h) out.push("Chưa có kết quả thật để so.");
      if (key === "price") return [...out, ...destNotes(cut, 0)];
      out.push(h <= sure ? "Đoạn đáng tin: trong quá khứ, ít nhất 3 trên 4 lần lệch không quá 1 ATR." : `Chỉ để tham khảo: đường này chỉ đáng tin trong ${sure} ${unit()} đầu, càng xa sai số càng tăng nhanh.`);
      return out;
    };
    return { name: key === "price" ? "Mũi tên giá chính" : `${NAME[key]} dự phóng`, color: COLOR[key], at, notes, when: `tính tại ${dmy(S.days[cut])}` };
  }

  /* Câu giải thích mũi tên giá thứ k (0: chính) tính tại mốc `cut`, kèm kết quả thật nếu đã biết. */
  function destNotes(cut, k) {
    const p = pathsAt(cut)[k];
    if (!p) return ["Lúc đó chưa đủ nến để mô phỏng."];
    const c = S.c[cut], j = cut + p.n, tol = M.tol;
    const way = p.level > c * (1 + tol) ? "cao hơn" : p.level < c * (1 - tol) ? "thấp hơn" : "quanh";
    return [
      `≈${round5(p.chance)}%: giá đóng cửa ${unit()} thứ ${p.n} (${S.days[j] === undefined ? "chưa tới" : dmy(S.days[j])}) nằm trong ±${num(100 * tol)}% quanh ${money(p.level)}, tức ${money(p.level / (1 + tol))} – ${money(p.level / (1 - tol))}. Đầu mũi tên ${way} giá lúc dự báo.`,
      relyNote(p.n),
      k ? `Mũi tên dự phòng: không trùng phần trúng với mũi tên trước, % không bao giờ ghi cao hơn mũi tên chính (mô phỏng ra ${Math.round(p.raw)}%).`
        : p.raw !== p.chance ? `Mô phỏng ra ${Math.round(p.raw)}%; số hiện ra đã hiệu chỉnh như bản web (hệ số khung Ngày, đo ở tầm 20 phiên).` : "",
      j <= seen() ? `Thực tế: ${money(S.c[j])}, ${hits(p.level, S.c[j]) ? "trúng" : "trượt"}.` : "Chưa có kết quả thật để so.",
      "Mũi tên chỉ nơi đến, giá không đi thẳng như vậy.",
    ].filter(Boolean);
  }

  /* Câu giải thích Dự đoán AI tại mốc `cut`: xu hướng, từng nhịp của đường qua các vùng cung cầu, kết quả thật nếu đã biết. */
  function aiNotes(cut) {
    const d = aiAt(cut);
    if (!d) return ["Lúc đó chưa đủ nến."];
    const c = S.c[cut], j = cut + d.n, err = aiError(d, cut, d.n);
    const trend = d.trend > 0 ? "tăng (lần phá cấu trúc SMC gần nhất là phá đỉnh)" : d.trend < 0 ? "giảm (lần phá cấu trúc SMC gần nhất là thủng đáy)" : "chưa rõ (chưa có lần phá cấu trúc)";
    const near = [-1, 1].map((way) => d.zones.filter((z) => z.way === way)[0]).filter(Boolean);
    // Phần điểm vượt / quay đầu của nhịp đi ngang (cung_cau.verdict), ví dụ "xu hướng SMC +2, vùng −1, thanh khoản −1: tổng 0, ...".
    const PARTS = [["trend", "xu hướng SMC"], ["zone", "vùng"], ["tests", "đã thử"], ["flow", "thanh khoản"], ["candle", "nến"]];
    const whyText = (w) => {
      const parts = PARTS.filter(([key]) => w[key]).map(([key, name]) => `${name} ${signed(w[key], 0)}`);
      const total = PARTS.reduce((sum, [key]) => sum + w[key], 0);
      return `${parts.join(", ")}: tổng ${signed(total, 0)}, ${total > 0 ? "dương nên vượt" : "không dương nên quay đầu"}`;
    };
    const aimName = (l) => (l.aim === "mẫu hình" ? `đích mẫu hình ${l.way > 0 ? "hai đáy" : "hai đỉnh"} (hai lần độ sâu nhịp đi ngang)` : l.aim === "mây mỏng" ? "chỗ mây mỏng" : l.aim);
    const steps = d.legs.filter((l) => l.h0 < d.n).map((l, k) => {
      const when = `, khoảng ${unit()} thứ ${Math.max(1, Math.round(Math.min(l.h1, d.n)))}`, move = l.way > 0 ? "lên" : "xuống";
      const pass = l.through.length ? `phá qua vùng ${l.through.map(zoneName).join(", ")}, ` : "";
      const bars = Math.round(l.h1 - l.h0);
      const stay = () => (bars ? `đi ngang ${bars} ${unit()} ở vùng ${zoneName(l.zone)} (tới ${unit()} thứ ${Math.round(l.h1)})` : `giá đã đi ngang đủ lâu ở vùng ${zoneName(l.zone)}`);
      const say = {
        "tới": () => `${move} ${pass}tới vùng ${zoneName(l.zone)}${when}, chậm dần khi tới gần`,
        "ngang vượt": () => `${stay()} rồi vượt (${whyText(l.why)})`,
        "ngang giữ": () => `${stay()} rồi quay đầu (${whyText(l.why)})`,
        "quay đầu": () => `quay đầu ${move} về ${aimName(l)} ${money(l.end)}${when}`,
        "tự do": () => `${move} ${pass}không còn vùng phía trước: đi một nhịp thường gặp của mã tới ${money(l.end)}${when}`,
        "yếu": () => `${move} ${pass}động lượng yếu: chỉ đi một nhịp ngắn tới ${money(l.end)}${when}`,
        "hồi": () => `hồi ${move} về ${money(l.end)}${when}`,
      }[l.act]();
      return `${k + 1}) ${say[0].toUpperCase()}${say.slice(1)}${l.capped ? ` (dừng ở mép vùng vận động, ${money(l.end)})` : ""}.`;
    });
    const SIGNS = { 1: "đà tăng yếu (RSI quá mua, MACD cắt xuống, cột MACD nhỏ dần)", [-1]: "đà giảm yếu (RSI quá bán, MACD cắt lên, cột MACD nhỏ dần)" };
    const tired = [1, -1].filter((w) => d.tired[w]).map((w) => `${SIGNS[w]}: ${d.tired[w]}/3 dấu hiệu`);
    const ml = d.ml, side = ml && (ml.p >= 0.5 ? 1 : -1), lean = ml && Math.round(100 * Math.max(ml.p, 1 - ml.p));
    const mlNote = !ml
      ? `Học máy: không có số ở mốc này (chỉ khung Ngày, 120 mã thanh khoản, từ 2018 tới lần huấn luyện cuối).`
      : ml.sure
        ? `Học máy tin cao: ${side > 0 ? "lên" : "xuống"} (${lean}% chạm ${side > 0 ? "+1 ATR trước −1 ATR" : "−1 ATR trước +1 ATR"} trong 10 phiên); nhịp đầu ${ml.lead === "đổi" ? "đổi chiều theo học máy" : "cùng chiều học máy"}. Đo trên 120 mã, ở mốc tin cao nhịp đầu chạm đúng chiều trước ${num(M.ml_right["2018–2024"], 1)}/100 (2018–2024), ${num(M.ml_right["2025–2026"], 1)}/100 (2025–2026); sau 10 phiên không sát hơn.`
        : `Học máy: nghiêng ${side > 0 ? "lên" : "xuống"} ${lean}%, chưa đủ tin (cần từ ${Math.round(100 * (0.5 + M.ml_edge))}%): đường theo cung cầu. Tính chung mọi mốc học máy chỉ đúng 51–53%.`;
    const half = d.half(d.n), f = d.force, rule = M.side;
    const forceNote = `Lúc dự báo: thanh khoản ${rule.flow_n} ${unit()} gần nhất, phiên tăng chiếm ${num(100 * f.share)}% khối lượng (${f.flow > 0 ? "bên mua mạnh hơn" : f.flow < 0 ? "bên bán mạnh hơn" : "chưa bên nào trội"}); nến ${rule.candle_n} ${unit()}, giá đóng cửa ${f.clv >= 0 ? "ở nửa trên" : "ở nửa dưới"} biên độ nến (${f.candle > 0 ? "nến của bên mua" : f.candle < 0 ? "nến của bên bán, bóng trên dài hoặc đóng gần đáy" : "chưa rõ"}). Hai yếu tố này chỉ tính cho lần gặp vùng trong ${rule.fresh} ${unit()} tới.`;
    return [
      `T+${d.n} (${dmy(S.days[j])}): ${money(d.level)}, ${signed((d.level / c - 1) * 100, 2)}% so với giá lúc dự báo.`,
      `Xu hướng ${trend}. ${near.length ? `Vùng hợp lưu gần nhất: ${near.map(zoneName).join("; ")}.` : "Không có vùng hợp lưu từ 2 điểm trong 10 ATR quanh giá."}`,
      ...(d.redrawn ? [`Tính lại theo hình vẽ tay: ${d.redrawn.join("; ")}. Mỗi hình là vùng mạnh như vùng hợp lưu từ 3 điểm (người dùng chọn); hình chữ nhật là vùng, Fibonacci là các mức có thể chững lại, đường xu hướng và cạnh kênh lấy giá ở ${unit()} đường tím gặp. Áp theo lý thuyết, chưa đo trên quá khứ.`] : []),
      mlNote,
      forceNote,
      ...(tired.length ? [`Động lượng: ${tired.join("; ")} (chỉ để xem, không rút ngắn nhịp: đo trên 120 mã, ở xu hướng tăng lúc này giá thường vẫn lên tiếp; học máy tự cân RSI, MACD).`] : []),
      ...(steps.length ? steps : ["Không có xu hướng và không có vùng gần: đường đứng yên."]),
      ...(half === null ? [] : [`Dải ${SIGMA} ở T+${d.n}: ${money(Math.max(0, d.level - half))} – ${money(d.level + half)} (σ: độ lệch chuẩn thay đổi giá 20 ${unit()} gần nhất, mở theo √số ${unit()}, như Bollinger; đo trên 120 mã khung Ngày, dải chứa giá đóng cửa thật ${M.ai_band_in[d.n]}/100 ở T+${d.n}, tức phần lớn số lần giá ra ngoài dải).`]),
      `Luật vẽ (người dùng chọn, áp theo lý thuyết): gặp vùng cản hay hỗ trợ thì chậm lại, đi ngang ${rule.bars[0]}–${rule.bars[1]} ${unit()} rồi vượt hoặc quay đầu. Điểm vượt: xu hướng SMC (ưu tiên) +2 khi đi thuận, −2 khi đi ngược; vùng −1, vùng mạnh (từ 3 điểm, vùng tuần) −2; mỗi lần đã thử vùng +1; thanh khoản, nến ±1 mỗi yếu tố. Tổng dương thì vượt và đi tiếp tới vùng kế, còn lại quay đầu về đích gần nhất: vùng phía bên kia (cung cầu, SMC), Kijun hoặc mây mỏng, không có thì theo mẫu hình hai đỉnh / hai đáy. Hai bên càng cân thì đi ngang càng lâu. Giá đang ở vùng thì quyết ngay; không thì nhịp đầu theo xu hướng SMC. Học máy tin cao thì nhịp đầu theo học máy. Đường không ra ngoài vùng vận động. Thời gian nhịp theo số đo, nhanh chậm theo nhịp SMC quá khứ của mã.`,
      err && err.known === d.n ? `Thực tế: ${money(S.c[j])}; sai lệch trung bình của đường ${num(err.line, 2)}% giá, đường đứng yên ${num(err.still, 2)}%: ${err.line < err.still ? "đường sát hơn" : "đường đứng yên sát hơn"}.` : "Chưa đủ kết quả thật để so.",
      "Đây là dự phóng theo cung cầu, giá không đi đúng như đường này.",
    ];
  }

  /* Những đường đang vẽ: at(i) = giá tại nến i, null = không có. */
  function traces() {
    const { cut } = state, out = [];
    for (const key of ["price", ...ROWS.slice(0, -1)]) { // giá đứng đầu: mũi tên giá dừng đúng trên Kijun thì hiện lời giải thích của giá
      if (!shown(key)) continue;
      const sh = shiftOf(key);
      if (key !== "price") {
        out.push({
          name: NAME[key], color: COLOR[key],
          at: (i) => (i < sh || i - sh > seen() ? null : actual(key, i - sh)),
          notes: (i) => [i > cut + sh ? "Kết quả thật, lúc dự báo chưa biết." : i > cut ? "Đã biết sẵn lúc dự báo vì tính từ giá cũ, không phải dự báo." : "", ABOUT[key]].filter(Boolean),
        });
      }
      if (key === "price" && !mine.ahead.arrows) continue; // mũi tên trắng đang tắt ở ⚙ Dự đoán
      if (key === "price" ? pathsAt(cut).length : forecast(cut, key, H) !== null) out.push(guessTrace(key, cut));
      if (state.old && key !== "price") for (let c = cut % H; c <= seen(); c += H) if (c >= S.first && c !== cut && forecast(c, key, H) !== null) out.push(guessTrace(key, c));
    }
    const straight = (name, color, i0, v0, i1, v1, end, notes) =>
      out.push({ name, color, at: (i) => (i < i0 || i > end ? null : v0 + ((v1 - v0) * (i - i0)) / (i1 - i0)), notes: () => notes });
    const curve = shown("price") && mine.ahead.curve && aiAt(cut);
    if (curve) out.push({ name: `Dự đoán AI T+${curve.n}`, color: CURVE, at: (i) => (i < cut || i > cut + curve.n ? null : curve.at(i - cut)), notes: () => aiNotes(cut) });
    const sure = trustAt(cut);
    if (sure) out.push({ name: "Mũi tên trắng: dự đoán uy tín", color: "#ffffff", at: (i) => (i < cut || i > cut + sure.n ? null : sure.from + ((sure.to - sure.from) * (i - cut)) / sure.n), notes: () => trustNotes(sure) });
    for (const p of arrowsOn() ? pathsAt(cut).slice(1) : []) {
      out.push({ name: "Mũi tên giá dự phòng", color: COLOR.price, at: (i) => (i < cut || i > cut + p.n ? null : p.at(i - cut)), notes: () => destNotes(cut, p.k) });
    }
    out.push(...studyTraces());
    if (mine.smc) {
      const { breaks, zones } = smcAt(cut);
      for (const b of breaks) {
        straight(`${SMC_NAME[b.kind]} ${b.way > 0 ? "↑" : "↓"}`, b.kind === "bos" ? COLOR.trend : css("--choch"), b.pivot, b.level, b.i, b.level, b.i, [
          `Giá đóng cửa ${dmy(S.days[b.i])} ${b.way > 0 ? "vượt đỉnh" : "thủng đáy"} xoay ${money(b.level)} của ${dmy(S.days[b.pivot])}.`,
          b.kind === "choch" ? "CHoCH: phá ngược xu hướng đang có, cấu trúc đổi tính chất." : b.kind === "bos" ? "BOS: phá cùng chiều xu hướng đang có, cấu trúc tiếp diễn." : "Lần phá cấu trúc đầu tiên trong dữ liệu.",
          "Đỉnh, đáy xoay: cao (thấp) hơn 3 nến mỗi bên, chỉ biết chắc sau 3 nến. Mô tả cấu trúc, không đổi dự phóng.",
        ]);
      }
      for (const z of zones.filter((x) => x.kind === "OB")) {
        const mid = (z.low + z.high) / 2;
        straight(`Order block ${z.way > 0 ? "tăng" : "giảm"}`, css(z.way > 0 ? "--up" : "--down"), z.i, mid, cut + H, mid, cut + H, [
          `Vùng ${money(z.low)} – ${money(z.high)}: nến ${z.way > 0 ? "giảm" : "tăng"} cuối cùng (${dmy(S.days[z.i])}) trước cú ${z.way > 0 ? "tăng" : "giảm"} mạnh phá cấu trúc.`,
          `Còn hiệu lực tới khi giá đóng cửa ${z.way > 0 ? "dưới" : "trên"} ${money(z.way > 0 ? z.low : z.high)}. Tính bằng nến tới mốc dự báo; đo trên quá khứ chưa cho lợi thế.`,
        ]);
      }
    }
    for (const l of trends) {
      const used = usable(cut).includes(l), name = lineName(l);
      straight(name[0].toUpperCase() + name.slice(1), l.color, l.a.i, l.a.v, l.b.i, l.b.v, used ? Math.max(l.b.i, cut + H) : l.b.i, [used ? "Bạn tự vẽ, đang được tính vào dự phóng." : "Có điểm nằm sau mốc dự báo nên không được tính tại mốc này."]);
    }
    const g = partOn("gap") && S.gap[cut - S.first];
    if (g) straight("Đường tới khe mây", COLOR.gap, cut, S.c[cut], cut + g[0], g[1], cut + g[0], [`Giá vừa vượt mây, mây phía trước mỏng và đổi màu sau ${g[0]} ${unit()}.`]);
    return out;
  }

  /* Khoảng cách (px) từ con trỏ tới các đoạn của đường trong vòng `span` nến quanh nến i. */
  function distance(point, i, span, at) {
    const spot = (k) => { const v = at(k); return v === null ? null : { x: X(k), y: Y(v) }; };
    let best = Infinity, a = spot(i - span);
    for (let k = i - span + 1; k <= i + span; k++) {
      const b = spot(k);
      if (a && b) {
        const dx = b.x - a.x, dy = b.y - a.y;
        const s = Math.max(0, Math.min(1, ((point.x - a.x) * dx + (point.y - a.y) * dy) / (dx * dx + dy * dy || 1)));
        best = Math.min(best, Math.hypot(point.x - a.x - s * dx, point.y - a.y - s * dy));
      }
      a = b;
    }
    return best;
  }

  const lineTip = el("div", { id: "line-tip" }), lineDot = el("div", { id: "line-dot" });
  lineTip.hidden = lineDot.hidden = true;
  $("chart").append(lineDot, lineTip);
  let pointer = null; // vị trí con trỏ trên biểu đồ; null = ngoài biểu đồ

  function showTip() {
    let best = null;
    if (S && pointer && !$("board-body").classList.contains("drawing")) { // đang cầm công cụ vẽ thì thôi
      const bar = chart.timeScale().coordinateToLogical(pointer.x);
      const span = Math.ceil(HIT / chart.timeScale().options().barSpacing) + 1;
      for (const line of traces()) {
        const d = distance(pointer, bar, span, line.at);
        if (d > HIT || (best && d > best.d - 0.5)) continue; // cách nhau dưới nửa px thì coi như trùng: lấy đường đứng trước trong traces()
        let i = bar; // đúng nến dưới con trỏ; con trỏ vừa quá đầu mút thì lấy nến cuối của đường
        for (let k = 1; line.at(i) === null; k++) i = line.at(bar - k) !== null ? bar - k : bar + k;
        best = { line, d, i };
      }
    }
    lineTip.hidden = lineDot.hidden = !best;
    if (!best) return;
    const { line, i } = best, v = line.at(i), x = X(i), y = Y(v), after = i - state.cut;
    lineTip.replaceChildren(
      el("div", { class: "t" }, el("span", { class: "key", style: `--c:${line.color}` }), line.name, el("b", {}, money(v))),
      el("div", { class: "muted" }, [dmy(S.days[i]), after > 0 ? `${after} ${unit()} sau mốc dự báo` : "", line.when && after !== 0 ? line.when : ""].filter(Boolean).join(" · ")),
      ...line.notes(i).map((text) => el("div", {}, text)));
    Object.assign(lineDot.style, { left: x + "px", top: y + "px", background: line.color });
    const place = (at, size, room) => Math.max(0, at + 14 + size > room ? at - 14 - size : at + 14) + "px";
    lineTip.style.left = place(pointer.x, lineTip.offsetWidth, $("chart").clientWidth);
    lineTip.style.top = place(pointer.y, lineTip.offsetHeight, $("chart").clientHeight);
  }
  // Tọa độ của con trỏ tính trong từng khung; ô giải thích và trendline chỉ dùng khung giá (số 0).
  chart.subscribeCrosshairMove((p) => { pointer = p.point && !p.paneIndex ? p.point : null; showTip(); });

  /* ---------- Công cụ vẽ ----------
   * Là bộ công cụ của web (chart-drawings.js). Hình vẽ nhớ theo từng mã, khóa lưu riêng nên không lẫn với hình trên web. */
  const TAB = "mophong";
  const drawings = ChartDrawings.create({
    chart, wrap: $("wrap"), surface: $("chart"), body: $("board-body"), bar: $("draw-bar"), toggle: $("draw-toggle"), isActive: () => true,
    series: { // trang này giữ giá chỉ số đã nhân S.scale, còn hình vẽ lưu giá thật
      attachPrimitive: (primitive) => candles.attachPrimitive(primitive),
      priceToCoordinate: (p) => (S && isNum(p) ? Y(p * S.scale) : null),
      coordinateToPrice: (y) => (S ? candles.coordinateToPrice(y) / S.scale : null),
    },
    settle: pullBack, onChange: trendsChanged,
  });

  /* Thời điểm của nến theo quy ước của công cụ vẽ: unix giây; tuần tính từ thứ Hai (trang này ghi tuần theo thứ Sáu). */
  const stampOf = (t) => (typeof t === "number" ? t : Date.parse(t + "T00:00:00Z") / 1000 - (state.tf === "W" ? 4 * 86400 : 0));
  /* Nến sau mốc dự báo chỉ đưa khối lượng (cho thước đo), không đưa giá: nam châm không được hút vào giá lúc đó chưa biết. */
  function feedDrawings() {
    const k = S.scale, bars = barsOf(0, Math.min(seen(), last()));
    drawings.setData(bars.map(({ open, high, low, close, volume }, i) => (i > state.cut ? { volume } : { open: open / k, high: high / k, low: low / k, close: close / k, volume })), S.days.map(stampOf), RES[state.tf] || state.tf);
  }
  /* Trendline vừa vẽ hoặc vừa kéo mà điểm cuối nằm trên nến sau mốc dự báo: giữ nguyên đường, chỉ dời điểm về mốc để không dính nến tương lai. */
  function pullBack(shape, { indexOf, timeOf }) {
    if (shape.tool !== "trend") return;
    const { cut } = state, [a, b] = [...shape.points].sort((p, q) => indexOf(p) - indexOf(q)), [i, j] = [indexOf(a), indexOf(b)];
    if (i >= cut || j <= cut || j > last()) return;
    shape.points = [a, { t: timeOf(cut), p: a.p + ((b.p - a.p) * (cut - i)) / (j - i) }];
  }
  function readTrends() {
    trends = drawings.shapes("trend").map(({ color, points }) => {
      const [a, b] = points.map(({ i, p }) => ({ i, v: p * S.scale })).sort((p, q) => p.i - q.i);
      return { a, b, color };
    }).filter(({ a, b }) => a.i < b.i);
  }
  let opening = false; // đang nạp hình của mã khác: setCut sẽ vẽ lại sau
  function trendsChanged() {
    if (opening || !S) return;
    const before = JSON.stringify([trends, drawnShapes]);
    readTrends();
    readDrawn();
    if (JSON.stringify([trends, drawnShapes]) !== before) linesChanged();
  }
  function openDrawings() {
    opening = true;
    feedDrawings();
    drawings.open(TAB, state.sym);
    opening = false;
    readTrends();
    readDrawn();
  }

  function linesChanged() {
    redone.clear();
    redoneAt.clear();
    drawChart();
    drawNow();
    drawBalance();
    drawTrial();
    sayTrends();
    freshLegend();
  }

  /* Câu cho biết trendline và hình vẽ tay đang đổi dự phóng thế nào; chưa vẽ gì thì không hiện. */
  function sayTrends() {
    const say = [trends.length ? linesSay() : "", drawnSay()].filter(Boolean).join(" ");
    $("draw-say").textContent = say;
    $("draw-say").hidden = !say || !legendOn();
  }
  function drawnSay() {
    if (!drawnShapes.length) return "";
    const d = aiAt(state.cut);
    if (!d) return "";
    return d.redrawn
      ? `Đường tím Dự đoán AI đã tính lại theo hình vẽ: ${d.redrawn.join("; ")}. Mỗi hình là vùng mạnh; áp theo lý thuyết, chưa kiểm trên quá khứ.`
      : "Hình vẽ có điểm nằm sau mốc dự báo hoặc cách giá quá 10 ATR, nên đường tím tại mốc này chưa đổi.";
  }

  function linesSay() {
    const { cut } = state;
    if (!usable(cut).length) return "Trendline có điểm nằm sau mốc dự báo nên không được tính tại mốc này.";
    const redo = withLines(cut);
    if (!redo) return "Lúc đó chưa đủ nến để mô phỏng nên trendline không đổi dự phóng.";
    const each = redo.drawn.map(({ name, now, chance, level, aim }) => {
      const up = now > 0;
      const role = aim >= 0 ? `là vùng đích phía ${aim ? "dưới" : "trên"}, khả năng chạm trước ${redo.scene[3 + aim][1]}%` : Math.abs(now) < M.away ? "giá đang ở sát nên không làm đích" : "không làm đích vì vùng khác dễ tới hơn";
      const odds = state.tf === "M" ? "" : `; khả năng giá đóng cửa ${up ? "vượt lên" : "thủng xuống"} khoảng ${Math.round(100 * chance)}%`; // khung tháng quá ít dữ liệu, như khả năng xuyên mây
      return `${name[0].toUpperCase() + name.slice(1)} đang ở ${money(level)}, ${up ? "trên" : "dưới"} giá: ${role}${odds}.`;
    });
    return `Đã tính theo trendline. ${each.join(" ")} Các số này chưa được kiểm trên quá khứ.`;
  }

  /* ---------- Chú thích trong khung giá ----------
   * Mọi chỉ báo của các nhóm đang bật, kể cả cái đang ẩn, mỗi cái một nút con mắt. Chỉ báo ở khung phụ chỉ ghi tên, số đã có ở góc khung của nó. */
  const ICON = (body) => `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  const EYE = ICON('<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>');
  const SHUT = ICON('<path d="M4 4l16 16M9.5 5.3A10 10 0 0 1 12 5c6.500 0 10 7 10 7a17 17 0 0 1-3 3.800M6.200 6.700A16 16 0 0 0 2 12s3.500 7 10 7a10 10 0 0 0 4.500-1M10 10a3 3 0 0 0 4 4"/>');
  function eye(id, on, name) {
    const say = `${on ? "Ẩn" : "Hiện"} ${name}`, button = el("button", { type: "button", class: "eye", "data-eye": id, "aria-pressed": String(on), title: say, "aria-label": say });
    button.innerHTML = on ? EYE : SHUT;
    return button;
  }
  const entry = (id, on, name, ...kids) => el("span", { class: "lg" + (on ? "" : " off") }, eye(id, on, name), ...(on ? kids : [name]));

  /* Giá trị thật rồi tới dự phóng (sau dấu →) của đường `key` tại nến i; chưa có thì bỏ trống. */
  function readingOf(key, i) {
    const { cut } = state, j = i - shiftOf(key), h = j - cut;
    const ai = key === "price" && mine.ahead.curve ? aiAt(cut) : null, main = key === "price" && !ai ? pathsAt(cut)[0] : null;
    const guess = key === "price" ? (h >= 1 && h <= mine.ahead.n ? (ai ? ai.at(h) : main ? main.at(h) : null) : null) : h >= 1 && h <= H ? forecast(cut, key, h) : null;
    const fact = j >= 0 && j <= seen() ? actual(key, j) : null;
    return [fact === null ? "" : el("b", {}, money(fact)), guess === null ? "" : el("span", {}, "→ ", el("b", {}, money(guess)))];
  }

  let reading = 0; // nến đang đọc số; góc các khung phụ ghi số của cùng nến này
  function readout(i) {
    const { cut } = state, box = $("legend");
    if (i === undefined || i < 0 || i >= S.days.length) i = Math.min(cut + (state.trial ? state.trial.open || TRY : H), S.days.length - 1);
    reading = i;
    const far = i > seen() && studies.some((s) => !s.pane && s.def.id !== "vpvr"); // con trỏ ở phần tương lai thì số của chỉ báo là của nến cuối đã có
    $("lg-day").replaceChildren(el("b", {}, dmy(S.days[i])), (i > cut ? ` · ${i - cut} ${unit()} sau mốc dự báo` : "") + (far ? ` · chỉ báo tính tới ${dmy(S.days[seen()])}` : ""));
    const kids = [entry("price", state.price, "Giá", keyMark("price"), "Giá", ...readingOf("price", i))];
    if (GROUPS.some((g) => g.ichimoku && mine.on[g.id])) {
      for (const p of PARTS) kids.push(entry("part:" + p.id, mine.parts.includes(p.id), p.label, ...p.keys.flatMap((key) => [keyMark(key), NAME[key] || p.label, ...(NAME[key] ? readingOf(key, i) : [])])));
    }
    for (const key of activeItems()) {
      const s = studies.find((x) => x.key === key), name = titleOf({ def: Indicators.get(ITEMS[key].def), params: mine.looks[key].params });
      kids.push(entry("item:" + key, Boolean(s), name, name, ...(s && !s.pane ? studyValues(s, i) : [])));
    }
    $("read").replaceChildren(...kids);
    $("read").hidden = !legendOn();
    $("lg-fold").replaceChildren(eye("all", legendOn(), "danh sách chỉ báo"));
    box.style.minHeight = box.offsetHeight + "px"; // rê chuột mà chú thích bớt dòng thì nó co giật: chỉ cho cao thêm
  }
  /* Số chỉ báo, bề rộng hoặc câu chữ vừa đổi: tính lại chiều cao chú thích, và chừa phía trên khung giá đúng chừng ấy để nến không bị che.
   * Đang kéo tự do thì thang giá phải đứng yên nên không chừa lại (force: đang vừa lại thang giá, xem fitPrice). */
  function freshLegend(force) {
    $("legend").style.minHeight = "";
    readout();
    if (hold === "free" && !force) return;
    scale().applyOptions({ scaleMargins: { top: Math.min(0.34, Math.max(0.06, ($("legend").offsetHeight + 10) / priceRoom)), bottom: 0.06 } });
  }
  $("legend").addEventListener("click", (e) => {
    const button = e.target.closest("[data-eye]");
    if (!button) return;
    const { eye: which } = button.dataset, [kind, id] = which.split(":");
    const flip = (list) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
    if (kind === "all") { foldLegend(!legendOn()); sayTrends(); freshLegend(); }
    else if (kind === "price") $("chips").querySelector('[data-v="price"]').click();
    else {
      if (kind === "part") mine.parts = flip(mine.parts);
      else mine.off = flip(mine.off);
      studiesChanged();
    }
    $("legend").querySelector(`[data-eye="${which}"]`).focus(); // danh sách vừa dựng lại: trả con trỏ bàn phím về nút cũ
  });
  chart.subscribeCrosshairMove((p) => S && readout(p.logical === undefined || p.point === undefined ? undefined : Math.round(p.logical)));

  /* ---------- Khối lượng và 6 nhóm chỉ báo ----------
   * Chỉ để xem: không tham gia đường dự phóng và xác suất. Công thức dùng chung với trang web (static/js/indicators/).
   * Biểu đồ của web có cùng hàng nút này (static/js/indicators/groups.js): sửa ITEMS, GROUPS thì sửa cả hai, test sẽ báo nếu lệch.
   * Mỗi chỉ báo có một bộ tham số và màu, dùng chung cho mọi nhóm và mọi khung; bb22 của nhóm 6 tách khỏi bb vì khác số nến.
   * ichimoku: nhóm có Ichimoku (các đường, mây và phần dự phóng của chúng, vẽ ở drawChart); không nhóm nào như vậy đang bật thì không vẽ. */
  const [PURPLE, GREEN, RED] = ["#ab47bc", "#4caf50", "#ef5350"];
  const average = (period, ma) => ({ def: "ma", params: { period }, colors: { ma } });
  const TONES = ["Trong suốt dần", "Đổi gam màu"]; // hai cách làm nhạt các cột MACD thấp
  const ITEMS = {
    volume: { def: "volume", alpha: 0.35 }, // cột trong suốt, để đường MA khối lượng nổi lên
    rsi: { def: "rsi", pane: "rsi-mfi", colors: { rsi: PURPLE } }, // cùng pane: chung một khung
    mfi: { def: "mfi", pane: "rsi-mfi", colors: { mfi: GREEN } },
    macd: { // cột cao nhất của mỗi sóng đậm nhất (xem toneOf, wavePeaks), nên hai màu gốc phải rực
      def: "macd", tones: true, colors: { hist: "#00c853", hist2: "#ff1744" },
      // Mặc định đổi gam sang xanh, hồng nhạt: cột đặc, cùng sắc (người dùng chọn 28/12/2026 cho web, trong suốt khó nhìn). Gam nhạt chỉ dùng ở kiểu đổi gam màu
      tints: [["histPale", "Gam nhạt của cột dương", "#b9f6ca"], ["hist2Pale", "Gam nhạt của cột âm", "#ffcdd2"]],
      more: [
        { key: "tone", label: "Kiểu nhạt dần", type: "select", options: TONES, default: TONES[1] },
        { key: "faint", label: "Độ trong suốt của cột thấp nhất (%)", type: "int", default: 96, min: 0, max: 100 },
      ],
    },
    bb: { def: "bollinger" },
    vpvr: { def: "vpvr", params: { rows: 50, side: "Trái" } },
    dmi: { def: "dmi", colors: { diPlus: GREEN, diMinus: RED, dx: "#ff9800" } },
    aroon: { def: "aroon" },
    correlation: { def: "correlation", colors: { r: "#1e88e5" } },
    ma200: average(200, "#ffffff"), ma100: average(100, "#ffeb3b"), ma50: average(50, "#f44336"),
    bb22: { def: "bollinger", params: { period: 22 } },
    supertrend: { def: "supertrend", params: { period: 12, factor: 2 }, colors: { up: "#1fd66b", down: "#b0563a" }, width: 3 }, // khác hẳn màu nến tăng, giảm
    rvgi: { def: "rvgi", params: { period: 10 } },
    vortex: { def: "vortex", params: { period: 12 } },
    psy: { def: "psy" },
    ulcer: { def: "ulcer" },
    bachtuoc: { def: "bachtuoc" }, // AFL Earth-2 (9Trading), tra ngày 24/12/2026
  };
  const GROUPS = [
    { id: "volume", name: "Khối lượng", on: true, items: ["volume"] },
    { id: "trade", name: "Nhóm 1: Trade", on: true, ichimoku: true, items: ["rsi", "mfi", "macd", "bb", "vpvr"] },
    { id: "strength", name: "Nhóm 2: Cường độ", ichimoku: true, items: ["dmi", "aroon", "bb", "vpvr"] },
    { id: "mood", name: "Nhóm 3: Tâm lý thị trường", items: ["psy", "ulcer", "bachtuoc"] }, // chèn vào 24/12/2026, các nhóm sau lùi một số
    { id: "relation", name: "Nhóm 4: Tương quan", ichimoku: true, items: ["correlation", "bb", "vpvr"] },
    { id: "west", name: "Nhóm 5: Phương tây", items: ["ma200", "ma100", "ma50", "bb", "rsi", "mfi", "macd", "vpvr"] },
    { id: "market", name: "Nhóm 6: Thị trường", items: ["vpvr", "bb22", "supertrend", "rvgi", "vortex"] },
  ];
  const ALL_PARTS = PARTS.map((p) => p.id);
  const SAVED = "stockboard.mophong.nhom.v2", SAVED_OLD = "stockboard.mophong.nhom.v1";
  const HEX = /^#[0-9a-f]{6}$/i;
  // Cặp so tương quan "A|B". i: chỉ số, s: ngành, m: mã, @ (chỉ ở A): mã đang xem, đổi mã thì cặp đổi theo.
  const START_CORR = { list: ["@|i:VNINDEX", "@|i:VN30"], show: "@|i:VNINDEX" };

  /* Các ô tham số của một chỉ báo: của chính công thức, rồi tới phần trang này thêm (more). */
  const specsOf = (item) => [...Indicators.get(item.def).params, ...(item.more || [])];
  /* Tham số và màu của một chỉ báo trong ITEMS; saved: bản người dùng đã chỉnh, số hỏng thì về mặc định. */
  function lookOf(item, saved = {}) {
    const def = Indicators.get(item.def), colors = {};
    const all = [...def.plots.flatMap((plot) => [[plot.key, plot.color], [plot.key + "2", plot.color2]]), ...(item.tints || []).map(([key, , color]) => [key, color])];
    for (const [key, color] of all) {
      if (!color) continue;
      const own = (saved.colors || {})[key];
      colors[key] = HEX.test(own) ? own : (item.colors || {})[key] || color;
    }
    return { params: Indicators.defaults({ params: specsOf(item) }, { ...item.params, ...saved.params }), colors };
  }
  /* Phần khác mặc định của một chỉ báo; null = y như mặc định. Chỉ lưu phần này, để sau này đổi mặc định thì chỗ người dùng chưa chỉnh cũng đổi theo. */
  function ownLook(key, look) {
    const base = lookOf(ITEMS[key]), diff = (what) => Object.fromEntries(Object.entries(look[what]).filter(([k, v]) => v !== base[what][k]));
    const out = { params: diff("params"), colors: diff("colors") };
    return Object.keys({ ...out.params, ...out.colors }).length ? out : null;
  }
  /* Cài đặt của bản v1, lúc mỗi nhóm còn nhớ riêng và lưu theo thứ tự này. Nhiều nhóm cùng chỉnh một chỉ báo thì lấy nhóm đứng trước.
   * v1 lưu cả giá trị mặc định: bỏ màu trùng màu gốc của chỉ báo và việc bật nhóm 1, để mặc định mới có tác dụng. */
  const ORDER_V1 = {
    volume: ["volume"], trade: ["rsi", "mfi", "macd", "bb", "vpvr"], strength: ["dmi", "vpvr"], relation: ["correlation", "vpvr"],
    west: ["ma200", "ma100", "ma50", "bb", "rsi", "mfi", "vpvr"], market: ["vpvr", "bb22", "supertrend", "rvgi", "vortex"],
  };
  function fromV1(old) {
    const out = { on: {}, looks: {}, corr: old.corr };
    for (const [id, keys] of Object.entries(ORDER_V1)) {
      const group = old[id] || {};
      if (id !== "trade") out.on[id] = group.on;
      keys.forEach((key, k) => {
        const { params, colors } = (Array.isArray(group.items) && group.items[k]) || {}, plain = lookOf({ def: ITEMS[key].def }).colors;
        const picked = Object.fromEntries(Object.entries(colors || {}).filter(([name, color]) => color !== plain[name]));
        out.looks[key] ||= ownLook(key, lookOf(ITEMS[key], { params, colors: picked }));
      });
    }
    return out;
  }
  /* Cài đặt dự đoán: n là tầm dự phóng giá của hàng nút Dự phóng (một trong M.curves), chung cho đường AI và vùng; curve, band, cone,
   * arrows: hiện đường AI, dải tím, hộp vùng cung cầu, mũi tên trắng (từ 28/12/2026 là mũi tên dự đoán uy tín, trustAt, luôn 10 nến;
   * vùng vận động không vẽ nữa). Mặc định hiện cả bốn (người dùng chọn 26/12/2026: giữ cả mũi tên lẫn đường cong, bật tắt ở ⚙). Khóa
   * cone giữ tên cũ để cài đặt đã lưu không mất. */
  const aheadOf = (a) => ({
    n: a && M.curves.includes(a.n) ? a.n : M.curve_n,
    ...Object.fromEntries(["curve", "band", "cone", "arrows"].map((k) => [k, a && typeof a[k] === "boolean" ? a[k] : true])),
  });
  /* mine = { on: {nhóm: đang bật?}, parts: các phần Ichimoku đang hiện, off: các chỉ báo đang ẩn bằng nút con mắt, legend: chú thích đang mở?,
   *   looks: {chỉ báo: { params, colors }}, corr: { list, show }, ahead: aheadOf, smc: vẽ SMC? } */
  function loadGroups() {
    const read = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } }; // không đọc được thì dùng mặc định
    const saved = read(SAVED) || fromV1(read(SAVED_OLD) || {}), on = saved.on || {}, looks = saved.looks || {}, { list, show } = saved.corr || {};
    const pair = (id) => (typeof id !== "string" ? "" : /^[ims]:[^|]+$/.test(id) ? "@|" + id : /^(@|[ims]:[^|]+)[|][ims]:[^|]+$/.test(id) ? id : ""); // v1 chỉ ghi vế B
    return {
      on: Object.fromEntries(GROUPS.map((g) => [g.id, typeof on[g.id] === "boolean" ? on[g.id] : Boolean(g.on)])),
      parts: ALL_PARTS.filter((id) => !Array.isArray(saved.parts) || saved.parts.includes(id)),
      off: Object.keys(ITEMS).filter((key) => Array.isArray(saved.off) && saved.off.includes(key)),
      legend: typeof saved.legend === "boolean" ? saved.legend : innerWidth > 720, // màn hẹp: mở sẵn thì chú thích che nửa khung giá
      looks: Object.fromEntries(Object.entries(ITEMS).map(([key, item]) => [key, lookOf(item, looks[key] || {})])),
      corr: { list: Array.isArray(list) ? [...new Set(list.map(pair).filter(Boolean))] : [...START_CORR.list], show: pair(show) || START_CORR.show },
      ahead: aheadOf(saved.ahead),
      smc: typeof saved.smc === "boolean" ? saved.smc : true, // SMC: CHoCH, BOS, order block (người dùng yêu cầu 26/12/2026)
    };
  }
  const mine = loadGroups();
  function keep() {
    const looks = Object.fromEntries(Object.entries(mine.looks).map(([key, look]) => [key, ownLook(key, look)]).filter(([, own]) => own));
    try { localStorage.setItem(SAVED, JSON.stringify({ ...mine, looks })); } catch { /* trình duyệt chặn lưu: vẫn dùng được, chỉ không nhớ */ }
  }

  const activeItems = () => [...new Set(GROUPS.filter((g) => mine.on[g.id]).flatMap((g) => g.items))];
  let studies = []; // chỉ báo đang vẽ: { key, item, def, params, colors, pane: khung thứ mấy (0 = khung giá), series: { plot: đường } }
  const worked = new Map(); // kết quả đã tính của mã và khung đang xem
  let lows = []; // chiều cao mong muốn (px) của từng khung phụ đang vẽ

  /* Cách ghi số của một chỉ báo. Theo mức giá (MA, dải Bollinger, MACD) thì cùng đơn vị với giá. */
  const compact = (v) => { const [size, unit] = Math.abs(v) >= 1e9 ? [1e9, " tỷ"] : Math.abs(v) >= 1e6 ? [1e6, " triệu"] : Math.abs(v) >= 1e3 ? [1e3, " nghìn"] : [1, ""]; return num(v / size, size > 1 ? 1 : 0) + unit; };
  const DIGITS = { dmi: 1, correlation: 2 };
  const digitsOf = (def) => def.precision ?? DIGITS[def.id];
  const textOf = (def) => (v) => (!S ? "" : def.format === "volume" ? compact(v) : digitsOf(def) !== undefined ? num(v, digitsOf(def)) : money(v));
  const titleOf = ({ def, params }) => (def.id === "correlation" ? `Tương quan ${pairName(mine.corr.show)} ${params.period}` : def.label(params));
  const labelOf = (plot, params) => (typeof plot.label === "function" ? plot.label(params) : plot.label);
  const isLine = (plot) => !plot.type || plot.type === "line" || plot.type === "histogram";
  /* Mức tham chiếu nét chấm: mảng cố định (RSI 70/30) hoặc hàm của tham số (PSY 75/25, ngưỡng Ulcer Index). */
  const levelsOf = (def, params) => (typeof def.levels === "function" ? def.levels(params) : def.levels) || [];

  /* Dựng lại các đường theo nhóm đang bật. Chỉ báo có ở nhiều nhóm thì chỉ vẽ một lần. */
  function buildStudies() {
    for (const s of studies) for (const line of Object.values(s.series)) chart.removeSeries(line);
    studies = [];
    const panes = [];
    for (const key of activeItems().filter((key) => !mine.off.includes(key))) {
      const item = ITEMS[key], def = Indicators.get(item.def), { params, colors } = mine.looks[key];
      let pane = 0;
      if (def.pane === "own") {
        const slot = item.pane || key;
        pane = panes.findIndex((p) => p.slot === slot) + 1 || panes.push({ slot, height: def.paneHeight || 120 });
      }
      const study = { key, item, def, params, colors, pane, series: {} }, own = digitsOf(def);
      for (const plot of def.plots.filter(isLine)) {
        const bars = plot.type === "histogram";
        study.series[plot.key] = chart.addSeries(bars ? LW.HistogramSeries : LW.LineSeries, {
          ...quiet, color: colors[plot.key], ...(bars ? {} : { lineWidth: item.width || plot.width || (pane || def.id === "ma" ? 2 : 1) }),
          // plot.dots: chỉ chấm tại các điểm có giá trị (chấm xanh Bạch tuộc), như trang biểu đồ của web.
          ...(plot.dots ? { lineVisible: false, pointMarkersVisible: true, pointMarkersRadius: 3 } : {}),
          priceFormat: { type: "custom", minMove: own === undefined ? 1 : 10 ** -own, formatter: textOf(def) },
          // Mức tham chiếu (70/30, 0, ±1) luôn nằm trong khung, dù đường chưa tới đó.
          autoscaleInfoProvider: (base) => {
            const info = base(), marks = def.id === "correlation" ? [-1, 1] : levelsOf(def, params);
            if (!info || !info.priceRange || !marks.length) return info;
            return { ...info, priceRange: { minValue: Math.min(info.priceRange.minValue, ...marks), maxValue: Math.max(info.priceRange.maxValue, ...marks) } };
          },
        }, pane);
      }
      const [first] = Object.values(study.series), [tint] = Object.values(colors);
      for (const price of levelsOf(def, params)) first.createPriceLine({ price, color: fade(tint, 0.6), lineWidth: 1, lineStyle: LW.LineStyle.Dotted, axisLabelVisible: false, title: "" });
      if (pane && !studies.some((s) => s.pane === pane)) first.attachPrimitive(layer("top", (scope) => drawPaneTop(pane, scope)));
      studies.push(study);
    }
    lows = panes.map((p) => p.height);
    fitHeight();
  }

  /* ---------- Vừa một màn hình ----------
   * Biểu đồ cao đúng phần còn lại của cửa sổ dưới các hàng nút. Khung giá nhường chỗ cho các khung chỉ báo nhưng giữ ít nhất một nửa;
   * bật nhiều nhóm quá thì các khung chỉ báo lùn lại tới PANE_MIN, sau đó mới phải cuộn trang. Khung chính chỉ được một phần chiều cao
   * (kiểu 4 ô) thì chia theo phần nó có, không đòi mức tối thiểu ấy. */
  const AXIS = 28, PRICE_MIN = 230, PANE_MIN = 56, GRID_MIN = 480; // px: trục thời gian, khung giá, khung chỉ báo, cả lưới khi chia hàng
  let priceRoom = 500; // chiều cao khung giá hiện tại
  function fitHeight() {
    const board = $("board"), above = board.classList.contains("full") || M.rank ? 0 : board.offsetTop; // có bảng mã mạnh ở trên thì tính từ thẻ biểu đồ
    const share = cellsNow().main.h;
    const total = Math.max(innerHeight - above - $("board-body").offsetTop - 10, share < 1 ? GRID_MIN : PRICE_MIN + lows.length * PANE_MIN + AXIS), own = total * share;
    const want = lows.reduce((sum, h) => sum + h, 0), half = Math.min(want, (own - AXIS) / 2);
    const given = share < 1 ? half : Math.max(Math.min(half, own - AXIS - PRICE_MIN), lows.length * PANE_MIN);
    const heights = lows.map((h) => (h * given) / want);
    priceRoom = own - AXIS - given;
    grid.style.height = total + "px";
    chart.panes().forEach((p, k) => p.setStretchFactor(k ? heights[k - 1] : priceRoom));
  }
  new ResizeObserver(fitHeight).observe($("above")); // các hàng nút xuống dòng, mở ô thử đoán
  addEventListener("resize", fitHeight);

  /* Thư viện giữ mép phải khi đổi bề rộng, nên thu hẹp là mốc dự báo trôi khỏi khung. Đổi bề rộng xong thì về vùng đã giữ (mark),
   * không giữ gì thì về vùng mặc định; after(đã giữ?) chạy sau cùng. */
  function steady(chart, box, home, after = () => {}) {
    const view = () => (S ? chart.timeScale().getVisibleLogicalRange() : null);
    let width = box.clientWidth, kept = null, frozen = null;
    new ResizeObserver(() => {
      if (box.clientWidth === width) return;
      width = box.clientWidth;
      const back = kept;
      kept = null;
      if (S && width) requestAnimationFrame(() => { chart.timeScale().setVisibleLogicalRange(back || home()); after(Boolean(back)); });
    }).observe(box);
    return {
      freeze(on) { frozen = on ? view() : null; }, // đang kéo vạch ngăn: giữ vùng lúc bắt đầu kéo, không để lệch dần
      mark() { kept = frozen || view(); }, // sắp đổi cỡ
      drop() { if (box.clientWidth === width) kept = null; }, // rốt cuộc bề rộng không đổi
    };
  }
  const keeper = steady(chart, $("chart"), () => home(), (kept) => (kept ? freshLegend() : fitPrice()));
  const keepers = () => [keeper, ...Object.values(sides).filter((side) => !side.box.hidden).map((side) => side.keeper)];
  /* Đổi cỡ các khung mà vẫn xem đúng đoạn cũ. */
  function reshape(change) {
    const all = keepers();
    for (const k of all) k.mark();
    change();
    for (const k of all) k.drop();
  }

  let backTo = 0; // chỗ cuộn trang trước khi phóng to
  const isFull = () => $("board").classList.contains("full");
  /* Phủ kín cửa sổ trình duyệt, cùng cách làm với web (history-chart.js). Cần tràn cả màn hình thì bấm thêm F11. */
  function setFull(on) {
    if (on) backTo = scrollY;
    reshape(() => {
      $("board").classList.toggle("full", on);
      document.body.classList.toggle("board-full", on);
      showFull();
      fitHeight();
    });
    if (!on) scrollTo(0, backTo);
  }
  function showFull() {
    $("full").setAttribute("aria-pressed", String(isFull()));
    $("full").textContent = isFull() ? "⤡ Về mặc định" : "⛶ Toàn màn hình";
  }
  showFull();
  $("full").addEventListener("click", () => setFull(!isFull()));
  // Esc: công cụ vẽ dùng trước (chart-drawings.js), rồi đóng bảng bố cục, bảng cài đặt, cuối cùng mới thu nhỏ.
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!panel.hidden) { openPanel(false); $("layout-btn").focus(); } else if (editing) { editing = ""; drawGroups(); } else if (isFull()) setFull(false);
  });

  /* ---------- Bố cục ----------
   * 6 kiểu chia, vạch ngăn và bảng chọn lấy từ web (chart-layout.js). Khác web: mỗi ô có việc cố định (PLACES), xếp theo thứ tự của
   * slotsOf: hết hàng trên mới xuống hàng dưới. W, M: khung phụ Tuần, Tháng; free: khung phụ tự chọn. */
  const PLACES = { one: ["main"], wide: ["main", "W"], three: ["main", "W", "M"], side: ["main", "W", "M"], four: ["main", "W", "free", "M"], center: ["W", "main", "M"] };
  const PLACE_NAME = { main: "khung chính", W: "Tuần", M: "Tháng", free: "tự chọn" };
  const START_KIND = "side";
  const START_SIZES = { side: { cols: [0.66, 0.34], rows: [[1], [0.5, 0.5]] } }; // hai khung phụ chia đều chiều cao
  const CELL_W = 180, CELL_H = 120; // px: khung nhỏ hơn thì trục giá chiếm gần hết
  const LAYOUT = "stockboard.mophong.bocuc.v1";
  const grid = $("grid"), narrow = matchMedia("(max-width: 720px)"); // màn hẹp: chia ra thì không khung nào xem được
  const low = matchMedia("(max-height: 700px)"); // cửa sổ thấp (laptop 1366×768): khung giá còn khoảng 230 px
  const sizesOf = (kind) => START_SIZES[kind] || ChartLayout.defaultSizes(kind);

  /* layout = { kind, sizes: {kiểu: { cols, rows }}, free: khung của ô tự chọn, legend: {kiểu: chú thích đang mở?} } */
  function loadLayout() {
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(LAYOUT)); } catch { /* không đọc được thì dùng mặc định */ }
    if (!saved || typeof saved !== "object") saved = {};
    const { sizes } = ChartLayout.readLayout({ sizes: { ...START_SIZES, ...saved.sizes } }), legend = saved.legend || {};
    return {
      kind: Object.hasOwn(PLACES, saved.kind) ? saved.kind : START_KIND, sizes,
      free: Object.hasOwn(M.frames, saved.free) ? saved.free : M.frames["4h"] ? "4h" : START_TF,
      legend: Object.fromEntries(Object.keys(PLACES).filter((kind) => typeof legend[kind] === "boolean").map((kind) => [kind, legend[kind]])),
    };
  }
  const layout = loadLayout();
  function keepLayout() {
    try { localStorage.setItem(LAYOUT, JSON.stringify(layout)); } catch { /* vẫn dùng được, chỉ không nhớ */ }
  }
  const kindNow = () => (narrow.matches ? "one" : layout.kind);
  /* Vị trí từng khung của kiểu đang dùng, tính theo phần của cả lưới: { main: { x, y, w, h }, … } */
  const cellsNow = () => Object.fromEntries(ChartLayout.geometry(kindNow(), layout.sizes[kindNow()]).cells.map((rect, k) => [PLACES[kindNow()][k], rect]));

  /* Danh sách chỉ báo ở khung chính nhớ riêng theo bố cục. Khung chính thấp hoặc hẹp thì mở sẵn sẽ che mất nến nên mặc định thu. */
  const FOLDED = ["three", "four"];
  const legendOn = () => (kindNow() === "one" ? mine.legend : layout.legend[kindNow()] ?? (mine.legend && !low.matches && !FOLDED.includes(kindNow())));
  function foldLegend(on) {
    if (kindNow() === "one") { mine.legend = on; keep(); } else { layout.legend[kindNow()] = on; keepLayout(); }
  }

  const pct = (v) => `${(v * 100).toFixed(3)}%`;
  const setRect = (node, { x, y, w, h }) => { Object.assign(node.style, { left: pct(x), top: pct(y), width: pct(w), height: pct(h) }); return node; };
  const sides = {}; // khung phụ đã dựng: {W, M, free}; dựng khi cần tới lần đầu
  const bars = []; // vạch ngăn

  function placeCells() {
    const kind = kindNow(), cells = cellsNow(), { splits } = ChartLayout.geometry(kind, layout.sizes[kind]);
    reshape(() => {
      grid.classList.toggle("split", kind !== "one");
      document.querySelector("main").classList.toggle("wide", kind !== "one");
      for (const side of Object.values(sides)) side.box.hidden = !cells[side.id];
      for (const [id, rect] of Object.entries(cells)) setRect(id === "main" ? $("wrap") : (sides[id] ||= makeSide(id)).box, rect);
      splits.forEach(({ axis, x, y, length }, k) => {
        const bar = bars[k] || addBar(k);
        bar.hidden = false;
        bar.className = "split-bar " + axis;
        bar.setAttribute("aria-orientation", axis === "x" ? "vertical" : "horizontal");
        Object.assign(bar.style, axis === "x" ? { left: pct(x), top: "0", width: "", height: "100%" } : { left: pct(x), top: pct(y), width: pct(length), height: "" });
      });
      bars.slice(splits.length).forEach((bar) => { bar.hidden = true; });
      fitHeight();
    });
    if (S) { sayTrends(); freshLegend(); }
    showSides();
  }

  function addBar(k) {
    const bar = bars[k] = el("div", { role: "separator", tabindex: "0", title: "Kéo để đổi cỡ khung; bấm đúp để về cỡ ban đầu", "aria-label": "Vạch ngăn giữa hai khung" });
    grid.append(bar);
    const split = () => ChartLayout.geometry(layout.kind, layout.sizes[layout.kind]).splits[k];
    const moveTo = (at) => {
      const s = split(), min = s.axis === "x" ? CELL_W / grid.clientWidth : CELL_H / grid.clientHeight;
      layout.sizes[layout.kind] = ChartLayout.moveSplit(layout.sizes[layout.kind], s, at, min);
      placeCells();
    };
    bar.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      bar.setPointerCapture(e.pointerId);
      const all = keepers();
      for (const keep of all) keep.freeze(true);
      const move = (m) => {
        const box = grid.getBoundingClientRect();
        moveTo(split().axis === "x" ? (m.clientX - box.left) / box.width : (m.clientY - box.top) / box.height);
        bar.classList.add("moving"); // placeCells vừa đặt lại className
      };
      bar.addEventListener("pointermove", move);
      bar.addEventListener("lostpointercapture", () => {
        bar.removeEventListener("pointermove", move);
        bar.classList.remove("moving");
        for (const keep of all) keep.freeze(false);
        keepLayout();
      }, { once: true });
    });
    bar.addEventListener("dblclick", () => { layout.sizes[layout.kind] = sizesOf(layout.kind); placeCells(); keepLayout(); });
    bar.addEventListener("keydown", (e) => {
      const s = split(), step = { ArrowLeft: -0.02, ArrowUp: -0.02, ArrowRight: 0.02, ArrowDown: 0.02 }[e.key];
      if (!step || (s.axis === "x") !== /Left|Right/.test(e.key)) return;
      e.preventDefault();
      moveTo((s.axis === "x" ? s.x : s.y) + step);
      keepLayout();
    });
    return bar;
  }

  /* Bảng chọn bố cục. */
  const panel = el("div", { class: "snap", id: "layouts", role: "group", "aria-label": "Các kiểu chia khung" }, ...Object.entries(ChartLayout.KINDS).map(([kind, { name }]) => {
    const say = `${name}: ${PLACES[kind].map((id) => PLACE_NAME[id]).join(", ")}`;
    return el("button", { type: "button", "data-kind": kind, title: say, "aria-label": say }, ...ChartLayout.geometry(kind, sizesOf(kind)).cells.map((rect) => setRect(el("span"), rect)));
  }));
  panel.hidden = true;
  $("layout-btn").after(panel);
  function openPanel(on) {
    panel.hidden = !on;
    $("layout-btn").setAttribute("aria-expanded", String(on));
    panel.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.kind === layout.kind)));
  }
  $("layout-btn").addEventListener("click", () => openPanel(panel.hidden));
  panel.addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    layout.kind = button.dataset.kind;
    openPanel(false);
    keepLayout();
    placeCells();
  });
  document.addEventListener("pointerdown", (e) => { if (!panel.hidden && !panel.parentNode.contains(e.target)) openPanel(false); });
  const showLayout = () => { $("layout-btn").hidden = narrow.matches; placeCells(); };
  for (const media of [narrow, low]) media.addEventListener("change", showLayout);

  /* ---------- Khung phụ ----------
   * Biểu đồ gọn của mã đang xem ở một khung khác, chỉ để xem: không có dự phóng, không có công cụ vẽ. Nến khung đó đã đóng tại mốc dự báo
   * của khung chính thì vẽ đậm, nến sau mốc vẽ mờ, lúc thử đoán thì che như khung chính. */
  const SIDE_BACK = 60; // số nến trước mốc hiện lúc đầu; bên phải chừa đủ phần mây đã biết trước
  const SIDE_ITEMS = ["bb", "volume"]; // chỉ báo của khung phụ, dùng chung tham số và màu với khung chính
  /* Nến tuần, tháng đang chạy, ghép từ các nến ngày đã đóng sau nến `last` của khung đó và không muộn hơn lúc `limit`. null = chưa có ngày nào.
   * from, to: các nến ngày đã ghép; end: lúc nến ngày cuối đóng. */
  function runningBar(tf, data, last, limit) {
    const days = (tf === "W" || tf === "M") && opened.D && opened.D[state.sym];
    if (!days) return null;
    const from = closedBy(days.end, data.end[last]), to = closedBy(days.end, limit);
    if (from >= to) return null;
    const { o, h, l, c, v } = Object.fromEntries(["o", "h", "l", "c", "v"].map((k) => [k, days[k].slice(from, to)]));
    return { o: o[0], h: Math.max(...h), l: Math.min(...l), c: c[c.length - 1], v: v.reduce((a, b) => a + b, 0), end: days.end[to - 1] };
  }
  const showSides = (force) => { for (const side of Object.values(sides)) side.show(force); };

  function makeSide(id) {
    const holder = el("div", { class: "hist-chart" }), title = el("b"), pick = el("span", { class: "seg", role: "group", "aria-label": "Khung thời gian của ô này" }), numbers = el("span"), say = el("p", { class: "side-say" });
    const box = el("section", { class: "side", "data-side": id, "aria-label": `Khung phụ: ${PLACE_NAME[id]}` }, holder, el("div", { class: "side-head" }, title, pick, numbers), say);
    grid.append(box);
    const chart = LW.createChart(holder, LOOK), candles = chart.addSeries(LW.CandlestickSeries, CANDLE);
    chart.applyOptions({ layout: { attributionLogo: false }, rightPriceScale: { scaleMargins: { top: 0.14, bottom: 0.22 } } }); // logo đã có ở khung chính; đáy chừa cho khối lượng
    const lines = Object.fromEntries(ROWS.slice(0, -1).map((key) => [key, chart.addSeries(LW.LineSeries, realLook(key))]));
    const plots = SIDE_ITEMS.flatMap((key) => Indicators.get(ITEMS[key].def).plots.filter(isLine).map((plot) => {
      const own = key === "volume" ? { priceScaleId: "volume", priceFormat: { type: "custom", minMove: 1, formatter: compact } } : {};
      return { key, plot, series: chart.addSeries(plot.type === "histogram" ? LW.HistogramSeries : LW.LineSeries, { ...quiet, ...(plot.type === "histogram" ? {} : { lineWidth: 1 }), ...own }) };
    }));
    chart.priceScale("volume").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });

    // Q: dữ liệu đang vẽ, chép từ source và có thêm nến đang chạy; cut, end: xem candlesOf; closed: nến cuối đã đóng tại mốc; drawn: đang vẽ mã, khung, mốc nào
    let Q = null, source = null, tf = "", cut = 0, end = 0, closed = 0, drawn = "";
    let worked = new Map(), redraw = () => {};
    const x = (i) => chart.timeScale().logicalToCoordinate(i), y = (v) => candles.priceToCoordinate(v);
    const visible = (key) => !mine.off.includes(key) && (key !== "volume" || mine.on.volume);
    const lookAt = (key) => ({ item: ITEMS[key], def: Indicators.get(ITEMS[key].def), ...mine.looks[key] });
    function outOf(key) {
      const { def, params } = lookAt(key), name = JSON.stringify([key, params]);
      if (!worked.has(name)) worked.set(name, def.compute(barsOf(0, Q.c.length - 1, Q), params));
      return worked.get(name);
    }
    candles.attachPrimitive(layer("bottom", ({ context: ctx }) => {
      const view = Q && chart.timeScale().getVisibleLogicalRange();
      if (!view) return;
      if (visible("bb")) {
        const { def, colors } = lookAt("bb"), band = def.plots.find((p) => p.type === "cloud"), out = outOf("bb");
        fillBand(ctx, x, y, out[band.upper], out[band.lower], Math.max(0, Math.floor(view.from)), Math.min(end, Math.ceil(view.to)), fade(colors[band.key], band.alpha));
      }
      if (mine.parts.includes("cloud")) fillCloud(ctx, x, y, SHIFT, closed + SHIFT, (i) => [Q.line.spanA[i - SHIFT], Q.line.spanB[i - SHIFT]], 0.2);
    }, (update) => { redraw = update; }));
    candles.attachPrimitive(layer("top", ({ context: ctx, mediaSize }) => { // vạch mốc dự báo như khung chính
      if (!Q) return;
      ctx.strokeStyle = css("--muted");
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x(cut), 0); ctx.lineTo(x(cut), mediaSize.height); ctx.stroke();
    }, () => {}));

    /* Giá của nến i như góc trên biểu đồ TradingView; không chỉ vào nến nào thì là nến cuối tới mốc dự báo. */
    function read(i) {
      if (!Q) return numbers.replaceChildren();
      if (i === undefined || i < 0 || i > end) i = cut;
      const change = i ? (Q.c[i] / Q.c[i - 1] - 1) * 100 : 0;
      const day = dmy(Q.days[i], tf).replace(/^\D+/, ""); // tên khung đã có ở đầu dòng: bỏ chữ "tuần", "tháng"
      numbers.replaceChildren(day + " ", el("span", { class: change < 0 ? "down" : "up" }, `O ${money(Q.o[i])} H ${money(Q.h[i])} L ${money(Q.l[i])} C ${money(Q.c[i])} (${signed(change, 2)}%)`));
    }
    chart.subscribeCrosshairMove((p) => read(p.point === undefined || p.logical === undefined ? undefined : Math.round(p.logical)));

    const home = () => ({ from: cut - SIDE_BACK, to: cut + SHIFT + 4 });
    function clear(text) {
      for (const series of [candles, ...Object.values(lines), ...plots.map((p) => p.series)]) series.setData([]);
      Q = source = null;
      drawn = "";
      say.textContent = text;
      read();
    }
    /* Vẽ theo mã, mốc của khung chính. Mốc đổi mà khung này không đổi gì thì khỏi vẽ lại, trừ khi force (đổi màu, tham số, phần ẩn). */
    function show(force) {
      const next = id === "free" ? layout.free : id, name = (M.frames[next] || { name: PLACE_NAME[id] }).name;
      if (box.hidden || !S) return;
      title.textContent = state.sym + (id === "free" ? "" : ` · ${name}`);
      pick.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tf === next)));
      if (!M.frames[next]) return clear(`Trang này không có khung ${name}.`);
      if (!opened[next]) { openFrame(next).then(() => show(force)); return; }
      const data = opened[next][state.sym];
      if (!data) return clear(`${state.sym} chưa đủ nến ở khung ${name}.`);
      const known = S.end[state.cut], limit = state.trial ? S.end[seen()] : Infinity;
      const at = closedBy(data.end, known) - 1, to = closedBy(data.end, limit) - 1;
      if (at < 0) return clear(`Tại mốc này chưa có nến ${name} nào.`);
      const extra = runningBar(next, data, to, limit), mark = extra && extra.end <= known ? to + 1 : at; // nến đang chạy có ngày nào sau mốc thì cũng vẽ mờ
      const now = [next, state.sym, at, to, mark, extra && extra.end].join(" ");
      if (now === drawn && !force) return;
      const same = source === data, view = same && chart.timeScale().getVisibleLogicalRange(), move = mark - cut;
      if (!same) {
        if (tf !== next) { clear(""); chart.applyOptions({ timeScale: { timeVisible: typeof data.days[0] === "number", secondsVisible: false } }); } // hai khung có kiểu mốc thời gian khác nhau
        chart.priceScale("right").applyOptions({ autoScale: true });
      }
      worked = new Map();
      [source, tf, closed, cut, end, drawn] = [data, next, at, mark, to + (extra ? 1 : 0), now];
      Q = extra ? { ...data, ...Object.fromEntries(["o", "h", "l", "c", "v"].map((k) => [k, [...data[k].slice(0, to + 1), extra[k]]])) } : data;
      say.textContent = "";
      candles.setData(candlesOf(Q, cut, end));
      for (const part of PARTS) for (const key of part.keys) if (lines[key]) lines[key].setData(mine.parts.includes(part.id) ? lineOf(Q, key, cut, end) : []);
      for (const { key, plot, series } of plots) {
        const look = lookAt(key);
        series.applyOptions({ color: look.colors[plot.key] });
        series.setData(visible(key) ? pointsOf(look, plot, outOf(key), Q.days, cut, end) : []);
      }
      chart.timeScale().setVisibleLogicalRange(view ? { from: view.from + move, to: view.to + move } : home());
      redraw();
      read();
    }

    if (id === "free") {
      pick.append(...Object.entries(M.frames).map(([tf, { name }]) => el("button", { type: "button", "data-tf": tf }, name)));
      pick.addEventListener("click", (e) => {
        if (!e.target.dataset.tf) return;
        layout.free = e.target.dataset.tf;
        keepLayout();
        show();
      });
    } else pick.remove();
    return { id, box, chart, show, keeper: steady(chart, holder, home), get now() { return { Q, tf, cut, end }; } };
  }

  /* Kết quả của một chỉ báo trên mọi nến đã đóng. Công thức chỉ nhìn về trước nên cắt ở nến nào cũng đúng như tính lúc đó. */
  function outOf({ def, params }) {
    const key = JSON.stringify([def.id, params, def.id === "correlation" ? mine.corr.show : ""]);
    if (!worked.has(key)) worked.set(key, def.id === "correlation" ? relate(mine.corr.show, params, last()) : def.compute(barsOf(0, last()), params));
    return worked.get(key);
  }
  const barsOf = (from, to, Q = S) => Array.from({ length: Math.max(0, to - from + 1) }, (_, k) => { const i = from + k; return { time: i, open: Q.o[i], high: Q.h[i], low: Q.l[i], close: Q.c[i], volume: Q.v[i] }; });
  const isNum = (v) => typeof v === "number" && Number.isFinite(v);

  /* Đưa số vào các đường, dừng ở nến được phép xem; phần sau mốc dự báo vẽ mờ như nến. */
  function fillStudies() {
    for (const s of studies) for (const plot of s.def.plots.filter(isLine)) fillPlot(s, plot);
  }
  function fillPlot(s, plot) {
    s.series[plot.key].setData(pointsOf(s, plot, outOf(s), S.days, state.cut, seen(), plot.type === "histogram" && !!s.item.tones));
  }
  /* Các điểm của một đường trong chỉ báo s; tones: tô cột theo độ cao so với đỉnh sóng chứa nó (MACD). Đỉnh của cột tới mốc dự báo chỉ
   * tính bằng cột tới mốc đó: màu của chúng không lộ phần sau mốc. */
  function pointsOf(s, plot, out, days, cut, end, tones = false) {
    const bars = plot.type === "histogram", values = out[plot.key], sign = plot.colorBy ? out[plot.colorBy] : values, data = [];
    const before = tones ? wavePeaks(values, Math.min(cut, end)) : null, after = tones && end > cut ? wavePeaks(values, end) : before;
    for (let i = 0; i <= end; i++) {
      if (!isNum(values[i])) continue;
      // Đường hai màu: đoạn nối mang màu thứ hai theo phiên cuối đoạn, như AmiBroker (xem splitColors ở web). plot.split: trên
      // ngưỡng (Ulcer Index); plot.colorBy: chuỗi kia < 0 (cặp ngoài Bạch tuộc đi xuống).
      const next = i < end && isNum(values[i + 1]) ? i + 1 : i;
      const second = bars ? sign[i] < 0 : plot.split ? values[next] > plot.split(s.params) : plot.colorBy ? sign[next] < 0 : false;
      const name = second ? plot.key + "2" : plot.key, dim = i > cut ? 0.5 : 1;
      // Thư viện luôn nối hai điểm liền nhau, và tô đoạn nối theo màu điểm trước: muốn hở (SuperTrend đổi chiều) thì điểm trước chỗ hở để trong suốt.
      const hole = plot.gaps && i < end && !isNum(values[i + 1]);
      const top = tones ? (i <= cut ? before : after)[i] : 0;
      const color = tones ? toneOf(s, name, top ? Math.abs(values[i]) / top : 1, dim) : fade(s.colors[name], hole ? 0 : ((bars && s.item.alpha) || plot.alpha || 1) * dim);
      data.push({ time: days[i], value: values[i], color });
    }
    return data;
  }

  /* Cột MACD tô theo độ cao: cột cao nhất của mỗi sóng (dãy cột liền nhau cùng dấu) đậm hết cỡ, càng thấp càng nhạt; như web từ 28/12/2026.
   * STEEP > 1: cột thấp ở hai rìa mỗi nhịp nhạt đi nhanh hơn hẳn so với đi đều theo độ cao. */
  const STEEP = 1.7;
  function toneOf({ colors, params }, name, part, dim) {
    const k = Math.min(1, part) ** STEEP;
    if (params.tone === TONES[0]) return fade(colors[name], (1 - ((1 - k) * params.faint) / 100) * dim);
    const channel = (hex, at) => parseInt(hex.slice(at, at + 2), 16), pale = colors[name + "Pale"];
    return fade("#" + [1, 3, 5].map((at) => Math.round(channel(pale, at) + (channel(colors[name], at) - channel(pale, at)) * k).toString(16).padStart(2, "0")).join(""), dim);
  }
  /* Đỉnh của sóng chứa từng cột (≥ 0 là dương), chỉ xét tới nến `end`; cùng cách với wavePeaks của web (chart-indicators.js). */
  function wavePeaks(values, end) {
    const out = [];
    for (let i = 0; i <= end;) {
      if (!isNum(values[i])) { i++; continue; }
      const up = values[i] >= 0;
      let j = i, top = 0;
      while (j <= end && isNum(values[j]) && (values[j] >= 0) === up) top = Math.max(top, Math.abs(values[j++]));
      for (let k = i; k < j; k++) out[k] = top;
      i = j;
    }
    return out;
  }
  /* Cuộn hoặc phóng to thì đọc lại số VPVR, vì nó tính trên vùng đang xem. */
  let viewMoved = false;
  chart.timeScale().subscribeVisibleLogicalRangeChange(() => {
    if (viewMoved) return;
    viewMoved = true;
    requestAnimationFrame(() => {
      viewMoved = false;
      if (!S) return;
      if (studies.some((s) => s.def.id === "vpvr")) readout(reading);
    });
  });

  /* Hồ sơ khối lượng (VPVR) của các nến đang hiện. Không lấy nến sau mốc dự báo, vì lúc đó chưa có chúng. */
  function profileOf(s) {
    const view = chart.timeScale().getVisibleLogicalRange();
    if (!view) return null;
    const from = Math.max(0, Math.ceil(view.from)), to = Math.min(state.cut, Math.floor(view.to)), key = JSON.stringify([from, to, s.params]);
    if (s.seen !== key) [s.seen, s.profile] = [key, s.def.compute(barsOf(from, to), s.params)];
    return s.profile.profile ? s.profile : null;
  }

  /* Phần vẽ tay trên khung giá: vùng giữa hai dải Bollinger và VPVR (mặc định bám mép trái để không che đường dự phóng). */
  function drawStudies(ctx, mediaSize) {
    const view = chart.timeScale().getVisibleLogicalRange();
    if (!view) return;
    for (const s of studies.filter((x) => !x.pane)) {
      const band = s.def.plots.find((p) => p.type === "cloud");
      if (band) {
        const out = outOf(s);
        fillBand(ctx, X, Y, out[band.upper], out[band.lower], Math.max(0, Math.floor(view.from)), Math.min(seen(), Math.ceil(view.to)), fade(s.colors[band.key], band.alpha));
      }
      if (s.def.id !== "vpvr") continue;
      const found = profileOf(s);
      if (!found) continue;
      const { rows, maxVolume, left } = found.profile, most = mediaSize.width * (left ? 0.22 : 0.3);
      for (const row of rows) {
        const top = Y(row.to), height = Y(row.from) - top;
        let from = 0; // phần mua bám mép, phần bán nối tiếp vào trong, như biểu đồ của web
        for (const [part, color] of [[row.buy, s.colors.profile], [row.sell, s.colors.profile2]]) {
          const width = (part / maxVolume) * most;
          if (!(width > 0)) continue;
          ctx.fillStyle = fade(color, row.inValueArea ? 0.58 : 0.42);
          ctx.fillRect(left ? from : mediaSize.width - from - width, top + 0.5, width, Math.max(1, height - 1));
          from += width;
        }
      }
      ctx.strokeStyle = fade(s.colors.lines, 0.8);
      ctx.lineWidth = 1;
      for (const level of found.lines.levels) {
        const y = Math.round(Y(level.price)) + 0.5;
        ctx.setLineDash(level.dash ? [4, 3] : []);
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(X(state.cut), y); ctx.stroke();
      }
      ctx.setLineDash([]);
    }
  }

  /* Góc trên của khung phụ: tên và số tại nến đang đọc (nến sau cùng đã có, nếu con trỏ ở phần tương lai); kèm vạch mốc dự báo như khung giá. */
  function drawPaneTop(pane, { context: ctx, mediaSize }) {
    if (!S) return;
    const x = X(state.cut);
    ctx.strokeStyle = css("--muted");
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, mediaSize.height); ctx.stroke();
    ctx.font = '12px -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
    ctx.textBaseline = "middle";
    const parts = studies.filter((s) => s.pane === pane).flatMap((s) => [[titleOf(s), css("--muted")], ...valuesOf(s, Math.min(reading, seen())).map(({ text, color }) => [text, color])]);
    const width = parts.reduce((sum, [text]) => sum + ctx.measureText(text).width + 8, 0);
    ctx.fillStyle = "rgba(30,34,45,.8)";
    ctx.fillRect(4, 4, width + 4, 18);
    let left = 8;
    for (const [text, color] of parts) { ctx.fillStyle = color; ctx.fillText(text, left, 14); left += ctx.measureText(text).width + 8; }
  }

  /* Số của từng đường tại nến i: [{ text, color }]. Một đường thì chỉ ghi số, nhiều đường thì kèm tên. */
  function valuesOf(s, i) {
    const out = outOf(s), plots = s.def.plots.filter(isLine);
    return plots.filter((plot) => isNum(out[plot.key][i])).map((plot) => ({
      text: (plots.length > 1 && !plot.bare ? labelOf(plot, s.params) + " " : "") + textOf(s.def)(out[plot.key][i]),
      color: (plot.type === "histogram" || plot.colorBy) && (plot.colorBy ? out[plot.colorBy] : out[plot.key])[i] < 0 ? s.colors[plot.key + "2"] || s.colors[plot.key] : s.colors[plot.key],
    }));
  }

  /* Số của một chỉ báo nằm trên khung giá, cho chú thích. */
  function studyValues(s, i) {
    const found = s.def.id === "vpvr" && profileOf(s);
    const list = s.def.id === "vpvr" ? (found ? s.def.legend(found).map(({ label, value }) => ({ text: `${label} ${money(value)}`, color: s.colors.lines })) : []) : valuesOf(s, Math.min(i, seen()));
    return list.map(({ text, color }) => el("b", { style: `color:${color}` }, text));
  }

  /* Để rê chuột vào đường của chỉ báo trên khung giá cũng có ô giải thích. */
  const studyTraces = () => studies.filter((s) => !s.pane).flatMap((s) => s.def.plots.filter(isLine).map((plot) => {
    const values = outOf(s)[plot.key], title = titleOf(s), label = labelOf(plot, s.params);
    return { name: label === title ? title : `${title}: ${label}`, color: s.colors[plot.key], at: (i) => (i < 0 || i > seen() || !isNum(values[i]) ? null : values[i]), notes: () => [s.def.desc[0].toUpperCase() + s.def.desc.slice(1), "Chỉ để xem, không tham gia đường dự phóng."] };
  }));

  /* Nút bật tắt và bảng cài đặt của từng nhóm. */
  let editing = ""; // nhóm đang mở cài đặt
  for (const g of GROUPS) {
    $("studies").append(el("span", { class: "study" },
      el("button", { type: "button", "data-group": g.id, title: "Bật hoặc tắt. Chỉ để xem, không đổi đường dự phóng" }, g.name),
      el("button", { type: "button", "data-set": g.id, "aria-label": `Cài đặt ${g.name}`, title: "Cài đặt tham số và màu" }, "⚙")));
  }
  function drawGroups() {
    $("studies").querySelectorAll("button").forEach((b) => {
      if (b.dataset.group) b.setAttribute("aria-pressed", String(mine.on[b.dataset.group]));
      else b.setAttribute("aria-expanded", String(b.dataset.set === editing));
    });
    const g = GROUPS.find((x) => x.id === editing), box = $("study-set");
    box.hidden = !g;
    if (!g) return;
    const rows = g.items.map((key) => {
      const item = ITEMS[key], def = Indicators.get(item.def), { params, colors } = mine.looks[key], at = { "data-item": key };
      const tonal = params.tone === TONES[1]; // đổi gam màu: ô trong suốt không dùng tới; ngược lại thì hai gam nhạt không dùng tới
      const numbers = specsOf(item).filter((p) => p.type !== "symbol" && !(p.key === "faint" && tonal)).map((p) => {
        const input = p.type === "select" ? el("select", { ...at, "data-param": p.key }, ...p.options.map((o) => el("option", o === params[p.key] ? { value: o, selected: "" } : { value: o }, o)))
          : el("input", { ...at, "data-param": p.key, type: "number", min: p.min, max: p.max, step: p.step || 1, value: params[p.key] });
        return el("label", {}, p.label, input);
      });
      const tints = def.plots.flatMap((plot) => [plot.key, plot.key + "2"].filter((key) => colors[key]).map((key) => {
        // Đường hai màu (Ulcer Index, cặp ngoài Bạch tuộc) không có type: lấy tên màu từ plot.names, khỏi ghi "undefined".
        const tone = plot.names ? plot.names[key === plot.key ? 0 : 1] : (key === plot.key ? { histogram: "dương", profile: "mua" } : { histogram: "âm", profile: "bán" })[plot.type];
        const name = labelOf(plot, params) + (plot.color2 && tone ? ` ${tone}` : "");
        return el("label", {}, name, el("input", { ...at, "data-color": key, type: "color", value: colors[key] }));
      }));
      if (tonal) tints.push(...item.tints.map(([name, label]) => el("label", {}, label, el("input", { ...at, "data-color": name, type: "color", value: colors[name] }))));
      if (key === "correlation") numbers.unshift(el("label", {}, "So với mã (gõ tay)", el("input", { id: "corr-with", list: "codes", autocomplete: "off", value: mine.corr.show.split("|")[1].slice(2) })));
      return el("div", { class: "set" }, el("b", {}, def.id === "ma" ? `MA ${params.period}` : def.short), ...numbers, ...tints);
    });
    if (g.ichimoku) rows.unshift(el("div", { class: "set" }, el("b", {}, "Ichimoku"), ...PARTS.map((p) =>
      el("button", { type: "button", class: "chip", "data-part": p.id, "aria-pressed": String(mine.parts.includes(p.id)) }, keyMark(p.keys[p.keys.length - 1]), p.label))));
    box.replaceChildren(el("div", { class: "row" }, el("b", {}, `Cài đặt ${g.name}`), el("button", { type: "button", "data-reset": g.id }, "Về mặc định"),
      el("span", { class: "muted" }, "Mỗi chỉ báo dùng chung một cài đặt ở mọi nhóm và mọi khung."), el("span", { class: "push" }), el("button", { type: "button", "data-close": "1" }, "Đóng")), ...rows);
  }
  /* Vẽ lại sau khi đổi nhóm, tham số hoặc màu. */
  function studiesChanged() {
    keep();
    buildStudies();
    drawGroups();
    if (!S) return;
    drawChart();
    freshLegend();
    drawCorr();
    showSides(true);
  }
  $("studies").addEventListener("click", async (e) => {
    const { group, set } = e.target.dataset;
    if (group) {
      if (group === "relation" && !mine.on.relation) await openFrame("compare-" + state.tf); // chuỗi so sánh chỉ giải nén khi cần
      mine.on[group] = !mine.on[group];
      studiesChanged();
    } else if (set) {
      editing = editing === set ? "" : set;
      if (editing && aheadOpen()) { $("ahead-gear").setAttribute("aria-expanded", "false"); drawAhead(); } // mỗi lúc một bảng cài đặt
      drawGroups();
    }
  });
  $("study-set").addEventListener("click", (e) => {
    const { reset, part, close } = (e.target.closest("button") || e.target).dataset;
    if (close) { editing = ""; return drawGroups(); }
    if (part) mine.parts = mine.parts.includes(part) ? mine.parts.filter((id) => id !== part) : [...mine.parts, part];
    else if (reset) {
      const g = GROUPS.find((x) => x.id === reset);
      for (const key of g.items) mine.looks[key] = lookOf(ITEMS[key]);
      mine.off = mine.off.filter((key) => !g.items.includes(key));
      if (g.ichimoku) mine.parts = [...ALL_PARTS];
    } else return;
    studiesChanged();
    if (part) $("study-set").querySelector(`[data-part="${part}"]`).focus(); // bảng vừa dựng lại: trả con trỏ bàn phím về nút cũ
  });
  $("study-set").addEventListener("change", (e) => {
    const { item, param, color } = e.target.dataset, look = mine.looks[item];
    if (e.target.id === "corr-with") return compareWith(e.target);
    if (!look) return;
    if (color) look.colors[color] = e.target.value;
    else {
      const spec = specsOf(ITEMS[item]).find((p) => p.key === param);
      const { ok, value } = Indicators.check(spec, e.target.value);
      e.target.setAttribute("aria-invalid", String(!ok));
      e.target.title = ok ? "" : `Cần số từ ${spec.min} tới ${spec.max}`;
      if (!ok) return; // giữ số cũ tới khi nhập đúng
      look.params[param] = value;
    }
    studiesChanged();
  });

  /* ---------- ⚙ Dự đoán: bật tắt đường AI, dải tím, vùng cung cầu, mũi tên trắng uy tín; tầm chọn ở hàng nút Dự phóng ---------- */
  const aheadOpen = () => $("ahead-gear").getAttribute("aria-expanded") === "true";
  function drawAhead() {
    const box = $("ahead-set"), a = mine.ahead;
    box.hidden = !aheadOpen();
    if (box.hidden) return;
    const parts = [["curve", "Đường Dự đoán AI"], ["band", `Dải ${SIGMA} quanh đường AI`], ["cone", "Vùng cung cầu"], ["arrows", `Mũi tên trắng: dự đoán uy tín (đo đúng từ ${M.trust.min}/100)`]];
    box.replaceChildren(
      el("div", { class: "row" }, el("b", {}, "Cài đặt dự đoán"), el("span", { class: "push" }), el("button", { type: "button", "data-close": "1" }, "Đóng")),
      el("div", { class: "set" }, ...parts.map(([k, label]) => el("label", {}, el("input", { type: "checkbox", "data-ahead": k, ...(a[k] ? { checked: "" } : {}) }), label))),
      el("p", { class: "muted" }, `Tầm ${a.n} ${unit()}: chọn ở hàng nút Dự phóng. Nút Giá ẩn hoặc hiện tất cả. Chỉ đổi phần vẽ, trình duyệt này nhớ lại cho lần sau.`));
  }
  $("ahead-gear").addEventListener("click", () => {
    $("ahead-gear").setAttribute("aria-expanded", String(!aheadOpen()));
    if (aheadOpen() && editing) { editing = ""; drawGroups(); } // mỗi lúc chỉ mở một bảng cài đặt
    drawAhead();
  });
  $("ahead-set").addEventListener("click", (e) => {
    if (!(e.target.closest("button") || e.target).dataset.close) return;
    $("ahead-gear").setAttribute("aria-expanded", "false");
    drawAhead();
  });
  $("ahead-set").addEventListener("change", (e) => {
    const k = e.target.dataset.ahead;
    if (!k) return;
    mine.ahead[k] = e.target.checked;
    aheadChanged();
  });
  function aheadChanged() {
    keep();
    if (!S) return;
    drawChart();
    drawBalance();
    freshLegend();
  }
  /* Hàng nút Dự phóng như web (người dùng 27/12/2026): tầm 5 · 10 · 20 · 26 dùng chung cho đường tím, hộp vùng, mũi tên trắng; Tắt = nút Giá. */
  $("horizon").append(el("span", { class: "muted" }, "Dự phóng"),
    ...M.curves.map((n) => el("button", { type: "button", class: "chip", "data-n": String(n), title: `Dự phóng ${n} nến tới: đường Dự đoán AI, vùng cung cầu, mũi tên giá trắng` }, String(n))),
    el("button", { type: "button", class: "chip", "data-n": "0", title: "Tắt dự phóng giá (như nút Giá)" }, "Tắt"));
  function syncHorizon() {
    $("horizon").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.n) ? state.price && Number(b.dataset.n) === mine.ahead.n : !state.price)));
    const chip = $("chips").querySelector('[data-v="price"]');
    if (chip) chip.setAttribute("aria-pressed", String(state.price));
  }
  $("horizon").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const n = Number(b.dataset.n);
    state.price = n > 0;
    if (n) mine.ahead.n = n;
    aheadChanged();
    drawAhead();
  });

  /* ---------- Bảng tương quan (nhóm 4) ---------- */
  const nameOf = (id) => (id === "@" ? state.sym : (id[0] === "s" ? "ngành " : "") + id.slice(2));
  const pairName = (pair) => { const [a, b] = pair.split("|"); return (a === "@" ? "" : nameOf(a) + " ") + "với " + nameOf(b); };

  /* Giá đóng cửa của một đối tượng so sánh, ghép theo từng nến đang xem; phiên nó không giao dịch thì giữ giá trước.
   * Sau phiên cuối mà nguồn có thì để trống, không kéo giá cũ ra so với giá mới. null = khung này không có đối tượng đó. */
  function closesOf(id) {
    if (id === "@") return S.c;
    const name = id.slice(2), pack = opened["compare-" + state.tf], here = id[0] === "m" && F[name]; // mã có trong trang thì có đủ mọi khung
    const days = here ? here.days : pack && pack.days;
    const closes = here ? here.c : pack && pack[{ i: "index", s: "sector", m: "stock" }[id[0]]][name];
    if (!days || !closes) return null;
    const at = new Map();
    closes.forEach((v, i) => { if (v !== null) at.set(days[i], v); });
    const end = [...at.keys()].pop();
    let before = null;
    return S.c.map((_, i) => (S.days[i] > end ? null : (before = at.get(S.days[i]) ?? before)));
  }
  /* Hệ số của một cặp trên các nến 0 … to. Nến nào thiếu một trong hai vế thì bỏ trống. */
  function relate(pair, params, to) {
    const [a, b] = pair.split("|").map(closesOf), bars = barsOf(0, to).map((bar, i) => ({ ...bar, close: a && a[i] }));
    return Indicators.get("correlation").compute(bars, params, { closes: () => a && b && b.map((v, i) => (a[i] === null ? null : v)) });
  }

  const MEANS = (r) => (r >= 0.7 ? "cùng chiều rõ" : r >= 0.3 ? "cùng chiều vừa" : r > -0.3 ? "gần như không liên quan" : r > -0.7 ? "ngược chiều vừa" : "ngược chiều rõ");
  function drawCorr() {
    $("corr").hidden = !mine.on.relation;
    if (!mine.on.relation || !S) return;
    const { list, show } = mine.corr, { period } = mine.looks.correlation.params, { cut } = state;
    $("corr-base").placeholder = `${state.sym} (mã đang xem)`;
    const head = el("tr", {}, ...["Mã, ngành, chỉ số", "So với", `Hệ số ${period} ${unit()} tới mốc`, `${period} ${unit()} trước đó`, "Nghĩa là", ""].map((t) => el("th", {}, t)));
    const body = el("tbody", {}, ...list.map((id) => {
      const [a, b] = id.split("|"), lack = [a, b].find((side) => !closesOf(side));
      const tr = el("tr", {}, el("td", {}, nameOf(a) + (a === "@" ? " (đang xem)" : "")), el("td", {}, nameOf(b) + (a === "@" && sameAs(b) ? " (chính mã này)" : "")));
      if (lack) tr.append(el("td", { class: "muted", colspan: 3 }, lack[0] !== "i" && typeof S.days[0] === "number" ? `${nameOf(lack)} chỉ có ở khung Ngày, Tuần, Tháng` : `khung này chưa có dữ liệu của ${nameOf(lack)}`));
      else {
        const { r } = relate(id, { period }, cut), [now, before] = [r[cut], r[cut - period] ?? null];
        const cell = (v) => el("td", v === null ? { class: "muted" } : {}, v === null ? "—" : num(v, 2));
        tr.append(cell(now), cell(before), el("td", { class: "muted" }, now === null ? "chưa đủ dữ liệu ở mốc này" : MEANS(now)));
      }
      tr.append(el("td", {}, el("button", { type: "button", "data-show": id, "aria-pressed": String(id === show) }, "Vẽ"), " ", el("button", { type: "button", "data-drop": id, "aria-label": `Xóa ${nameOf(a)} với ${nameOf(b)} khỏi bảng` }, "Xóa")));
      return tr;
    }));
    $("corr-table").replaceChildren(el("thead", {}, head), body);
    $("corr-note").textContent = `Từ −1 tới 1: gần 1 là đi cùng chiều, gần −1 là ngược chiều, gần 0 là không liên quan. Tính trên giá đóng cửa của ${period} ${unit()}, dừng ở mốc dự báo; đổi số này ở ⚙ của nhóm 3. Đường trên biểu đồ là dòng đang bật “Vẽ”.`
      + (M.sectors.length ? " Chỉ số ngành: bình quân theo vốn hóa của tối đa 15 mã lớn nhất ngành, mỗi mã không quá 35%. Ngành và các mã không có nút ở đầu trang chỉ có nến ngày nên không so được ở khung 15 phút, 1 giờ, 4 giờ." : " Lần chạy này không đọc được kho nến nên chưa có ngành và các mã khác.");
  }
  const sameAs = (id) => id !== "@" && id[0] !== "s" && id.slice(2) === state.sym; // đúng là mã đang xem
  /* Chữ người dùng gõ → id; null = không có trong dữ liệu của trang. Gõ thường hay hoa đều được. */
  const stocks = [...names.filter((n) => !M.indexes.includes(n)), ...M.peers];
  function findId(text) {
    const typed = text.trim().normalize("NFC").toUpperCase().replace(/^NGÀNH /, "");
    for (const [kind, list] of [["i:", M.indexes], ["m:", stocks], ["s:", M.sectors]]) {
      const name = list.find((n) => n.toUpperCase() === typed);
      if (name) return kind + name;
    }
    return null;
  }
  const noSuch = (text) => `Không có “${text.trim()}”: chỉ nhận chỉ số, tên ngành và các mã giao dịch từ 100 triệu đồng mỗi phiên.`;
  for (const [label, list] of [["chỉ số", M.indexes], ["mã", stocks], ["ngành", M.sectors]]) $("codes").append(...list.map((value) => el("option", { value, label })));

  /* Vì sao cặp a, b không so được; "" = được. */
  const badPair = (a, b) => (a === b || (a === "@" && sameAs(b)) ? "Hai vế là cùng một mã." : "");
  /* Ô "So với mã" trong cài đặt nhóm 4: vẽ ngay hệ số của mã đang xem với mã vừa gõ, và thêm cặp đó vào bảng nếu chưa có. */
  function compareWith(input) {
    const b = findId(input.value), wrong = b ? badPair("@", b) : noSuch(input.value);
    input.setAttribute("aria-invalid", String(Boolean(wrong)));
    input.title = wrong;
    if (wrong) return;
    const pair = "@|" + b;
    if (!mine.corr.list.includes(pair)) mine.corr.list.push(pair);
    mine.corr.show = pair;
    studiesChanged();
  }
  function addPair() {
    const [base, pick] = [$("corr-base").value, $("corr-pick").value], a = base.trim() ? findId(base) : "@", b = findId(pick);
    const had = mine.corr.list.some((id) => id === `${a}|${b}` || id === `${b}|${a}`);
    const wrong = !a ? noSuch(base) : !pick.trim() ? "Gõ mã muốn so vào ô thứ hai." : !b ? noSuch(pick) : badPair(a, b) || (had ? "Cặp này đã có trong bảng." : "");
    $("corr-say").textContent = wrong;
    if (wrong) return;
    mine.corr.list.push(`${a}|${b}`);
    $("corr-pick").value = "";
    keep();
    drawCorr();
  }
  $("corr-add").addEventListener("click", addPair);
  for (const id of ["corr-base", "corr-pick"]) $(id).addEventListener("keydown", (e) => { if (e.key === "Enter") addPair(); });
  $("corr-table").addEventListener("click", (e) => {
    const { show, drop } = e.target.dataset;
    if (drop) mine.corr.list = mine.corr.list.filter((id) => id !== drop);
    if (show) mine.corr.show = show;
    if (show || drop) studiesChanged();
  });

  /* ---------- Cảnh báo sớm: dải Bollinger của khung nhỏ hơn vừa mở hoặc vừa đóng ---------- */
  let B = {}; // {mã: {khung: {from: từ lúc nào thì có dải để so, rows: [[từ, tới, 1 mở / -1 đóng]]}}}
  function bandSay() {
    const order = ["15m", "1h", "4h", "D", "W", "M"], now = S.end[state.cut], has = B[state.sym] || {};
    const small = order.slice(0, order.indexOf(state.tf)).filter((tf) => has[tf] && has[tf].from <= now);
    const name = (list) => list.map((tf) => M.frames[tf].name).join(", ");
    const at = (way) => small.filter((tf) => has[tf].rows.some(([from, to, w]) => w === way && from <= now && (to === null || now < to)));
    const open = at(1), shut = at(-1), parts = [open.length ? `vừa mở ở khung ${name(open)}` : "", shut.length ? `vừa đóng ở khung ${name(shut)}` : ""].filter(Boolean);
    $("bb-say").classList.toggle("hot", parts.length > 0);
    $("bb-say").title = `Mở: dải rộng ra từ 1,25 lần so với ${M.bands.back} nến trước; đóng: hẹp lại từng ấy. “Vừa” là trong ${M.bands.fresh} nến của khung đó. Chỉ là cảnh báo, không đổi đường giá và xác suất.`;
    $("bb-say").textContent = parts.length ? `⚠ Dải Bollinger ${parts.join("; ")}: giá có thể điều chỉnh.`
      : state.tf === "15m" ? "" : small.length ? `Dải Bollinger khung nhỏ hơn (${name(small)}): chưa vừa mở hay đóng.` : "Dải Bollinger khung nhỏ hơn: lúc đó chưa có nến để xét.";
  }

  /* ---------- Bảng tại mốc đang xem ---------- */
  function tag(err) {
    const [icon, text, color] = err <= 0.5 ? ["✓", "trúng", "--good"] : err <= 1 ? ["≈", "gần", "--warn"] : ["✕", "lệch", "--bad"];
    return el("span", { class: "tag" }, el("i", { style: `color:var(${color})` }, icon), text);
  }

  function drawNow() {
    const { cut } = state;
    const c = S.c[cut], atr = S.atr[cut];
    const known = seen() - cut; // số nến đã có kết quả
    $("now-title").textContent = `Khung ${M.frames[state.tf].name}, đứng ở ${dmy(S.days[cut])}: ${state.sym} giá ${money(c)}`;
    const say = $("verdict");
    if (known === 0) {
      say.textContent = `Đây là dự phóng cho ${H} ${unit()} tới (${M.frames[state.tf].long}), ${state.trial ? "kết quả đang được che" : "chưa có kết quả để so"}.`;
    } else {
      const h = Math.min(H, known);
      const f = forecast(cut, "price", h), a = S.c[cut + h];
      const when = h === known && !state.trial ? `tới nến mới nhất (${dmy(S.days[cut + h])}, ${h} ${unit()})` : `${h} ${unit()} sau`;
      say.textContent = `${when[0].toUpperCase() + when.slice(1)}: giá thật ${money(a)} (${signed((a / c - 1) * 100, 1)}%)` + (f === null ? "." : `, đường của kịch bản chính ở ${money(f)} (${signed((f / c - 1) * 100, 1)}%).`);
    }
    const top = el("tr", {}, el("th", { rowspan: 2 }, "Đường"), el("th", { rowspan: 2 }, "Cách tính"), el("th", { rowspan: 2 }, "Lúc đó"));
    const sub = el("tr");
    for (const h of MARKS) {
      top.append(el("th", { class: "g gs", colspan: 3 }, `Sau ${h} ${unit()}`));
      sub.append(el("th", { class: "gs" }, "Dự phóng"), el("th", {}, "Thật"), el("th", {}, "Kết quả"));
    }
    const body = el("tbody");
    const picks = S.pick[cut - S.first];
    for (const key of ROWS) {
      const at = FC.indexOf(key);
      if (forecast(cut, key, H) === null) {
        body.append(el("tr", {}, el("td", {}, keyMark(key), NAME[key]), el("td", { class: "muted", colspan: 2 + 3 * MARKS.length }, "Chưa đủ nến để tính đường này")));
        continue;
      }
      const how = key === "price" ? "Kịch bản chính" : key === "spanA" ? "(Tenkan + Kijun) ÷ 2" : METHOD[picks[at]];
      const tr = el("tr", {}, el("td", {}, keyMark(key), NAME[key]), el("td", { class: "muted" }, how), el("td", {}, money(actual(key, cut))));
      for (const h of MARKS) {
        const f = forecast(cut, key, h);
        tr.append(el("td", { class: "gs" }, money(f)));
        if (h <= known) {
          const a = actual(key, cut + h);
          tr.append(el("td", {}, money(a)), el("td", { title: `Lệch ${signed(((f - a) / c) * 100, 1)}% giá` }, tag(Math.abs(f - a) / atr)));
        } else tr.append(el("td", { class: "muted" }, "chưa có"), el("td"));
      }
      body.append(tr);
    }
    $("now").replaceChildren(el("thead", {}, top, sub), body);
    $("now-note").textContent = `Trúng: lệch không quá 0,5 ATR. Gần: không quá 1 ATR. ATR là mức dao động trung bình của một nến, lúc đó bằng ${money(atr)} (${num((atr / c) * 100, 1)}% giá).`;
  }

  /* Mây phía trước tại mốc `cut`: dày mỏng, khả năng xuyên qua, và chuyện đã xảy ra (chỉ tính tới nến được phép xem). */
  function cloudSay(cut) {
    const info = S.cloud[cut - S.first];
    if (!info) return "Mây phía trước: lúc đó chưa đủ nến để xét.";
    const [side, thick, odds] = info;
    const size = `Mây phía trước ${thick >= 10 ? "dày" : "mỏng"}, trung bình ${num(thick / 10, 1)} ATR`;
    if (!side) return `${size}. Giá đang nằm trong mây nên mây không đẩy về phía nào.`;
    const out = [`${size}, nằm ${side > 0 ? "dưới" : "trên"} giá.`];
    // Khung tháng quá ít dữ liệu: số báo ra không khớp thực tế nên không hiện.
    if (state.tf !== "M") out.push(`Khả năng giá xuyên hẳn qua mây trong ${H} ${unit()}: khoảng ${odds}%.`);
    const known = Math.min(H, seen() - cut);
    let when = 0;
    for (let k = 1; k <= known && !when; k++) {
      const edges = [S.line.spanA[cut + k - SHIFT], S.line.spanB[cut + k - SHIFT]];
      if (side > 0 ? S.c[cut + k] < Math.min(...edges) : S.c[cut + k] > Math.max(...edges)) when = k;
    }
    if (when) out.push(`Thực tế: xuyên qua sau ${when} ${unit()}.`);
    else if (known === H) out.push("Thực tế: không xuyên qua.");
    return out.join(" ");
  }

  /* Hai kịch bản giá, và kịch bản nào đã xảy ra (chỉ tính tới nến được phép xem). */
  function sceneSay(cut) {
    const scene = sceneAt(cut);
    if (!scene) return "Kịch bản giá: lúc đó chưa đủ nến để mô phỏng.";
    const { still, real, when, aims, main } = scene;
    const each = aims.map((a) => `${a === main ? "Kịch bản chính" : main ? "Kịch bản ngược" : "Kịch bản"} ${sign(a)}: chạm ${money(a.level)} trước, ở ${unit()} thứ ${a.arrive}, ${dmy(S.days[cut + a.arrive])} (${a.names}${a.walls ? `; giữa đường gặp ${a.walls}` : ""}; ${countSay(cut, a.arrive)}).`);
    each.push(`Còn ${still}% không chạm vùng nào trong ${H} ${unit()}.`);
    if (real !== null && when <= seen() - cut) each.push(`Thực tế: ${real === 2 ? "không chạm vùng nào" : `chạm vùng ${real ? "dưới" : "trên"} trước, sau ${when} ${unit()}`}.`);
    return each.join(" ");
  }

  /* Mũi tên giá tại mốc `cut`, và mũi tên nào đã trúng (chỉ tính tới nến được phép xem). */
  function destSay(cut) {
    const n = mine.ahead.n, paths = pathsAt(cut), j = cut + n;
    if (!paths.length) return S.dest[cut - S.first] ? `Mũi tên giá ${n} ${unit()}: không có mũi tên đủ tin cậy. ${relyNote(n)}` : "Mũi tên giá: lúc đó chưa đủ nến để mô phỏng.";
    const each = paths.map((p) => `${p.k ? "dự phòng" : "chính"} ${money(p.level)} ≈${round5(p.chance)}%`);
    let say = `Mũi tên giá (giá đóng cửa ${unit()} thứ ${n}${S.days[j] === undefined ? "" : ", " + dmy(S.days[j])}, trong ±${num(100 * M.tol)}%): ${each.join("; ")}.`;
    if (j <= seen()) {
      const hit = paths.find((p) => hits(p.level, S.c[j])); // các mũi tên không trùng phần trúng nên trúng nhiều nhất một
      say += ` Thực tế ${money(S.c[j])}: ${hit ? `trúng mũi tên ${hit.k ? "dự phòng " + money(hit.level) : "chính"}` : `trượt cả ${paths.length} mũi tên`}.`;
    }
    return say;
  }

  /* Dự đoán AI tại mốc `cut` và kết quả thật (chỉ tính tới nến được phép xem). */
  function curveSay(cut) {
    const d = aiAt(cut);
    if (!d) return "";
    const c = S.c[cut], j = cut + d.n, first = d.legs.find((l) => l.way), err = aiError(d, cut, d.n);
    let say = `Dự đoán AI T+${d.n} (${dmy(S.days[j])}): ${money(d.level)} (${signed((d.level / c - 1) * 100, 2)}%)`
      + (first ? `; nhịp đầu ${first.way > 0 ? "lên" : "xuống"} tới ${money(first.end)}${d.ml && d.ml.sure ? ` (theo học máy tin cao ${Math.round(100 * Math.max(d.ml.p, 1 - d.ml.p))}%)` : ""}.` : "; không có xu hướng và không có vùng cung cầu gần, đường đứng yên.");
    if (err && err.known === d.n) say += ` Thực tế ${money(S.c[j])}; sai lệch trung bình ${num(err.line, 2)}% (đường đứng yên ${num(err.still, 2)}%).`;
    return say;
  }

  /* Dự đoán AI tầm đang chọn trên mọi mốc của khung đang xem, ở các mã của trang này (M.ai, xem score_ai). */
  function curveStats() {
    const n = mine.ahead.n, [count, err, still, closer, legs, right] = (M.ai[state.tf] || {})[n] || [];
    if (state.tf === "M" || !(count >= 50)) return "";
    const pct = (part, all) => `${num((100 * part) / all)}%`;
    return `Kiểm lại T+${n} trên các mã ở trang này (${num(count)} mốc): sai lệch trung bình của đường ${num(err / count, 2)}% giá, đường đứng yên ${num(still / count, 2)}%; đường sát giá thật hơn ở ${pct(closer, count)} số mốc`
      + (legs ? `; nhịp đầu đúng hướng ${pct(right, legs)}.` : ".");
  }

  /* Mũi tên giá trên mọi mốc của khung đang xem, ở các mã của trang này: báo bao nhiêu, trúng bao nhiêu (M.dest, xem score_dest). */
  function destStats() {
    const [cuts, n, main, still, told, sides, sideHit] = (M.dest[state.tf] || {})[mine.ahead.n] || [];
    if (state.tf === "M" || !(cuts >= 50)) return ""; // quá ít mốc, như oddsSay
    const pct = (part, all) => `${num((100 * part) / all)}%`;
    if (!n) return `Kiểm lại trên các mã ở trang này (${num(cuts)} mốc): tầm ${mine.ahead.n} ${unit()} không có mũi tên nào đủ tin cậy.`;
    return `Kiểm lại trên các mã ở trang này: có mũi tên ở ${pct(n, cuts)} số mốc (${num(n)} mốc); mũi tên chính báo ${pct(told, n)} thì trúng ${pct(main, n)}, đoán giá đứng yên ở các mốc đó trúng ${pct(still, n)}`
      + (sides ? `; mũi tên dự phòng trúng ${pct(sideHit, sides)}.` : ".");
  }
  /* Câu nói mũi tên ở tầm n chỉ hiện khi nào (M.rely, đo trên 120 mã). */
  function relyNote(n) {
    const [main, side] = M.rely[n] || [null, null];
    if (main === null) return `Tầm ${n} ${unit()}: đo trên 120 mã khung ngày, mũi tên không trúng hơn đoán giá đứng yên nên không vẽ.`;
    return `Chỉ vẽ khi mũi tên chính từ ${Math.round(100 * main)}%: mức mà trên 120 mã khung ngày trúng hơn hẳn đoán giá đứng yên` + (side === null ? "; không vẽ mũi tên dự phòng." : ".");
  }

  /* Khả năng vượt từng dao găm, và chuyện đã xảy ra (chỉ tính tới nến được phép xem). */
  function passSay(cut) {
    const odds = S.pass[cut - S.first], c = S.c[cut], known = Math.min(H, seen() - cut);
    if (state.tf === "M") return ""; // quá ít dữ liệu, như khả năng xuyên mây
    const each = ["dg65", "dg129"].map((key, k) => {
      if (odds[k] === null) return "";
      const level = S.line[key][cut], up = level > c;
      let when = 0;
      for (let h = 1; h <= known && !when; h++) if (up ? S.c[cut + h] > level : S.c[cut + h] < level) when = h;
      return `${NAME[key]} ${money(level)} ${up ? "cản phía trên, khả năng vượt" : "đỡ phía dưới, khả năng thủng"} khoảng ${odds[k]}%` + (when ? ` (thực tế: ${up ? "vượt" : "thủng"} sau ${when} ${unit()})` : known === H ? ` (thực tế: không ${up ? "vượt" : "thủng"})` : "");
    }).filter(Boolean);
    return each.length ? `Trong ${H} ${unit()}: ${each.join("; ")}.` : "";
  }

  /* Khả năng báo ra (xuyên mây: M.cross, vượt dao găm: M.pass, kịch bản chính: M.scene) có khớp với quá khứ của khung đang xem không. */
  function oddsSay(all) {
    const cells = all.filter(([n]) => n >= 50);
    if (state.tf === "M" || !cells.length) return "";
    const each = cells.map(([n, told, real]) => `báo ${num((100 * told) / n)}% thì thật ${num((100 * real) / n)}% (${num(n)} mốc)`);
    return `Kiểm lại trên các mã ở trang này: ${each.join("; ")}.`;
  }

  /* ---------- Vùng cân bằng: Kijun và mây mỏng của các khung, nhìn từ mốc dự báo ---------- */
  function drawBalance() {
    const { cut } = state;
    const c = S.c[cut], k = S.line.kijun[cut], atr = S.atr[cut];
    const far = (v) => `${signed((v / c - 1) * 100, 1)}%`;
    $("balance-title").textContent = `${state.sym}: vùng cân bằng và mây mỏng các khung, đứng ở ${dmy(S.days[cut])}`;
    $("balance-say").textContent = `Kijun ${money(k)} (${far(k)} so với giá). ${sceneSay(cut)}`;
    // Khung tháng: oddsSay để trống vì quá ít mốc, nên ghi số đo trên mẫu lớn để người đọc không tin nhầm.
    $("balance-scene").textContent = state.tf === "M"
      ? "Khung tháng quá ít dữ liệu: cả 100 mã chỉ có 558 mốc để đo, báo 54% thì thật 55%, báo 64% thì thật 69%. Chỉ để tham khảo."
      : oddsSay(M.scene[state.tf].main);
    $("balance-dest").textContent = destSay(cut);
    $("balance-dest-stats").textContent = destStats();
    $("balance-curve").textContent = curveSay(cut);
    $("balance-curve-stats").textContent = curveStats();
    $("balance-cloud").textContent = cloudSay(cut);
    $("balance-cross").textContent = oddsSay(M.cross[state.tf]);
    $("balance-pass").textContent = passSay(cut);
    $("balance-passed").textContent = oddsSay(M.pass[state.tf]);
    const rows = zonesAt(cut), some = rows.filter((z) => z.k);
    const mid = (z) => (z.low + z.high) / 2, names = (list) => list.map((z) => M.frames[z.tf].name).join(", ");
    const same = some.filter((z) => Math.abs(mid(z) - k) <= atr);
    const up = some.filter((z) => mid(z) > c), down = some.filter((z) => mid(z) <= c);
    $("balance-thin").textContent = [
      same.length ? `Mây mỏng trùng Kijun: ${names(same)}.` : "Không khung nào có mây mỏng trùng Kijun.",
      up.length ? `Trên giá: ${names(up)}.` : "", down.length ? `Dưới giá: ${names(down)}.` : "",
    ].filter(Boolean).join(" ");
    const head = el("tr");
    for (const t of ["Khung", "Kijun", "Cách giá", "Mây phía trước", "Vùng giá", "Cách giá", "Tới chỗ đó sau", "Trùng Kijun"]) head.append(el("th", {}, t));
    const body = el("tbody");
    for (const tf of ZONE_TF) {
      const z = rows.find((r) => r.tf === tf), tr = el("tr", {}, el("td", {}, M.frames[tf].name));
      if (z) tr.append(el("td", {}, money(z.kijun)), el("td", { class: z.kijun > c ? "up" : "down" }, far(z.kijun)));
      if (!z || !z.k) tr.append(el("td", { class: "muted", colspan: z ? 5 : 7 }, z ? "không có chỗ mỏng" : "lúc đó chưa đủ nến"));
      else tr.append(
        el("td", {}, z.twist ? "Khe, đổi màu" : "Mỏng"), el("td", {}, `${money(z.low)} – ${money(z.high)}`),
        el("td", { class: mid(z) > c ? "up" : "down" }, far(mid(z))), el("td", {}, `${z.k} ${M.frames[tf].unit}`),
        el("td", {}, same.includes(z) ? "✓" : ""));
      body.append(tr);
    }
    $("balance-table").replaceChildren(el("thead", {}, head), body);
  }

  /* ---------- Độ tin cậy ---------- */
  const REL = ["tenkan", "kijun", "spanB", "dg65", "dg129", "price"];
  const stats = () => (state.scope === "all" ? M.all[state.tf] : S.stats);
  const hitOf = (cell) => cell[state.tol === 1 ? 3 : 2];
  const TARGET = 75;
  const thin = (cell) => cell[6] < 5; // ít hơn 5 giai đoạn h nến tách rời theo thời gian

  /* Số nến liên tiếp, tính từ nến đầu, giữ được TARGET%. */
  function reach(cells, hit) {
    const n = cells.findIndex((cell) => !cell || hit(cell) < TARGET);
    return n < 0 ? cells.length : n;
  }

  /* Như reach, thành chữ; kèm dấu * khi nến cuối của đoạn đó có quá ít mẫu. */
  function reachText(cells, hit, word) {
    const n = reach(cells, hit);
    if (!cells[0]) return "—";
    return n ? `${n} ${word}${thin(cells[n - 1]) ? " *" : ""}` : "không đạt";
  }

  function drawRel() {
    const st = stats();
    const tolText = state.tol === 1 ? "1 ATR" : "0,5 ATR";
    $("rel-title").textContent = `Khung ${M.frames[state.tf].name}: dự phóng đáng tin tới bao nhiêu ${unit()}?`;
    $("rel-sub").textContent = `Tỉ lệ dự phóng lệch không quá ${tolText}, đo trên ${num(st.price[0][0])} mốc quá khứ (${state.scope === "all" ? Object.keys(F).join(", ") : state.sym}).`;
    const svg = $("rel").querySelector("svg");
    const W = svg.clientWidth || 900, HH = 300, L = 44, R = 16, T = 12, B = 34;
    svg.setAttribute("viewBox", `0 0 ${W} ${HH}`);
    const px = (h) => L + ((h - 1) / (H - 1)) * (W - L - R);
    const py = (v) => T + (1 - v / 100) * (HH - T - B);
    const NS = "http://www.w3.org/2000/svg";
    const s = (tagName, attrs, text) => {
      const n = document.createElementNS(NS, tagName);
      for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
      if (text) n.textContent = text;
      return n;
    };
    const kids = [];
    for (const v of [0, 25, 50, 75, 100]) {
      if (v !== TARGET) kids.push(s("line", { x1: L, x2: W - R, y1: py(v), y2: py(v), stroke: css("--grid") }));
      kids.push(s("text", { x: L - 8, y: py(v) + 4, "text-anchor": "end", fill: css("--muted"), "font-size": 12 }, v + "%"));
    }
    kids.push(s("line", { x1: L, x2: W - R, y1: py(TARGET), y2: py(TARGET), stroke: css("--muted"), "stroke-width": 1.5, "stroke-dasharray": "6 4" }));
    for (const h of [1, 5, BOLD, 15, 20, H]) kids.push(s("text", { x: px(h), y: HH - 12, "text-anchor": "middle", fill: css("--muted"), "font-size": 12 }, h === 1 ? "1 " + unit() : h));
    for (const key of REL) {
      kids.push(s("path", {
        d: st[key].map((cell, k) => (cell ? `${k ? "L" : "M"}${px(k + 1).toFixed(1)},${py(hitOf(cell)).toFixed(1)}` : "")).join(""),
        fill: "none", stroke: COLOR[key], "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round",
        ...(key === "price" ? { "stroke-dasharray": "2 5" } : {}),
      }));
    }
    const hair = s("line", { y1: T, y2: HH - B, stroke: css("--muted"), visibility: "hidden" });
    kids.push(hair);
    svg.replaceChildren(...kids);

    const tip = $("tip");
    svg.onpointermove = (e) => {
      const box = svg.getBoundingClientRect();
      const h = Math.max(1, Math.min(H, Math.round(1 + ((e.clientX - box.left - L) / (W - L - R)) * (H - 1))));
      hair.setAttribute("x1", px(h)); hair.setAttribute("x2", px(h)); hair.setAttribute("visibility", "visible");
      const rows = REL.filter((key) => st[key][h - 1]).map((key) => ({ key, v: hitOf(st[key][h - 1]) })).sort((a, b) => b.v - a.v);
      tip.replaceChildren(el("span", { class: "muted" }, `Sau ${h} ${unit()}`), ...rows.map((r) => el("div", {}, keyMark(r.key, r.key === "price"), el("b", {}, num(r.v) + "%"), NAME[r.key])));
      tip.hidden = false;
      const left = px(h) + 14;
      tip.style.left = (left + 190 > W ? px(h) - 190 : left) + "px";
      tip.style.top = "16px";
    };
    svg.onpointerleave = () => { tip.hidden = true; hair.setAttribute("visibility", "hidden"); };
    $("rel-legend").replaceChildren(...REL.map((key) => el("span", {}, keyMark(key, key === "price"), NAME[key])),
      el("span", {}, el("span", { class: "key dash", style: "--c:var(--muted);border-top-width:2px" }), `Mục tiêu ${TARGET}%`));

    const top = el("tr", {}, el("th", { rowspan: 2 }, "Đường"), el("th", { rowspan: 2, title: "Số nến liên tiếp giữ được tỉ lệ trúng từ 75% trở lên" }, "Đạt 75% tới"));
    const sub = el("tr");
    for (const g of [`Lệch ≤ ${tolText}`, "Đúng hướng", "Sai số trung bình (ATR)", "Sai số nếu đoán “giữ nguyên” (ATR)"]) {
      top.append(el("th", { class: "g gs", colspan: 3 }, g));
      MARKS.forEach((h, k) => sub.append(el("th", { class: k ? "" : "gs" }, `${h} ${unit()}`)));
    }
    const body = el("tbody");
    for (const key of ROWS) {
      const cells = st[key];
      const tr = el("tr", {}, el("td", {}, keyMark(key), NAME[key]), el("td", {}, reachText(cells, hitOf, unit())));
      const put = (fn) => MARKS.forEach((h, k) => {
        const cell = cells[h - 1], few = cell && thin(cell);
        tr.append(el("td", { class: (k ? "" : "gs") + (few || !cell ? " muted" : "") }, cell ? fn(cell) + (few ? " *" : "") : "—"));
      });
      put((x) => num(hitOf(x)) + "%");
      put((x) => (x[4] === null ? "—" : num(x[4]) + "%"));
      put((x) => num(x[1], 2));
      put((x) => num(x[5], 2));
      body.append(tr);
    }
    $("stats").replaceChildren(el("thead", {}, top, sub), body);
  }

  /* ---------- Xếp hạng mã mạnh (chỉ có khi chạy --manh) ---------- */
  const QUAD = { leading: "Dẫn dắt", weakening: "Suy yếu", lagging: "Tụt hậu", improving: "Cải thiện" };
  const RATING = (v) => (v >= 0.5 ? "Mua mạnh" : "Mua"); // cùng ngưỡng với trang chi tiết mã; dưới 0,1 đã bị loại
  const MARK = (v) => (v <= 1.5 ? "Mua mạnh" : v <= 2.5 ? "Mua" : v <= 3.5 ? "Giữ" : v <= 4.5 ? "Bán" : "Bán mạnh");

  const place = (now) => (now.cloud.includes(null) ? "Chưa đủ nến" : now.c > Math.max(...now.cloud) ? "Trên mây" : now.c < Math.min(...now.cloud) ? "Dưới mây" : "Trong mây");

  function drawRank() {
    const head = el("tr");
    for (const t of ["Mã", "Giá", "So VNINDEX 3 tháng", "6 tháng", "Góc RRG", "Điểm kỹ thuật", "Chuyên gia", "Tỷ đồng/phiên", "Giá so với mây", `Dao găm 65 sau ${H} phiên`, `Dao găm 129 sau ${H} phiên`]) head.append(el("th", {}, t));
    const pct = (v) => el("td", { class: v >= 0 ? "up" : "down" }, signed(v, 1) + "%");
    const body = el("tbody");
    for (const [name, r] of Object.entries(M.rank.rows)) {
      const now = M.now.D[name];
      const dagger = (key) => {
        const [a, f] = now.dagger[key];
        return el("td", {}, price(f, now.scale), el("span", { class: "muted" }, ` (${signed((f / a - 1) * 100, 1)}%)`));
      };
      body.append(el("tr", {},
        el("td", {}, el("button", { type: "button", "data-v": name, title: r.name || name }, name)), el("td", {}, price(now.c, now.scale)),
        pct(r.rs[0]), pct(r.rs[1]), el("td", {}, QUAD[r.quad] || "—"), el("td", {}, `${RATING(r.rating)} (${num(r.rating, 2)})`),
        r.mark === null ? el("td", { class: "muted" }, "chưa có") : el("td", {}, `${MARK(r.mark)} (${r.experts})`),
        el("td", {}, num(r.value)), el("td", {}, place(now)), dagger("dg65"), dagger("dg129")));
    }
    $("rank").replaceChildren(el("thead", {}, head), body);
    $("rank-sub").textContent = `Trong ${M.rank.liquid} mã HOSE và HNX giao dịch từ ${M.rank.minValue} tỷ đồng/phiên, ${M.rank.rated} mã được TradingView chấm từ Mua trở lên, và ${names.length} mã trong số đó còn mạnh hơn VNINDEX ở cả 3 lẫn 6 tháng. Xếp từ mạnh nhất.`;
    $("rank-card").hidden = $("bias").hidden = false;
    $("rank").addEventListener("click", (e) => {
      const sym = e.target.dataset.v;
      if (sym) F[sym] ? setSym(sym) : setFrame(START_TF).then(() => setSym(sym)); // mã mới niêm yết không có khung tháng
    });
  }

  /* ---------- Bảng đa khung của mã đang xem ---------- */
  function drawFrames() {
    $("frames-title").textContent = `${state.sym} ở mọi khung`;
    const head = el("tr");
    for (const t of ["Khung", `${H} nến tới là`, "Nến mới nhất", "Giá", "Giá so với mây", `Dao găm 65 → sau ${H} nến`, "Đáng tin tới", `Dao găm 129 → sau ${H} nến`, "Đáng tin tới"]) head.append(el("th", {}, t));
    const body = el("tbody");
    for (const [tf, f] of Object.entries(M.frames)) {
      const now = M.now[tf][state.sym];
      const tr = el("tr", {}, el("td", {}, el("button", { type: "button", "data-v": tf, "aria-pressed": String(tf === state.tf), ...(now ? {} : { disabled: "" }) }, f.name)), el("td", { class: "muted" }, f.long));
      if (now) {
        tr.append(el("td", {}, dmy(now.at, tf)), el("td", {}, price(now.c, now.scale)), el("td", {}, place(now)));
        for (const key of ["dg65", "dg129"]) {
          const d = now.dagger[key];
          if (!d) { tr.append(el("td", { class: "muted", colspan: 2 }, "chưa đủ nến")); continue; }
          tr.append(
            el("td", {}, `${price(d[0], now.scale)} → ${price(d[1], now.scale)} `, el("span", { class: "muted" }, d[0] <= now.c ? "hỗ trợ" : "kháng cự")),
            el("td", {}, reachText(M.all[tf][key], (cell) => cell[3], "nến")));
        }
      } else tr.append(el("td", { class: "muted", colspan: 7 }, "chưa đủ nến"));
      body.append(tr);
    }
    $("frames-table").replaceChildren(el("thead", {}, head), body);
  }

  /* ---------- Khe mây và xu hướng ở mọi khung ---------- */
  const WAY = { 1: "Tăng", 0: "Lẫn lộn", "-1": "Giảm" };
  const share = (a, b) => num((100 * a) / b) + "%";

  function drawGaps() {
    const rows = Object.entries(M.frames).map(([tf, f]) => ({ tf, f, now: M.now[tf][state.sym] }));
    const list = (d) => rows.filter((r) => r.now && r.now.gap && r.now.gap.dir === d).map((r) => r.f.name);
    const up = list(1), down = list(-1);
    $("gap-title").textContent = `${state.sym}: khe mây và xu hướng ở mọi khung`;
    const part = (names, text) => (names.length ? `${names.length} khung ${text} (${names.join(", ")})` : `không khung nào ${text}`);
    $("gap-say").textContent = !up.length && !down.length ? "Lúc này không khung nào thỏa điều kiện khe mây."
      : `Khe mây: ${part(up, "hướng lên")}, ${part(down, "hướng xuống")}. ` + "Chỉ để xem, không tham gia đường dự phóng.";
    const top = el("tr", {}, el("th", { rowspan: 2 }, "Khung"), el("th", { class: "g gs", colspan: 3 }, "Nến mới nhất"), el("th", { class: "g gs", colspan: 5 }, `Quy tắc khe mây trên quá khứ, trong ${H} nến sau`));
    const sub = el("tr");
    ["Khe mây phía trước", "Cách giá", "Xu hướng đỉnh/đáy", "Số lần có khe", "Chạm khe", "Chạm mức đối xứng", "Đúng hướng", "Đoán bừa"].forEach((t, k) => sub.append(el("th", { class: k === 0 || k === 3 ? "gs" : "" }, t)));
    const body = el("tbody");
    for (const { tf, f, now } of rows) {
      const tr = el("tr", {}, el("td", {}, f.name));
      if (!now) tr.append(el("td", { class: "muted gs", colspan: 3 }, "chưa đủ nến"));
      else {
        const g = now.gap;
        if (g) tr.append(el("td", { class: "gs" }, `${g.dir > 0 ? "▲" : "▼"} ${price(g.level, now.scale)}, sau ${g.k} ${f.unit}`), el("td", { class: g.dir > 0 ? "up" : "down" }, signed((g.level / now.c - 1) * 100, 1) + "%"));
        else tr.append(el("td", { class: "muted gs" }, "không có"), el("td", { class: "muted" }, "—"));
        tr.append(now.trend === null ? el("td", { class: "muted" }, "chưa đủ đỉnh, đáy") : el("td", {}, WAY[now.trend]));
      }
      const [u, d, hit, mirror, right, ups, all, most] = M.gap[tf], times = u + d, few = most / H < 5;
      const put = (text, first) => tr.append(el("td", { class: (first ? "gs" : "") + (few ? " muted" : "") }, text + (few ? " *" : "")));
      if (times) {
        put(num(times), true); put(share(hit, times)); put(share(mirror, times)); put(share(right, times)); put(share(u * ups / all + d * (1 - ups / all), times));
      } else tr.append(el("td", { class: "muted gs", colspan: 5 }, "chưa có"));
      body.append(tr);
    }
    $("gap-table").replaceChildren(el("thead", {}, top, sub), body);
  }

  /* ---------- Điều khiển ---------- */
  function press(box, test) {
    box.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(test(b.dataset.v))));
  }

  const home = () => ({ from: state.cut - 75, to: state.cut + 72 });

  /* ---------- Thử đoán: che phần sau mốc, mở dần từng nến ---------- */
  const newTrial = () => ({ open: 0, guess: 0, peeked: false }); // guess: 1 tăng, -1 giảm, 0 chưa chọn

  function setOpen(open) {
    const t = state.trial;
    t.open = Math.max(0, Math.min(TRY, open));
    t.peeked = t.peeked || t.open > 0; // đã thấy kết quả thì không cho chọn lại
    drawChart();
    drawNow();
    readout();
    drawTrial();
    showSides();
  }

  function drawTrial() {
    const { trial, cut } = state;
    document.querySelector("main").classList.toggle("trial", Boolean(trial));
    $("trial").hidden = !trial;
    $("try").setAttribute("aria-pressed", String(Boolean(trial)));
    $("play").disabled = $("today").disabled = Boolean(trial); // hai nút này đi tới chỗ đang che
    if (!trial) return;
    const { open, guess } = trial;
    const c = S.c[cut], aim = forecast(cut, "price", TRY), main = pathsAt(cut)[0];
    const WORD = { 1: "tăng", 0: "đứng yên", "-1": "giảm" };
    const way = (v) => Math.sign(v - c);
    const worth = (v) => `${money(v)} (${signed((v / c - 1) * 100, 1)}%)`;

    $("guess-ask").textContent = `${state.sym} đang ${money(c)}. Sau ${TRY} ${unit()} giá sẽ:`;
    $("guess").querySelectorAll("button").forEach((b) => { b.disabled = trial.peeked && Number(b.dataset.v) !== guess; });
    press($("guess"), (v) => Number(v) === guess);
    $("open").value = open;
    $("open-prev").disabled = open === 0;
    $("open-next").disabled = open === TRY;
    $("open-day").textContent = `${open}/${TRY} ${unit()}` + (open ? ` · ${dmy(S.days[cut + open])}` : "");
    $("open").setAttribute("aria-valuetext", $("open-day").textContent);

    const parts = [];
    if (open === 0) {
      parts.push(aim === null ? "Mã này chưa đủ nến để công thức đoán." : `Công thức đoán ${WORD[way(aim)]}, tới ${worth(aim)}${main ? `; mũi tên giá chính: ≈${round5(main.chance)}% giá ${unit()} thứ ${main.n} nằm trong ±${num(100 * M.tol)}% quanh ${money(main.level)}` : ""}.`);
      if (!trial.peeked) parts.push(guess ? `Bạn đoán ${WORD[guess]}. Kéo thanh để mở từng ${unit()}.` : `Chọn Tăng hoặc Giảm trước, rồi kéo thanh để mở từng ${unit()}.`);
    } else {
      const a = S.c[cut + open], f = forecast(cut, "price", open), off = `lệch ${num(Math.abs(f - a) / S.atr[cut], 1)} ATR`;
      if (open < TRY) parts.push(`Sau ${open} ${unit()}: giá thật ${worth(a)}` + (f === null ? "." : `, công thức dự phóng ${worth(f)}, ${off}.`));
      else {
        const judge = (g) => (way(a) === 0 ? "hòa" : g === way(a) ? "ĐÚNG" : "SAI");
        parts.push(`Kết quả sau ${TRY} ${unit()}: giá ${WORD[way(a)]}, ${worth(a)}.`);
        if (guess) parts.push(`Bạn đoán ${WORD[guess]}: ${judge(guess)}.`);
        if (f !== null) parts.push(`Công thức đoán ${WORD[way(f)]}, tới ${worth(f)}: ${judge(way(f))}, ${off}.`);
      }
    }
    $("trial-say").textContent = parts.join(" ");
    const cell = M.all[state.tf].price[TRY - 1];
    $("trial-note").textContent = `Kéo “Mốc dự báo” ở trên để thử lượt khác.` + (cell && cell[4] !== null
      ? ` Trên ${num(cell[0])} mốc quá khứ của khung này, công thức đoán đúng hướng giá sau ${TRY} ${unit()} ${num(cell[4])}% số lần (tung đồng xu là 50%), nên một lượt đúng hay sai chưa nói lên điều gì.` : "");
  }

  /* ---------- Kéo tự do hay khóa tự động ----------
   * Khóa tự động: thang giá co giãn theo các nến đang xem, chỉ kéo ngang. Kéo tự do: thang giá đứng yên, kéo được cả lên xuống.
   * Cùng cách làm với biểu đồ web (chart-cell.js): kéo trục giá thì thư viện tự thả thang giá, nhấp đúp trục giá thì khóa lại. */
  const HOLD = "stockboard.mophong.thanggia";
  const scale = () => chart.priceScale("right");
  let hold = "auto";
  try { if (localStorage.getItem(HOLD) === "free") hold = "free"; } catch { /* không có localStorage */ }
  function keepHold(mode) {
    hold = mode;
    press($("hold"), (v) => v === hold);
    try { localStorage.setItem(HOLD, mode); } catch { /* vẫn dùng được, chỉ không nhớ */ }
  }
  /* Vừa thang giá với vùng đang xem một lần; đang kéo tự do thì sau đó thả lại. */
  function fitPrice() {
    scale().applyOptions({ autoScale: true });
    freshLegend(true);
    if (hold === "free") requestAnimationFrame(() => requestAnimationFrame(() => hold === "free" && scale().applyOptions({ autoScale: false }))); // chờ thư viện vẽ xong
  }
  $("hold").addEventListener("click", (e) => {
    const mode = e.target.dataset.v;
    if (!mode) return;
    scale().applyOptions({ autoScale: mode === "auto" });
    keepHold(mode);
  });
  for (const type of ["pointerup", "dblclick"]) $("chart").addEventListener(type, () => setTimeout(() => {
    const mode = scale().options().autoScale ? "auto" : "free";
    if (mode !== hold) keepHold(mode);
  }, 0));
  press($("hold"), (v) => v === hold);

  function setCut(cut, keepView) {
    const before = state.cut;
    if (state.trial) state.trial = newTrial(); // đổi mốc, đổi mã, đổi khung: bắt đầu lượt mới
    const end = last() - (state.trial ? TRY : 0);
    $("cut").max = end;
    state.cut = Math.max(S.first, Math.min(end, cut));
    const range = keepView ? chart.timeScale().getVisibleLogicalRange() : null;
    $("cut").value = state.cut;
    $("cut-day").textContent = dmy(S.days[state.cut]);
    $("cut").setAttribute("aria-valuetext", dmy(S.days[state.cut]));
    drawChart();
    const move = state.cut - before;
    chart.timeScale().setVisibleLogicalRange(range ? { from: range.from + move, to: range.to + move } : home());
    drawNow();
    drawBalance();
    drawTrial();
    sayTrends();
    bandSay();
    if (range) readout();
    else fitPrice();
    drawCorr();
    showSides();
  }

  /* back: số nến lùi từ nến cuối; giữ nguyên khi đổi mã hoặc đổi khung. */
  function setSym(sym, back = last() - state.cut) {
    stop();
    state.sym = sym;
    S = F[sym];
    redone.clear();
    redoneAt.clear();
    worked.clear();
    openDrawings();
    $("cut").min = S.first;
    $("try").disabled = last() - TRY < S.first; // chạy với --phien quá nhỏ thì không đủ nến để che
    if ($("try").disabled) state.trial = null;
    press($("syms"), (v) => v === sym);
    press($("rank"), (v) => v === sym);
    $("sub").textContent = `Giá điều chỉnh, VNDirect. Khung ${M.frames[state.tf].name}: chạy lại ${num(S.fc.length)} nến, từ ${dmy(S.days[S.first])} tới ${dmy(S.days[last()])}.`;
    const lack = ROWS.filter((k) => forecast(last(), k, H) === null).map((k) => NAME[k]);
    $("tf-note").textContent = `${state.sym} khung ${M.frames[state.tf].name} có ${num(S.bars)} nến, từ ${dmy(S.from)}; ${H} nến tới là ${M.frames[state.tf].long}. Chỉ tính trên nến đã đóng.` + (lack.length ? ` Chưa đủ nến cho: ${lack.join(", ")}.` : "");
    $("eff").textContent = `${num(S.fc.length)} mốc mỗi mã chỉ tương đương khoảng ${Math.round(S.fc.length / H)}`;
    $("scope").querySelector('[data-v="one"]').textContent = `Chỉ ${sym}`;
    $("tfs").querySelectorAll("button").forEach((b) => { b.disabled = !M.now[b.dataset.v][sym]; });
    $("syms").querySelectorAll("button").forEach((b) => { b.disabled = !F[b.dataset.v]; });
    drawFrames();
    drawGaps();
    setCut(last() - back, false);
    drawRel();
  }

  async function setFrame(tf) {
    const data = await openFrame(tf);
    if (mine.on.relation) await openFrame("compare-" + tf);
    const every = [candles, ...[real, dash, tail, ...ways, ...studies.map((s) => s.series)].flatMap((group) => Object.values(group))];
    for (const series of every) series.setData([]); // hai khung có kiểu mốc thời gian khác nhau
    const back = S ? last() - state.cut : H;
    state.tf = tf;
    F = data;
    S = null;
    $("back").textContent = `${H} ${unit()} trước`;
    $("try").textContent = `Thử đoán ${TRY} ${unit()}`;
    press($("tfs"), (v) => v === tf);
    chart.applyOptions({ timeScale: { timeVisible: typeof Object.values(F)[0].days[0] === "number", secondsVisible: false } });
    setSym(F[state.sym] ? state.sym : Object.keys(F)[0], back);
  }

  names.forEach((n) => $("syms").append(el("button", { type: "button", "data-v": n }, n)));
  $("syms").addEventListener("click", (e) => e.target.dataset.v && setSym(e.target.dataset.v));
  for (const [tf, f] of Object.entries(M.frames)) $("tfs").append(el("button", { type: "button", "data-v": tf }, f.name));
  for (const id of ["tfs", "frames-table"]) $(id).addEventListener("click", (e) => e.target.dataset.v && setFrame(e.target.dataset.v));

  $("chips").append(el("button", { type: "button", class: "chip", "data-v": "price", "aria-pressed": "true" }, keyMark("price"), "Giá"));
  $("chips").append(el("button", { type: "button", class: "chip", "data-v": "old", "aria-pressed": "false", title: `Vẽ thêm các dự phóng đã tính ở những mốc khác, cách nhau ${H} nến` }, "Chồng các dự phóng cũ"));
  $("chips").append(el("button", { type: "button", class: "chip", "data-v": "smc", "aria-pressed": String(mine.smc), title: "CHoCH, BOS và order block (OB) tính bằng nến tới mốc dự báo. Nút này chỉ bật, tắt hình vẽ: Dự đoán AI luôn dùng SMC" }, "SMC: CHoCH, OB"));
  $("chips").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const v = b.dataset.v; // "price", "old" hoặc "smc"
    if (v === "smc") { mine.smc = !mine.smc; keep(); } else state[v] = !state[v];
    b.setAttribute("aria-pressed", String(v === "smc" ? mine.smc : state[v]));
    drawChart();
    freshLegend();
  });

  $("scope").append(el("button", { type: "button", "data-v": "all" }, "Tất cả mã"), el("button", { type: "button", "data-v": "one" }, ""));
  $("tol").append(el("button", { type: "button", "data-v": "1" }, "Lệch ≤ 1 ATR"), el("button", { type: "button", "data-v": "0.5" }, "Lệch ≤ 0,5 ATR"));
  const syncRel = () => { if (!S) return; press($("scope"), (v) => v === state.scope); press($("tol"), (v) => Number(v) === state.tol); drawRel(); };
  $("scope").addEventListener("click", (e) => { if (e.target.dataset.v) { state.scope = e.target.dataset.v; syncRel(); } });
  $("tol").addEventListener("click", (e) => { if (e.target.dataset.v) { state.tol = Number(e.target.dataset.v); syncRel(); } });

  let timer = 0;
  function stop() {
    clearInterval(timer);
    timer = 0;
    $("play").textContent = "Chạy lần lượt";
    $("reveal").textContent = "Mở dần";
  }
  $("play").addEventListener("click", () => {
    if (timer) return stop();
    if (state.cut >= last()) setCut(last() - 6 * H, true);
    $("play").textContent = "Dừng";
    timer = setInterval(() => (state.cut >= last() ? stop() : setCut(state.cut + 1, true)), 180);
  });
  let queued = false;
  $("cut").addEventListener("input", () => {
    stop();
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; setCut(Number($("cut").value), true); });
  });
  const go = (fn, keep) => () => { stop(); setCut(fn(), keep); };
  $("prev").addEventListener("click", go(() => state.cut - 1, true));
  $("next").addEventListener("click", go(() => state.cut + 1, true));
  $("back").addEventListener("click", go(() => last() - H, false));
  $("today").addEventListener("click", go(() => last(), false));

  $("open").max = TRY;
  $("try").addEventListener("click", () => {
    stop();
    state.trial = state.trial ? null : newTrial();
    setCut(state.trial ? last() - TRY : state.cut, false);
  });
  $("guess").addEventListener("click", (e) => {
    if (!e.target.dataset.v) return;
    state.trial.guess = Number(e.target.dataset.v);
    drawTrial();
  });
  $("open").addEventListener("input", () => { stop(); setOpen(Number($("open").value)); });
  $("open-prev").addEventListener("click", () => { stop(); setOpen(state.trial.open - 1); });
  $("open-next").addEventListener("click", () => { stop(); setOpen(state.trial.open + 1); });
  $("reveal").addEventListener("click", () => {
    if (timer) return stop();
    if (state.trial.open >= TRY) setOpen(0);
    $("reveal").textContent = "Dừng";
    timer = setInterval(() => {
      setOpen(state.trial.open + 1);
      if (state.trial.open >= TRY) stop();
    }, 600);
  });
  new ResizeObserver(() => S && drawRel()).observe($("rel"));

  if (M.rank) drawRank();
  showLayout();
  buildStudies();
  drawGroups();
  Promise.all(["zones", "bands"].map(openFrame)).then(([zones, bands]) => { [Z, B] = [zones, bands]; return setFrame(START_TF); }).then(syncRel);
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
