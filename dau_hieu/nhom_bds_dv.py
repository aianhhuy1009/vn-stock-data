"""Dấu hiệu giai đoạn 1 cho bất động sản và dịch vụ, CNTT (thiết kế v9 mục 6, bảng "Áp dụng theo nhóm ngành").

Bất động sản: A1-BĐS, A2, A4, B1, B3a, B3b, B3d, B4-BĐS, B6 (nới), B7, B8.
Dịch vụ, CNTT: A1-SX, A5, A6, B2, B5, B6, B8.
A6 với bất động sản đo cùng tồn kho dở dang như A2 (cùng chuỗi nguyên nhân), nên chỉ tính A2.
A8, A9, A10, A14 thuộc giai đoạn 2, chưa làm ở đây.
Mọi ngưỡng đọc từ config/nguong_thu_nghiem.json.
"""
from __future__ import annotations

from .du_lieu import BoSo, lui
from .dau_hieu import (_rec, chuoi_ham, chuoi_so_du, ket_trang_thai, pct, tang_truong, tien, trong_yeu_tien, ty)
from .thong_ke import lop1


def so_goc(bs: BoSo, fields, p, so_quy=8):
    """Số gốc từng dòng (tỷ) cho 8 quý đến p, để truy vết khi VCI đổi phân loại giữa các dòng."""
    return {f: {lui(p, i): ty(bs.get(f, lui(p, i))) for i in range(so_quy - 1, -1, -1)} for f in fields}


def tong(bs: BoSo, fields, p):
    """Cộng các trường; trường nào thiếu coi là chưa có, cả nhóm thiếu thì None."""
    vs = [bs.get(f, p) for f in fields]
    return None if all(v is None for v in vs) else sum(v or 0 for v in vs)


def chuoi_tong(bs: BoSo, fields, p, cfg):
    """Quan sát 'số dư cuối quý so cùng kỳ' của một tổng nhiều trường, cho mọi kỳ trước p."""
    def g(k):
        v, _ = tang_truong(tong(bs, fields, k), tong(bs, fields, lui(k, 4)), bs.get("bsa53", lui(k, 4)), cfg)
        return v
    return chuoi_ham(bs, g, p)


def _ty_le_dt(v, dt):
    return None if v is None or not dt or dt <= 0 else v / dt * 100


# ------------------------------------------------------------------ bất động sản
TRA_TRUOC = ("bsa58", "bsa170")  # người mua trả trước ngắn hạn + dài hạn
# Tồn kho bất động sản = dở dang (noc19) + hàng hóa bất động sản (noc24). VCI chuyển số giữa hai dòng này theo
# từng quý (VHM Q2/2026: noc19 22.174 tỷ, noc24 204.486 tỷ; Q3/2026: noc19 242.587 tỷ, noc24 122 tỷ), nên dùng
# riêng noc19 làm chuỗi so cùng kỳ sẽ sai. Lệch khỏi thiết kế v9 (chỉ ghi noc19): chờ Anh duyệt.
DO_DANG_BDS = ("noc19", "noc24")


def A1_BDS(bs, p, cfg):
    c = cfg["A1_BDS"]
    r = _rec("A1-BĐS", "Người mua trả trước tăng mạnh (bất động sản)", "Dự án bất động sản", 4)
    a, b = tong(bs, TRA_TRUOC, p), tong(bs, TRA_TRUOC, lui(p, 4))
    g, ly = tang_truong(a, b, bs.get("bsa53", lui(p, 4)), cfg)
    dt = bs.ttm("isa3", p)
    tl = _ty_le_dt(a, dt)
    dd = tong(bs, DO_DANG_BDS, p)
    r["so_lieu"] = {"tra_truoc_ty": ty(a), "cung_ky_ty": ty(b), "tang_pct": g, "doanh_thu_4q_ty": ty(dt),
                    "tra_truoc_chia_dt_4q_pct": None if tl is None else round(tl, 1),
                    "tra_truoc_chia_ton_kho_bds_pct": None if not dd or a is None else round(a / dd * 100, 1),
                    "xu_huong_8q_ty": {lui(p, i): ty(tong(bs, TRA_TRUOC, lui(p, i))) for i in range(7, -1, -1)}}
    k1 = g is not None and g >= c["tra_truoc_tang_tu_pct"]
    k2 = tl is not None and tl >= c["tra_truoc_tu_pct_doanh_thu_4q"]
    r["vi_sao"].append(f"trả trước (ngắn + dài hạn) {tien(a)} so {tien(b)} cùng kỳ: {pct(g) if g is not None else ly} "
                       f"(bật khi từ +{c['tra_truoc_tang_tu_pct']:g}%); bằng {'—' if tl is None else f'{tl:.1f}%'} "
                       f"doanh thu 4 quý (cần từ {c['tra_truoc_tu_pct_doanh_thu_4q']:g}%)")
    l1 = lop1(chuoi_tong(bs, TRA_TRUOC, p, cfg), g, "tang", "tang_truong_pct", cfg, "số dư cuối quý so cùng kỳ")
    r["lop1"] = l1
    ty_, mo_ta = trong_yeu_tien(bs, (a or 0) - (b or 0), p, cfg)
    r["so_lieu"]["trong_yeu_mo_ta"] = mo_ta
    r["pham_vi"] = "số dư trả trước; trả trước tăng không đồng nghĩa doanh thu chắc chắn tăng"
    r["chua_kiem"].append("tiến độ bàn giao, tiền hoàn trả khách [Cần PDF]")
    return ket_trang_thai(r, k1 and k2, l1["ket_luan"], ty_, "Thiếu điều kiện cần", toi_da_tb=True)


def A2(bs, p, cfg):
    c = cfg["A2"]
    r = _rec("A2", "Dự án bất động sản sắp ra hàng", "Dự án bất động sản", 4)
    a, b = tong(bs, DO_DANG_BDS, p), tong(bs, DO_DANG_BDS, lui(p, 4))
    g, ly = tang_truong(a, b, bs.get("bsa53", lui(p, 4)), cfg)
    t1, t0 = tong(bs, TRA_TRUOC, p), tong(bs, TRA_TRUOC, lui(p, 4))
    tt_tang = t1 is not None and t0 is not None and t1 > t0
    r["so_lieu"] = {"so_goc_tung_dong_ty": so_goc(bs, DO_DANG_BDS, p), "ton_kho_bds_noc19_noc24_ty": ty(a), "cung_ky_ty": ty(b), "tang_pct": g, "tra_truoc_ty": ty(t1),
                    "tra_truoc_cung_ky_ty": ty(t0)}
    bat = g is not None and g >= c["do_dang_tang_tu_pct"] and tt_tang
    r["vi_sao"].append(f"tồn kho bất động sản (dở dang noc19 + hàng BĐS noc24) {tien(a)} so {tien(b)} cùng kỳ: {pct(g) if g is not None else ly} "
                       f"(bật khi từ +{c['do_dang_tang_tu_pct']:g}%); trả trước {tien(t0)} → {tien(t1)}: "
                       f"{'tăng' if tt_tang else 'không tăng (điều kiện cần trả trước cũng tăng không đạt)'}")
    l1 = lop1(chuoi_tong(bs, DO_DANG_BDS, p, cfg), g, "tang", "tang_truong_pct", cfg, "số dư cuối quý so cùng kỳ")
    r["lop1"] = l1
    ty_, mo_ta = trong_yeu_tien(bs, (a or 0) - (b or 0), p, cfg)
    r["so_lieu"]["trong_yeu_mo_ta"] = mo_ta
    r["pham_vi"] = "số dư tồn kho bất động sản và trả trước; gồm cả quỹ đất, chưa tách dự án"
    r["chua_kiem"].append("pháp lý, tiến độ, sản phẩm đủ điều kiện bán [Cần PDF]")
    return ket_trang_thai(r, bat, l1["ket_luan"], ty_, "Thiếu điều kiện cần", toi_da_tb=True)


def B3a(bs, p, cfg):
    c = cfg["B3a"]
    r = _rec("B3a", "Ứng trước nhà cung cấp tăng bất thường", "Dòng tiền ra ngoài hoạt động", 2)
    return _b3(bs, p, cfg, r, ("bsa10",), c["tang_tu_pct"], c["tu_pct_von_chu"],
               "có thể là hoạt động bình thường (đặt cọc dự án); đối tượng, hàng hóa nhận về [Cần PDF]")


def B3b(bs, p, cfg):
    c = cfg["B3b"]
    r = _rec("B3b", "Phải thu khác tăng mạnh", "Dòng tiền ra ngoài hoạt động", 2)
    return _b3(bs, p, cfg, r, ("bsa13", "bsa27"), c["tang_tu_pct"], c["tu_pct_von_chu"],
               "nội dung phải thu khác [Cần PDF]")


def B3d(bs, p, cfg):
    c = cfg["B3d"]
    r = _rec("B3d", "Khoản cho vay tăng", "Dòng tiền ra ngoài hoạt động", 2)
    return _b3(bs, p, cfg, r, ("bsa159", "bsa162"), c["tang_tu_pct"], c["tu_pct_von_chu"],
               "đối tượng vay [Cần PDF]; chưa tách được tăng do cho vay mới với tăng do đổi phân loại hoặc phạm vi hợp nhất",
               gom_0_la_thieu=True, theo_muc_tang=True)


def _b3(bs, p, cfg, r, fields, tang_tu, tu_pct_vc, ghi_chu, gom_0_la_thieu=False, theo_muc_tang=False):
    """theo_muc_tang=False: số dư / vốn chủ (B3a, B3b). True: phần tăng thêm / vốn chủ kỳ này (B3d, Anh chốt 09/12)."""
    a, b = tong(bs, fields, p), tong(bs, fields, lui(p, 4))
    vc = bs.get("bsa78", p)
    if gom_0_la_thieu and not a and b:
        r["so_lieu"] = {"so_du_ty": ty(a), "cung_ky_ty": ty(b)}
        r["vi_sao"].append(f"{'+'.join(fields)} về 0 từ {tien(b)}: VCI có thể ngừng ghi trường này (độ đủ một phần), "
                           "không kết luận khoản cho vay đã thu về")
        r["lop1"] = None
        return ket_trang_thai(r, False, "Không", None, "Không", du_lieu="Một phần")
    g, ly = tang_truong(a, b, bs.get("bsa53", lui(p, 4)), cfg)
    tu_so = (None if a is None or b is None else a - b) if theo_muc_tang else a
    tl = None if not vc or tu_so is None else tu_so / vc * 100
    ten_tl = "phần tăng thêm bằng" if theo_muc_tang else "bằng"
    r["so_lieu"] = {"so_du_ty": ty(a), "cung_ky_ty": ty(b), "tang_pct": g,
                    ("muc_tang_chia_von_chu_pct" if theo_muc_tang else "chia_von_chu_pct"): None if tl is None else round(tl, 1)}
    bat = g is not None and g >= tang_tu and tl is not None and tl >= tu_pct_vc
    r["vi_sao"].append(f"{'+'.join(fields)} {tien(a)} so {tien(b)} cùng kỳ: {pct(g) if g is not None else ly} "
                       f"(bật khi từ +{tang_tu:g}%); {ten_tl} {'—' if tl is None else f'{tl:.1f}%'} vốn chủ "
                       f"(cần từ {tu_pct_vc:g}%; bật khi đạt cả hai)")
    l1 = lop1(chuoi_tong(bs, fields, p, cfg), g, "tang", "tang_truong_pct", cfg, "số dư cuối quý so cùng kỳ")
    r["lop1"] = l1
    ty_, mo_ta = trong_yeu_tien(bs, (a or 0) - (b or 0), p, cfg)
    r["so_lieu"]["trong_yeu_mo_ta"] = mo_ta
    r["chua_kiem"].append(ghi_chu + "; chỉ cảnh báo, không gọi tên bên liên quan")
    if theo_muc_tang:  # B3d: câu giới hạn dữ liệu theo lời Anh 09/12, không ước đoán nguyên nhân
        r["pham_vi"] = ("dữ liệu VCI hiện chưa đủ để phân biệt khoản cho vay mới với biến động do phân loại lại. "
                        "Chưa xác nhận nguyên nhân tăng.")
        if bat:
            r["vi_sao"].append("Khoản cho vay tăng bất thường; " + r["pham_vi"])
    return ket_trang_thai(r, bat, l1["ket_luan"], ty_, "Thiếu điều kiện cần", toi_da_tb=True)


def B4_BDS(bs, p, cfg):
    c = cfg["B4_BDS"]
    r = _rec("B4", "Tồn kho phình mà không bán được (bất động sản: tồn kho tăng, trả trước giảm)", "Dự án bất động sản", 4)
    a, b = tong(bs, DO_DANG_BDS, p), tong(bs, DO_DANG_BDS, lui(p, 4))
    g, ly = tang_truong(a, b, bs.get("bsa53", lui(p, 4)), cfg)
    t1, t0 = tong(bs, TRA_TRUOC, p), tong(bs, TRA_TRUOC, lui(p, 4))
    tt_giam = t1 is not None and t0 is not None and t1 < t0
    r["so_lieu"] = {"so_goc_tung_dong_ty": so_goc(bs, DO_DANG_BDS, p), "ton_kho_bds_noc19_noc24_ty": ty(a), "cung_ky_ty": ty(b), "tang_pct": g, "tra_truoc_ty": ty(t1),
                    "tra_truoc_cung_ky_ty": ty(t0)}
    bat = g is not None and g >= c["do_dang_tang_tu_pct"] and tt_giam
    r["vi_sao"].append(f"tồn kho bất động sản (noc19 + noc24) {pct(g) if g is not None else ly} (bật khi từ +{c['do_dang_tang_tu_pct']:g}%) và trả trước "
                       f"{tien(t0)} → {tien(t1)}: {'giảm' if tt_giam else 'không giảm (điều kiện trả trước giảm không đạt)'}")
    l1 = lop1(chuoi_tong(bs, DO_DANG_BDS, p, cfg), g, "tang", "tang_truong_pct", cfg, "số dư cuối quý so cùng kỳ")
    r["lop1"] = l1
    ty_, mo_ta = trong_yeu_tien(bs, (a or 0) - (b or 0), p, cfg)
    r["so_lieu"]["trong_yeu_mo_ta"] = mo_ta
    return ket_trang_thai(r, bat, l1["ket_luan"], ty_, "Thiếu điều kiện cần")


def B6_BDS(bs, p, cfg):
    """B6 nới cho bất động sản: chỉ bật khi CFO 8 quý âm (và LNST 8 quý dương)."""
    r = _rec("B6", "Lãi không ra tiền nhiều quý (bất động sản: CFO 8 quý âm)", "Vốn lưu động", 4)
    c1, c0 = bs.ttm("cfa18", p), bs.ttm("cfa18", lui(p, 4))
    l1_, l0 = bs.ttm("isa20", p), bs.ttm("isa20", lui(p, 4))
    cfo8 = None if c1 is None or c0 is None else c1 + c0
    ln8 = None if l1_ is None or l0 is None else l1_ + l0
    r["so_lieu"] = {"cfo_8q_ty": ty(cfo8), "lnst_8q_ty": ty(ln8)}
    if ln8 is None or ln8 <= 0 or cfo8 is None:
        r["vi_sao"].append("LNST 8 quý không dương hoặc thiếu số: không tính")
        bat = False
    else:
        bat = cfo8 < 0
        r["vi_sao"].append(f"CFO 8 quý {tien(cfo8)}, LNST 8 quý {tien(ln8)} (bất động sản chỉ bật khi CFO 8 quý âm)")
    r["lop1"] = None
    return ket_trang_thai(r, bat, "Không áp dụng lớp 1 (mức tuyệt đối)", "Vừa" if bat else None, "Có" if bat else "Không")


# ------------------------------------------------------------------ dịch vụ, CNTT (và xây lắp)
DT_CHUA_TH = ("bsa167", "bsa76")  # doanh thu chưa thực hiện ngắn hạn + dài hạn


def A5(bs, p, cfg):
    c = cfg["A5"]
    r = _rec("A5", "Đã thu tiền, chưa ghi doanh thu", "Đơn hàng", 2)
    a, b = tong(bs, DT_CHUA_TH, p), tong(bs, DT_CHUA_TH, lui(p, 4))
    g, ly = tang_truong(a, b, bs.get("bsa53", lui(p, 4)), cfg)
    tl = _ty_le_dt(a, bs.ttm("isa3", p))
    r["so_lieu"] = {"dt_chua_thuc_hien_ty": ty(a), "cung_ky_ty": ty(b), "tang_pct": g,
                    "chia_dt_4q_pct": None if tl is None else round(tl, 1)}
    bat = (g is not None and g >= c["dt_chua_thuc_hien_tang_tu_pct"] and tl is not None
           and tl >= c["tu_pct_doanh_thu_4q"])
    r["vi_sao"].append(f"doanh thu chưa thực hiện {tien(a)} so {tien(b)} cùng kỳ: {pct(g) if g is not None else ly} "
                       f"(bật khi từ +{c['dt_chua_thuc_hien_tang_tu_pct']:g}%); bằng {'—' if tl is None else f'{tl:.1f}%'} "
                       f"doanh thu 4 quý (cần từ {c['tu_pct_doanh_thu_4q']:g}%)")
    l1 = lop1(chuoi_tong(bs, DT_CHUA_TH, p, cfg), g, "tang", "tang_truong_pct", cfg, "số dư cuối quý so cùng kỳ")
    r["lop1"] = l1
    ty_, mo_ta = trong_yeu_tien(bs, (a or 0) - (b or 0), p, cfg)
    r["so_lieu"]["trong_yeu_mo_ta"] = mo_ta
    r["chua_kiem"].append("nghĩa vụ còn phải thực hiện [Cần PDF]")
    return ket_trang_thai(r, bat, l1["ket_luan"], ty_, "Thiếu điều kiện cần")


def A6(bs, p, cfg):
    c = cfg["A6"]
    r = _rec("A6", "Hợp đồng đang làm chưa nghiệm thu (CNTT, xây lắp)", "Đơn hàng", 2)
    a, b = bs.get("noc19", p), bs.get("noc19", lui(p, 4))
    g, ly = tang_truong(a, b, bs.get("bsa53", lui(p, 4)), cfg)
    tl = _ty_le_dt(a, bs.ttm("isa3", p))
    r["so_lieu"] = {"do_dang_noc19_ty": ty(a), "cung_ky_ty": ty(b), "tang_pct": g,
                    "chia_dt_4q_pct": None if tl is None else round(tl, 1)}
    bat = g is not None and g >= c["do_dang_tang_tu_pct"] and tl is not None and tl >= c["tu_pct_doanh_thu_4q"]
    r["vi_sao"].append(f"chi phí dở dang (noc19) {tien(a)} so {tien(b)} cùng kỳ: {pct(g) if g is not None else ly} "
                       f"(bật khi từ +{c['do_dang_tang_tu_pct']:g}%); bằng {'—' if tl is None else f'{tl:.1f}%'} "
                       f"doanh thu 4 quý (cần từ {c['tu_pct_doanh_thu_4q']:g}%)")
    l1 = lop1(chuoi_so_du(bs, "noc19", p, cfg), g, "tang", "tang_truong_pct", cfg, "số dư cuối quý so cùng kỳ")
    r["lop1"] = l1
    ty_, mo_ta = trong_yeu_tien(bs, (a or 0) - (b or 0), p, cfg)
    r["so_lieu"]["trong_yeu_mo_ta"] = mo_ta
    r["chua_kiem"].append("nghiệm thu [Cần PDF]")
    return ket_trang_thai(r, bat, l1["ket_luan"], ty_, "Thiếu điều kiện cần", toi_da_tb=True)
