"""Dấu hiệu giai đoạn 1 cho doanh nghiệp sản xuất (thiết kế v9): A1-SX, A3, A4, B1, B2, B4, B5, B6, B7, B8.

Chỉ tính và giải thích vì sao bật / chưa bật. Không gửi Telegram, không đổi nhãn.
Thứ tự xét (mục 5): điều kiện bật -> bất thường (lớp 1) -> trọng yếu -> bản chất -> trạng thái, độ tin cậy.
"""
from __future__ import annotations

import json
import os

from . import PHIEN_BAN_CONG_THUC
from .chi_so import (cfo_ttm, dang_thuc_no_vay, ebitda_ttm, ebit_loi_ttm, kiem_dinh_nghia_nguyen_gia,
                     ky_thuyet_minh_no_vay_gan_nhat, lai_vay_ttm, no_rong, no_vay, nguyen_gia_cua_so, so_ngay)
from .du_lieu import TY, BoSo, kiem_luy_ke_truong, lui
from .thong_ke import lop1

CFG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "nguong_thu_nghiem.json")


def doc_cau_hinh(path: str = CFG_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def ty(v, nd=0):
    return None if v is None else round(v / TY, nd)


def tien(v) -> str:
    """Số tiền tỷ đồng để ghi vào câu giải thích; thiếu số ghi rõ, không làm hỏng câu."""
    return "thiếu số" if v is None else f"{v / TY:,.0f} tỷ"


def pct(v, nd=1) -> str:
    return "—" if v is None else f"{v:+.{nd}f}%"


# ------------------------------------------------------------------ tăng trưởng và chuỗi quan sát
def tang_truong(moi, cu, tong_ts=None, cfg=None):
    """% thay đổi. Kỳ gốc <= 0 hoặc < 1% tổng tài sản: không tính % (mục 4, trường hợp khó)."""
    if moi is None or cu is None:
        return None, "thiếu số"
    if cu <= 0:
        return None, "kỳ gốc bằng 0 hoặc âm: không tính %, chỉ xét chênh lệch tuyệt đối"
    if tong_ts and cfg and cu < cfg["lop1"]["ky_goc_nho_pct_tong_tai_san"] / 100 * tong_ts:
        return None, "kỳ gốc dưới 1% tổng tài sản: mới phát sinh, không tính %"
    return (moi - cu) / cu * 100, None


def chuoi_so_du(bs: BoSo, field: str, p: str, cfg):
    """Quan sát loại 'số dư cuối quý so cùng kỳ' cho mọi kỳ TRƯỚC p (không gồm p)."""
    out = []
    for k in bs.ky_list:
        if k >= p:
            break
        g, _ = tang_truong(bs.get(field, k), bs.get(field, lui(k, 4)), bs.get("bsa53", lui(k, 4)), cfg)
        if g is not None:
            out.append((k, g))
    return out


def chuoi_ham(bs: BoSo, fn, p: str):
    """Quan sát từ một hàm fn(k) -> số, cho mọi kỳ trước p."""
    out = []
    for k in bs.ky_list:
        if k >= p:
            break
        v = fn(k)
        if v is not None:
            out.append((k, v))
    return out


def tt_ttm(bs: BoSo, fn_ttm, k: str, cfg):
    g, _ = tang_truong(fn_ttm(k), fn_ttm(lui(k, 4)))
    return g


def trong_yeu_tien(bs: BoSo, so_tien: float, p: str, cfg) -> tuple[str, str]:
    c = cfg["trong_yeu"]["gia_tri_tien"]
    dt, ts, vc, ln = bs.ttm("isa3", p), bs.get("bsa53", p), bs.get("bsa78", p), bs.ttm("isa20", p)
    a = abs(so_tien)
    ty_le = {"doanh_thu_4q": None if not dt else a / dt * 100, "tong_tai_san": None if not ts else a / ts * 100,
             "von_chu": None if not vc else a / vc * 100, "loi_nhuan_4q": None if not ln or ln <= 0 else a / ln * 100}
    mo_ta = ", ".join(f"{k} {v:.1f}%" for k, v in ty_le.items() if v is not None)
    L = c["lon"]
    if ((ty_le["doanh_thu_4q"] or 0) >= L["pct_doanh_thu_4q"] or (ty_le["tong_tai_san"] or 0) >= L["pct_tong_tai_san"]
            or (ty_le["von_chu"] or 0) >= L["pct_von_chu"] or (ty_le["loi_nhuan_4q"] or 0) >= L["pct_loi_nhuan_4q"]):
        return "Lớn", mo_ta
    V = c["vua"]
    if (ty_le["doanh_thu_4q"] or 0) >= V["pct_doanh_thu_4q"] or (ty_le["tong_tai_san"] or 0) >= V["pct_tong_tai_san"]:
        return "Vừa", mo_ta
    return "Nhỏ", mo_ta


def ket_trang_thai(rec: dict, bat: bool, bat_thuong: str, trong_yeu: str | None, ban_chat: str,
                   du_lieu: str = "Đủ", toi_da_tb: bool = False) -> dict:
    """Mục 5: bất thường xét trước; trọng yếu Nhỏ chỉ Watch trên webapp; thêm bản chất Có = Signal."""
    rec.update({"dieu_kien_bat": bat, "bat_thuong": bat_thuong, "trong_yeu": trong_yeu, "ban_chat": ban_chat,
                "du_lieu": du_lieu})
    if du_lieu == "Thiếu nhiều":
        rec["trang_thai"] = "Chưa đủ dữ liệu"
        return rec
    if not bat:
        rec["trang_thai"] = "Không bật"
        return rec
    if bat_thuong == "Không":
        rec["trang_thai"] = "Không bật"
        l1 = rec.get("lop1") or {}
        chi_tiet = (f" (giá trị {l1['gia_tri']:.2f}; {l1['so_quan_sat']} quan sát; trung vị {l1.get('trung_vi', 0):.2f}; "
                    f"P90 {l1['p_tren']:.2f}; P10 {l1['p_duoi']:.2f}; 3 MAD = {l1['nguong_mad']:.2f})"
                    if l1.get("p_tren") is not None and l1.get("gia_tri") is not None else "")
        rec["vi_sao"].append("điều kiện bật đạt nhưng không bất thường so với lịch sử riêng" + chi_tiet +
                             ": dừng (mục 5 bước 1)")
        return rec
    if trong_yeu == "Nhỏ":
        rec["trang_thai"] = "Watch"
        rec["vi_sao"].append("trọng yếu Nhỏ: chỉ lưu Watch trên webapp")
    else:
        rec["trang_thai"] = "Signal" if ban_chat == "Có" else "Watch"
    lich_su_12 = bat_thuong == "Có theo lịch sử" and (rec.get("lop1") or {}).get("so_quan_sat", 0) >= 12
    if du_lieu == "Đủ" and ban_chat == "Có" and lich_su_12 and not toi_da_tb:
        rec["do_tin_cay"] = "Cao"
    elif du_lieu == "Thiếu nhiều":
        rec["do_tin_cay"] = "Thấp"
    else:
        rec["do_tin_cay"] = "Trung bình"
    rec["muc_tac_dong"] = trong_yeu
    return rec


def _rec(ma, ten, nhom_nguyen_nhan, do_gan):
    return {"ma": ma, "ten": ten, "chuoi_nguyen_nhan": nhom_nguyen_nhan, "do_gan_quy": do_gan,
            "vi_sao": [], "so_lieu": {}, "pham_vi": None, "chua_kiem": []}


# ------------------------------------------------------------------ từng dấu hiệu
def A1_SX(bs, p, cfg):
    r = _rec("A1-SX", "Người mua trả trước tăng mạnh (sản xuất, dịch vụ)", "Đơn hàng", 2)
    a, b = bs.get("bsa58", p), bs.get("bsa58", lui(p, 4))
    g, ly_do = tang_truong(a, b, bs.get("bsa53", lui(p, 4)), cfg)
    dt, dt0 = bs.get("isa3", p), bs.get("isa3", lui(p, 4))
    tl, tl0 = (None if not dt or a is None else a / dt * 100), (None if not dt0 or b is None else b / dt0 * 100)
    r["so_lieu"] = {"tra_truoc_ty": ty(a), "cung_ky_ty": ty(b), "tang_pct": g,
                    "tra_truoc_chia_dt_quy_pct": tl, "cung_ky_pct": tl0}
    bat = g is not None and g >= cfg["A1_SX"]["tra_truoc_tang_tu_pct"] and tl is not None and tl0 is not None and tl > tl0
    r["vi_sao"].append(f"trả trước {tien(a)} so {tien(b)} cùng kỳ: " +
                       (f"{g:+.1f}%" if g is not None else ly_do) + " (bật khi từ +30% và tỷ lệ trên doanh thu quý tăng)")
    l1 = lop1(chuoi_so_du(bs, "bsa58", p, cfg), g, "tang", "tang_truong_pct", cfg, "số dư cuối quý so cùng kỳ")
    r["lop1"] = l1
    ty_, mo_ta = trong_yeu_tien(bs, (a or 0) - (b or 0), p, cfg)
    r["so_lieu"]["trong_yeu_mo_ta"] = mo_ta
    r["pham_vi"] = "chỉ số dư trả trước; hợp đồng, đơn hàng cần PDF"
    r["chua_kiem"].append("đơn hàng, hợp đồng [Cần PDF]")
    return ket_trang_thai(r, bat, l1["ket_luan"], ty_, "Thiếu điều kiện cần", toi_da_tb=True)


def A3(bs, p, cfg):
    c = cfg["A3"]
    w = c["cua_so_quy"]
    p0 = lui(p, w)
    r = _rec("A3", "XDCB chuyển thành tài sản cố định", "Dự án đầu tư lớn", 2)
    x0, x1 = bs.get("bsa188", p0), bs.get("bsa188", p)
    if x0 is None or x1 is None or x0 <= 0:
        r["vi_sao"].append("thiếu số XDCB hoặc XDCB đầu cửa sổ bằng 0")
        return ket_trang_thai(r, False, "Không", None, "Không", du_lieu="Thiếu nhiều")
    giam = x0 - x1
    giam_pct = giam / x0 * 100
    ng = nguyen_gia_cua_so(bs, p0, p)
    dinh_nghia = [kiem_dinh_nghia_nguyen_gia(bs, k) for k in (p0, lui(p, 1), p)]
    dn_ok = all(d.get("khop") for d in dinh_nghia)
    r["so_lieu"] = {"cua_so": f"{p0} → {p}", "xdcb_dau_ty": ty(x0), "xdcb_cuoi_ty": ty(x1), "xdcb_giam_ty": ty(giam),
                    "xdcb_giam_pct": round(giam_pct, 2), "nguyen_gia_tang_gop_ty": ty(ng["tang"]),
                    "nguyen_gia_giam_ty": ty(ng["giam"]), "nguyen_gia_thay_doi_rong_ty": ty(ng["thay_doi_rong"]),
                    "chi_tiet_nguyen_gia": ng["chi_tiet"], "kiem_dinh_nghia_noc37": dinh_nghia}
    bat = giam_pct >= c["xdcb_giam_tu_pct"]
    r["vi_sao"].append(f"XDCB {ty(x0):,.0f} tỷ ({p0}) → {ty(x1):,.0f} tỷ ({p}): "
                       f"{'giảm' if giam_pct >= 0 else 'tăng'} {abs(giam_pct):.1f}% trong cửa sổ "
                       f"{w} quý (bật khi giảm từ {c['xdcb_giam_tu_pct']:g}%)")
    if not bat:
        r["vi_sao"].append("XDCB không giảm đủ trong cửa sổ: A3 không bật")
        r["lop1"] = None
        return ket_trang_thai(r, False, "Không", None, "Không")
    if not dn_ok:
        r["chua_kiem"].append("định nghĩa noc37 (tăng nguyên giá lũy kế) chưa khớp đẳng thức đầu năm + tăng + giảm = cuối kỳ")
    ban_chat = "Không"
    if ng["tang"] is not None and dn_ok:
        ty_le = ng["tang"] / giam * 100
        r["so_lieu"]["tang_nguyen_gia_chia_xdcb_giam_pct"] = round(ty_le, 1)
        if ty_le >= c["nguyen_gia_tang_toi_thieu_pct_phan_giam"]:
            ban_chat = "Có"
            r["vi_sao"].append(f"nguyên giá tăng gộp {ty(ng['tang']):,.0f} tỷ = {ty_le:.0f}% phần XDCB giảm (đạt từ "
                               f"{c['nguyen_gia_tang_toi_thieu_pct_phan_giam']:g}%)")
        else:
            r["vi_sao"].append(f"nguyên giá tăng gộp chỉ {ty_le:.0f}% phần XDCB giảm: có thể xóa sổ, thoái dự án, "
                               "đổi phân loại; cần đọc thuyết minh, không gọi là hoàn thành")
    else:
        r["vi_sao"].append("chưa có số tăng nguyên giá gộp đã xác minh: không khẳng định XDCB đã chuyển thành TSCĐ")
    r["chua_kiem"].append("biên bản bàn giao, thanh lý, xóa sổ [Cần PDF]")
    r["pham_vi"] = "XDCB và nguyên giá TSCĐ trên VCI; tăng nguyên giá gồm cả mua sắm mới, không chỉ XDCB chuyển sang"
    l1 = lop1(chuoi_so_du(bs, "bsa188", p, cfg), (x1 - (bs.get("bsa188", lui(p, 4)) or 0)) /
              (bs.get("bsa188", lui(p, 4)) or 1) * 100 if bs.get("bsa188", lui(p, 4)) else None,
              "hai_phia", "tang_truong_pct", cfg, "số dư cuối quý so cùng kỳ")
    r["lop1"] = l1
    ty_, mo_ta = trong_yeu_tien(bs, giam, p, cfg)
    r["so_lieu"]["trong_yeu_mo_ta"] = mo_ta
    # A3 dùng cửa sổ 2 quý; lớp 1 trên chuỗi cùng kỳ chỉ để tham khảo, bất thường lấy theo quy mô cửa sổ
    bt = l1["ket_luan"] if l1["ket_luan"] != "Không" else "Có theo quy mô (chưa đủ lịch sử)"
    return ket_trang_thai(r, bat, bt, ty_, ban_chat, toi_da_tb=True)


def A4(bs, p, cfg):
    r = _rec("A4", "Đang đầu tư mở rộng", "Dự án đầu tư lớn", 4)
    capex = bs.ttm("cfa19", p, dau=-1.0)
    kh = bs.ttm("cfa2", p)
    x, ts = bs.get("bsa188", p), bs.get("bsa53", p)
    k1 = capex is not None and kh and capex >= cfg["A4"]["capex_chia_khau_hao_tu"] * kh
    k2 = x is not None and ts and x / ts * 100 >= cfg["A4"]["xdcb_tu_pct_tong_tai_san"]
    r["so_lieu"] = {"capex_4q_ty": ty(capex), "khau_hao_4q_ty": ty(kh),
                    "capex_chia_khau_hao": None if not kh or capex is None else round(capex / kh, 2),
                    "xdcb_chia_tong_ts_pct": None if not ts or x is None else round(x / ts * 100, 2)}
    r["vi_sao"].append(f"capex 4 quý / khấu hao = {r['so_lieu']['capex_chia_khau_hao']} (bật khi từ 2); "
                       f"XDCB / tổng tài sản = {r['so_lieu']['xdcb_chia_tong_ts_pct']}% (bật khi từ 10%)")
    r["lop1"] = None
    ty_, _ = trong_yeu_tien(bs, x or 0, p, cfg)
    return ket_trang_thai(r, bool(k1 or k2), "Có theo quy mô (chưa đủ lịch sử)" if (k1 or k2) else "Không",
                          ty_, "Thiếu điều kiện cần", toi_da_tb=True)


def B1(bs, p, cfg):
    r = _rec("B1", "Vay ngắn hạn (gồm vay dài hạn đến hạn) lớn hơn tiền", "Khả năng trả nợ", 2)
    v = bs.get("bsa56", p)
    tien = (bs.get("bsa2", p) or 0) + (bs.get("bsa5", p) or 0)
    cfo = bs.ttm("cfa18", p)
    tl = None if not tien else v / tien
    r["so_lieu"] = {"vay_ngan_han_bsa56_ty": ty(v), "tien_va_dtnh_ty": ty(tien), "ty_le": None if tl is None else round(tl, 2),
                    "cfo_4q_ty": ty(cfo)}
    bat = tl is not None and tl >= cfg["B1"]["vay_nh_chia_tien_tu"] and cfo is not None and cfo < 0
    r["vi_sao"].append(f"vay ngắn hạn / (tiền + đầu tư ngắn hạn) = {r['so_lieu']['ty_le']} "
                       f"({'đạt' if tl is not None and tl >= cfg['B1']['vay_nh_chia_tien_tu'] else 'chưa đạt'} mốc "
                       f"{cfg['B1']['vay_nh_chia_tien_tu']:g}); CFO 4 quý = {ty(cfo):,.0f} tỷ "
                       f"({'âm' if cfo is not None and cfo < 0 else 'dương: điều kiện CFO âm không đạt'})")
    r["pham_vi"] = "bsa56 gồm vay dài hạn đến hạn (noc67); trái phiếu đến hạn không tách được; không phải tổng nghĩa vụ đến hạn"
    r["chua_kiem"] += ["tiền bị hạn chế, cầm cố", "lịch đáo hạn [Cần PDF]"]
    r["lop1"] = None
    return ket_trang_thai(r, bat, "Không áp dụng lớp 1 (mức tuyệt đối)", "Vừa" if bat else None,
                          "Có" if bat else "Không", toi_da_tb=True)


def B2(bs, p, cfg):
    r = _rec("B2", "Phải thu khách hàng tăng nhanh hơn doanh thu", "Vốn lưu động", 2)
    a, b = bs.get("bsa9", p), bs.get("bsa9", lui(p, 4))
    g, ly = tang_truong(a, b, bs.get("bsa53", lui(p, 4)), cfg)
    gdt, _ = tang_truong(bs.ttm("isa3", p), bs.ttm("isa3", lui(p, 4)))
    n1, n0 = so_ngay(bs, p), so_ngay(bs, lui(p, 4))
    ddso = None if n1["dso"] is None or n0["dso"] is None else n1["dso"] - n0["dso"]
    r["so_lieu"] = {"phai_thu_ty": ty(a), "cung_ky_ty": ty(b), "phai_thu_tang_pct": g, "doanh_thu_4q_tang_pct": gdt,
                    "dso": n1["dso"], "dso_cung_ky": n0["dso"], "dso_doi_ngay": ddso}
    chenh = None if g is None or gdt is None else g - gdt
    bat = (chenh is not None and chenh >= cfg["B2"]["chenh_tang_truong_tu_diem"] and ddso is not None
           and ddso >= cfg["B2"]["dso_tang_tu_ngay"])
    r["vi_sao"].append(f"phải thu {g:+.1f}% so doanh thu 4 quý {gdt:+.1f}%: chênh {chenh:+.1f} điểm (bật khi từ 20); "
                       f"DSO đổi {ddso:+.1f} ngày (bật khi từ +15)" if chenh is not None and ddso is not None else
                       f"thiếu số: {ly}")
    l1 = lop1(chuoi_so_du(bs, "bsa9", p, cfg), g, "tang", "tang_truong_pct", cfg, "số dư cuối quý so cùng kỳ")
    r["lop1"] = l1
    ty_, mo_ta = trong_yeu_tien(bs, (a or 0) - (b or 0), p, cfg)
    r["so_lieu"]["trong_yeu_mo_ta"] = mo_ta
    r["chua_kiem"].append("tuổi nợ [Cần PDF]; chỉ cảnh báo, không kết luận nợ xấu")
    return ket_trang_thai(r, bat, l1["ket_luan"], ty_, "Có" if bat else "Không")


def B4_SX(bs, p, cfg):
    r = _rec("B4", "Tồn kho phình mà không bán được (sản xuất: thành phẩm)", "Vốn lưu động", 2)
    a, b = bs.get("noc20", p), bs.get("noc20", lui(p, 4))
    g, ly = tang_truong(a, b, bs.get("bsa53", lui(p, 4)), cfg)
    gdt, _ = tang_truong(bs.ttm("isa3", p), bs.ttm("isa3", lui(p, 4)))
    chenh = None if g is None or gdt is None else g - gdt
    tk, tk0 = bs.get("bsa16", p), bs.get("bsa16", lui(p, 4))
    gtk, _ = tang_truong(tk, tk0)
    r["so_lieu"] = {"thanh_pham_ty": ty(a), "cung_ky_ty": ty(b), "thanh_pham_tang_pct": g,
                    "doanh_thu_4q_tang_pct": gdt, "ton_kho_bsa16_ty": ty(tk), "ton_kho_cung_ky_ty": ty(tk0),
                    "ton_kho_tang_pct": gtk, "nguyen_lieu_noc17_ty": ty(bs.get("noc17", p)),
                    "nguyen_lieu_cung_ky_ty": ty(bs.get("noc17", lui(p, 4)))}
    bat = chenh is not None and chenh >= cfg["B4_SX"]["chenh_thanh_pham_doanh_thu_tu_diem"]
    r["vi_sao"].append(f"thành phẩm {g:+.1f}% so doanh thu 4 quý {gdt:+.1f}%: chênh {chenh:+.1f} điểm (bật khi từ 25). "
                       "Nguyên liệu tăng chỉ ghi chú (có thể tích trữ)" if chenh is not None else f"thiếu số: {ly}")
    l1 = lop1(chuoi_so_du(bs, "noc20", p, cfg), g, "tang", "tang_truong_pct", cfg, "số dư cuối quý so cùng kỳ")
    r["lop1"] = l1
    ty_, mo_ta = trong_yeu_tien(bs, (a or 0) - (b or 0), p, cfg)
    r["so_lieu"]["trong_yeu_mo_ta"] = mo_ta
    return ket_trang_thai(r, bat, l1["ket_luan"], ty_, "Thiếu điều kiện cần")


B5_TRUONG = {"noc125": "cổ tức", "noc127": "lãi tỷ giá đã thực hiện", "noc128": "lãi tỷ giá chưa thực hiện",
             "noc155": "lãi thanh lý đầu tư", "noc130": "doanh thu tài chính khác"}


def B5(bs, p, cfg):
    r = _rec("B5", "Thu nhập ngoài hoạt động cốt lõi, không đều", "Thu nhập ngoài cốt lõi, không đều", 2)
    kieu = {f: kiem_luy_ke_truong(bs, f) for f in list(B5_TRUONG) + ["noc122"]}
    tp = {}
    for f, ten in B5_TRUONG.items():
        tp[f"{f} {ten}"] = bs.ttm(f, p) if kieu[f] in ("rieng_quy", "chua_xac_nhan") else None
    tp["isa102 lãi liên doanh"] = bs.ttm("isa102", p)
    tp["isa14 thu nhập khác ròng"] = bs.ttm("isa14", p)
    tong = sum(v for v in tp.values() if v is not None)
    pbt = bs.ttm("isa16", p)
    tl = None if not pbt or pbt <= 0 else tong / pbt * 100
    r["so_lieu"] = {"thanh_phan_4q_ty": {k: ty(v, 1) for k, v in tp.items()}, "tong_4q_ty": ty(tong),
                    "ln_truoc_thue_4q_ty": ty(pbt), "ty_le_pct": None if tl is None else round(tl, 1),
                    "kieu_so_thuyet_minh": kieu, "lai_tien_gui_noc123_khong_tinh_4q_ty": ty(bs.ttm("noc123", p))}
    qs = {lui(p, i): bs.get("noc155", lui(p, i)) for i in range(4)}
    r["so_lieu"]["noc155_theo_quy_ty"] = {k: ty(v) for k, v in qs.items()}
    bat = tl is not None and tl >= cfg["B5"]["tu_pct_ln_truoc_thue"]
    r["vi_sao"].append(f"thu nhập ngoài cốt lõi 4 quý {ty(tong):,.0f} tỷ / LN trước thuế 4 quý {ty(pbt):,.0f} tỷ = "
                       f"{tl:.1f}% (bật khi từ 30%)" if tl is not None else "LN trước thuế 4 quý không dương")
    r["chua_kiem"].append("chỉ gọi 'một lần' khi đã kiểm không lặp lại trong lịch sử")
    r["lop1"] = None
    return ket_trang_thai(r, bat, "Không áp dụng lớp 1 (tỷ lệ tuyệt đối)", "Vừa" if bat else None,
                          "Có" if bat else "Không")


def B6(bs, p, cfg):
    r = _rec("B6", "Lãi không ra tiền nhiều quý", "Vốn lưu động", 2)
    cfo8 = None if bs.ttm("cfa18", p) is None or bs.ttm("cfa18", lui(p, 4)) is None else bs.ttm("cfa18", p) + bs.ttm("cfa18", lui(p, 4))
    ln8 = None if bs.ttm("isa20", p) is None or bs.ttm("isa20", lui(p, 4)) is None else bs.ttm("isa20", p) + bs.ttm("isa20", lui(p, 4))
    tl = None if not ln8 or ln8 <= 0 or cfo8 is None else cfo8 / ln8 * 100
    r["so_lieu"] = {"cfo_8q_ty": ty(cfo8), "lnst_8q_ty": ty(ln8), "cfo_chia_ln_pct": None if tl is None else round(tl, 1)}
    bat = tl is not None and tl < cfg["B6"]["cfo_chia_ln_8q_duoi_pct"]
    r["vi_sao"].append(f"CFO 8 quý / LNST 8 quý = {tl:.1f}% (bật khi dưới 50%, chỉ khi LN 8 quý dương)"
                       if tl is not None else "LNST 8 quý không dương hoặc thiếu số: không tính")
    r["lop1"] = None
    return ket_trang_thai(r, bat, "Không áp dụng lớp 1 (tỷ lệ tuyệt đối)", "Vừa" if bat else None,
                          "Có" if bat else "Không")


def B7(bs, p, cfg):
    """Hai cờ riêng: (a) hoạt động và khả năng trả lãi, (b) đòn bẩy. Mỗi cờ có câu nguyên nhân."""
    c, ty_cfg = cfg["B7"], cfg["trong_yeu"]
    r = _rec("B7", "Khả năng trả nợ yếu đi", "Dự án đầu tư lớn", 2)
    eb = ebitda_ttm(bs, p)
    lv = lai_vay_ttm(bs, p)
    nv = no_vay(bs, p)
    nr = no_rong(bs, p)
    cf = cfo_ttm(bs, p)
    E, L, N, NR, CF = eb["gia_tri"], lv["gia_tri"], nv["gia_tri"], nr["gia_tri"], cf["gia_tri"]
    # tỷ số chỉ tính khi mẫu số có nghĩa
    e_l = E / L if (E is not None and L is not None and L > 0) else None
    nr_e = NR / E if (E is not None and NR is not None and E > 0 and NR > 0) else None
    cf_n = CF / N * 100 if (CF is not None and N is not None and N > 0) else None
    r["so_lieu"] = {"ebit_loi_4q_ty": ty(eb["ebit_loi"]), "khau_hao_4q_ty": ty(eb["khau_hao"]), "ebitda_4q_ty": ty(E),
                    "lai_vay_4q_ty": ty(L), "no_vay_ty": ty(N), "no_rong_ty": ty(NR), "cfo_4q_ty": ty(CF),
                    "ebitda_chia_lai_vay": None if e_l is None else round(e_l, 2),
                    "no_rong_chia_ebitda": None if nr_e is None else round(nr_e, 2),
                    "no_rong_chi_tiet": {k: (ty(v) if isinstance(v, (int, float)) else v) for k, v in nr.items()
                                         if k not in ("thanh_phan_tien", "thanh_phan_dau_tu_ngan_han")},
                    "thanh_phan_tien_ty": {k: ty(v) for k, v in nr["thanh_phan_tien"].items()},
                    "thanh_phan_dau_tu_ngan_han_ty": {k: ty(v) for k, v in nr["thanh_phan_dau_tu_ngan_han"].items()}}
    # (a)
    co_a, ly_a, muc_a = False, [], None
    if E is not None and E <= 0 and (L or 0) > 0 and (N or 0) > 0:
        co_a, muc_a = True, "Lớn"
        ly_a.append("kinh doanh lỗ ở cấp EBITDA, có chi phí lãi vay và nợ vay")
    elif e_l is not None:
        if e_l < ty_cfg["ebitda_lai_vay_lan"]["rui_ro_lon_duoi"]:
            muc_a = "Lớn"
        elif e_l < ty_cfg["ebitda_lai_vay_lan"]["rui_ro_vua_duoi"]:
            muc_a = "Vừa"
        if e_l < c["ebitda_lai_vay_duoi"]:
            co_a = True
            ly_a.append(f"EBITDA chỉ gấp {e_l:.2f} lần lãi vay (dưới {c['ebitda_lai_vay_duoi']:g})")
        else:
            ly_a.append(f"EBITDA gấp {e_l:.2f} lần lãi vay (từ {c['ebitda_lai_vay_duoi']:g} trở lên: chưa có rủi ro trả lãi)")
    elif L is not None and L <= 0:
        ly_a.append("không có chi phí lãi vay dương trong 4 quý: không tính EBITDA/lãi vay")
    else:
        ly_a.append("thiếu số để tính EBITDA/lãi vay")
    # (b) Anh chọn phương án 2 (09/12): CHỈ nợ vay ròng/EBITDA; chỉ khi nợ ròng > 0 và EBITDA 4 quý > 0.
    co_b, ly_b, muc_b, danh_gia_b = False, [], None, None
    t3, t4 = c["no_rong_ebitda_theo_doi_tren"], c["no_rong_ebitda_nghiem_trong_tren"]
    if NR is None or E is None:
        danh_gia_b = "Chưa kết luận"
        ly_b.append("thiếu số nợ vay ròng hoặc EBITDA: chưa kết luận về đòn bẩy")
    elif NR <= 0:
        danh_gia_b = "Không có đòn bẩy ròng"
        ly_b.append("nợ vay ròng âm (tiền và đầu tư ngắn hạn lớn hơn nợ vay): không xếp rủi ro đòn bẩy")
    elif E <= 0:
        danh_gia_b = "Chưa kết luận"
        ly_b.append("EBITDA 4 quý không dương: mẫu số không hợp lệ, không tính nợ ròng/EBITDA; chưa kết luận về đòn bẩy, "
                    "KHÔNG có nghĩa là không có rủi ro (khả năng trả lãi xét ở cờ a)")
    else:
        if nr_e > t4:
            co_b, muc_b = True, "Lớn"
            ly_b.append(f"nợ vay ròng gấp {nr_e:.2f} lần EBITDA (trên {t4:g}: nghiêm trọng)")
        elif nr_e > t3:
            co_b, muc_b = True, "Vừa"
            ly_b.append(f"nợ vay ròng gấp {nr_e:.2f} lần EBITDA (trên {t3:g}: theo dõi)")
        else:
            ly_b.append(f"nợ vay ròng / EBITDA = {nr_e:.2f} lần (không trên {t3:g})")
        danh_gia_b = "Bật" if co_b else "Không bật"
    # Các chỉ báo dưới đây CHỈ theo dõi riêng: không chạm co_b, muc_b (Anh chốt 09/12).
    tdr = cfg["chi_bao_theo_doi_rieng"]
    theo_doi = {"cfo_4q_ty": ty(CF), "cfo_chia_no_vay_pct": None if cf_n is None else round(cf_n, 1),
                "moc_tham_khao_pct": tdr["cfo_chia_no_vay"]["duoi_pct"],
                "duoi_moc": cf_n is not None and cf_n < tdr["cfo_chia_no_vay"]["duoi_pct"],
                "ghi_chu": "chỉ báo theo dõi riêng; không kích hoạt cờ B7 nào"}
    if CF is not None and CF < 0:
        theo_doi["cfo_4q_am_ty"] = ty(CF)
    canh_bao = []
    vc_p = bs.get("bsa78", p)
    # Kỳ hạn và thanh khoản: vay ngắn hạn (bsa56, gồm vay dài hạn đến hạn) so cùng kỳ, kèm B1
    tv = tdr["vay_ngan_han_tang"]
    v1, v0 = bs.get("bsa56", p), bs.get("bsa56", lui(p, 4))
    gv = None if v1 is None or not v0 else (v1 - v0) / v0 * 100
    b1 = B1(bs, p, cfg)["dieu_kien_bat"]
    dat_v = (gv is not None and gv >= tv["tang_tu_pct"] and bool(vc_p) and v1 / vc_p * 100 >= tv["du_no_tu_pct_von_chu"])
    theo_doi["vay_ngan_han"] = {"ten": tv["_ten"], "vay_ngan_han_ty": ty(v1), "cung_ky_ty": ty(v0),
                                "tang_pct": None if gv is None else round(gv, 1),
                                "chia_von_chu_pct": None if v1 is None or not vc_p else round(v1 / vc_p * 100, 1),
                                "dat_nguong": dat_v, "B1_bat": b1}
    if dat_v:
        canh_bao.append(f"{tv['_ten']}: vay ngắn hạn {gv:+.0f}% so cùng kỳ, bằng {v1 / vc_p * 100:.0f}% vốn chủ")
    if b1:
        canh_bao.append(f"{tv['_ten']}: B1 đang bật (vay ngắn hạn lớn so tiền, CFO âm), xét riêng ở B1")
    # Biến động cơ cấu huy động vốn: trái phiếu dài hạn (noc96), chỉ kỳ có thuyết minh và đẳng thức nợ vay khớp
    tt = tdr["trai_phieu_tang"]
    tp_td = {"ten": tt["_ten"], "dat_nguong": False}
    k_tm = ky_thuyet_minh_no_vay_gan_nhat(bs, p)
    if k_tm:
        dt_ = dang_thuc_no_vay(bs, k_tm, c["lech_dang_thuc_no_vay_toi_da_pct"])
        r["so_lieu"]["dang_thuc_no_vay"] = {"ky": k_tm, **{k: (ty(v) if isinstance(v, float) and abs(v) > 1e6 else v)
                                                           for k, v in dt_.items()}}
        tp1, tp0 = bs.get("noc96", k_tm), bs.get("noc96", lui(k_tm, 4))
        tp_td.update({"ky_thuyet_minh": k_tm, "trai_phieu_ty": ty(tp1), "cung_ky_ty": ty(tp0)})
        if dt_["ket_qua"] == "khớp" and tp1 and tp0:
            g = (tp1 - tp0) / tp0 * 100
            vc = bs.get("bsa78", k_tm)
            tp_td.update({"tang_pct": round(g, 1), "chia_von_chu_pct": None if not vc else round(tp1 / vc * 100, 1)})
            if g >= tt["tang_tu_pct"] and vc and tp1 / vc * 100 >= tt["du_no_tu_pct_von_chu"]:
                tp_td["dat_nguong"] = True
                canh_bao.append(f"{tt['_ten']}: trái phiếu dài hạn {g:+.0f}% so cùng kỳ, bằng {tp1 / vc * 100:.0f}% vốn chủ "
                                f"(kỳ thuyết minh {k_tm}); đã nằm trong nợ vay ròng, không cộng thêm")
        elif dt_["ket_qua"] != "khớp":
            tp_td["ghi_chu"] = f"cấu trúc nợ vay kỳ {k_tm} chưa đối chiếu được: không xét trái phiếu"
        elif not tp1:
            tp_td["ghi_chu"] = f"không có trái phiếu dài hạn (noc96 = 0, kỳ thuyết minh {k_tm})"
    else:
        tp_td["ghi_chu"] = "không có thuyết minh nợ vay trong 4 quý gần nhất: không xét trái phiếu"
    theo_doi["trai_phieu"] = tp_td
    theo_doi["canh_bao"] = canh_bao
    r["theo_doi_rieng"] = theo_doi
    r["co_a"] = {"bat": co_a, "muc": muc_a, "nguyen_nhan": ly_a}
    r["co_b"] = {"bat": co_b, "muc": muc_b, "danh_gia": danh_gia_b, "nguyen_nhan": ly_b}
    r["vi_sao"] += [f"(a) {'BẬT' if co_a else 'không bật'}: " + "; ".join(ly_a),
                    f"(b) {'BẬT' if co_b else 'không bật'}: " + "; ".join(ly_b)]
    for cb in canh_bao:
        r["vi_sao"].append(f"theo dõi riêng (không kích hoạt B7): {cb}")
    if cf_n is not None:
        r["vi_sao"].append(f"theo dõi riêng (không kích hoạt B7): CFO 4 quý {tien(CF)} = {cf_n:.1f}% nợ vay"
                           + (f", dưới mốc tham khảo {tdr['cfo_chia_no_vay']['duoi_pct']:g}%" if theo_doi["duoi_moc"] else ""))
    r["pham_vi"] = ("EBITDA từ EBIT lõi; nợ vay ngân hàng và trái phiếu trên bảng cân đối; chưa gồm nợ thuê hoạt động, "
                    "lãi vay vốn hóa, trái phiếu đến hạn: không phải bức tranh đòn bẩy hoàn chỉnh")
    r["chua_kiem"] += ["nợ thuê hoạt động", "lịch đáo hạn 12-24 tháng", "lãi vay vốn hóa [Cần PDF]"]
    r["lop1"] = None
    muc = "Lớn" if "Lớn" in (muc_a, muc_b) else ("Vừa" if (co_a or co_b) else None)
    return ket_trang_thai(r, co_a or co_b, "Không áp dụng lớp 1 (mức tuyệt đối)", muc, "Có" if (co_a or co_b) else "Không",
                          toi_da_tb=True)


B8_TRUONG = ["bsa16", "bsa188", "bsa9", "bsa56", "bsa71", "bsa58", "bsa30"]


def B8(bs, p, cfg):
    r = _rec("B8", "Biến động lớn bất thường (chỉ ghi chú)", "Ghi chú", 0)
    ts1, ts0 = bs.get("bsa53", p), bs.get("bsa53", lui(p, 1))
    dts = None if not ts0 or ts1 is None else (ts1 - ts0) / ts0 * 100
    lon = []
    for f in B8_TRUONG:
        a, b = bs.get(f, p), bs.get(f, lui(p, 1))
        if a is not None and b and ts1 and abs(a - b) >= 0.02 * ts1:
            g = (a - b) / abs(b) * 100
            if abs(g) >= 40:
                lon.append(f"{f} {bs.nhan(f)} {ty(b):,.0f} → {ty(a):,.0f} tỷ ({g:+.0f}% trong 1 quý)")
    r["so_lieu"] = {"tong_ts_doi_quy_pct": None if dts is None else round(dts, 1), "khoan_muc": lon}
    r["vi_sao"].append("; ".join(lon) + ": có thể do hợp nhất, thoái vốn, tái phân loại, cần đọc thuyết minh"
                       if lon else "không khoản mục chính nào đổi từ 40% trong 1 quý")
    r["trang_thai"] = "Chỉ ghi chú" if lon else "Không bật"
    r["lop1"] = None
    return r


DAU_HIEU_SAN_XUAT = [A1_SX, A3, A4, B1, B2, B4_SX, B5, B6, B7, B8]


def nhom_nganh(bs: BoSo) -> str:
    """Nhóm ngành theo hồ sơ VCI (bảng 'Áp dụng theo nhóm ngành', v9 mục 6).
    ngan_hang | chung_khoan | bat_dong_san | dich_vu | san_xuat. Vận tải biển, điện, thép, hóa chất vào sản xuất."""
    pr = bs.profile or {}
    if pr.get("isBank") or pr.get("comTypeCode") == "NH":
        return "ngan_hang"
    if pr.get("comTypeCode") == "CK":
        return "chung_khoan"
    if pr.get("comTypeCode") == "BH":
        return "bao_hiem"
    icb = str(pr.get("icbCodeLv2") or "")
    if icb == "8600":
        return "bat_dong_san"
    if icb in ("9500", "5300", "5500", "5700", "6500"):  # CNTT, bán lẻ, truyền thông, du lịch giải trí, viễn thông
        return "dich_vu"
    return "san_xuat"


def danh_sach_dau_hieu(nhom: str):
    from . import ngan_hang as nh
    from . import nhom_bds_dv as bd
    return {
        "san_xuat": DAU_HIEU_SAN_XUAT,
        "bat_dong_san": [bd.A1_BDS, bd.A2, A4, B1, bd.B3a, bd.B3b, bd.B3d, bd.B4_BDS, bd.B6_BDS, B7, B8],
        "dich_vu": [A1_SX, bd.A5, bd.A6, B2, B5, B6, B8],
        "ngan_hang": [nh.C1, nh.C2, nh.C3, nh.C4],
        # nhóm D (công ty chứng khoán) thuộc giai đoạn 2; bảo hiểm chưa hỗ trợ
        "chung_khoan": [],
        "bao_hiem": [],
    }[nhom]


GHI_CHU_NHOM = {
    "chung_khoan": "Công ty chứng khoán: nhóm D thuộc giai đoạn 2 (thiết kế v9 mục 13). Giai đoạn 1 chỉ kiểm dữ liệu.",
    "bao_hiem": "Bảo hiểm: chưa hỗ trợ.",
    "bat_dong_san": "Bất động sản: A6 đo cùng tồn kho dở dang như A2 nên chỉ tính A2. Tồn kho bất động sản = noc19 + noc24 "
                    "(VCI chuyển số giữa hai dòng theo quý).",
    "ngan_hang": "Ngân hàng: B5 và A14 chưa làm (B5 cần dò trường thu nhập ngoài lãi riêng ngân hàng; A14 thuộc giai đoạn 2).",
}


def chay(bs: BoSo, p: str, cfg: dict | None = None, nhom: str | None = None) -> dict:
    cfg = cfg or doc_cau_hinh()
    nhom = nhom or nhom_nganh(bs)
    return {"ma": bs.sym, "ky": p, "nhom_nganh": nhom, "ghi_chu_nhom": GHI_CHU_NHOM.get(nhom),
            "data_version": bs.data_version, "fetched_at": bs.fetched_at,
            "cong_bo_vci": bs.cong_bo_vci(p), "phien_ban_cong_thuc": PHIEN_BAN_CONG_THUC,
            "phien_ban_cau_hinh": cfg["phien_ban"], "loai_so": bs.loai_so,
            "dau_hieu": [_chay_mot(f, bs, p, cfg) for f in danh_sach_dau_hieu(nhom)]}


def _chay_mot(f, bs, p, cfg):
    """Một dấu hiệu lỗi (thiếu trường ở mã lạ) không làm mất các dấu hiệu khác; ghi rõ là lỗi tính, không đoán."""
    try:
        return f(bs, p, cfg)
    except Exception as e:  # noqa: BLE001
        ten = f.__name__
        ma = {"A1_SX": "A1-SX", "A1_BDS": "A1-BĐS"}.get(ten, ten.split("_")[0])
        return {"ma": ma, "ten": ten, "trang_thai": "Lỗi tính", "vi_sao": [f"{type(e).__name__}: {str(e)[:120]}"],
                "so_lieu": {}, "chua_kiem": []}
