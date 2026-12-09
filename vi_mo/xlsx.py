"""Đọc bảng tính .xlsx bằng thư viện chuẩn (zipfile + XML), để chạy trên Render không cần cài thêm gói.
Chỉ đọc giá trị đã lưu trong ô (số, chuỗi), không tính công thức."""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _cot(ref: str) -> int:
    s = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in s:
        n = n * 26 + ord(ch) - 64
    return n - 1


def doc(b: bytes) -> dict[str, list[list]]:
    """bytes .xlsx -> {tên sheet: danh sách hàng (list giá trị, None khi trống)}."""
    z = zipfile.ZipFile(io.BytesIO(b))
    chuoi = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            chuoi.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    dich = {r.get("Id"): r.get("Target") for r in rels}
    out = {}
    for sh in wb.find("m:sheets", NS):
        tgt = dich[sh.get(_REL)].lstrip("/")
        path = tgt if tgt.startswith("xl/") else "xl/" + tgt
        root = ET.fromstring(z.read(path))
        hang = []
        for row in root.iter("{%s}row" % NS["m"]):
            vals = {}
            for c in row.findall("m:c", NS):
                t, v = c.get("t"), c.find("m:v", NS)
                if t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
                elif v is None:
                    continue
                elif t == "s":
                    val = chuoi[int(v.text)]
                elif t in ("str", "e"):
                    val = v.text
                elif t == "b":
                    val = v.text == "1"
                else:
                    try:
                        val = float(v.text)
                    except (TypeError, ValueError):
                        val = v.text
                vals[_cot(c.get("r"))] = val
            if vals:
                r = [None] * (max(vals) + 1)
                for k, v in vals.items():
                    r[k] = v
                hang.append(r)
            else:
                hang.append([])
        out[sh.get("name")] = hang
    return out
