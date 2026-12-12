"""Test riêng: CIR ngân hàng vào hợp đồng (api.to_contract), PR 35 sửa CIR, bản CIR 4 quý (Anh chốt 12-12-2026).

Chỉ kiểm bước chuyển dữ liệu: không đổi ngưỡng hay công thức chấm FA. Chạy offline:  python test_cir.py
CIR dùng chấm = tổng chi phí hoạt động 4 quý / tổng thu nhập hoạt động 4 quý (không lấy trung bình 4 tỷ lệ),
không gồm dự phòng; thiếu một quý thì thiếu dữ liệu, không tính bằng 3 quý. CIR một quý của VCI chỉ hiển thị.
Các trường hợp Anh yêu cầu: CIR có giá trị, bằng 0, thiếu, sai đơn vị phần trăm/thập phân, mã không áp dụng.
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
import fin_metrics as fm  # noqa: E402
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


def q(k: int, toi=None, ppop=None) -> dict:
    h = {"p": f"{k // 10}Q{k % 10}", "k": k, "rev": 1.0, "npat": 1.0}
    if toi is not None:
        h["toi"] = toi
    if ppop is not None:
        h["ppop"] = ppop
    return h


# 4 quý liền nhau, mới nhất trước; chi phí hoạt động = toi - ppop
H4 = [q(20263, 100, 70), q(20262, 100, 60), q(20261, 100, 65), q(20254, 100, 65)]  # 30+40+35+35 = 140/400

# ---------------------------------------------------------------- 1. fin_metrics.cir_ttm (cách tính)
r = fm.cir_ttm(H4, "rieng_quy")
kiem(r["trang_thai"] == "VALID" and r["gia_tri"] == 35.0, "4 quý: 140/400 = 35%")
kiem(r["ky"] == ["2026Q3", "2026Q2", "2026Q1", "2025Q4"], "4 quý liền nhau qua năm (2025Q4 -> 2026Q1)")
kiem(r["chi_phi_4q"] == 140 and r["thu_nhap_4q"] == 400, "ghi tổng chi phí và tổng thu nhập 4 quý")
kiem(r["cir_quy_tinh"] == 30.0, "ghi CIR quý mới nhất tự tính (để đối chiếu)")
# tổng chia tổng, không lấy trung bình 4 tỷ lệ: quý thu nhập lớn nặng hơn
Hw = [q(20263, 1000, 800), q(20262, 100, 20), q(20261, 100, 20), q(20254, 100, 20)]  # (200+80+80+80)/1300
r = fm.cir_ttm(Hw, "rieng_quy")
kiem(r["gia_tri"] == round(440 / 1300 * 100, 2), "tổng chi phí / tổng thu nhập (33,85%)")
kiem(r["gia_tri"] != 65.0, "không lấy trung bình cộng 4 tỷ lệ (sẽ ra 65%)")
# thiếu quý: MISSING, không tính bằng 3 quý
r = fm.cir_ttm(H4[:3], "rieng_quy")
kiem(r["trang_thai"] == "MISSING" and r["gia_tri"] is None, "chỉ có 3 quý: MISSING, không tính 3 quý")
kiem("2025Q4" in r["ly_do"], "ghi quý thiếu")
r = fm.cir_ttm([H4[0], H4[1], H4[3], q(20253, 100, 65)], "rieng_quy")
kiem(r["trang_thai"] == "MISSING" and "2026Q1" in r["ly_do"], "hở quý 2026Q1: MISSING, không ghép quý không liền")
r = fm.cir_ttm([H4[0], q(20262, 100), H4[2], H4[3]], "rieng_quy")
kiem(r["trang_thai"] == "MISSING" and "trước dự phòng" in r["ly_do"], "một quý thiếu LN trước dự phòng: MISSING")
r = fm.cir_ttm([q(20263, None, 70)] + H4[1:], "rieng_quy")
kiem(r["trang_thai"] == "MISSING" and "thu nhập" in r["ly_do"], "quý mới nhất thiếu tổng thu nhập: MISSING")
r = fm.cir_ttm([q(20263, float("nan"), 70)] + H4[1:], "rieng_quy")
kiem(r["trang_thai"] == "MISSING", "NaN là thiếu")
kiem(fm.cir_ttm([], "rieng_quy")["trang_thai"] == "MISSING", "không có quý: MISSING")
# CIR bằng 0 / số lỗi
r = fm.cir_ttm([q(k, 100, 100) for k in (20263, 20262, 20261, 20254)], "rieng_quy")
kiem(r["trang_thai"] == "INVALID" and r["gia_tri"] is None, "chi phí 4 quý bằng 0 (CIR 0%): INVALID")
r = fm.cir_ttm([q(k, 100, 99) for k in (20263, 20262, 20261, 20254)], "rieng_quy")
kiem(r["trang_thai"] == "INVALID", "CIR 4 quý 1% ngoài khoảng 5-200%: INVALID")
r = fm.cir_ttm([q(k, 100, -150) for k in (20263, 20262, 20261, 20254)], "rieng_quy")
kiem(r["trang_thai"] == "INVALID", "CIR 4 quý 250%: INVALID")
r = fm.cir_ttm([q(k, -10, -20) for k in (20263, 20262, 20261, 20254)], "rieng_quy")
kiem(r["trang_thai"] == "INVALID", "tổng thu nhập 4 quý không dương: INVALID")
r = fm.cir_ttm([q(k, 100, -50) for k in (20263, 20262, 20261, 20254)], "rieng_quy")
kiem(r["trang_thai"] == "VALID" and r["gia_tri"] == 150.0, "LN trước dự phòng âm: CIR 150% vẫn tính")
r = fm.cir_ttm(H4, "chua_xac_nhan")
kiem(r["trang_thai"] == "INVALID", "số quý chưa xác nhận là riêng quý (có thể lũy kế): INVALID")
kiem(fm.cir_ttm(H4, "luy_ke")["trang_thai"] == "VALID", "số lũy kế đã tách ra riêng quý: dùng được")


# ---------------------------------------------------------------- 2. fetch_data.financials (đọc dòng BCTC)
def inc_df(rows, don_vi=1e9, co_toi=True, co_ppop=True, loai="rieng_quy"):
    out = []
    for (y, k, toi, ppop) in rows:
        d = {"Năm": y, "Kỳ": k, "Thu nhập lãi thuần": toi * 0.8 * don_vi,
             "Lợi nhuận sau thuế của cổ đông của Ngân hàng mẹ": ppop * 0.5 * don_vi,
             "Trích lập dự phòng tổn thất tín dụng": -ppop * 0.2 * don_vi, "_loai_so": loai}
        if co_toi:
            d["Tổng thu nhập hoạt động"] = toi * don_vi
        if co_ppop:
            d["Lợi nhuận thuần hoạt động trước khi trích lập dự phòng tổn thất tín dụng"] = ppop * don_vi
        out.append(d)
    return pd.DataFrame(out)


# OCB thật (VCI, đồng): 4 quý 2025Q4-2026Q3; đối chiếu tay ra 33,40%
OCB = [(2026, 3, 3290845569824.0, 2147447178083.0), (2026, 2, 3205362002175.0, 2151161142213.0),
       (2026, 1, 2722294898946.0, 1712595019130.0), (2025, 4, 3743487843106.0, 2621312370541.0),
       (2025, 3, 2931201426991.0, 1861816399107.0)]
f = fd.financials(inc_df(OCB, don_vi=1), None, True)
kiem(f["cir"]["trang_thai"] == "VALID" and f["cir"]["gia_tri"] == 33.4, "OCB số thật: CIR 4 quý 33,40% (khớp tay)")
kiem(f["cir"]["cir_quy_tinh"] == 34.74, "OCB quý 2026Q3 tự tính 34,74% (khớp VCI)")
kiem(f["cir"]["thu_nhap_4q"] == round(sum(x[2] for x in OCB[:4]) / 1e9), "OCB: tổng thu nhập 4 quý quy về tỷ đồng")
# NVB thật: CIR quý 33,77% nhưng 4 quý 52,38%
NVB = [(2026, 3, 1837334000000.0, 1216907000000.0), (2026, 2, 1132003000000.0, 609205000000.0),
       (2026, 1, 972884000000.0, 513902000000.0), (2025, 4, 485196000000.0, -231776000000.0)]
f = fd.financials(inc_df(NVB, don_vi=1), None, True)
kiem(f["cir"]["gia_tri"] == 52.38 and f["cir"]["cir_quy_tinh"] == 33.77, "NVB số thật: 4 quý 52,38%, quý 33,77%")
# đơn vị: số đồng hay số tỷ đồng cho cùng CIR
f1 = fd.financials(inc_df([(2026, 3, 100, 70), (2026, 2, 100, 60), (2026, 1, 100, 65), (2025, 4, 100, 65)]),
                   None, True)
f2 = fd.financials(inc_df([(2026, 3, 100, 70), (2026, 2, 100, 60), (2026, 1, 100, 65), (2025, 4, 100, 65)],
                          don_vi=1), None, True)
kiem(f1["cir"]["gia_tri"] == f2["cir"]["gia_tri"] == 35.0, "số đồng hay số tỷ đồng: cùng CIR 35%")
f = fd.financials(inc_df(OCB, don_vi=1, co_toi=False), None, True)
kiem(f["cir"]["trang_thai"] == "MISSING", "thiếu dòng tổng thu nhập hoạt động: MISSING (không lấy thu nhập lãi thay)")
f = fd.financials(inc_df(OCB, don_vi=1, co_ppop=False), None, True)
kiem(f["cir"]["trang_thai"] == "MISSING", "thiếu dòng LN trước dự phòng: MISSING (không lấy LN trước thuế thay)")
f = fd.financials(inc_df(OCB[:3], don_vi=1), None, True)
kiem(f["cir"]["trang_thai"] == "MISSING", "BCTC chỉ có 3 quý: MISSING")
f = fd.financials(inc_df(OCB, don_vi=1, loai="chua_xac_nhan"), None, True)
kiem(f["cir"]["trang_thai"] == "INVALID", "BCTC chưa xác nhận số riêng quý: INVALID")
kiem("cir" not in fd.financials(inc_df(OCB, don_vi=1), None, False), "không phải ngân hàng: không tính CIR")
f_cu = fd.financials(inc_df(OCB, don_vi=1), None, True)
kiem(set(f_cu["chi_so"]) == set(fd.financials(inc_df(OCB, don_vi=1, co_toi=False, co_ppop=False),
                                             None, True)["chi_so"]), "thêm CIR không đổi các chỉ số BCTC khác")


# ---------------------------------------------------------------- 3. CIR một quý của VCI: chỉ hiển thị
kiem(api.cir_mot_quy(31.57) == {"trang_thai": "VALID", "gia_tri": 31.57, "ly_do": None}, "một quý 31,57%")
kiem(api.cir_mot_quy(0.3157)["gia_tri"] == 31.57, "một quý dạng thập phân 0,3157 quy ra 31,57%")
kiem(api.cir_mot_quy(-0.3474)["gia_tri"] == 34.74, "một quý âm (quy ước dấu VCI) lấy trị tuyệt đối")
kiem(api.cir_mot_quy(1.2)["gia_tri"] == 120.0, "một quý thập phân 1,2 quy ra 120%")
kiem(api.cir_mot_quy("31.57")["gia_tri"] == 31.57, "một quý dạng chuỗi số đọc được")
for z in (0, 0.0, -0.0):
    kiem(api.cir_mot_quy(z)["trang_thai"] == "INVALID", f"một quý {z!r}: INVALID")
for sai in (3157.0, 315.7, 3.157):
    kq = api.cir_mot_quy(sai)
    kiem(kq["trang_thai"] == "INVALID" and "sai đơn vị" in kq["ly_do"], f"một quý {sai}: INVALID, nghi sai đơn vị")
for bien in (5.0, 200.0):
    kiem(api.cir_mot_quy(bien)["gia_tri"] == bien, f"một quý {bien}% ở biên vẫn nhận")
for m in (None, float("nan"), "abc", "", True):
    kiem(api.cir_mot_quy(m)["trang_thai"] == "MISSING", f"một quý {m!r}: MISSING")


# ---------------------------------------------------------------- 4. Hợp đồng (api.to_contract)
def snap(cir_quy=34.74, bank=True, ttm=33.4, roe=12.0, ttm_trang_thai="VALID") -> dict:
    val = {"period": "2026Q3", "pb": 1.5, "roe_pct": roe, "npl_pct": 1.2, "llr_pct": 120.0, "nim_pct": 3.1}
    if cir_quy is not None:
        val["cir_pct"] = cir_quy
    fin = {"quarters": [{"p": "2026Q3", "rev": 100.0, "npat": 30.0}], "chi_so": {}}
    if bank and ttm_trang_thai is not None:
        fin["cir"] = {"trang_thai": ttm_trang_thai, "gia_tri": ttm if ttm_trang_thai == "VALID" else None,
                      "ky": ["2026Q3", "2026Q2", "2026Q1", "2025Q4"], "chi_phi_4q": 4268,
                      "thu_nhap_4q": 12962, "ly_do": None if ttm_trang_thai == "VALID" else "thiếu quý 2025Q4"}
    return {"symbol": "OCB" if bank else "FPT", "sector_type": "bank" if bank else "non_bank",
            "icb": {"l2": "Ngân hàng" if bank else "Công nghệ"},
            "company": {"exchange": "HOSE", "name": "x"}, "valuation": val, "fin": fin,
            "ta": {"error": "khong co gia"}, "meta": {"src": "vci"}}


def hop_dong(s: dict, cir: bool | None = True) -> dict:
    code, d = api.to_contract(copy.deepcopy(s), cir=cir)
    assert code == 200, d
    return d


def ratios(d: dict) -> dict:
    return d["fa"]["ratios"]


# cờ tắt (mặc định): hợp đồng giữ đúng như cũ
d = hop_dong(snap(), cir=None)
kiem("cir_pct" not in ratios(d), "cờ mặc định tắt: không đưa CIR")
kiem("cir_chuyen_doi" not in d["meta"], "cờ tắt: meta không đổi")
kiem(not api.cir_hop_dong_bat(), "CIR_HOP_DONG mặc định tắt")
os.environ["CIR_HOP_DONG"] = "1"
kiem("cir_pct" in ratios(hop_dong(snap(), cir=None)), "CIR_HOP_DONG=1 bật qua biến môi trường")
os.environ.pop("CIR_HOP_DONG")
s_cu = snap()
d_cu, d_moi = hop_dong(s_cu, cir=False), hop_dong(s_cu, cir=True)
kiem({k: v for k, v in ratios(d_moi).items() if k != "cir_pct"} == ratios(d_cu),
     "bật cờ chỉ thêm cir_pct, các chỉ số khác giữ nguyên")
kiem(s_cu["meta"] == {"src": "vci"}, "không sửa meta của snapshot gốc")
# cờ bật: chấm bằng CIR 4 quý, CIR một quý chỉ ở meta để hiển thị
d = hop_dong(snap(cir_quy=34.74, ttm=33.4))
kiem(ratios(d)["cir_pct"] == 33.4, "cir_pct trong hợp đồng là CIR 4 quý (33,40), không phải một quý")
cc = d["meta"]["cir_chuyen_doi"]
kiem(cc["trang_thai"] == "VALID" and cc["cir_quy_pct"] == 34.74, "CIR một quý chỉ ghi ở meta để xem xu hướng")
kiem(cc["ky"] == ["2026Q3", "2026Q2", "2026Q1", "2025Q4"] and cc["thu_nhap_4q"] == 12962, "ghi 4 quý đã dùng")
kiem(not any(v == 34.74 for v in ratios(d).values()), "CIR một quý không nằm trong fa.ratios")
# CIR 4 quý thiếu: không lấy CIR một quý thay
d = hop_dong(snap(cir_quy=31.57, ttm_trang_thai="MISSING"))
kiem("cir_pct" not in ratios(d), "4 quý thiếu: không đưa CIR, không thay bằng một quý")
kiem(d["meta"]["cir_chuyen_doi"]["trang_thai"] == "MISSING", "4 quý thiếu: MISSING")
kiem(d["meta"]["cir_chuyen_doi"]["cir_quy_pct"] == 31.57, "4 quý thiếu: vẫn hiển thị một quý")
d = hop_dong(snap(ttm_trang_thai=None))
kiem("cir_pct" not in ratios(d) and d["meta"]["cir_chuyen_doi"]["trang_thai"] == "MISSING",
     "snapshot chưa có CIR 4 quý (bản cũ): MISSING")
d = hop_dong(snap(ttm_trang_thai="INVALID"))
kiem("cir_pct" not in ratios(d) and d["meta"]["cir_chuyen_doi"]["trang_thai"] == "INVALID", "4 quý lỗi: INVALID")
d = hop_dong(snap(cir_quy=None))
kiem(ratios(d)["cir_pct"] == 33.4, "VCI thiếu CIR một quý: vẫn chấm bằng 4 quý")
kiem(d["meta"]["cir_chuyen_doi"]["cir_quy_trang_thai"] == "MISSING", "VCI thiếu một quý: ghi MISSING ở phần hiển thị")
# mã không áp dụng
d = hop_dong(snap(31.57, bank=False))
kiem("cir_pct" not in ratios(d), "không phải ngân hàng: không đưa CIR")
kiem("cir_chuyen_doi" not in d["meta"], "không phải ngân hàng: không ghi trạng thái CIR")
kiem(api.chuan_hoa_cir(snap(31.57, bank=False))["trang_thai"] == "KHONG_AP_DUNG", "không phải ngân hàng: KHONG_AP_DUNG")
s_nb = snap(31.57, bank=False)
s_nb["fin"]["cir"] = {"trang_thai": "VALID", "gia_tri": 30.0}
kiem("cir_pct" not in ratios(hop_dong(s_nb)), "không phải ngân hàng: bỏ qua cả khi dữ liệu có CIR")

# fetch_data.valuation (bước trước): vẫn đọc CIR một quý để hiển thị
rt = pd.DataFrame([{"Năm": 2026, "Kỳ": 3, "P/B": 1.5, "ROE": 0.18, "CIR": 0.3157}])
kiem(fd.valuation(rt, True, frac=True).get("cir_pct") == 31.57, "valuation: VCI 0,3157 -> 31,57%")
kiem("cir_pct" not in fd.valuation(rt, False, frac=True), "valuation: không phải ngân hàng không lấy CIR")


# ---------------------------------------------------------------- 5. Tác động lên chấm FA (ngưỡng 35% giữ nguyên)
def tieu_chi_cir(d: dict) -> list:
    return [t for t in cham_fa.cham(d, {})["tieu_chi"] if t["ten"] == "Chi phí hoạt động thấp"]


kiem(tieu_chi_cir(hop_dong(snap(), cir=False)) == [], "cờ tắt: FA không thấy CIR (như hiện tại)")
kiem(len(tieu_chi_cir(hop_dong(snap(ttm=33.4)))) == 1, "cờ bật: CIR 4 quý 33,40% tới được bộ chấm FA")
kiem(tieu_chi_cir(hop_dong(snap(cir_quy=33.77, ttm=52.38))) == [],
     "kiểu NVB: một quý 33,77% nhưng 4 quý 52,38% thì không cộng")
kiem(tieu_chi_cir(hop_dong(snap(ttm=40.0))) == [], "CIR 40% không cộng (ngưỡng 35% không đổi)")
kiem(tieu_chi_cir(hop_dong(snap(ttm_trang_thai="INVALID"))) == [], "CIR lỗi không vào bộ chấm")
fa_cu = cham_fa.cham(hop_dong(snap(roe=12.0), cir=False), {})
fa_moi = cham_fa.cham(hop_dong(snap(roe=12.0)), {})
kiem(fa_moi["diem_bctc"] - fa_cu["diem_bctc"] == 1, "ROE 12% + CIR 4 quý 33,40%: nhóm hiệu quả 0 -> +1")
fa_moi = cham_fa.cham(hop_dong(snap(roe=18.0)), {})
fa_cu = cham_fa.cham(hop_dong(snap(roe=18.0), cir=False), {})
kiem(fa_moi["diem_bctc"] == fa_cu["diem_bctc"], "ROE 18% đã +1: CIR không cộng thêm (nhóm tối đa 1)")

print(f"test_cir: {OK} kiểm tra đạt, {len(LOI)} sai")
sys.exit(1 if LOI else 0)
