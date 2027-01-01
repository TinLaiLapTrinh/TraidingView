---
name: doc-ma-nguon
description: Bản đồ và cách đọc toàn bộ mã nguồn StockBoard (Flask, JS, RRG, DNSE, VPS, VNDirect, TradingView). Dùng khi cần hiểu hoặc giải thích dự án, tìm file/hàm lo một việc, lần theo luồng dữ liệu, đọc hết code, hoặc trước khi sửa việc chạm nhiều module.
---

# Đọc mã nguồn StockBoard

Mục tiêu: hiểu đúng phần code liên quan **trước khi** trả lời hoặc sửa. Bản đồ ở đây chỉ đường; kết luận phải dựa trên code vừa đọc.

## Bước 1: chọn phạm vi

- **Câu hỏi hoặc sửa một việc cụ thể**: xem bảng "Theo việc" bên dưới, đọc đúng các file đó.
- **Hiểu tổng thể**: đọc [references/luong-du-lieu.md](references/luong-du-lieu.md), rồi bản đồ backend và frontend.
- **Đọc toàn bộ code**: làm theo "Đọc hết" ở cuối.

Tài liệu đi kèm, mở khi cần:

- [references/backend.md](references/backend.md): từng file Python, hàm chính, bảng DB, endpoint, CLI, test.
- [references/frontend.md](references/frontend.md): từng trang, file JS, chỉ báo, biến toàn cục.
- [references/luong-du-lieu.md](references/luong-du-lieu.md): dữ liệu đi từ nguồn tới màn hình; chỗ README cũ hơn code.

## Bước 2: kiểm tra bản đồ còn mới không

```bash
git ls-files -co --exclude-standard app migrations tests docs ichimoku_forecast run.py   # gồm cả file chưa commit
```

File có trong danh sách mà bản đồ không nhắc là file mới: đọc nó, rồi bổ sung vào `references/`. Sửa code làm đổi tên hàm, thêm file hay đổi luồng dữ liệu thì sửa bản đồ trong cùng lượt đó.

## Bước 3: đọc

- Đọc docstring/chú thích đầu file trước: hầu hết file tự giải thích giao thức, đơn vị và lý do thiết kế ở đó.
- File trên 500 dòng (`mo_phong_backtest.py`, `chart-indicators.js`, `rrg.js`, `dnse.py`, `style.css`, `rrg.py`, `chart-cell.js`, `chart-drawings.js`, `ichimoku-forecast.js`): tìm hàm bằng Grep rồi đọc đoạn cần; đọc hết thì chia đoạn khoảng 400 dòng.
- Không `cat` nhiều file lớn trong một lệnh: kết quả dài bị cắt mà dễ không nhận ra. Thấy báo bị cắt thì đọc lại phần thiếu.
- Lấy dàn ý của file lớn:
  - Python: Grep `^\s*(async )?def |^class `
  - JS: Grep `^\s*(async )?function |^\s*class |^\s*const [A-Z_]+ =`

## Theo việc

| Việc | Đọc |
|---|---|
| Bảng giá Việt Nam (bảng điện) | `services/board.py`, `services/ssi.py`, `board_rows` trong `services/vps.py`, `routes/api.py` (`board*`), `js/board.js`, `js/board-core.js`, `css/board.css`, `tests/test_board.py` |
| Bảng giá quốc tế, tìm mã | `services/home.py` (`price_board`, `board_page`: Việt Nam), `services/tradingview.py` (thị trường khác, `_vn_moved`), `routes/api.py` (`screener`, `search`), `js/screener.js`, `js/common.js` |
| Biểu đồ nến, lịch sử giá | `services/history.py`, `routes/api.py` (`history`), `js/chart-cell.js` |
| Khung 4 giờ, Tuần, Tháng | `js/chart-cell.js` (`GROUPED`, `setCandles`, `mergeBars`), `TA.group` và `TA.periodStart` trong `js/indicators/core.js` |
| Thanh công cụ vẽ | `js/chart-drawings.js`, `#draw-bar` trong `symbol.html`, `.draw-*` trong `style.css`, `tests/js/drawings.test.js` |
| Tab biểu đồ: thêm, sao chép, tách, nhúng, đóng, đổi tên, mở mã khác | `js/chart-tabs.js`, `show` trong `js/history-chart.js`, `open` trong `js/chart-cell.js`, `store` và `open` của `js/chart-indicators.js`, `js/chart-drawings.js`, `.ct-*` trong `style.css`, `tests/js/tabs.test.js` |
| Chia màn hình, kéo thả tab, cỡ ô | `js/chart-layout.js`, `js/history-chart.js` (`arrange`, `activate`), `.cell*`, `.snap`, `.split-bar` trong `style.css`, `tests/js/layout.test.js` |
| Đổi mã tại chỗ, tìm mã trên biểu đồ | `js/history-chart.js` (`searchBox`, `openSymbol`, `popstate`), `go` trong `js/chart-tabs.js`, `js/chart-cell.js` (`setSymbol`, `loadSymbol`), `js/symbol.js` (`symbolchange`), ô tìm trong `js/common.js` |
| Toàn màn hình | cuối `js/history-chart.js` (`setFull`), `.hist-card.full` trong `style.css`, `setFull` của `js/chart-indicators.js` |
| Giá hoặc nến realtime | `services/dnse.py`, `routes/api.py` (`stream`), `js/realtime.js`, `js/history-chart.js` (`syncBars`), `js/chart-cell.js` (`mergeBars`, `backfill`) |
| Nến giây | `services/dnse.py` (`TradeTape`, `trade_bars`, `_sync_tape`), `routes/api.py` (`_second_history`) |
| Chỉ báo (công thức) | `docs/cong-thuc-chi-bao-ky-thuat.md`, `js/indicators/core.js`, file chỉ báo, `tests/js/indicators.test.js` |
| Chỉ báo (vẽ, cài đặt, chú thích) | `js/chart-indicators.js`, `js/indicators/core.js` |
| Chỉ báo: vị trí, độ đậm, bản lưu | `js/chart-indicators.js` (`PLACES`, `WEIGHTS`, `readList`, `Instance.attach`) |
| Thanh công cụ (nút thả xuống, nút A), danh sách nhóm chỉ báo, bảng ⚙, bảng tương quan | `.chart-toolbar` trong `symbol.html`, `setDrop` và `syncToolbar` trong `js/history-chart.js`, `.tb-*` trong `style.css`; `js/indicators/groups.js` (khai báo), `js/chart-groups.js` (danh sách, ⚙, bảng), phần "Khối lượng và các nhóm chỉ báo" trong `js/chart-indicators.js`, `.study*`, `.set*` trong `style.css` |
| Ichimoku | `js/indicators/ichimoku.js` |
| Dự phóng Ichimoku trên web | `CONTEXT_CLAUDE_CODE.md`, phụ lục của `docs/cong-thuc-chi-bao-ky-thuat.md`, `docs/ly-thuyet-duong-gia-du-phong.md` (kịch bản giá), `docs/ly-thuyet-duong-gia-du-phong.md` (riêng đường giá), `js/indicators/ichimoku-forecast.js`, `drawShapes` trong `js/chart-indicators.js` |
| Backtest dự phóng | `ichimoku_forecast/mo_phong_backtest.py`, `tests/test_mo_phong_backtest.py` |
| Lỗi đã biết | cuối [references/luong-du-lieu.md](references/luong-du-lieu.md) |
| RRG | `services/rrg.py`, `services/vps.py`, `routes/api.py` (`rrg`, `rrg_stream`), `js/rrg.js` |
| Hàng hóa (trang `/hang-hoa`, mục Hàng hóa thanh bên phải) | `services/commodities.py`, `services/simplize.py`, `services/sjc.py`, `futures` và `recent_daily` trong `services/tradingview.py`, `routes/api.py` (`commodities`), `js/commodities.js`, `goodsHtml` trong `js/signal-panel.js`, `css/commodities.css`, `.cm-dot` trong `style.css`, `tests/test_commodities.py` |
| Nhóm ngành | `services/groups.py`, `routes/api.py` (`groups_list`, `_attach_groups`), `js/groups.js`, `SECTOR_COLORS` trong `js/rrg.js` |
| Bộ lọc | `services/filters.py`, `services/indicators.py`, `routes/api.py` (`filter_screen`), `js/filter.js`, `docs/ke-hoach-bo-loc-chi-bao.md` |
| Nạp dữ liệu vào kho | `cli.py`, `services/collector.py`, `services/store.py`, `models.py` |
| Chọn DB, migration | `app/__init__.py` (`resolve_database_uri`), `config.py`, `migrations/versions/`, `tests/test_db_config.py` |
| Thay hoặc thêm nguồn giá | `docs/ke-hoach-thay-nguon-gia.md`, `services/tradingview.py`, file của nguồn liên quan |
| Tin tức: trang `/tin-tuc`, mục Tin tức ở thanh bên phải trang biểu đồ | `services/news.py` (nguồn, bỏ trùng, gắn mã và nhóm), `news` trong `services/history.py` (tin VNDirect), `routes/api.py` (`news_board`, `news_symbol`), `js/news-core.js`, `js/news.js`, `js/news-panel.js`, nhánh `news` của `render` trong `js/stock-panel.js`, `.nw-*`, `.sp-news*` trong `style.css`, `tests/test_news.py`, `tests/js/news.test.js`; khảo sát nguồn ban đầu: `docs/ke-hoach-tin-tuc-vietstock.md` |

Đường dẫn rút gọn: `services/`, `routes/`, `cli.py`, `models.py`, `config.py` nằm trong `app/`; `js/` là `app/static/js/`.

## Đọc hết

Đọc theo thứ tự này, mỗi dòng một lượt. Các file trong một lượt đọc song song bằng Read, mỗi file một lệnh gọi.

1. Khung: `run.py`, `app/__init__.py`, `app/config.py`, `app/models.py`, `app/cli.py`
2. API và trang: `app/routes/api.py`, `app/routes/pages.py`
3. Nguồn REST và kho: `tradingview.py`, `history.py`, `cache.py`, `store.py`, `collector.py`
4. Lọc và nhóm: `filters.py`, `indicators.py`, `groups.py`
5. Realtime: `dnse.py` (3 đoạn), `vps.py`
6. RRG: `rrg.py` (2 đoạn)
7. JS nền: `common.js`, `realtime.js`, `screener.js`, `symbol.js`, `filter.js`, `groups.js`, và `app/templates/*.html`
8. Biểu đồ: `history-chart.js`, `chart-tabs.js`, `chart-layout.js`, `chart-cell.js` (2 đoạn), `chart-indicators.js` (5 đoạn), `chart-drawings.js` (3 đoạn)
9. Chỉ báo: `indicators/core.js` và 14 file chỉ báo; `ichimoku.js` trước `ichimoku-forecast.js`
10. Trang RRG: `rrg.js` (3 đoạn)
11. Test: `tests/*.py`, `tests/js/*.test.js`
12. Dự phóng Ichimoku: `CONTEXT_CLAUDE_CODE.md`, `ichimoku_forecast/mo_phong_backtest.py` (5 đoạn; từ `TEMPLATE` trở đi là trang HTML)
13. Còn lại: `migrations/versions/*.py`, `docs/*.md`, `app/static/css/style.css`

Bỏ qua `app/static/vendor/`, `.env`, `.venv/`, `instance/`, `ichimoku_forecast/ket_qua/`.

## Khi trả lời

- Dẫn chứng bằng liên kết tới file và dòng vừa đọc.
- Phân biệt điều đã thấy trong code với điều suy ra. Phần nào chưa đọc thì nói là chưa đọc.
- Thấy code lệch README/docs thì nêu ra, không tự sửa tài liệu khi chưa được yêu cầu.
