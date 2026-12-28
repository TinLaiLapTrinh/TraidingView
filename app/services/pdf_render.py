"""In trang HTML ra PDF bằng Chrome hoặc Edge chạy ẩn (headless): nơi duy nhất trong app gọi trình duyệt của máy.

Dùng cho nút "Xuất báo cáo doanh nghiệp" (services/company_report.py). Không thêm thư viện PDF (venv chỉ có Flask, SQLAlchemy,
requests...; quy tắc dự án: không thêm thư viện khi chưa hỏi), mà Chrome thì có sẵn trên máy người dùng (đo 27/12/2026:
C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe; Edge không cài). Khổ giấy lấy theo `@page` của trang (1280×720).

Mỗi lần in dùng một thư mục tạm riêng làm hồ sơ trình duyệt (--user-data-dir): không đụng Chrome người dùng đang mở, không
lưu cookie, và in xong thì xóa.
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

TIMEOUT = 90  # giây: lần đầu Chrome dựng hồ sơ mới mất 3–6 giây, báo cáo ~20 trang SVG in thêm vài giây
CANDIDATES = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
)
PATH_NAMES = ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge")
FLAGS = ("--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
         "--disable-sync", "--disable-background-networking", "--hide-scrollbars", "--no-pdf-header-footer",
         "--run-all-compositor-stages-before-draw")


class PdfError(Exception):
    """Không in được PDF (không có trình duyệt, trình duyệt lỗi hoặc quá giờ): route trả 503 kèm lời báo."""


def find_browser(configured=None, exists=os.path.isfile, which=shutil.which):
    """Đường dẫn trình duyệt: BROWSER_PATH (nếu đặt) -> chỗ cài mặc định của Windows -> PATH. Không có thì None."""
    if configured:
        return configured if exists(configured) else None
    for path in CANDIDATES:
        if path and exists(path):
            return path
    for name in PATH_NAMES:
        found = which(name)
        if found:
            return found
    return None


def html_to_pdf(html, browser=None, timeout=TIMEOUT, run=subprocess.run, find=find_browser):
    """Chuỗi HTML -> nội dung file PDF (bytes)."""
    exe = find(browser)
    if not exe:
        where = f"BROWSER_PATH={browser} không tồn tại" if browser else "không tìm thấy Chrome hoặc Edge trên máy"
        raise PdfError(f"Chưa in được PDF: {where}. Cài Chrome, hoặc đặt BROWSER_PATH trong .env là đường dẫn chrome.exe "
                       "hay msedge.exe; tạm thời tải bản HTML rồi in ra PDF bằng trình duyệt.")
    folder = tempfile.mkdtemp(prefix="stockboard-pdf-")
    try:
        src, out = os.path.join(folder, "report.html"), os.path.join(folder, "report.pdf")
        with open(src, "w", encoding="utf-8") as f:
            f.write(html)
        args = [exe, *FLAGS, f"--user-data-dir={os.path.join(folder, 'profile')}", f"--print-to-pdf={out}",
                Path(src).as_uri()]
        try:
            res = run(args, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise PdfError(f"Trình duyệt in PDF quá {timeout} giây, thử lại sau") from None
        except OSError as exc:
            raise PdfError(f"Không chạy được trình duyệt {exe}: {exc}") from None
        if not os.path.isfile(out) or os.path.getsize(out) == 0:
            raise PdfError(f"Trình duyệt không tạo được PDF (mã thoát {getattr(res, 'returncode', '?')})")
        with open(out, "rb") as f:
            return f.read()
    finally:
        # Chrome có thể giữ file hồ sơ thêm chốc lát sau khi thoát: xóa không được thì để Windows dọn thư mục tạm.
        shutil.rmtree(folder, ignore_errors=True)
