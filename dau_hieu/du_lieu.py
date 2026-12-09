"""Đọc ảnh chụp VCI (repo vn-stock-snapshots) và dựng chuỗi số theo quý.

Quy ước:
- Kỳ viết "2026Q3". Đơn vị lưu nội bộ: đồng (như VCI); hàm hiển thị đổi sang tỷ.
- Kết quả kinh doanh và lưu chuyển tiền đi qua bộ kiểm "số riêng quý hay lũy kế" (vci_client.loai_so_lieu).
- Thuyết minh (NOTE) trộn số dư và số phát sinh; số phát sinh được kiểm riêng từng trường (kiem_luy_ke_truong).
- Thuyết minh nợ vay (noc65..noc98) bằng 0 ở một quý mà tổng noc65/noc93 cũng bằng 0 nghĩa là
  "kỳ này không có thuyết minh", không phải "không có nợ" (HPG, MSN chỉ có Q2, Q4).
"""
from __future__ import annotations

import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

SECTIONS = ["BALANCE_SHEET", "INCOME_STATEMENT", "CASH_FLOW", "NOTE"]
TY = 1e9


def ky(y: int, q: int) -> str:
    return f"{y}Q{q}"


def tach_ky(p: str) -> tuple[int, int]:
    return int(p[:4]), int(p[-1])


def lui(p: str, n: int) -> str:
    y, q = tach_ky(p)
    i = y * 4 + (q - 1) - n
    return ky(i // 4, i % 4 + 1)


# ---------------------------------------------------------------- ảnh chụp
def doc_index(root: str, sym: str) -> list[dict]:
    path = os.path.join(root, sym, "index.jsonl")
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def chon_anh_chup(root: str, sym: str, den_ngay: str | None = None) -> dict:
    """Bản ảnh chụp mà nhà đầu tư thấy vào ngày `den_ngay` (YYYY-MM-DD, giờ VN): lần lấy cuối cùng
    có ngày lấy <= den_ngay; nếu lần đó không đổi nội dung thì dùng file nó trỏ tới (same_as)."""
    idx = doc_index(root, sym)
    hop = [e for e in idx if den_ngay is None or e["fetched_at"][:10] <= den_ngay]
    if not hop:
        raise LookupError(f"{sym}: không có ảnh chụp nào đến ngày {den_ngay}")
    e = hop[-1]
    fn = e.get("file") or e.get("same_as")
    with gzip.open(os.path.join(root, sym, fn)) as f:
        doc = json.load(f)
    doc["_index_entry"] = e
    return doc


# ---------------------------------------------------------------- bộ số
class BoSo:
    """Số của một mã từ một ảnh chụp. get(truong, ky) trả số riêng quý (dòng chảy) hoặc số dư cuối quý."""

    NO_VAY_NOTE = [f"noc{i}" for i in range(65, 99)]

    def __init__(self, doc: dict):
        self.doc = doc
        self.sym = doc["symbol"]
        self.data_version = doc["data_version"]
        self.fetched_at = doc["fetched_at"]
        raw = doc["raw"]
        self.labels = {}
        for items in (raw.get("METRICS") or {}).values():
            for it in items:
                if it.get("field"):
                    self.labels.setdefault(it["field"], it.get("titleVi") or "")
        self.profile = raw.get("PROFILE") or {}
        self.loai_so = {}
        self.q: dict[str, dict[str, dict]] = {}  # section -> kỳ -> {field: value}
        self.y: dict[str, dict[int, dict]] = {}
        for sec in SECTIONS:
            rows = [r for r in raw[sec].get("quarters") or [] if 1 <= int(r.get("lengthReport") or 0) <= 4]
            years = raw[sec].get("years") or []
            self.y[sec] = {int(r["yearReport"]): r for r in years}
            if sec in ("INCOME_STATEMENT", "CASH_FLOW"):
                rows, self.loai_so[sec] = self._rieng_quy(rows, years)
            else:
                self.loai_so[sec] = "so_du" if sec == "BALANCE_SHEET" else "tron"
            self.q[sec] = {ky(int(r["yearReport"]), int(r["lengthReport"])): r for r in rows}
        self.ky_list = sorted(set().union(*[set(v) for v in self.q.values()]), key=tach_ky)
        self.periods = {p["report_period"]: p for p in doc.get("periods") or []}

    @staticmethod
    def _rieng_quy(rows, years):
        import pandas as pd
        from vci_client import loai_so_lieu
        if not rows:
            return rows, "chua_xac_nhan"
        loai, df = loai_so_lieu(pd.DataFrame(rows), pd.DataFrame(years))
        out = []
        for r in df.to_dict("records"):
            out.append({k: (None if isinstance(v, float) and v != v else v) for k, v in r.items()})
        return out, loai

    def _sec(self, field: str) -> str:
        """bs* bảng cân đối, is* kết quả kinh doanh, cf* lưu chuyển tiền, no* thuyết minh (noc DN, nob NH, nos CTCK).
        Riêng nos*: VCI để một số trường trong bảng cân đối; tìm trong NOTE trước, không có thì bảng cân đối."""
        pre = field[:2]
        if pre == "no":
            if field.startswith("nos") and not any(field in r for r in self.q.get("NOTE", {}).values()):
                return "BALANCE_SHEET"
            return "NOTE"
        return {"bs": "BALANCE_SHEET", "is": "INCOME_STATEMENT", "cf": "CASH_FLOW"}[pre]

    def raw(self, field: str, p: str):
        row = self.q[self._sec(field)].get(p)
        if row is None:
            return None
        v = row.get(field)
        return float(v) if isinstance(v, (int, float)) else None

    def get(self, field: str, p: str):
        v = self.raw(field, p)
        if v is None:
            return None
        if field in self.NO_VAY_NOTE and not self.co_thuyet_minh_no_vay(p):
            return None  # thiếu thuyết minh kỳ này, không phải bằng 0
        return v

    def co_thuyet_minh_no_vay(self, p: str) -> bool:
        a, b = self.raw("noc65", p), self.raw("noc93", p)
        return bool((a or 0) != 0 or (b or 0) != 0)

    def ttm(self, field: str, p: str, dau: float = 1.0):
        """Tổng 4 quý đến kỳ p (số riêng quý). Thiếu một quý -> None."""
        vs = [self.get(field, lui(p, i)) for i in range(4)]
        if any(v is None for v in vs):
            return None
        return dau * sum(vs)

    def nhan(self, field: str) -> str:
        return self.labels.get(field, "?")

    def cong_bo_vci(self, p: str):
        d = (self.periods.get(p) or {}).get("public_date_vci") or {}
        vals = sorted({str(v)[:10] for v in d.values() if v})
        return vals[-1] if vals else None


# ---------------------------------------------------------------- thuyết minh lũy kế
def kiem_luy_ke_truong(bs: BoSo, field: str, so_nam: int = 2, tol: float = 0.03) -> str:
    """Một trường dòng chảy trong NOTE là số riêng quý hay lũy kế từ đầu năm?
    So với số cả năm: tổng 4 quý khớp -> 'rieng_quy'; quý 4 khớp (và khác tổng) -> 'luy_ke';
    còn lại -> 'chua_xac_nhan'. Xét `so_nam` năm đủ 4 quý gần nhất có số."""
    sec = bs._sec(field)
    ket = []
    for y in sorted(bs.y[sec], reverse=True):
        nam = bs.y[sec][y].get(field)
        qs = [bs.raw(field, ky(y, q)) for q in (1, 2, 3, 4)]
        if not isinstance(nam, (int, float)) or abs(nam) < 1 or any(v is None for v in qs):
            continue
        tong = abs(sum(qs) - nam) <= tol * abs(nam)
        q4 = abs(qs[3] - nam) <= tol * abs(nam) and abs(sum(qs) - nam) > tol * abs(nam)
        ket.append("rieng_quy" if tong else "luy_ke" if q4 else "khong_ro")
        if len(ket) == so_nam:
            break
    if ket and all(k == "rieng_quy" for k in ket):
        return "rieng_quy"
    if ket and all(k == "luy_ke" for k in ket):
        return "luy_ke"
    return "chua_xac_nhan"


def phat_sinh_cua_so(bs: BoSo, field: str, p_dau: str, p_cuoi: str):
    """Số phát sinh của trường lũy kế từ đầu năm trong cửa sổ (p_dau, p_cuoi] (không gồm quý p_dau).
    Cùng năm: YTD(cuối) − YTD(đầu). Vắt qua năm: (cả năm trước − YTD(đầu)) + YTD(cuối).
    Trả (giá trị, cách tính) hoặc (None, lý do)."""
    yd, qd = tach_ky(p_dau)
    yc, qc = tach_ky(p_cuoi)
    vd, vc = bs.raw(field, p_dau), bs.raw(field, p_cuoi)
    if vd is None or vc is None:
        return None, "thiếu số"
    if yd == yc:
        return vc - vd, f"YTD {p_cuoi} − YTD {p_dau}"
    if yc == yd + 1:
        nam = bs.y[bs._sec(field)].get(yd, {}).get(field)
        v4 = bs.raw(field, ky(yd, 4))
        base = nam if isinstance(nam, (int, float)) else v4
        if base is None:
            return None, "thiếu số cả năm"
        return (base - vd) + vc, f"(cả năm {yd} − YTD {p_dau}) + YTD {p_cuoi}"
    return None, "cửa sổ quá 1 năm"
