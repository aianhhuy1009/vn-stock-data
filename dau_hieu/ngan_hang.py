"""Dấu hiệu nhóm C (ngân hàng), giai đoạn 1, thiết kế v9 mục 6.

C1 lãi ghi sổ chưa thu được tiền; C2 nợ nhóm 2 tăng; C3 lãi nhờ thu nợ đã xử lý; C4 chi phí vốn có thể tăng.
Mã VCI (đã dò 08/12): cho vay KH bsb104, tiền gửi KH bsb113, lãi và phí phải thu bsb265, thu nhập lãi isb25,
chi phí lãi isb26, lãi thực thu cfb75, thu nợ đã xử lý cfb106, nợ nhóm 1-5 nob40-nob44, tiền gửi không kỳ hạn nob66,
tổng tiền gửi theo loại nob65. B5 và A14 cho ngân hàng chưa làm (B5 cần dò trường thu nhập ngoài lãi riêng ngân hàng).
"""
from __future__ import annotations

from .du_lieu import BoSo, lui
from .dau_hieu import _rec, chuoi_ham, ket_trang_thai, tien, ty
from .thong_ke import lop1

TY_NH = "mức trọng yếu cho tỷ lệ ngân hàng chưa có ngưỡng riêng trong thiết kế: tạm xếp Vừa"
NHOM_NO = ["nob40", "nob41", "nob42", "nob43", "nob44"]


def _bq(bs: BoSo, field: str, p: str):
    """Bình quân đầu và cuối 4 quý (số dư kỳ p−4 và kỳ p)."""
    a, b = bs.get(field, p), bs.get(field, lui(p, 4))
    return None if a is None or b is None else (a + b) / 2


def lai_du_thu_tren_du_no(bs, p):
    v, d = bs.get("bsb265", p), _bq(bs, "bsb104", p)
    return None if v is None or not d else v / d * 100


def thuc_thu_chia_ghi_so(bs, p):
    a, b = bs.ttm("cfb75", p), bs.ttm("isb25", p)
    return None if a is None or not b else a / b * 100


def ty_le_nhom(bs, p, nhom):
    vs = [bs.get(f, p) for f in NHOM_NO]
    if any(v is None for v in vs) or not sum(vs):
        return None
    return sum(vs[i] for i in nhom) / sum(vs) * 100


def casa(bs, p):
    a, b = bs.get("nob66", p), bs.get("nob65", p) or bs.get("bsb113", p)
    return None if a is None or not b else a / b * 100


def C1(bs, p, cfg):
    c = cfg["C1"]
    r = _rec("C1", "Lãi ghi sổ nhưng chưa thu được tiền", "Chất lượng tài sản ngân hàng", 2)
    x1, x0 = lai_du_thu_tren_du_no(bs, p), lai_du_thu_tren_du_no(bs, lui(p, 4))
    tt = thuc_thu_chia_ghi_so(bs, p)
    d = None if x1 is None or x0 is None else x1 - x0
    r["so_lieu"] = {"lai_du_thu_ty": ty(bs.get("bsb265", p)), "lai_du_thu_chia_du_no_bq_pct": None if x1 is None else round(x1, 3),
                    "cung_ky_pct": None if x0 is None else round(x0, 3), "doi_diem": None if d is None else round(d, 3),
                    "lai_thuc_thu_4q_ty": ty(bs.ttm("cfb75", p)), "thu_nhap_lai_4q_ty": ty(bs.ttm("isb25", p)),
                    "thuc_thu_chia_ghi_so_pct": None if tt is None else round(tt, 1)}
    k1 = d is not None and d >= c["lai_du_thu_tren_du_no_tang_tu_diem"]
    k2 = tt is not None and tt < c["thuc_thu_chia_ghi_so_duoi_pct"]
    r["vi_sao"].append(f"lãi dự thu / dư nợ bình quân {'—' if x1 is None else f'{x1:.2f}%'} so "
                       f"{'—' if x0 is None else f'{x0:.2f}%'} cùng kỳ ({'—' if d is None else f'{d:+.2f}'} điểm, bật khi từ "
                       f"+{c['lai_du_thu_tren_du_no_tang_tu_diem']:g}); lãi thực thu 4 quý = "
                       f"{'—' if tt is None else f'{tt:.1f}%'} thu nhập lãi ghi sổ (bật khi dưới {c['thuc_thu_chia_ghi_so_duoi_pct']:g}%)")
    r["chua_kiem"].append("lãi thực thu có thể thuộc nhiều kỳ: chỉ là chỉ báo bổ trợ")
    hist = chuoi_ham(bs, lambda k: (lambda a, b: None if a is None or b is None else a - b)(
        lai_du_thu_tren_du_no(bs, k), lai_du_thu_tren_du_no(bs, lui(k, 4))), p)
    l1 = lop1(hist, d, "tang", "diem_pct", cfg, "tỷ lệ tính lại so cùng kỳ")
    r["lop1"] = l1
    r["chua_kiem"].append(TY_NH)
    return ket_trang_thai(r, k1 and k2, l1["ket_luan"], "Vừa", "Thiếu điều kiện cần")


def C2(bs, p, cfg):
    c = cfg["C2"]
    r = _rec("C2", "Nợ nhóm 2 tăng", "Chất lượng tài sản ngân hàng", 2)
    n2, n20 = ty_le_nhom(bs, p, [1]), ty_le_nhom(bs, lui(p, 4), [1])
    x, x0 = ty_le_nhom(bs, p, [2, 3, 4]), ty_le_nhom(bs, lui(p, 4), [2, 3, 4])
    d = None if n2 is None or n20 is None else n2 - n20
    r["so_lieu"] = {"ty_le_nhom2_pct": None if n2 is None else round(n2, 3), "cung_ky_pct": None if n20 is None else round(n20, 3),
                    "doi_diem": None if d is None else round(d, 3), "ty_le_nhom3_5_pct": None if x is None else round(x, 3),
                    "nhom3_5_cung_ky_pct": None if x0 is None else round(x0, 3),
                    "no_nhom_ty": {f: ty(bs.get(f, p)) for f in NHOM_NO}}
    bat = d is not None and d >= c["ty_le_nhom2_tang_tu_diem"]
    r["vi_sao"].append(f"nợ nhóm 2 / tổng dư nợ {'—' if n2 is None else f'{n2:.2f}%'} so {'—' if n20 is None else f'{n20:.2f}%'} "
                       f"cùng kỳ ({'—' if d is None else f'{d:+.2f}'} điểm, bật khi từ +{c['ty_le_nhom2_tang_tu_diem']:g}); "
                       f"nhóm 3-5 (nợ xấu) {'—' if x is None else f'{x:.2f}%'} so {'—' if x0 is None else f'{x0:.2f}%'}")
    r["chua_kiem"].append("chuyển nhóm nợ, nợ tái cơ cấu [Cần PDF]; nhóm 2 tăng không nhất thiết thành nợ xấu")
    hist = chuoi_ham(bs, lambda k: (lambda a, b: None if a is None or b is None else a - b)(
        ty_le_nhom(bs, k, [1]), ty_le_nhom(bs, lui(k, 4), [1])), p)
    l1 = lop1(hist, d, "tang", "diem_pct", cfg, "tỷ lệ tính lại so cùng kỳ")
    r["lop1"] = l1
    r["chua_kiem"].append(TY_NH)
    return ket_trang_thai(r, bat, l1["ket_luan"], "Vừa", "Thiếu điều kiện cần", toi_da_tb=True)


def C3(bs, p, cfg):
    c = cfg["C3"]
    r = _rec("C3", "Lãi nhờ thu nợ đã xóa", "Thu nhập ngoài cốt lõi, không đều", 2)
    a, pbt = bs.ttm("cfb106", p), bs.ttm("isa16", p)
    tl = None if a is None or not pbt or pbt <= 0 else a / pbt * 100
    r["so_lieu"] = {"thu_no_da_xu_ly_4q_ty": ty(a), "ln_truoc_thue_4q_ty": ty(pbt), "ty_le_pct": None if tl is None else round(tl, 1)}
    bat = tl is not None and tl >= c["thu_no_xu_ly_tu_pct_ln_truoc_thue"]
    r["vi_sao"].append(f"thu nợ đã xử lý 4 quý (dòng tiền) {tien(a)} = {'—' if tl is None else f'{tl:.1f}%'} LN trước thuế 4 quý "
                       f"(bật khi từ {c['thu_no_xu_ly_tu_pct_ln_truoc_thue']:g}%)")
    r["chua_kiem"].append("chưa đối chiếu số thu trên dòng tiền với thu nhập đã ghi nhận: chưa rõ phần vào lợi nhuận")
    r["lop1"] = None
    return ket_trang_thai(r, bat, "Không áp dụng lớp 1 (tỷ lệ tuyệt đối)", "Vừa" if bat else None,
                          "Thiếu điều kiện cần", toi_da_tb=True)


def C4(bs, p, cfg):
    c = cfg["C4"]
    r = _rec("C4", "Chi phí vốn có thể tăng (tiền gửi không kỳ hạn giảm)", "Chi phí vốn ngân hàng", 2)
    x1, x0 = casa(bs, p), casa(bs, lui(p, 4))
    d = None if x1 is None or x0 is None else x1 - x0
    cp, tg = bs.ttm("isb26", p, dau=-1.0), _bq(bs, "bsb113", p)
    cp0, tg0 = bs.ttm("isb26", lui(p, 4), dau=-1.0), _bq(bs, "bsb113", lui(p, 4))
    cv = None if cp is None or not tg else cp / tg * 100
    cv0 = None if cp0 is None or not tg0 else cp0 / tg0 * 100
    r["so_lieu"] = {"casa_pct": None if x1 is None else round(x1, 2), "cung_ky_pct": None if x0 is None else round(x0, 2),
                    "doi_diem": None if d is None else round(d, 2),
                    "chi_phi_lai_chia_tien_gui_bq_pct": None if cv is None else round(cv, 2),
                    "cung_ky_chi_phi_lai_pct": None if cv0 is None else round(cv0, 2)}
    bat = d is not None and d <= -c["casa_giam_tu_diem"]
    r["vi_sao"].append(f"tiền gửi không kỳ hạn / tổng tiền gửi {'—' if x1 is None else f'{x1:.2f}%'} so "
                       f"{'—' if x0 is None else f'{x0:.2f}%'} cùng kỳ ({'—' if d is None else f'{d:+.2f}'} điểm, bật khi giảm từ "
                       f"{c['casa_giam_tu_diem']:g}); tham khảo chi phí lãi 4 quý / tiền gửi bình quân "
                       f"{'—' if cv is None else f'{cv:.2f}%'} so {'—' if cv0 is None else f'{cv0:.2f}%'} "
                       "(chi phí lãi gồm cả giấy tờ có giá, vay liên ngân hàng: chỉ tham khảo)")
    r["chua_kiem"].append("không tự kết luận NIM giảm; cơ cấu cho vay [Cần PDF]")
    hist = chuoi_ham(bs, lambda k: (lambda a, b: None if a is None or b is None else a - b)(casa(bs, k), casa(bs, lui(k, 4))), p)
    l1 = lop1(hist, d, "giam", "diem_pct", cfg, "tỷ lệ tính lại so cùng kỳ")
    r["lop1"] = l1
    r["chua_kiem"].append(TY_NH)
    return ket_trang_thai(r, bat, l1["ket_luan"], "Vừa", "Thiếu điều kiện cần")
