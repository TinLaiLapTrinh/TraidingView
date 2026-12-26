"""Nơi duy nhất hiện thông báo của hệ điều hành từ server (Windows toast), dùng cho trang Tín hiệu.

Người dùng chọn ngày 25/12/2026: báo thẳng về máy thay vì nhờ trình duyệt, để không cần mở tab StockBoard. App chạy trên chính
máy người dùng (127.0.0.1), nên server tự hiện thông báo Windows được.

Cách làm: chạy một tiến trình PowerShell 5.1 (có sẵn trên Windows 10/11) gọi API WinRT ToastNotificationManager, không thêm thư
viện Python. Thông báo đứng tên "Windows PowerShell" (APP_ID là mã ứng dụng có sẵn của PowerShell, không cần đăng ký). Bấm vào
thông báo mở trang Tín hiệu trên trình duyệt mặc định (activationType="protocol").

Không gọi gì khi tạo đối tượng. Test không bật: signals.start (chỉ run.py gọi) mới gắn notifier vào SignalService.
"""

import base64
import logging
import os
import subprocess
import threading
from xml.sax.saxutils import escape

log = logging.getLogger(__name__)

APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"
POWERSHELL = "powershell.exe"
RUN_TIMEOUT = 30  # giây: PowerShell khởi động ~1 giây; quá chừng này coi như lỗi
TAG_MAX = 16  # Windows 10 bản cũ giới hạn tag 16 ký tự
CREATE_NO_WINDOW = 0x08000000  # không bật cửa sổ console khi server chạy nền


def available():
    return os.name == "nt"


def toast_xml(title, body="", launch=None):
    """XML của một thông báo (mẫu ToastGeneric: một dòng tiêu đề đậm, một dòng nội dung)."""
    attr = f' activationType="protocol" launch="{escape(launch, {chr(34): "&quot;"})}"' if launch else ""
    lines = f"<text>{escape(title)}</text>" + (f"<text>{escape(body)}</text>" if body else "")
    return f'<toast{attr}><visual><binding template="ToastGeneric">{lines}</binding></visual></toast>'


def script(messages, launch=None):
    """Lệnh PowerShell hiện lần lượt các thông báo. Mỗi XML được mã hóa base64 (UTF-8) nên chữ có dấu, dấu nháy trong tên
    công ty hay ghi chú không phá được câu lệnh."""
    out = [
        "$ErrorActionPreference = 'Stop'",
        "$ProgressPreference = 'SilentlyContinue'",  # lần đầu PowerShell in tiến trình nạp module ra stderr, lẫn vào log lỗi
        # lỗi ghi thẳng ra stderr dạng chữ (luồng lỗi của PowerShell bị đổi sang CLIXML khi chạy -EncodedCommand)
        "trap { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }",
        "$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]",
        "$null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]",
        f"$n = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{APP_ID}')",
    ]
    for m in messages:
        xml = base64.b64encode(toast_xml(m["title"], m.get("body", ""), launch).encode("utf-8")).decode("ascii")
        tag = "".join(ch for ch in str(m.get("tag") or "") if ch.isalnum() or ch == "-")[:TAG_MAX]
        out.append("$d = New-Object Windows.Data.Xml.Dom.XmlDocument")
        out.append(f"$d.LoadXml([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{xml}')))")
        out.append("$t = [Windows.UI.Notifications.ToastNotification]::new($d)")
        if tag:
            out.append(f"$t.Tag = '{tag}'; $t.Group = 'stockboard'")  # cùng tag thì thông báo mới thay thông báo cũ
        out.append("$n.Show($t)")
    return "\n".join(out)


class WindowsToast:
    """notifier của SignalService: show() trả về ngay, PowerShell chạy ở luồng nền; lỗi chỉ ghi log."""

    def __init__(self, launch=None):
        self.launch = launch

    def available(self):
        return available()

    def show(self, messages):
        if not messages or not available():
            return None
        encoded = base64.b64encode(script(messages, self.launch).encode("utf-16-le")).decode("ascii")
        thread = threading.Thread(target=self._run, args=(encoded,), name="os-notify", daemon=True)
        thread.start()
        return thread

    def _run(self, encoded):
        cmd = [POWERSHELL, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
        try:
            res = subprocess.run(cmd, capture_output=True, timeout=RUN_TIMEOUT, creationflags=CREATE_NO_WINDOW)
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("Thông báo Windows: không chạy được PowerShell: %s", exc)
            return
        if res.returncode != 0:
            err = res.stderr.decode("utf-8", "replace").strip().splitlines()
            log.warning("Thông báo Windows lỗi (mã %s): %s", res.returncode, err[0] if err else "")
