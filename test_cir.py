"""Test riêng: CIR ngân hàng đi từ bảng chỉ số VCI sang hợp đồng (api.to_contract), PR sửa CIR 12-12-2026.

Chỉ kiểm bước chuyển dữ liệu: không đổi ngưỡng hay công thức chấm FA. Chạy offline:  python test_cir.py
Các trường hợp Anh yêu cầu: CIR có giá trị, bằng 0, thiếu, sai đơn vị phần trăm/thập phân, mã không áp dụng
(không phải ngân hàng). Thêm: cờ tắt giữ đúng hợp đồng cũ, số âm, chuỗi lỗi, và tác động lên chấm FA.
"""
from __future__ import annotations

import copy
import os
import sys

import pandas as pd

os.environ.setdefault("CACHE_OFF", "1")
os.environ.pop("CIR_HOP_DONG", None)

import api  # noqa: E402
import fetch_data as fd  # noqa: E402
from agents import cham_fa  # noqa: E402

OK = 0
LOI: list[str] = []


def kiem(dk: bool, ten: str) -> None:
    global OK
    if dk:
        OK += 1
    else:
        LOI.append(ten)
        print("SAI:", ten)


def snap(cir=None, bank=True, co_cir=True, roe=12.0) -> dict:
    val = {"period": "2026Q3", "pb": 1.5, "roe_pct": roe, "npl_pct": 1.2, "llr_pct": 120.0, "nim_pct": 3.1}
    if co_cir:
        val["cir_pct"] = cir
    return {"symbol": "VCB" if bank else "FPT", "sector_type": "bank" if bank else "non_bank",
            "icb": {"l2": "Ngân hàng" if bank else "Công nghệ"},
            "company": {"exchange": "HOSE", "name": "x"}, "valuation": val,
            "fin": {"quarters": [{"p": "2026Q3", "rev": 100.0, "npat": 30.0}], "chi_so": {}},
            "ta": {"error": "khong co gia"}, "meta": {"src": "vci"}}


def hop_dong(s: dict, cir: bool | None = True) -> dict:
    code, d = api.to_contract(copy.deepcopy(s), cir=cir)
    assert code == 200, d
    return d


def ratios(d: dict) -> dict:
    return d["fa"]["ratios"]


# 1. Cờ tắt (mặc định): hợp đồng giữ đúng như cũ, không có CIR, không thêm meta
d = hop_dong(snap(31.57), cir=None)
kiem("cir_pct" not in ratios(d), "cờ mặc định tắt: không đưa CIR")
kiem("cir_chuyen_doi" not in d["meta"], "cờ tắt: meta không đổi")
kiem(not api.cir_hop_dong_bat(), "CIR_HOP_DONG mặc định tắt")
os.environ["CIR_HOP_DONG"] = "1"
kiem("cir_pct" in ratios(hop_dong(snap(31.57), cir=None)), "CIR_HOP_DONG=1 bật qua biến môi trường")
os.environ.pop("CIR_HOP_DONG")
s_cu = snap(31.57)
d_cu, d_moi = hop_dong(s_cu, cir=False), hop_dong(s_cu, cir=True)
kiem({k: v for k, v in ratios(d_moi).items() if k != "cir_pct"} == ratios(d_cu),
     "bật cờ chỉ thêm cir_pct, các chỉ số khác giữ nguyên")
kiem(s_cu["meta"] == {"src": "vci"}, "không sửa meta của snapshot gốc")

# 2. CIR có giá trị (đã là %)
d = hop_dong(snap(31.57))
kiem(ratios(d).get("cir_pct") == 31.57, "CIR 31,57% đưa sang đúng số")
kiem(d["meta"]["cir_chuyen_doi"]["trang_thai"] == "VALID", "CIR có giá trị là VALID")
kiem(d["meta"]["cir_chuyen_doi"]["gia_tri_nguon"] == 31.57, "ghi số nguồn để truy vết")

# 3. CIR bằng 0: INVALID, không đưa sang (không được thành 'Chi phí hoạt động thấp')
for z in (0, 0.0, -0.0):
    d = hop_dong(snap(z))
    kiem("cir_pct" not in ratios(d), f"CIR {z!r} không đưa sang")
    kiem(d["meta"]["cir_chuyen_doi"]["trang_thai"] == "INVALID", f"CIR {z!r} là INVALID")

# 4. CIR thiếu: MISSING
for s_ in (snap(co_cir=False), snap(None), snap(float("nan")), snap("abc"), snap(""), snap(True)):
    d = hop_dong(s_)
    kiem("cir_pct" not in ratios(d), f"CIR thiếu/lỗi ({s_['valuation'].get('cir_pct')!r}) không đưa sang")
    kiem(d["meta"]["cir_chuyen_doi"]["trang_thai"] == "MISSING",
         f"CIR thiếu/lỗi ({s_['valuation'].get('cir_pct')!r}) là MISSING")

# 5. Đơn vị phần trăm/thập phân
d = hop_dong(snap(0.3157))
kiem(ratios(d).get("cir_pct") == 31.57, "CIR dạng thập phân 0,3157 quy ra 31,57%")
d = hop_dong(snap(1.2))
kiem(ratios(d).get("cir_pct") == 120.0, "CIR thập phân 1,2 (ngân hàng chi phí vượt thu nhập) quy ra 120%")
d = hop_dong(snap("31.57"))
kiem(ratios(d).get("cir_pct") == 31.57, "CIR dạng chuỗi số đọc được")
for sai in (3157.0, 315.7, 3.157):
    d = hop_dong(snap(sai))
    kiem("cir_pct" not in ratios(d), f"CIR {sai} (nghi sai đơn vị) không đưa sang")
    kiem(d["meta"]["cir_chuyen_doi"]["trang_thai"] == "INVALID", f"CIR {sai} là INVALID")
    kiem("sai đơn vị" in d["meta"]["cir_chuyen_doi"]["ly_do"], f"CIR {sai} ghi lý do sai đơn vị")
for bien in (5.0, 200.0):
    kiem(ratios(hop_dong(snap(bien))).get("cir_pct") == bien, f"CIR {bien}% ở biên khoảng hợp lý vẫn nhận")
d = hop_dong(snap(-31.57))
kiem(ratios(d).get("cir_pct") == 31.57, "CIR âm (quy ước dấu chi phí) lấy trị tuyệt đối")

# 6. Mã không áp dụng (không phải ngân hàng): không đưa CIR dù nguồn có cột CIR
d = hop_dong(snap(31.57, bank=False))
kiem("cir_pct" not in ratios(d), "không phải ngân hàng: không đưa CIR")
kiem("cir_chuyen_doi" not in d["meta"], "không phải ngân hàng: không ghi trạng thái CIR")
kiem(api.chuan_hoa_cir(snap(31.57, bank=False))["trang_thai"] == "KHONG_AP_DUNG",
     "không phải ngân hàng là KHONG_AP_DUNG")

# 7. fetch_data.valuation (bước trước hợp đồng): VCI trả phân số, 0 bị loại, chỉ ngân hàng có CIR
rt = pd.DataFrame([{"Năm": 2026, "Kỳ": 3, "P/B": 1.5, "ROE": 0.18, "CIR": 0.3157}])
kiem(fd.valuation(rt, True, frac=True).get("cir_pct") == 31.57, "valuation: VCI 0,3157 -> 31,57%")
kiem("cir_pct" not in fd.valuation(rt.assign(CIR=0.0), True, frac=True), "valuation: CIR 0 bị loại")
kiem("cir_pct" not in fd.valuation(rt.drop(columns=["CIR"]), True, frac=True), "valuation: thiếu cột CIR")
kiem("cir_pct" not in fd.valuation(rt, False, frac=True), "valuation: không phải ngân hàng không lấy CIR")

# 8. Tác động lên chấm FA (ngưỡng 35% giữ nguyên, chỉ kiểm dữ liệu đi tới được bộ chấm)
def tieu_chi_cir(d: dict) -> list:
    return [t for t in cham_fa.cham(d, {})["tieu_chi"] if t["ten"] == "Chi phí hoạt động thấp"]


kiem(tieu_chi_cir(hop_dong(snap(31.57), cir=False)) == [], "cờ tắt: FA không thấy CIR (như hiện tại)")
kiem(len(tieu_chi_cir(hop_dong(snap(31.57)))) == 1, "cờ bật: CIR 31,57% tới được bộ chấm FA")
kiem(tieu_chi_cir(hop_dong(snap(40.0))) == [], "CIR 40% không cộng (ngưỡng 35% không đổi)")
kiem(tieu_chi_cir(hop_dong(snap(0))) == [], "CIR 0 không bao giờ thành 'Chi phí hoạt động thấp'")
kiem(tieu_chi_cir(hop_dong(snap(3157.0))) == [], "CIR sai đơn vị không vào bộ chấm")
fa_cu = cham_fa.cham(hop_dong(snap(31.57, roe=12.0), cir=False), {})
fa_moi = cham_fa.cham(hop_dong(snap(31.57, roe=12.0)), {})
kiem(fa_moi["diem_bctc"] - fa_cu["diem_bctc"] == 1, "ROE 12% + CIR 31,57%: nhóm hiệu quả 0 -> +1 (minh họa tác động)")
fa_moi = cham_fa.cham(hop_dong(snap(31.57, roe=18.0)), {})
fa_cu = cham_fa.cham(hop_dong(snap(31.57, roe=18.0), cir=False), {})
kiem(fa_moi["diem_bctc"] == fa_cu["diem_bctc"], "ROE 18% đã +1: CIR không cộng thêm (nhóm tối đa 1)")

print(f"test_cir: {OK} kiểm tra đạt, {len(LOI)} sai")
sys.exit(1 if LOI else 0)
