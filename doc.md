# Chạy StockBoard trên VS Code: hướng dẫn cho người mới

Làm lần lượt từ trên xuống. Hướng dẫn viết cho **Windows**. Lần đầu mất khoảng 15 phút cài đặt, cộng 15–20 phút để máy tự tải dữ liệu.

| Bước | Việc | Làm khi nào |
|---|---|---|
| [1](#1-cài-phần-mềm) | Cài Python, VS Code, Git | Một lần |
| [2](#2-lấy-mã-nguồn-và-mở-thư-mục) | Lấy mã nguồn, mở thư mục trong VS Code | Một lần |
| [3](#3-mở-terminal-cửa-sổ-gõ-lệnh) | Mở Terminal để gõ lệnh | Mỗi lần làm việc |
| [4](#4-tạo-và-vào-môi-trường-ảo-venv) | Tạo và vào môi trường ảo `.venv` | Tạo một lần, vào mỗi lần |
| [5](#5-cài-thư-viện) | Cài thư viện | Một lần (và khi `requirements.txt` đổi) |
| [6](#6-tạo-file-cấu-hình-env) | Tạo file cấu hình `.env` | Một lần |
| [7](#7-tạo-bảng-và-nạp-dữ-liệu) | Tạo bảng, nạp dữ liệu | Một lần |
| [8](#8-chạy-dự-án) | Chạy dự án | Mỗi lần làm việc |

---

## 1. Cài phần mềm

| Phần mềm | Tải ở đâu | Ghi chú |
|---|---|---|
| **Python 3.14** | [python.org/downloads](https://www.python.org/downloads/) | Dự án đang chạy trên bản 3.14 |
| **VS Code** | [code.visualstudio.com](https://code.visualstudio.com/) | Trình soạn code |
| **Git** | [git-scm.com](https://git-scm.com/download/win) | Để tải mã nguồn |
| Extension **Python** (của Microsoft) | Trong VS Code: bấm `Ctrl+Shift+X`, gõ `Python`, bấm **Install** | Tự cài kèm Python Debugger |
| *(Tùy chọn)* MySQL 8 | [dev.mysql.com/downloads](https://dev.mysql.com/downloads/installer/) | Chỉ cần nếu không muốn dùng SQLite |
| *(Tùy chọn)* Node.js 18+ | [nodejs.org](https://nodejs.org/) | Chỉ để chạy test JavaScript |

> [!IMPORTANT]
> Màn hình đầu tiên của bộ cài Python có ô **"Add python.exe to PATH"**. **Phải tích ô này** rồi mới bấm Install Now. Quên tích thì lệnh `python` sẽ không chạy được.

Kiểm tra đã cài xong: mở Terminal (xem [bước 3](#3-mở-terminal-cửa-sổ-gõ-lệnh)) rồi gõ hai lệnh sau. Mỗi lệnh in ra một số phiên bản là được.

```cmd
python --version
git --version
```

---

## 2. Lấy mã nguồn và mở thư mục

**Nếu chưa có mã nguồn:** mở Terminal ở nơi muốn lưu (ví dụ `C:\Users\<tên bạn>`) rồi gõ:

```cmd
git clone https://github.com/TinLaiLapTrinh/TraidingView.git TradingView
```

**Mở thư mục trong VS Code:**

1. Menu **File → Open Folder…** (phím tắt `Ctrl+K` rồi `Ctrl+O`).
2. Chọn thư mục **TradingView**, bấm **Select Folder**.
3. VS Code hỏi *"Do you trust the authors…?"*: bấm **Yes, I trust the authors**.

> [!TIP]
> Mở đúng thư mục thì cột **Explorer** bên trái hiện ngay `app`, `run.py`, `requirements.txt`. Nếu chỉ thấy một thư mục `TradingView` lồng bên trong, bạn đang mở thư mục cha: mở lại và chọn thư mục bên trong.

![Hình minh họa bố cục VS Code](docs/images/vscode-bo-cuc.svg)

*Hình minh họa (vẽ lại, không phải ảnh chụp). Các số đỏ:*

| Số | Là gì |
|---|---|
| **1** | Thư mục dự án đang mở (File → Open Folder) |
| **2** | Menu **Terminal → New Terminal** để mở cửa sổ gõ lệnh |
| **3** | Khung Terminal, nơi gõ mọi lệnh trong hướng dẫn này |
| **4** | Nút **+** mở thêm terminal; mũi tên **˅** để chọn loại (Command Prompt / PowerShell) |
| **5** | Chữ **`(.venv)`**: đã vào môi trường ảo, dùng được thư viện của dự án |
| **6** | Python đang dùng. Phải ghi `'.venv'`; bấm vào đây để đổi |
| **7** | **Run and Debug** (`Ctrl+Shift+D`): chạy bằng nút F5, xem [mục 8](#chạy-bằng-nút-f5) |

---

## 3. Mở Terminal (cửa sổ gõ lệnh)

**Trong VS Code (nên dùng):** menu **Terminal → New Terminal**, hoặc bấm `` Ctrl+` `` (phím `` ` `` nằm ngay dưới phím `Esc`). Terminal mở sẵn ở thư mục dự án.

Hướng dẫn này dùng **Command Prompt (cmd)**, loại terminal ít gặp lỗi quyền nhất. Để VS Code luôn mở cmd:

1. Bấm `Ctrl+Shift+P`, gõ **`Terminal: Select Default Profile`**, Enter.
2. Chọn **Command Prompt**.
3. Đóng terminal cũ (biểu tượng thùng rác) rồi mở terminal mới.

**Ngoài VS Code (khi cần):**

- Mở thư mục `TradingView` trong File Explorer, bấm vào **thanh địa chỉ**, gõ `cmd` rồi Enter. Cmd sẽ mở sẵn ở đúng thư mục đó.
- Hoặc bấm `Win+R`, gõ `cmd`, Enter, rồi chuyển vào thư mục dự án:

  ```cmd
  cd /d C:\Users\<tên bạn>\TradingView
  ```

> [!IMPORTANT]
> Mọi lệnh bên dưới phải gõ khi terminal **đang đứng ở thư mục dự án**, tức dòng nhắc kết thúc bằng `...\TradingView>`.

---

## 4. Tạo và vào môi trường ảo `.venv`

`.venv` là một "hộp" riêng chứa Python và thư viện của dự án, để không lẫn với các dự án khác trên máy.

**Tạo (chỉ một lần):**

```cmd
python -m venv .venv
```

Nếu VS Code hỏi *"We noticed a new environment has been created… select it for the workspace folder?"*, bấm **Yes**.

**Vào `.venv` (mỗi lần mở terminal mới):**

| Loại terminal | Lệnh |
|---|---|
| Command Prompt (cmd) | `.venv\Scripts\activate` |
| PowerShell | `.venv\Scripts\Activate.ps1` |

Vào thành công thì đầu dòng nhắc có chữ **`(.venv)`**:

```text
(.venv) C:\Users\<tên bạn>\TradingView>
```

Thoát ra: gõ `deactivate`.

> [!TIP]
> **Để VS Code tự vào `.venv`, khỏi gõ lệnh trên:** bấm `Ctrl+Shift+P`, gõ **`Python: Select Interpreter`**, chọn dòng **`.\.venv\Scripts\python.exe`**. Từ đó mỗi terminal mới mở đều tự có `(.venv)`, và góc dưới bên phải hiện `('.venv': venv)` (số **6** trong hình).

> [!WARNING]
> PowerShell báo **"running scripts is disabled on this system"**: chuyển sang cmd như ở [bước 3](#3-mở-terminal-cửa-sổ-gõ-lệnh), hoặc chạy lệnh sau một lần rồi mở lại terminal:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```

---

## 5. Cài thư viện

Kiểm tra đầu dòng đã có `(.venv)`, rồi gõ:

```cmd
pip install -r requirements.txt
```

Nếu muốn chạy test, cài thêm `pytest`:

```cmd
pip install -r requirements-dev.txt
```

Kiểm tra: `pip list` có `Flask` trong danh sách là được.

> [!CAUTION]
> Cài khi **chưa** có `(.venv)` thì thư viện vào Python chung của máy, còn dự án vẫn báo thiếu thư viện. Vào `.venv` trước, rồi mới cài.

---

## 6. Tạo file cấu hình `.env`

Chép file mẫu thành `.env`:

```cmd
copy .env.example .env
```

Mở `.env` trong VS Code (bấm vào tên file ở cột Explorer) và chọn loại database:

| Muốn dùng | Sửa trong `.env` |
|---|---|
| **SQLite**: dễ nhất, không cài thêm gì | `DB_BACKEND=sqlite` |
| **MySQL** | `DB_BACKEND=mysql` và `DATABASE_URL=mysql+pymysql://root:MẬT_KHẨU@localhost:3306/stockboard` |

Nếu dùng MySQL, phải tạo database trước, trong MySQL Workbench hoặc MySQL Command Line:

```sql
CREATE DATABASE stockboard CHARACTER SET utf8mb4;
```

Các khóa sau **không bắt buộc**. Để trống thì tính năng đó tắt, app vẫn chạy:

| Khóa | Dùng cho | Lấy ở đâu |
|---|---|---|
| `DNSE_API_KEY`, `DNSE_API_SECRET` | Giá realtime HOSE/HNX/UPCOM | developers.dnse.com.vn |
| `NVIDIA_API_KEY`, `GEMINI_API_KEY` | Trợ lý AI trên trang biểu đồ | build.nvidia.com, aistudio.google.com |

> [!CAUTION]
> `.env` chứa mật khẩu và khóa riêng: **không gửi cho ai, không đưa lên Git**. File này đã nằm trong `.gitignore`.

---

## 7. Tạo bảng và nạp dữ liệu

**Tạo bảng** trong database đã chọn (cũng chạy lại lệnh này mỗi khi kéo code mới về):

```cmd
flask --app run.py db upgrade
```

**Nạp dữ liệu** từ internet. Gõ lần lượt từng lệnh, chờ lệnh trước xong rồi mới gõ lệnh sau:

```cmd
flask --app run.py refresh-universe
flask --app run.py refresh-candles
flask --app run.py refresh-fundamentals
flask --app run.py refresh-groups
flask --app run.py refresh-sectors
```

| Lệnh | Tải gì | Thời gian |
|---|---|---|
| `refresh-universe` | Danh sách ~1.500 mã của 3 sàn | Vài giây |
| `refresh-candles` | Nến ngày của mọi mã | Lâu nhất, khoảng 10–15 phút |
| `refresh-fundamentals` | Chỉ số cơ bản, vốn hóa | Khoảng 5 phút |
| `refresh-groups` | Xếp mã vào nhóm ngành | Vài giây |
| `refresh-sectors` | Tính sẵn chỉ số của từng nhóm ngành | Khoảng 30 giây |

> [!TIP]
> **Không muốn gõ?** Bỏ qua phần nạp dữ liệu và chạy luôn [bước 8](#8-chạy-dự-án). Khoảng 30 giây sau khi mở, server tự nạp toàn bộ dữ liệu (terminal in các dòng `* Tự cập nhật: ...`). Trong lúc chờ, trang **Bảng giá** vẫn xem được; **Nhóm ngành**, **RRG**, **Bộ lọc** cần nạp xong mới có số liệu.

Kiểm tra dữ liệu đã vào chưa:

```cmd
flask --app run.py db-info
```

Lệnh này in ra database đang dùng (mật khẩu đã được che) và số dòng của từng bảng.

---

## 8. Chạy dự án

```cmd
python run.py
```

Chạy đúng thì terminal in ra như sau:

```text
 * DB: sqlite:///...\TradingView\instance\stockboard.db
 * Tự cập nhật dữ liệu: 15:30 mỗi ngày (giờ VN), lỡ giờ thì chạy bù khi mở server
 * Serving Flask app 'app'
 * Running on http://127.0.0.1:5000
Press CTRL+C to quit
```

Mở trình duyệt vào **http://127.0.0.1:5000**, hoặc giữ `Ctrl` rồi bấm vào đường link ngay trong terminal.

**Dừng server:** bấm vào terminal rồi nhấn `Ctrl+C`.

> [!NOTE]
> Server tự cập nhật dữ liệu mỗi ngày lúc **15:30** (sau giờ đóng cửa sàn). Khi chỉ muốn thử code mà không để server tự tải dữ liệu, thêm dòng `AUTO_UPDATE_AT=off` vào `.env`.

**Kết quả khi chạy thành công:**

| Bảng giá (`/`) | Nhóm ngành (`/nhom-nganh`) |
|---|---|
| ![Trang Bảng giá](docs/images/bang-gia.jpg) | ![Trang Nhóm ngành](docs/images/nhom-nganh.jpg) |

Bấm vào một mã (ví dụ FPT) để mở biểu đồ nến:

![Trang biểu đồ của mã FPT](docs/images/bieu-do.jpg)

### Chạy bằng nút F5

Có thể lưu sẵn cấu hình chạy để bấm **F5** thay vì gõ lệnh. Thư mục `.vscode/` nằm trong `.gitignore`, nên mỗi máy tự tạo các file dưới đây một lần.

**1. Tạo file `.vscode/launch.json`** (trong cột Explorer: chuột phải → New Folder `.vscode`, rồi New File `launch.json`) và dán:

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "StockBoard: chạy server",
      "type": "debugpy",
      "request": "launch",
      "program": "${workspaceFolder}/run.py",
      "cwd": "${workspaceFolder}",
      "console": "integratedTerminal"
    },
    {
      "name": "StockBoard: server thử (cổng 5050, không tự cập nhật)",
      "type": "debugpy",
      "request": "launch",
      "program": "${workspaceFolder}/run.py",
      "cwd": "${workspaceFolder}",
      "console": "integratedTerminal",
      "env": { "PORT": "5050", "AUTO_UPDATE_AT": "off", "VPS_ENABLED": "0" }
    },
    {
      "name": "Chạy test (pytest)",
      "type": "debugpy",
      "request": "launch",
      "module": "pytest",
      "args": ["-q"],
      "cwd": "${workspaceFolder}",
      "console": "integratedTerminal"
    }
  ]
}
```

**2. Tạo file `.vscode/settings.json`** để VS Code tự chọn `.venv` và mở cmd:

```json
{
  "python.defaultInterpreterPath": "${workspaceFolder}\\.venv\\Scripts\\python.exe",
  "python.terminal.activateEnvironment": true,
  "terminal.integrated.defaultProfile.windows": "Command Prompt"
}
```

**3. Dùng:** bấm `Ctrl+Shift+D` (số **7** trong hình), chọn cấu hình ở ô trên cùng, bấm **F5** để chạy và **Shift+F5** để dừng. Muốn dừng ở một dòng code để xem giá trị biến, bấm vào lề trái cạnh số dòng để đặt chấm đỏ (breakpoint).

---

## Mỗi lần làm việc

1. Mở VS Code: **File → Open Recent → TradingView**.
2. Bấm `` Ctrl+` `` mở terminal và kiểm tra có `(.venv)`. Chưa có thì gõ `.venv\Scripts\activate`.
3. Gõ `python run.py` (hoặc bấm F5), rồi mở http://127.0.0.1:5000.
4. Xong việc thì bấm `Ctrl+C` trong terminal.

## Lệnh hay dùng

| Việc | Lệnh |
|---|---|
| Chạy server | `python run.py` |
| Xem đang dùng database nào | `flask --app run.py db-info` |
| Lấy code mới về | `git pull` |
| Sau khi lấy code mới | `pip install -r requirements.txt` rồi `flask --app run.py db upgrade` |
| Tính lại biểu đồ nhóm ngành | `flask --app run.py refresh-sectors` |
| Chạy test Python | `pytest -q` |
| Chạy test JavaScript (cần Node) | `node --test tests/js/` |

## Lỗi thường gặp

| Thấy gì | Cách sửa |
|---|---|
| `'python' is not recognized…` | Cài lại Python và tích **Add python.exe to PATH**, hoặc gõ `py` thay cho `python` |
| `No module named 'flask'` hoặc `'flask' is not recognized…` | Chưa vào `.venv` ([bước 4](#4-tạo-và-vào-môi-trường-ảo-venv)) hoặc chưa cài thư viện ([bước 5](#5-cài-thư-viện)) |
| `running scripts is disabled on this system` | Dùng cmd, hoặc xem cảnh báo ở [bước 4](#4-tạo-và-vào-môi-trường-ảo-venv) |
| `* Không kết nối được DB ...` | Kiểm tra `DATABASE_URL` trong `.env`, MySQL đã bật và đã tạo database `stockboard`. Muốn nhanh thì đổi sang `DB_BACKEND=sqlite` |
| Trang Nhóm ngành, RRG, Bộ lọc trống | Chưa nạp dữ liệu ([bước 7](#7-tạo-bảng-và-nạp-dữ-liệu)) |
| Báo cổng 5000 đang bận | Một server khác đang chạy. Tắt nó đi, hoặc thêm `PORT=5050` vào `.env` rồi mở http://127.0.0.1:5050 |
| Biểu đồ nhóm ngành không có phiên mới | `flask --app run.py refresh-sectors` |
