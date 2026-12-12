"""Đối chiếu tay CIR ngân hàng: in số gốc VCI để tính lại CIR bằng tay (PR sửa CIR, 12-12-2026). Chỉ ĐỌC.

Với mỗi mã: (1) mọi dòng statistics-financial có CIR, giữ nguyên số và loại kỳ VCI trả (ratioType);
(2) các dòng báo cáo kết quả kinh doanh có tên chứa "thu nhập hoạt động", "chi phí hoạt động", "dự phòng",
"trước chi phí dự phòng", kèm mã trường và tên tiếng Việt VCI, 8 quý gần nhất (số riêng từng quý sau khi đã
tách lũy kế) và số cả năm. Người đọc tự tính chi phí hoạt động / tổng thu nhập hoạt động.

Dùng: python tools/doi_chieu_cir.py VCB ACB TCB ...   In mỗi mã một dòng "DC|{json}".
"""
from __future__ import annotations

import json
import sys
import time
import unicodedata
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import vci_client as vc  # noqa: E402

TU_KHOA = ("thu nhap hoat dong", "chi phi hoat dong", "du phong", "truoc chi phi du phong", "loi nhuan thuan",
           "thu nhap lai thuan", "loi nhuan truoc thue")


def khong_dau(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s).lower()).replace("đ", "d")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def thu(fn, lan=4):
    loi = None
    for i in range(lan):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            loi = e
            time.sleep(2 * (i + 1))
    raise loi


def mot_ma(sym: str) -> dict:
    out = {"ma": sym}
    d = thu(lambda: (vc._req(f"{vc.IQ}/company/{sym}/statistics-financial", timeout=20) or {}).get("data") or [])
    out["chi_so"] = sorted(([{k: x.get(k) for k in ("ratioType", "yearReport", "quarter", "lengthReport", "cir", "roe",
                                                    "netInterestMargin")} for x in d if "cir" in x]),
                           key=lambda x: (str(x.get("ratioType")), -(x.get("yearReport") or 0), -(x.get("quarter") or 0)))[:16]
    be = vc.VCIBackend(sym)
    lab = thu(be.labels)
    out["truong"] = {f: t for f, t in lab.items()
                     if f.startswith("isb") and any(k in khong_dau(t) for k in TU_KHOA)}
    inc = thu(be.income)
    inc = inc.sort_values(["Năm", "Kỳ"], ascending=False)
    out["loai_so"] = str(inc["_loai_so"].iloc[0]) if "_loai_so" in inc.columns else None
    out["quy"] = [{"ky": f"{int(r['Năm'])}Q{int(r['Kỳ'])}",
                   **{f: (None if r.get(f) is None or r.get(f) != r.get(f) else float(r[f])) for f in out["truong"]}}
                  for _, r in inc.head(8).iterrows()]
    y = thu(lambda: (vc._req(f"{vc.IQ}/company/{sym}/financial-statement?section=INCOME_STATEMENT", timeout=20)
                     or {}).get("data", {}).get("years") or [])
    out["nam"] = [{"nam": x.get("yearReport"), **{f: x.get(f) for f in out["truong"]}}
                  for x in sorted(y, key=lambda x: -(x.get("yearReport") or 0))[:2]]
    return out


def main(argv):
    for sym in argv[1:]:
        try:
            r = mot_ma(sym.upper())
        except Exception as e:  # noqa: BLE001
            r = {"ma": sym, "loi": str(e)[:200]}
        print("DC|" + json.dumps(r, ensure_ascii=False, default=str), flush=True)


if __name__ == "__main__":
    main(sys.argv)
