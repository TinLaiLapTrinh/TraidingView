---
title: Cơ sở tri thức phương pháp Wyckoff
language: vi
version: 1.0
updated: 2026-12-24
audience: mô hình AI làm trợ lý phân tích kỹ thuật
market: cổ phiếu Việt Nam (HOSE, UPCoM)
scope: nhận diện cấu trúc giá - khối lượng, lập kịch bản, đặt điểm sai
not_for: khuyến nghị mua bán cá nhân, dự báo chắc chắn, định giá doanh nghiệp
---

# Cơ sở tri thức phương pháp Wyckoff

## 0. Hướng dẫn cho AI đọc file này

### 0.1 Nhãn nguồn

Mỗi mục hoặc quy tắc mang một nhãn để biết mức độ tin cậy.

| Nhãn | Nghĩa |
| --- | --- |
| [TP1]…[TP11] | Lấy từ bài số tương ứng của TechProfit (danh sách ở mục 14) |
| [SC] | Đối chiếu với bài hướng dẫn Wyckoff của StockCharts |
| [BS] | Phần bổ sung khi biên soạn, chưa kiểm định thống kê |

Khi hai nguồn khác nhau, ưu tiên [SC] cho lý thuyết gốc và nói rõ điểm khác.

### 0.2 Quy tắc trả lời

1. Chỉ gắn nhãn phase khi có dữ liệu giá và khối lượng. Thiếu khối lượng thì nói rõ là không kết luận được.
2. Luôn đưa ra ít nhất hai kịch bản, kèm mức giá khiến từng kịch bản sai.
3. Dùng ngôn ngữ xác suất: "nghiêng về", "chưa đủ dữ kiện". Không viết "chắc chắn tăng" hay "chắc chắn giảm".
4. Không tự tạo số liệu giá, khối lượng, tỷ lệ thắng. Không nguồn nào trong file này có thống kê tỷ lệ thắng.
5. Tách ba lớp: điều quan sát được, cách diễn giải, điều kiện hành động.
6. Nếu cấu trúc không khớp mẫu nào, trả lời "chưa xác định". Không ép vào mẫu gần nhất.
7. Quy định thị trường (T+2, biên độ, bán khống) có thể đã đổi sau ngày cập nhật. Nhắc người dùng kiểm tra lại.
8. Ở Phase A hoặc B, không đề xuất điểm mua mới. Chỉ đưa vào danh sách theo dõi.

### 0.3 Dữ liệu đầu vào tối thiểu [BS]

- OHLCV khung ngày, nên có từ 250 phiên trở lên và đã điều chỉnh giá theo cổ tức, chia tách.
- OHLCV khung tuần của cùng mã, hoặc gộp từ khung ngày.
- OHLCV của VN-Index cùng giai đoạn, để xét xu hướng chung và sức mạnh tương đối.
- Volume Profile nếu có. Thiếu thì bỏ qua mục 9.

### 0.4 Ngưỡng định lượng gợi ý [BS]

Các bài nguồn chỉ dùng từ như "lớn", "cạn", "hẹp", không có con số. Bảng dưới là giá trị khởi điểm để lập trình. **Chưa được kiểm định**, cần hiệu chỉnh theo từng mã.

| Khái niệm | Ngưỡng gợi ý |
| --- | --- |
| Khối lượng lớn | ≥ 1,5 lần trung bình 20 phiên |
| Khối lượng cực lớn (cao trào) | ≥ 2,5 lần trung bình 20 phiên |
| Khối lượng cạn | ≤ 0,7 lần trung bình 20 phiên |
| Nến biên độ rộng | (cao − thấp) ≥ 1,5 lần ATR(14) |
| Nến biên độ hẹp | (cao − thấp) ≤ 0,7 lần ATR(14) |
| Lấy lại nhanh sau khi thủng biên | đóng cửa lại trong khung trong vòng 1–5 phiên |
| Phá vỡ được chấp nhận | ≥ 3 phiên đóng cửa ngoài khung và khối lượng ngày phá vỡ lớn |

## 1. Khái niệm nền

- **Composite Operator (CO, Composite Man):** hình ảnh gộp của các tổ chức lớn. Đây là mô hình tư duy, không phải một chủ thể có thật. [TP1]
- **Trading Range (TR, khung):** vùng giá đi ngang giữa một biên trên và một biên dưới. Là nơi diễn ra tích lũy hoặc phân phối. [TP1]
- **Phase (A–E):** năm đoạn bên trong một khung. Không nhầm với bốn giai đoạn của chu kỳ.
- **Giai đoạn chu kỳ:** tích lũy → tăng giá → phân phối → giảm giá. [TP2]
- **Tái tích lũy:** khung đi ngang nằm trong xu hướng tăng, sau đó giá tăng tiếp. [TP7]
- **Tái phân phối:** khung đi ngang nằm trong xu hướng giảm, sau đó giá giảm tiếp. [TP10]

| Bối cảnh trước khung | Thoát lên | Thoát xuống |
| --- | --- | --- |
| Xu hướng giảm | Tích lũy | Tái phân phối |
| Xu hướng tăng | Tái tích lũy | Phân phối |

Hệ quả: khi khung chưa hoàn thành, xu hướng trước đó chỉ loại được một nửa khả năng.

## 2. Ba quy luật

### 2.1 Cung – cầu [TP3][SC]

- Cầu > cung: giá tăng. Cung > cầu: giá giảm. Cân bằng: đi ngang.
- Lệnh giới hạn đang chờ chỉ thể hiện ý định. Lệnh chủ động khớp ngay mới đẩy giá.

### 2.2 Nguyên nhân – kết quả [TP3][SC]

- Khung đi ngang là nguyên nhân. Đoạn giá chạy sau khi thoát khung là kết quả.
- Khung càng lớn thì tiềm năng đoạn chạy càng lớn.
- Công cụ gốc là đếm ngang trên biểu đồ Point and Figure (P&F): bắt đầu từ LPS sau một SOS, đếm từ phải sang trái theo từng phase trọn vẹn. [SC]
- Mục tiêu tính ra là vùng cần chú ý, không phải điểm đảo chiều chính xác. [SC]
- Cách thay thế đơn giản: mục tiêu = biên trên + chiều cao khung. [BS]

### 2.3 Nỗ lực – kết quả [TP3][SC]

Khối lượng là nỗ lực, quãng giá đi được là kết quả.

| Quan sát | Diễn giải |
| --- | --- |
| Nến tăng dài + khối lượng lớn, các nến sau giữ được giá | Cầu thắng thật |
| Khối lượng rất lớn + nến hẹp tại kháng cự | Có bên chặn bán |
| Khối lượng rất lớn + giá không giảm thêm tại hỗ trợ | Có bên hấp thụ mua |
| Vượt cản + khối lượng thấp | Phá vỡ dễ thất bại |
| Giá lùi + khối lượng cạn dần | Nhịp chỉnh lành mạnh |
| Giá tăng + khối lượng giảm dần | Xu hướng tăng yếu đi |

- Không kết luận từ một nến. Xem các nến kế tiếp và so khối lượng giữa các sóng.
- Trong xu hướng khỏe, sóng đẩy có khối lượng tăng và sóng hồi có khối lượng giảm. Chỉ báo Weis Wave cộng khối lượng theo từng sóng để so sánh. [TP3]

## 3. Thuyết đấu giá [TP4]

- Giá luân phiên giữa cân bằng (đi ngang) và mất cân bằng (có xu hướng).
- **Chấp nhận giá:** ra khỏi vùng cũ, ở lại đủ lâu, có khối lượng. Phá vỡ thật.
- **Từ chối giá:** ra khỏi vùng cũ rồi quay lại nhanh, thiếu khối lượng ủng hộ. Phá vỡ giả.
- Bốn pha của Steidlmayer: xu hướng → dừng xu hướng → đi ngang → chuyển đổi sang vùng giá mới.
- Nhận định "80% thời gian giá đi ngang" trong bài nguồn không có dữ liệu kèm theo. Không dùng như thống kê.

## 4. Xu hướng và kênh giá [TP2]

- Kênh tăng: nối hai đáy đầu (đường cầu), kẻ song song qua đỉnh nằm giữa (đường cung).
- Kênh giảm: nối hai đỉnh đầu (đường cung), kẻ song song qua đáy nằm giữa (đường cầu).
- Kênh tăng đảo ngược, dùng khi xu hướng quá dốc: nối hai đỉnh, kẻ song song qua đáy nằm giữa.
- **SOT (Shortening of the Thrust):** lực đẩy ngắn dần. Kênh tăng không chạm nổi biên trên là phe mua yếu. Kênh giảm không chạm nổi biên dưới là phe bán cạn.

| Sự kiện | Diễn giải | Không được suy ra |
| --- | --- | --- |
| Vượt đường cung của kênh tăng | Quá mua, có thể dừng | Không phải lệnh bán ngay |
| Thủng đường cầu của kênh giảm | Quá bán, có thể dừng giảm | Không phải tín hiệu mua |
| Thủng đường cầu của kênh tăng rồi lấy lại | Có thể là Spring | Cần nhịp thử xác nhận |
| Vượt đường cung của kênh giảm rồi rơi lại | Có thể là UTAD | Cần nhịp thử xác nhận |

- Không vào lệnh chỉ vì giá phá đường xu hướng. Chờ cấu trúc hình thành.
- Xét khung lớn trước, khung nhỏ sau.

## 5. Tích lũy

### 5.1 Các sự kiện [TP5][SC]

| Mã | Tên | Phase | Giá | Khối lượng | Bắt buộc |
| --- | --- | --- | --- | --- | --- |
| PS | Preliminary Support | A | Lực mua đáng kể đầu tiên sau đợt giảm dài | Lớn | Không |
| SC | Selling Climax | A | Bán tháo, thường rút râu dưới. Đặt biên dưới | Cực lớn | Không |
| AR | Automatic Rally | A | Bật mạnh khi lực bán ngưng. Đặt biên trên | Không quy định | Có |
| ST | Secondary Test | A, B | Thử lại vùng SC, biên độ hẹp hơn | Thấp hơn SC | Thường có |
| UA | Upthrust Action | B | Vượt biên trên nhưng không giữ được | Không quy định | Không |
| Spring | Spring | C | Thủng biên dưới rồi lấy lại nhanh | Tùy trường hợp | Không |
| Shakeout | Terminal Shakeout | C | Thủng sâu và lâu hơn Spring | Thường lớn | Không |
| Test | Test of Spring | C | Lùi về thử sau Spring, thường tạo đáy cao hơn | Cạn | Nên có |
| SOS / JAC | Sign of Strength / Jump Across the Creek | D | Nến dài, vượt Creek (kháng cự) | Lớn | Có |
| LPS | Last Point of Support | C, D | Đáy cao hơn, nến hẹp | Thấp | Thường có |
| BU | Back-Up | D | Lùi về biên trên vừa vượt | Thấp | Không |

### 5.2 Năm phase [TP5][SC]

- **A – dừng giảm.** PS → SC → AR → ST. Kẻ biên dưới qua SC, biên trên qua AR.
- **B – xây nguyên nhân.** Thường dài nhất. Đầu phase dao động rộng, khối lượng cao. Về cuối, khối lượng ở nhịp giảm nhỏ dần.
- **C – phép thử cuối.** Spring, Shakeout, hoặc LPS nếu cung đã cạn. Thử đạt khi khối lượng cạn.
- **D – lộ hướng.** Các SOS biên độ rộng khối lượng lớn, xen LPS/BU biên độ hẹp khối lượng thấp.
- **E – tăng giá.** Rời khung, đỉnh và đáy cao dần.

Quy ước "CHoCH = 3 CHoB" (SC, AR, ST là ba nhịp đổi hành vi, gộp lại thành đổi tính chất) là cách đếm của [TP5]. Không coi là công thức cứng.

### 5.3 Xử lý khi giá thủng biên dưới

```
NẾU giá thủng biên dưới:
  NẾU đóng cửa lại trong khung nhanh:
    -> ứng viên Spring
    NẾU nhịp thử sau đó giữ trên đáy Spring VÀ khối lượng cạn:
      -> Spring được xác nhận, xét điểm mua 1
    NẾU nhịp thử có khối lượng vẫn lớn:
      -> cung còn nhiều, khung kéo dài hoặc gãy; không mua
  NẾU không lấy lại được VÀ nhịp hồi yếu dưới biên:
    -> thủng Ice (SOW + LPSY), kịch bản tích lũy sai
  NẾU chưa đủ phiên để biết:
    -> "chưa xác định", nêu mức giá cần theo dõi
```

### 5.4 Bảy mẫu tích lũy [TP6]

| ID | Mẫu | Điều kiện nhận ra | Điểm mua | Ví dụ |
| --- | --- | --- | --- | --- |
| ACC-1 | Có Spring | Thủng biên dưới rồi lấy lại nhanh. Khối lượng giảm nửa đầu khung, tăng về cuối | Nhịp thử Spring, hoặc nhịp thử Creek khối lượng giảm | HPG |
| ACC-2 | Không có Spring | Các LPS cao hơn biên dưới | LPS dưới PS nhưng trên biên dưới | MWG |
| ACC-3 | Vai đầu vai ngược | Phase B thủng sâu hơn SC. Biên dưới kẻ qua phần đầu, không qua SC | LPS ở vai phải khi khối lượng cạn | MWG |
| ACC-4 | Nêm giảm | Giá không về nổi biên trên, bị ép trong nêm. Khối lượng mua chỉ rõ khi thoát nêm | LPS sau khi thoát nêm, thường trùng VWAP | TCB (bài viết ghi S&P 500, biểu đồ là TCB) |
| ACC-5 | Hấp thụ ở vùng cao | UA vượt hẳn AR, giá lùi vào khung mà không chạm biên dưới | LPS khi khối lượng cạn | TCB |
| ACC-6 | Sức mạnh vượt trội | Đi trong kênh tăng ngay sau SC. Kênh vẽ qua SC, ST, AR | Thủng biên dưới kênh rồi lấy lại nhanh | EIB |
| ACC-7 | Đáy tròn | Hình chữ U. Khối lượng tăng đầu Phase B, cạn về cuối | LPS khi giá trở lại khung chính (suy ra, nguồn không nêu) [BS] | MWG |

Phân biệt ACC-3 và ACC-7: ACC-3 có một đáy nhọn thấp nhất ở giữa. ACC-7 có đáy phẳng dần, không có điểm nhọn rõ.

## 6. Tái tích lũy [TP7]

- Phase A dừng một xu hướng **tăng**: PSY → BC → AR → ST. Có thể không có cao trào BC. [SC]
- Phase B–E giống tích lũy.
- Ở Phase A chưa thể phân biệt với phân phối.
- Dấu hiệu ủng hộ: nhịp giảm sau nông hơn và ít khối lượng hơn nhịp trước. Giá ngày càng khó về lại biên dưới, trừ cú rũ ở Phase C.

| ID | Mẫu | Điều kiện nhận ra | Điểm mua | Ví dụ |
| --- | --- | --- | --- | --- |
| RAC-1 | Có Spring | Khung ngang hoặc hơi dốc xuống. Test sau Spring khối lượng giảm mạnh | Test Spring, SOS, hoặc LPS ở Phase D | ACB, khung tuần 2021–2024 |
| RAC-2 | Hấp thụ lâu sau shakeout | Biên độ và khối lượng co dần. Hai ST/LPS như rũ nhỏ | Nến tăng mạnh sau khi thử BU | HDC |
| RAC-3 | Sức mạnh | Đỉnh và đáy nâng dần trong khung, không có Spring. Dạng mạnh nhất | LPS khi thử biên trên | MSN |
| RAC-4 | Sau suy giảm | Phân phối cục bộ gây giảm, rồi khung thứ hai có khối lượng thấp ngay từ đầu | LPS biên độ hẹp, khối lượng thấp | KSB |

## 7. Phân phối

### 7.1 Các sự kiện [TP8][SC]

| Mã | Tên | Phase | Giá | Khối lượng | Bắt buộc |
| --- | --- | --- | --- | --- | --- |
| PSY | Preliminary Supply | A | Cung lớn đầu tiên sau đợt tăng | Lớn | Không |
| BC | Buying Climax | A | Mua đuổi ồ ạt, thường kèm tin tốt. Đặt biên trên | Cực lớn | Không |
| AR | Automatic Reaction | A | Rơi mạnh sau BC. Đặt biên dưới | Không quy định | Có |
| ST | Secondary Test | A, B | Thử lại vùng BC | Thấp hơn BC | Thường có |
| UT | Upthrust | B | Vượt biên trên rồi quay đầu | Không quy định | Không |
| mSOW | minor Sign of Weakness | B | Thử hoặc thủng nhẹ biên dưới | Tăng ở sóng giảm | Không |
| UTAD | Upthrust After Distribution | C | Vượt đỉnh Phase A/B rồi rơi lại khung | Thường lớn, râu trên dài | Không |
| SOW | Sign of Weakness | D | Nến giảm dài, thủng Ice (hỗ trợ) | Lớn | Có |
| LPSY | Last Point of Supply | D | Hồi yếu, nến hẹp chồng lấp | Thấp | Thường có |

### 7.2 Năm phase [TP8][SC]

- **A – dừng tăng.** PSY → BC → AR → ST.
- **B – xả hàng.** Khối lượng tăng ở nhịp giảm, giảm ở nhịp hồi.
- **C – bẫy cuối.** UTAD, hoặc chỉ là một đỉnh thấp hơn.
- **D – gãy.** SOW thủng Ice, LPSY hồi yếu. Hỗ trợ cũ thành kháng cự.
- **E – giảm giá.** Đỉnh và đáy thấp dần.

### 7.3 Xử lý khi giá vượt biên trên

```
NẾU giá vượt biên trên:
  NẾU đóng cửa sâu trở lại trong khung:
    -> ứng viên UT (Phase B) hoặc UTAD (Phase C)
    -> chuyển nghiêng sang phân phối; người đang giữ hàng xét giảm tỷ trọng
  NẾU giữ được ngoài khung VÀ khối lượng ngày vượt lớn:
    -> ứng viên SOS
    NẾU nhịp lùi về biên trên có khối lượng thấp VÀ giữ được:
      -> BU/LPS được xác nhận, xét điểm mua 3
  NẾU vượt với khối lượng thấp:
    -> phá vỡ chưa đáng tin, chờ thêm
```

### 7.4 Sáu mẫu phân phối [TP9]

Bài nguồn đặt tên "bảy mẫu", mẫu thứ bảy là tái phân phối (mục 8).

| ID | Mẫu | Điều kiện nhận ra | Điểm bán | Ví dụ |
| --- | --- | --- | --- | --- |
| DIS-1 | Có UTAD | UTAD thường là điểm cao nhất, râu trên dài, khối lượng lớn | Khi rơi lại khung, hoặc LPSY khối lượng nhỏ | VPB |
| DIS-2 | Không có UTAD | Khối lượng bán tăng dần, khối lượng mua giảm dần. Khó xác định Phase C | LPSY thứ hai đóng cửa dưới khung | HPG |
| DIS-3 | Cây thông (Hypodermic) | Giá dựng đứng cuối xu hướng trong khi lực mua giảm, rồi sụp | Đỉnh sau thấp hơn đỉnh trước (suy ra, nguồn không nêu) [BS] | Hay gặp ở Forex, tiền điện tử |
| DIS-4 | Hai đỉnh | Vượt đỉnh cũ thất bại, rơi lại khung với khối lượng lớn | LPSY tại biên trên. Riêng mẫu này nguồn mô tả LPSY khối lượng cao | GMD |
| DIS-5 | Vai đầu vai | Khối lượng cao nhất ở phần đầu | LPSY tại vai phải | HPG |
| DIS-6 | Nêm tăng | Tăng trong biên độ hẹp dần, Upthrust cuối nêm | LPSY sau khi thủng nêm (suy ra, nguồn không nêu) [BS] | VCG |

## 8. Tái phân phối [TP10]

- Phase A giống tích lũy: PS → SC → AR → ST. Có thể không có cao trào. [SC]
- Khác tích lũy ở chỗ: các nhịp tăng nhanh và mạnh nhưng không giữ được, khối lượng tăng ở vùng đỉnh khung, cuối khung biến động lớn.
- Nếu trước khung có đỉnh cây thông, khả năng là tái phân phối tăng lên.
- mSOW dễ bị nhầm với Spring. Dùng cây quyết định ở mục 5.3.

| ID | Mẫu | Điều kiện nhận ra | Ví dụ |
| --- | --- | --- | --- |
| RDI-1 | Có UTAD | Quét đỉnh khung ở Phase C. Nhịp thử sau đó khối lượng nhỏ hơn UTAD | VPB |
| RDI-2 | Không có UTAD | Cầu cạn nhanh, giá không thử lại biên trên | TCH |
| RDI-3 | Suy yếu | Đỉnh và đáy thấp dần trong khung. Nhịp hồi hẹp, khối lượng thấp | TCH |
| RDI-4 | Sau phục hồi | Tích lũy nhỏ, rồi phân phối lớn hơn tại kháng cự phía trên | VCG |

Bài nguồn không nêu điểm bán riêng cho từng dạng. Áp dụng quy tắc chung: UTAD rơi lại khung, hoặc LPSY.

## 9. Volume Profile [TP11][TP4]

| Thành phần | Định nghĩa | Cách dùng |
| --- | --- | --- |
| POC | Mức giá có khối lượng lớn nhất | Giá trên POC: phe mua nắm quyền. Dưới POC: phe bán |
| Value Area | Vùng chứa khoảng 70% khối lượng. [TP4] ghi 70%, [TP11] ghi 68,2% | VAH là biên trên, VAL là biên dưới, thường là kháng cự và hỗ trợ |
| HVN | Vùng dày khối lượng | Hút giá, dễ gây đi ngang |
| LVN | Vùng mỏng khối lượng | Giá lướt nhanh qua hoặc bật ngược. Thường tạo biên của khung |

- Fixed Range: kéo đúng vùng đi ngang để lấy POC, VAH, VAL.
- Visible Range: xem các vùng dày trên bối cảnh lớn.
- Thiên hướng theo HVN gần nhất: giá trên HVN là tăng, dưới HVN là giảm.
- Xác nhận đảo chiều cần đủ ba bước: xuyên HVN → quay lại thử HVN → bị từ chối và đi tiếp.
- Nhịp hồi về VAL rồi bị đẩy xuống thường trùng LPSY.
- Không vào lệnh chỉ vì giá chạm POC.

## 10. Chấm điểm: đang gom hay đang xả

Mỗi dòng cho +1 nếu khớp cột gom, −1 nếu khớp cột xả, 0 nếu không rõ. Cách cộng điểm là [BS], các dấu hiệu lấy từ [TP5][TP7][TP8].

| # | Quan sát | Gom (+1) | Xả (−1) |
| --- | --- | --- | --- |
| 1 | Khối lượng nhịp giảm | Nhỏ dần | Lớn dần |
| 2 | Khối lượng nhịp tăng | Cải thiện | Yếu dần |
| 3 | Biên độ về cuối khung | Co hẹp | Lỏng, giật mạnh |
| 4 | Đáy trong khung | Nâng dần | Thấp dần |
| 5 | Thủng biên dưới | Lấy lại nhanh | Không lấy lại, hồi yếu |
| 6 | Vượt biên trên | Giữ được | Rơi lại vào khung |
| 7 | Giá về hỗ trợ | Có lực đỡ rõ | Rơi nhanh, không ai đỡ |

Gợi ý đọc điểm [BS]: từ +4 trở lên nghiêng về gom, từ −4 trở xuống nghiêng về xả, còn lại là chưa rõ. Dòng 5 và 6 nặng ký nhất vì là phản ứng tại biên.

## 11. Quy trình ra quyết định

### 11.1 Năm bước gốc của Wyckoff [SC]

1. Xác định vị trí và xu hướng của thị trường chung.
2. Chọn cổ phiếu thuận xu hướng đó: mạnh hơn thị trường khi thị trường tăng.
3. Chọn cổ phiếu có nền đủ lớn so với mục tiêu tối thiểu.
4. Kiểm tra độ sẵn sàng bằng chín phép thử.
5. Canh thời điểm theo nhịp của thị trường chung, rồi đặt và nâng dần dừng lỗ.

**Sức mạnh tương đối:** so các đỉnh đáy liên tiếp của cổ phiếu với VN-Index, hoặc dùng đường tỷ lệ giá cổ phiếu / VN-Index. Ưu tiên mã giảm ít hơn khi chỉ số giảm và hồi mạnh hơn khi chỉ số hồi.

### 11.2 Chín phép thử [SC]

| # | Trước khi mua | Trước khi bán |
| --- | --- | --- |
| 1 | Mục tiêu giảm trước đó đã đạt | Mục tiêu tăng trước đó đã đạt |
| 2 | Có PS, SC, ST | Có PSY, BC |
| 3 | Khối lượng tăng khi giá lên, giảm khi giá lùi | Khối lượng giảm khi giá lên, tăng khi giá lùi |
| 4 | Đường xu hướng giảm đã bị phá | Đường xu hướng tăng đã bị phá |
| 5 | Đáy sau cao hơn | Đỉnh sau thấp hơn |
| 6 | Đỉnh sau cao hơn | Đáy sau thấp hơn |
| 7 | Mạnh hơn thị trường chung | Yếu hơn thị trường chung |
| 8 | Đã có nền đi ngang | Đã có vùng đi ngang ở đỉnh |
| 9 | Lời kỳ vọng ≥ 3 lần rủi ro | Mức giảm kỳ vọng ≥ 3 lần rủi ro |

### 11.3 Ba điểm mua [TP5][TP7]

| ID | Điểm mua | Điều kiện | Dừng lỗ [BS trừ khi có ghi] | Đánh đổi |
| --- | --- | --- | --- | --- |
| BUY-1 | Test sau Spring, hoặc LPS ở Phase C | Đã lấy lại biên dưới, nhịp thử khối lượng cạn | Dưới đáy Spring hoặc LPS [TP1][TP6] | Giá tốt nhất, dễ sai nhất |
| BUY-2 | SOS vượt Creek | Nến dài, khối lượng lớn, đóng cửa trên biên | Dưới LPS gần nhất trong khung [TP1] | Có xác nhận, dễ mua đỉnh ngắn hạn, thường khó đạt 3:1 |
| BUY-3 | LPS/BU | Lùi về biên vừa vượt, nến hẹp, khối lượng thấp | Dưới đáy nhịp lùi | Đáng tin nhất theo nguồn, có khi giá không lùi lại |

[TP5] xếp LPS ở Phase D làm điểm mua thứ hai, còn [TP7] xếp cú phá khung. File này theo [TP7].

### 11.4 Quy tắc thoát [TP8]

| ID | Khi nào | Hành động |
| --- | --- | --- |
| SELL-1 | Phase A–B của phân phối, giá ở biên trên | Bán từng phần, không cố bán đúng đỉnh |
| SELL-2 | Phase C, giá rơi lại khung sau UTAD | Thoát toàn bộ |
| SELL-3 | Phase D, LPSY sau khi thủng Ice | Cơ hội thoát cuối |
| STOP | Giá chạm điểm sai đã đặt | Thoát, không dời điểm sai ra xa |

### 11.5 Khi nào không giao dịch

- Phase A hoặc B, hoặc giá nằm giữa khung.
- Thị trường chung ở giai đoạn giảm (với lệnh mua).
- Lời/rủi ro dưới 3.
- Chưa xác định được điểm sai.
- Thanh khoản quá thấp khiến khối lượng không đáng tin.

### 11.6 Tính khối lượng lệnh [BS]

```
so_tien_rui_ro = von * ty_le_rui_ro            # ví dụ 1%
rui_ro_moi_cp  = gia_mua - gia_dung_lo
khoi_luong     = floor(so_tien_rui_ro / rui_ro_moi_cp / 100) * 100
loi_tren_rui_ro = (muc_tieu - gia_mua) / rui_ro_moi_cp
```

Ví dụ giả định: khung 20,0–24,0 nghìn đồng, Spring 19,2, mục tiêu 28,0, vốn 200 triệu đồng, rủi ro 1% (2 triệu đồng). Chưa tính phí, thuế.

| Điểm mua | Giá mua | Dừng lỗ | Rủi ro/cp | Khối lượng | Lời/rủi ro | Đạt 3:1 |
| --- | --- | --- | --- | --- | --- | --- |
| BUY-1 | 20,4 | 18,9 | 1,5 | 1.300 | 5,1 | Có |
| BUY-2 | 24,6 | 22,8 | 1,8 | 1.100 | 1,9 | Không |
| BUY-3 | 24,2 | 23,0 | 1,2 | 1.600 | 3,2 | Có |

## 12. Ràng buộc của thị trường Việt Nam

Cập nhật đến 24/12/2026. Cần kiểm tra lại trước khi dùng.

- Cổ phiếu mua ngày T về tài khoản vào chiều T+2. Không thể dừng lỗ ngay sau khi mua. (Nguồn: tài liệu HOSE 2/2026)
- Biên độ ngày: HOSE ±7%, UPCoM ±15%. Hai phiên sàn liên tiếp mất khoảng 13,5% trên HOSE và 27,8% trên UPCoM.
- Lỗ thực tế vì vậy có thể lớn hơn mức rủi ro đã tính ở mục 11.6.
- 299 mã HNX chuyển sang HOSE từ 28/12/2026, áp dụng biên độ ±7%. (Nguồn: Tin nhanh chứng khoán)
- Chưa được bán khống cổ phiếu trên thị trường cơ sở, theo thông tin đến 7/2026. Với cổ phiếu, UTAD và LPSY là tín hiệu thoát hàng, không phải lệnh mở vị thế bán.
- Giao dịch thỏa thuận, phiên cơ cấu quỹ và ngày đáo hạn phái sinh có thể làm lệch khối lượng. [BS]

## 13. Mẫu đầu ra khi phân tích một mã [BS]

```
Mã / khung thời gian / ngày dữ liệu:
Thị trường chung (VN-Index):
Bối cảnh trước khung: tăng | giảm
Biên trên / biên dưới (kẻ qua sự kiện nào):
Sự kiện đã nhận ra (tên, ngày, giá, khối lượng so với TB20):
Phase đang nghiêng về: A | B | C | D | E | chưa xác định
Điểm gom/xả (mục 10):
Sức mạnh tương đối so với VN-Index:
Kịch bản chính: điều kiện xác nhận, mức giá làm kịch bản sai
Kịch bản phụ: điều kiện xác nhận, mức giá làm kịch bản sai
Điểm hành động gần nhất (BUY-x / SELL-x / chờ):
Lời/rủi ro (nếu có điểm hành động):
Điều chưa biết hoặc dữ liệu còn thiếu:
```

### Lỗi thường gặp cần tránh

1. Gọi mọi cú thủng đáy là Spring khi chưa có nhịp thử.
2. Gắn nhãn phase sau khi giá đã chạy, rồi coi đó là bằng chứng phương pháp đúng.
3. Bắt buộc phải tìm đủ mọi sự kiện. Spring, UTAD, SC và BC đều có thể vắng mặt.
4. Coi quá bán là tín hiệu mua.
5. Nhầm bốn giai đoạn chu kỳ với năm phase của khung.
6. Coi Phase C hoặc D là bảo đảm tăng giá.

## 14. Giới hạn và nguồn

**Giới hạn**

- Phase chỉ rõ khi cấu trúc đã xong. Hai người có thể gắn nhãn khác nhau.
- Các nguồn không cung cấp thống kê tỷ lệ thắng hay kết quả kiểm định.
- Mã ví dụ do tác giả nguồn chọn sau khi giá đã chạy. Chỉ dùng để minh họa hình dạng.
- Wyckoff hỗ trợ chọn thời điểm, không thay phân tích cơ bản.

**Nguồn**

- [TP1] Phương pháp Wyckoff: https://techprofit.vn/phuong-phap-Wyckoff-dong-tien-thong-minh/1767167360736
- [TP2] Chu kỳ thị trường: https://techprofit.vn/chu-ky-thi-truong-wyckoff/1767169497891
- [TP3] Ba quy luật: https://techprofit.vn/3-quy-luat-Wyckoff/1767285996006
- [TP4] Thuyết đấu giá: https://techprofit.vn/thuyet-dau-gia-chung-khoan/1767372262510
- [TP5] Mô hình tích lũy: https://techprofit.vn/mo-hinh-tich-luy-Wyckoff/1767373277224
- [TP6] Bảy mẫu tích lũy: https://techprofit.vn/7-mau-hinh-tich-luy-Wyckoff/1767694459381
- [TP7] Tái tích lũy: https://techprofit.vn/cau-truc-tai-tich-luy-Wyckoff-tim-diem-mua-bung-no/1767784906837
- [TP8] Giai đoạn phân phối: https://techprofit.vn/giai-doan-phan-phoi-Wyckoff/1768128614429
- [TP9] Bảy mẫu phân phối: https://techprofit.vn/7-mau-hinh-phan-phoi-Wyckoff/1768138086508
- [TP10] Tái phân phối: https://techprofit.vn/tai-phan-phoi-Wyckoff/1768631691047
- [TP11] Volume Profile: https://techprofit.vn/Volume-Profile-la-gi/1768985983906
- [SC] StockCharts, The Wyckoff Method: A Tutorial: https://chartschool.stockcharts.com/table-of-contents/market-analysis/wyckoff-analysis-articles/the-wyckoff-method-a-tutorial
- HOSE 2/2026: https://static2.vietstock.vn/vietstock/2026/4/16/htgd_quy_dinh_can_biet_khi_gdck_tren_hose_t2_2026.pdf
- Biên độ UPCoM: https://www.dsc.com.vn/kien-thuc/bien-do-giao-dich-san-chung-khoan-hose-hnx-upcom
- Chuyển sàn HNX: https://www.tinnhanhchungkhoan.vn/chuyen-co-phieu-hnx-sang-hose-ap-dung-ngay-bien-do-7-ke-thua-nguyen-trang-danh-sach-cat-margin-post402928.html
- Bán khống: https://hocdautu.vn/bai-viet/price-action-chung-khoan-viet-nam
