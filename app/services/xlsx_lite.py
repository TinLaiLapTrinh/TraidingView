"""Đọc, ghi file Excel (.xlsx) đơn giản bằng thư viện chuẩn: file .xlsx là một gói zip chứa XML.

Có file này vì trang Quản lý danh mục cần nhập, xuất Excel mà dự án không thêm thư viện (openpyxl) khi chưa hỏi. Chỉ làm phần đủ dùng:
chữ, số, dòng tiêu đề đậm và cố định, độ rộng cột. Không đọc công thức (lấy số Excel đã tính sẵn), định dạng, biểu đồ, file .xls cũ.
"""

import io
import re
import zipfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
MAX_UNZIPPED = 40 * 1024 * 1024  # byte: file nén nhỏ có thể bung ra rất lớn, quá mức này thì từ chối
MAX_ROWS, MAX_COLS = 20000, 200
_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")  # ký tự XML không cho phép: Excel sẽ báo file hỏng


def _letters(i):
    """0 -> A, 26 -> AA."""
    out = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        out = chr(65 + r) + out
    return out


def _index(ref):
    """'AB12' -> 27."""
    n = 0
    for ch in ref:
        if not ch.isalpha():
            break
        n = n * 26 + ord(ch.upper()) - 64
    return n - 1


def write(sheets):
    """bytes của file .xlsx. sheets: [(tên, [tiêu đề], [[ô, ...], ...])]; ô là số, chữ hoặc None (để trống)."""
    def cell(value, col, row, style):
        ref = f"{_letters(col)}{row}"
        if value is None or value == "":
            return ""
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return f'<c r="{ref}" s="{1 if float(value).is_integer() else 2}"><v>{value!r}</v></c>'
        text = escape(_BAD.sub("", str(value)))
        return f'<c r="{ref}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{text}</t></is></c>'

    def sheet(header, rows):
        widths = [min(45, max([len(str(h))] + [len(str(r[i])) for r in rows[:200] if i < len(r) and r[i] is not None]) + 3)
                  for i, h in enumerate(header)]
        cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths))
        body = "".join(f'<row r="{n}">{"".join(cell(v, i, n, 3 if n == 1 else 0) for i, v in enumerate(r))}</row>'
                       for n, r in enumerate([header, *rows], 1))
        return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{MAIN}"><sheetViews><sheetView workbookViewId="0">'
                f'<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                f'<cols>{cols}</cols><sheetData>{body}</sheetData></worksheet>')

    ids = range(1, len(sheets) + 1)
    files = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in ids)
            + "</Types>",
        "_rels/.rels": f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{MAIN}" xmlns:r="{REL}"><sheets>'
            + "".join(f'<sheet name="{escape(s[0], {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>' for i, s in zip(ids, sheets))
            + "</sheets></workbook>",
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{PKG}">'
            + "".join(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in ids)
            + f'<Relationship Id="rId{len(sheets) + 1}" Type="{REL}/styles" Target="styles.xml"/></Relationships>',
        # Kiểu ô: 0 thường, 1 số nguyên có ngăn nghìn, 2 số lẻ 2 chữ số, 3 tiêu đề đậm
        "xl/styles.xml": f'<styleSheet xmlns="{MAIN}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
            '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border/></borders>'
            '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="4"><xf/><xf numFmtId="3" applyNumberFormat="1"/>'
            '<xf numFmtId="4" applyNumberFormat="1"/><xf fontId="1" applyFont="1"/></cellXfs></styleSheet>',
    }
    for i, (_, header, rows) in zip(ids, sheets):
        files[f"xl/worksheets/sheet{i}.xml"] = sheet(header, rows)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text if text.startswith("<?xml") else '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + text)
    return buf.getvalue()


def read(data):
    """[(tên sheet, [[ô, ...], ...])]; ô là float, chữ hoặc None. Dòng trống vẫn giữ để số dòng khớp với Excel. File hỏng: ValueError."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise ValueError("File Excel quá lớn")
            names = set(z.namelist())
            shared = []
            if "xl/sharedStrings.xml" in names:
                shared = ["".join(t.text or "" for t in si.iter(f"{{{MAIN}}}t")) for si in _xml(z, "xl/sharedStrings.xml")]
            rels = {r.get("Id"): r.get("Target") for r in _xml(z, "xl/_rels/workbook.xml.rels")}
            out = []
            for s in _xml(z, "xl/workbook.xml").iter(f"{{{MAIN}}}sheet"):
                target = (rels.get(s.get(f"{{{REL}}}id")) or "").lstrip("/")
                path = target if target.startswith("xl/") else f"xl/{target}"
                if path in names:
                    out.append((s.get("name") or "", _rows(_xml(z, path), shared)))
            return out
    except (zipfile.BadZipFile, KeyError, IndexError, ET.ParseError, NotImplementedError, RuntimeError) as exc:
        raise ValueError("Không đọc được file Excel: cần file .xlsx, không đặt mật khẩu (file .xls cũ thì mở bằng Excel rồi lưu lại .xlsx)") from exc


def _xml(z, name):
    raw = z.read(name)
    if b"<!DOCTYPE" in raw[:2000] or b"<!ENTITY" in raw:  # file .xlsx thật không có: chặn XML lồng thực thể làm treo máy chủ
        raise ValueError("File Excel có nội dung lạ, không đọc")
    return ET.fromstring(raw)


def _rows(root, shared):
    rows = []
    for row in root.iter(f"{{{MAIN}}}row"):
        at = int(row.get("r") or len(rows) + 1)
        if at > MAX_ROWS:
            raise ValueError(f"File quá {MAX_ROWS:,} dòng".replace(",", "."))
        while len(rows) < at:
            rows.append([])
        cells = rows[at - 1]
        for c in row.iter(f"{{{MAIN}}}c"):
            i = _index(c.get("r")) if c.get("r") else len(cells)
            if not 0 <= i < MAX_COLS:
                continue
            while len(cells) <= i:
                cells.append(None)
            kind, v = c.get("t"), c.find(f"{{{MAIN}}}v")
            if kind == "inlineStr":
                cells[i] = "".join(t.text or "" for t in c.iter(f"{{{MAIN}}}t")) or None
            elif v is not None and v.text is not None:
                if kind == "s":
                    cells[i] = shared[int(v.text)] or None
                elif kind in ("str", "e", "b", "d"):
                    cells[i] = v.text
                else:
                    try:
                        cells[i] = float(v.text)
                    except ValueError:
                        cells[i] = v.text
    return rows
