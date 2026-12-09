"""Bài kiểm công thức dấu hiệu báo trước (thiết kế v9 mục 6A). Dữ liệu giả lập, số tính tay ghi trong từng bài.
Chạy: python3 -m pytest -q test_dau_hieu.py  (hoặc python3 test_dau_hieu.py)"""
import copy
import json
import re
import os
import sys

sys.path.insert(0, ".")
from dau_hieu.bang_chi_bao import quan_sat  # noqa: E402
from dau_hieu.chi_so import dang_thuc_no_vay, no_rong, nguyen_gia_cua_so  # noqa: E402
from dau_hieu.dau_hieu import A3, B1, B7, doc_cau_hinh, tang_truong  # noqa: E402
from dau_hieu.du_lieu import BoSo, kiem_luy_ke_truong, lui, phat_sinh_cua_so  # noqa: E402
from dau_hieu.thong_ke import lop1, mad, phan_vi, trung_vi  # noqa: E402

T = 1e9
CFG = doc_cau_hinh()
KY = [f"{y}Q{q}" for y in range(2018, 2027) for q in (1, 2, 3, 4)][:35]  # 2018Q1..2026Q3


def doc_gia(bs_fn=None, is_fn=None, cf_fn=None, note_fn=None, nam_note=None):
    """Tạo ảnh chụp giả: mỗi *_fn(ky, i) trả dict trường -> giá trị (tỷ)."""
    raw = {}
    for sec, fn in (("BALANCE_SHEET", bs_fn), ("INCOME_STATEMENT", is_fn), ("CASH_FLOW", cf_fn), ("NOTE", note_fn)):
        rows, years = [], {}
        for i, k in enumerate(KY):
            y, q = int(k[:4]), int(k[-1])
            vals = {f: v * T for f, v in (fn(k, i) if fn else {}).items()}
            rows.append({"yearReport": y, "lengthReport": q, "publicDate": None, **vals})
            for f, v in vals.items():
                years.setdefault(y, {"yearReport": y, "lengthReport": 5}).setdefault(f, 0)
                years[y][f] += v
        if sec == "NOTE" and nam_note:
            years = {y: {"yearReport": y, "lengthReport": 5, **{f: v * T for f, v in d.items()}} for y, d in nam_note.items()}
        raw[sec] = {"quarters": rows, "years": [v for y, v in years.items() if y < 2026]}
    raw["METRICS"] = {}
    return BoSo({"symbol": "GIA", "data_version": "test", "fetched_at": "2026-12-09", "periods": [], "raw": raw})


# ---------------------------------------------------------------- thống kê
def test_phan_vi_mad_tinh_tay():
    xs = [1, 2, 3, 4, 100]
    assert trung_vi(xs) == 3
    assert mad(xs) == 1  # |x-3| = 2,1,0,1,97 -> trung vị 1
    assert abs(phan_vi(xs, 0.9) - 61.6) < 1e-9  # h = 3.6 -> 4 + 0.6*(100-4)


def test_lop1_ghi_phia_mad_va_khong_kiem_sai_phia():
    ls = [(f"k{i}", 10.0 + (i % 5)) for i in range(20)]  # 10..14, trung vị 12, MAD 1
    up = lop1(ls, 30.0, "tang", "tang_truong_pct", CFG, "số dư cuối quý so cùng kỳ")
    assert up["ket_luan"] == "Có theo lịch sử"
    assert any("cao hơn trung vị" in k for k in up["kich_hoat"])
    down_wrong_side = lop1(ls, -30.0, "tang", "tang_truong_pct", CFG, "x")
    assert down_wrong_side["ket_luan"] == "Không"  # chỉ kiểm phía tăng
    down = lop1(ls, -30.0, "giam", "tang_truong_pct", CFG, "x")
    assert any("thấp hơn trung vị" in k for k in down["kich_hoat"]) and any(k.startswith("P10") for k in down["kich_hoat"])


def test_lop1_moc_quan_sat_va_mad_qua_nho():
    it = [(f"k{i}", 10.0) for i in range(7)]
    r = lop1(it, 50.0, "tang", "tang_truong_pct", CFG, "x")
    assert r["so_quan_sat"] == 7 and r["ket_luan"].startswith("Có theo quy mô")
    r = lop1([(f"k{i}", 10.0) for i in range(10)], 10.5, "tang", "tang_truong_pct", CFG, "x")
    assert r["ket_luan"] == "Không"  # MAD = 0 không được làm 10,5% thành bất thường
    assert any("không dùng phép MAD" in g for g in r["ghi_chu"])
    r = lop1([(f"k{i}", 10.0) for i in range(10)], 45.0, "tang", "tang_truong_pct", CFG, "x")
    assert "ngưỡng tuyệt đối" in r["kich_hoat"][0]  # 8-11 quan sát, MAD quá nhỏ -> ngưỡng tuyệt đối 30


def test_kong_ghi_lich_su_bao_gom_ky_dang_xet():
    bs = doc_gia(bs_fn=lambda k, i: {"bsa16": 100 + i, "bsa53": 1000})
    from dau_hieu.dau_hieu import chuoi_so_du
    ls = chuoi_so_du(bs, "bsa16", "2026Q3", CFG)
    assert all(k < "2026Q3" for k, _ in ls) and len(ls) == 30  # 35 quý − 4 kỳ gốc − kỳ đang xét


def test_khong_tron_quy_va_ttm():
    bs = doc_gia(is_fn=lambda k, i: {"isa5": 10 + i, "isa9": -1, "isa10": -1}, cf_fn=lambda k, i: {"cfa2": 1, "cfa18": 5},
                 bs_fn=lambda k, i: {"bsa53": 1000})
    # quan sát EBIT lõi TTM: TTM so TTM cùng kỳ; 35 quý -> TTM đầu ở quý 4, so được từ quý 8 -> 28 quan sát kể cả kỳ cuối
    ls = [quan_sat(bs, "ebit_loi_ttm", k) for k in bs.ky_list]
    assert sum(v is not None for v in ls) == 28


def test_tang_truong_ky_goc_nho():
    assert tang_truong(50, 5, 1000, CFG)[0] is None  # 5 < 1% tổng tài sản
    assert tang_truong(50, -5)[0] is None
    assert tang_truong(150, 100)[0] == 50


# ---------------------------------------------------------------- thuyết minh lũy kế, A3
def _note_ng(k, i):
    # nguyên giá đầu năm 100; tăng lũy kế theo quý 10, 25, 60, 70; giảm lũy kế −1, −2, −3, −4
    q = int(k[-1])
    tang = {1: 10, 2: 25, 3: 60, 4: 70}[q]
    giam = {1: -1, 2: -2, 3: -3, 4: -4}[q]
    dau = 100 + (int(k[:4]) - 2018) * 66
    return {"noc35": dau + tang + giam, "noc36": dau, "noc37": tang, "noc38": giam}


def test_noc37_la_luy_ke_va_cua_so_vat_nam():
    nam = {y: {"noc37": 70, "noc38": -4} for y in range(2018, 2026)}
    bs = doc_gia(note_fn=_note_ng, nam_note=nam)
    assert kiem_luy_ke_truong(bs, "noc37") == "luy_ke"
    assert phat_sinh_cua_so(bs, "noc37", "2026Q1", "2026Q3")[0] == 50 * T  # 60 − 10
    assert phat_sinh_cua_so(bs, "noc37", "2025Q3", "2026Q1")[0] == (70 - 60 + 10) * T  # (năm − YTD Q3) + YTD Q1


def test_A3_cua_so_hai_quy_giam_tong_cong():
    nam = {y: {"noc37": 70, "noc38": -4} for y in range(2018, 2026)}
    # XDCB 100 ở 2026Q1, 80 ở 2026Q2 (giảm 20%), 40 ở 2026Q3 -> giảm tổng cộng 60% từ t−2
    xd = {"2026Q1": 100, "2026Q2": 80, "2026Q3": 40}
    bs = doc_gia(bs_fn=lambda k, i: {"bsa188": xd.get(k, 100), "bsa53": 2000, "bsa78": 500},
                 is_fn=lambda k, i: {"isa3": 100, "isa20": 10}, note_fn=_note_ng, nam_note=nam)
    r = A3(bs, "2026Q3", CFG)
    assert r["so_lieu"]["xdcb_giam_pct"] == 60.0
    assert r["so_lieu"]["cua_so"] == "2026Q1 → 2026Q3"
    # tăng nguyên giá gộp 50 >= 70% × 60 = 42 -> bản chất Có
    assert r["so_lieu"]["nguyen_gia_tang_gop_ty"] == 50 and r["ban_chat"] == "Có"
    assert r["do_tin_cay"] != "Cao"  # thiếu bằng chứng bàn giao: tối đa Trung bình


def test_A3_xdcb_giam_ma_nguyen_gia_khong_tang():
    nam = {y: {"noc37": 70, "noc38": -4} for y in range(2018, 2026)}
    note = lambda k, i: {**_note_ng(k, i), **({"noc37": 10, "noc35": _note_ng(k, i)["noc36"] + 10 - 3} if k == "2026Q3" else {})}
    xd = {"2026Q1": 100, "2026Q3": 40}
    bs = doc_gia(bs_fn=lambda k, i: {"bsa188": xd.get(k, 100), "bsa53": 2000, "bsa78": 500},
                 is_fn=lambda k, i: {"isa3": 100, "isa20": 10}, note_fn=note, nam_note=nam)
    r = A3(bs, "2026Q3", CFG)
    assert r["ban_chat"] != "Có" and any("cần đọc thuyết minh" in v for v in r["vi_sao"])


# ---------------------------------------------------------------- nợ vay, B7
def _b7(E_quy, lai_quy, vay_nh, vay_dh, tien, dtnh, cfo_quy, note=None):
    return doc_gia(
        bs_fn=lambda k, i: {"bsa56": vay_nh, "bsa71": vay_dh, "bsa2": tien, "bsa5": dtnh, "bsa53": 10000, "bsa78": 3000},
        is_fn=lambda k, i: {"isa5": E_quy, "isa9": 0, "isa10": 0, "isa8": -lai_quy, "isa3": 1000, "isa20": 1},
        cf_fn=lambda k, i: {"cfa2": 0, "cfa18": cfo_quy},
        note_fn=note)


def test_B7_ebitda_am_no_rong_am_chi_bat_a():
    bs = _b7(E_quy=-25, lai_quy=10, vay_nh=1000, vay_dh=1000, tien=3000, dtnh=2000, cfo_quy=100)
    r = B7(bs, "2026Q3", CFG)  # EBITDA −100, nợ ròng −3000 (ví dụ thiết kế)
    assert r["co_a"]["bat"] and not r["co_b"]["bat"]
    assert r["so_lieu"]["no_rong_chia_ebitda"] is None
    assert any("lỗ ở cấp EBITDA" in s for s in r["co_a"]["nguyen_nhan"])
    assert any("nợ vay ròng âm" in s for s in r["co_b"]["nguyen_nhan"])


def test_B7_ebitda_am_no_rong_duong_xet_b_theo_tieu_chi_khac():
    bs = _b7(E_quy=-25, lai_quy=10, vay_nh=1000, vay_dh=4000, tien=100, dtnh=0, cfo_quy=50)
    r = B7(bs, "2026Q3", CFG)
    assert r["co_a"]["bat"]
    assert r["so_lieu"]["no_rong_chia_ebitda"] is None  # EBITDA âm: không tính
    # CFO/nợ vay 200/5000 = 4% dưới mốc 10%, nhưng chỉ theo dõi riêng (Anh chốt 09/12): cờ (b) không bật
    assert r["theo_doi_rieng"]["cfo_chia_no_vay_pct"] == 4.0 and r["theo_doi_rieng"]["duoi_moc"]
    assert not r["co_b"]["bat"]
    # EBITDA <= 0 là mẫu số không hợp lệ: Chưa kết luận, không phải "không có rủi ro"
    assert r["co_b"]["danh_gia"] == "Chưa kết luận"
    assert any("mẫu số không hợp lệ" in s and "KHÔNG có nghĩa là không có rủi ro" in s for s in r["co_b"]["nguyen_nhan"])


def test_B7_cfo_va_B1_khong_kich_hoat_co_b_khi_no_rong_duong():
    # Nợ ròng dương 4900, EBITDA 4 quý 4000 -> 1,23 lần (dưới 4); CFO 4 quý âm; vay ngắn hạn 3000 / tiền 100 (B1 bật).
    bs = _b7(E_quy=1000, lai_quy=10, vay_nh=3000, vay_dh=2000, tien=100, dtnh=0, cfo_quy=-10)
    r = B7(bs, "2026Q3", CFG)
    assert B1(bs, "2026Q3", CFG)["dieu_kien_bat"]
    assert r["theo_doi_rieng"]["cfo_4q_am_ty"] == -40 and r["theo_doi_rieng"]["duoi_moc"]
    assert not r["co_b"]["bat"] and not r["co_a"]["bat"] and r["trang_thai"] == "Không bật"
    assert "cfo_no_vay_duoi_pct" not in CFG["B7"]  # khóa cấu hình đã chuyển ra khỏi B7
    # đối chứng: nợ ròng / EBITDA từ 4 lần thì cờ (b) bật
    bs = _b7(E_quy=250, lai_quy=10, vay_nh=3000, vay_dh=2000, tien=100, dtnh=0, cfo_quy=-10)  # 4900 / 1000 = 4,9
    assert B7(bs, "2026Q3", CFG)["co_b"]["bat"]


def test_B7_chieu_nguong_dung_huong():
    # EBITDA 4 quý 400, lãi vay 4 quý 200 -> 2 lần: rủi ro Vừa, (a) bật vì < 3
    bs = _b7(E_quy=100, lai_quy=50, vay_nh=500, vay_dh=500, tien=0, dtnh=0, cfo_quy=100)
    r = B7(bs, "2026Q3", CFG)
    assert r["so_lieu"]["ebitda_chia_lai_vay"] == 2.0 and r["co_a"]["muc"] == "Vừa" and r["co_a"]["bat"]
    assert r["so_lieu"]["no_rong_chia_ebitda"] == 2.5 and r["co_b"]["muc"] is None  # 1000/400
    # lãi vay bằng 0: không tính tỷ số
    r = B7(_b7(100, 0, 500, 500, 0, 0, 100), "2026Q3", CFG)
    assert r["so_lieu"]["ebitda_chia_lai_vay"] is None
    # nợ vay bằng 0: không tính CFO/nợ vay
    r = B7(_b7(100, 0, 0, 0, 10, 0, 100), "2026Q3", CFG)
    assert r["theo_doi_rieng"]["cfo_chia_no_vay_pct"] is None and not r["co_b"]["bat"]


def test_no_rong_thanh_phan_va_ten_goi():
    bs = _b7(100, 10, 300, 700, 200, 50, 100)
    n = no_rong(bs, "2026Q3")
    assert n["gia_tri"] == 750 * T and n["ten_goi"] == "nợ vay ròng theo bảng cân đối"


def test_thuyet_minh_no_vay_q1_q3_bang_0_la_thieu_so():
    note = lambda k, i: ({"noc65": 300, "noc66": 250, "noc67": 50, "noc93": 700, "noc94": 700, "noc95": 0, "noc96": 0, "noc97": 0, "noc98": 0}
                         if k[-1] in "24" else {"noc65": 0, "noc66": 0, "noc67": 0, "noc93": 0, "noc94": 0})
    bs = _b7(100, 10, 300, 700, 200, 50, 100, note=note)
    assert bs.get("noc67", "2026Q3") is None and bs.get("noc67", "2026Q2") == 50 * T
    d = dang_thuc_no_vay(bs, "2026Q2", 1.0)
    assert d["ket_qua"] == "khớp"
    assert dang_thuc_no_vay(bs, "2026Q3", 1.0)["co_thuyet_minh"] is False


def test_dang_thuc_lech_thi_khong_doi_chieu():
    note = lambda k, i: {"noc65": 300, "noc66": 200, "noc67": 50, "noc93": 700, "noc94": 700, "noc95": 0, "noc96": 0, "noc97": 0, "noc98": 0}
    bs = _b7(100, 10, 300, 700, 200, 50, 100, note=note)
    assert dang_thuc_no_vay(bs, "2026Q2", 1.0)["ket_qua"] == "cấu trúc nợ vay chưa đối chiếu được"


# ---------------------------------------------------------------- bất động sản, dịch vụ, ngân hàng (09/12)
from dau_hieu import nhom_bds_dv as BD  # noqa: E402
from dau_hieu import ngan_hang as NH  # noqa: E402
from dau_hieu.dau_hieu import nhom_nganh  # noqa: E402
from dau_hieu.kiem_du_lieu import kiem  # noqa: E402


def _bds(tra_truoc, noc19, noc24=None, dt=100.0):
    n = len(KY)
    return doc_gia(bs_fn=lambda k, i: {"bsa58": tra_truoc(i), "bsa170": 0.0, "bsa53": 10000.0, "bsa78": 3000.0,
                                       "bsa16": noc19(i) + (noc24(i) if noc24 else 0)},
                   is_fn=lambda k, i: {"isa3": dt},
                   note_fn=lambda k, i: {"noc19": noc19(i), "noc24": noc24(i) if noc24 else 0.0})


def test_A2_dung_noc19_cong_noc24_khi_vci_chuyen_dong():
    # quý 34 (2026Q3) so quý 30 (2025Q3): tồn kho BĐS 1000 -> 1500 (+50%), dù noc19 riêng nhảy 1000 -> 100 -> 1500
    noc19 = lambda i: 100.0 if i == 33 else (1500.0 if i == 34 else 1000.0)  # noqa: E731
    noc24 = lambda i: 1300.0 if i == 33 else 0.0  # noqa: E731
    bs = _bds(lambda i: 500.0 + (100.0 if i == 34 else 0.0), noc19, noc24)
    r = BD.A2(bs, "2026Q3", CFG)
    assert r["so_lieu"]["ton_kho_bds_noc19_noc24_ty"] == 1500 and round(r["so_lieu"]["tang_pct"], 6) == 50.0
    assert r["dieu_kien_bat"] is True  # +50% từ 30%, trả trước 500 -> 600 tăng
    # quý 33 (2026Q2): tổng 1400 so 1000 = +40%, không phải -90% như khi chỉ dùng noc19
    assert round(BD.tong(bs, BD.DO_DANG_BDS, "2026Q2") / T) == 1400


def test_A1_BDS_can_ca_tang_truong_va_ty_le_doanh_thu():
    # trả trước 100 -> 140 (+40%); doanh thu 4 quý 400 -> 35% (đạt 10%)
    bs = _bds(lambda i: 140.0 if i == 34 else 100.0, lambda i: 1000.0)
    r = BD.A1_BDS(bs, "2026Q3", CFG)
    assert round(r["so_lieu"]["tang_pct"], 6) == 40.0 and r["so_lieu"]["tra_truoc_chia_dt_4q_pct"] == 35.0
    assert r["dieu_kien_bat"] is True
    bs = _bds(lambda i: 14.0 if i == 34 else 10.0, lambda i: 1000.0, dt=1000.0)  # 14 / 4000 = 0,35% < 10%
    assert BD.A1_BDS(bs, "2026Q3", CFG)["dieu_kien_bat"] is False


def test_B3d_ve_0_la_thieu_so_khong_phai_da_thu():
    bs = doc_gia(bs_fn=lambda k, i: {"bsa159": 0.0 if i >= 32 else 500.0, "bsa162": 0.0, "bsa78": 3000.0, "bsa53": 9000.0})
    r = BD.B3d(bs, "2026Q3", CFG)
    assert r["dieu_kien_bat"] is False and r["du_lieu"] == "Một phần" and "không kết luận" in r["vi_sao"][0]


def test_B6_BDS_chi_bat_khi_cfo_8q_am():
    bs = doc_gia(is_fn=lambda k, i: {"isa20": 10.0}, cf_fn=lambda k, i: {"cfa18": 1.0})  # CFO dương, thấp
    assert BD.B6_BDS(bs, "2026Q3", CFG)["dieu_kien_bat"] is False
    bs = doc_gia(is_fn=lambda k, i: {"isa20": 10.0}, cf_fn=lambda k, i: {"cfa18": -1.0})
    r = BD.B6_BDS(bs, "2026Q3", CFG)
    assert r["dieu_kien_bat"] is True and r["so_lieu"]["cfo_8q_ty"] == -8


def test_A5_A6_nguong_doc_tu_cau_hinh():
    # doanh thu chưa thực hiện 50 -> 80 (+60%), doanh thu 4 quý 400 -> 20% (đạt 5%)
    bs = doc_gia(bs_fn=lambda k, i: {"bsa167": 80.0 if i == 34 else 50.0, "bsa76": 0.0, "bsa53": 2000.0},
                 is_fn=lambda k, i: {"isa3": 100.0}, note_fn=lambda k, i: {"noc19": 30.0 if i == 34 else 20.0})
    assert BD.A5(bs, "2026Q3", CFG)["dieu_kien_bat"] is True
    a6 = BD.A6(bs, "2026Q3", CFG)  # noc19 +50% đạt; 30/400 = 7,5% đạt 5%
    assert round(a6["so_lieu"]["tang_pct"], 6) == 50.0 and a6["dieu_kien_bat"] is True
    cfg = copy.deepcopy(CFG)
    cfg["A6"]["do_dang_tang_tu_pct"] = 60.0
    assert BD.A6(bs, "2026Q3", cfg)["dieu_kien_bat"] is False


def _nh(**kw):
    d = {"bsb104": 1000.0, "bsb265": 6.0, "bsb113": 1000.0, "nob65": 1000.0, "nob66": 330.0,
         "nob40": 970.0, "nob41": 10.0, "nob42": 5.0, "nob43": 5.0, "nob44": 10.0}
    return d


def test_C1_C2_C4_tinh_tay():
    def bs_fn(k, i):
        d = _nh()
        if i == 34:  # 2026Q3
            d.update({"bsb265": 8.0, "nob41": 15.0, "nob40": 965.0, "nob66": 290.0})
        return d
    bs = doc_gia(bs_fn=lambda k, i: {f: v for f, v in bs_fn(k, i).items() if f.startswith("bs")},
                 note_fn=lambda k, i: {f: v for f, v in bs_fn(k, i).items() if f.startswith("nob")},
                 is_fn=lambda k, i: {"isb25": 20.0, "isb26": -10.0, "isa16": 10.0},
                 cf_fn=lambda k, i: {"cfb75": 17.0, "cfb106": 2.0})
    c1 = NH.C1(bs, "2026Q3", CFG)
    # lãi dự thu 8 / dư nợ bình quân 1000 = 0,8% so 0,6% -> +0,2 điểm; thực thu 68/80 = 85% < 90%
    assert abs(c1["so_lieu"]["doi_diem"] - 0.2) < 1e-9 and c1["so_lieu"]["thuc_thu_chia_ghi_so_pct"] == 85.0
    assert c1["dieu_kien_bat"] is True
    c2 = NH.C2(bs, "2026Q3", CFG)  # nhóm 2: 1,5% so 1,0% -> +0,5 điểm (từ 0,3)
    assert abs(c2["so_lieu"]["doi_diem"] - 0.5) < 1e-9 and c2["dieu_kien_bat"] is True
    assert abs(c2["so_lieu"]["ty_le_nhom3_5_pct"] - 2.0) < 1e-9
    c4 = NH.C4(bs, "2026Q3", CFG)  # CASA 29% so 33% -> -4 điểm (giảm từ 3)
    assert abs(c4["so_lieu"]["doi_diem"] + 4.0) < 1e-9 and c4["dieu_kien_bat"] is True
    c3 = NH.C3(bs, "2026Q3", CFG)  # thu nợ 8 / LNTT 40 = 20% (từ 15%)
    assert c3["so_lieu"]["ty_le_pct"] == 20.0 and c3["dieu_kien_bat"] is True


def test_nhom_nganh_va_truong_nos_trong_bang_can_doi():
    bs = doc_gia(bs_fn=lambda k, i: {"bsa53": 1.0})
    for prof, nhom in (({"isBank": True}, "ngan_hang"), ({"comTypeCode": "CK"}, "chung_khoan"),
                       ({"icbCodeLv2": "8600"}, "bat_dong_san"), ({"icbCodeLv2": "9500"}, "dich_vu"),
                       ({"icbCodeLv2": "2700"}, "san_xuat")):
        bs.profile = prof
        assert nhom_nganh(bs) == nhom
    assert bs._sec("nos446") == "BALANCE_SHEET"  # không có trong NOTE giả -> bảng cân đối
    assert bs._sec("nob41") == "NOTE" and bs._sec("bsb104") == "BALANCE_SHEET" and bs._sec("cfb75") == "CASH_FLOW"


def test_kiem_ton_kho_thuyet_minh_0_la_thieu_khong_phai_lech():
    bs = doc_gia(bs_fn=lambda k, i: {"bsa16": 100.0, "bsa53": 500.0, "bsa96": 500.0},
                 note_fn=lambda k, i: {"noc19": 0.0 if i == 33 else 100.0})
    k = [x for x in kiem(bs, "2026Q3", "san_xuat", CFG) if x["ten"].startswith("Thuyết minh tồn kho")][0]
    assert k["ket_qua"] == "đạt" and "không có thuyết minh tồn kho ở 2026Q2" in k["chi_tiet"]
    bs = doc_gia(bs_fn=lambda k, i: {"bsa16": 100.0}, note_fn=lambda k, i: {"noc19": 50.0 if i == 33 else 100.0})
    k = [x for x in kiem(bs, "2026Q3", "san_xuat", CFG) if x["ten"].startswith("Thuyết minh tồn kho")][0]
    assert k["ket_qua"] == "lệch" and "2026Q2" in k["chi_tiet"]


# ---------------------------------------------------------------- 3 bài kiểm Anh yêu cầu 09/12
def test_ton_kho_bds_chuyen_phan_loai_tong_khong_doi_khong_bao_tang():
    # Tổng tồn kho BĐS giữ 1000 mọi quý; VCI chuyển 900 từ noc19 sang noc24 ở quý cuối.
    noc19 = lambda i: 100.0 if i == 34 else 1000.0  # noqa: E731
    noc24 = lambda i: 900.0 if i == 34 else 0.0  # noqa: E731
    bs = _bds(lambda i: 400.0 if i == 34 else 500.0, noc19, noc24)  # trả trước giảm, để B4 chỉ phụ thuộc tồn kho
    for f in (BD.A2, BD.B4_BDS):
        r = f(bs, "2026Q3", CFG)
        assert r["so_lieu"]["tang_pct"] == 0.0 and r["dieu_kien_bat"] is False, f.__name__
        goc = r["so_lieu"]["so_goc_tung_dong_ty"]
        assert goc["noc19"]["2026Q3"] == 100 and goc["noc24"]["2026Q3"] == 900  # số gốc từng dòng được lưu để truy vết
    # đối chứng: nếu chỉ dùng noc19 thì đã thấy giảm 90%, đúng là biến động giả
    assert round(BD.tong(bs, ("noc19",), "2026Q3") / T) == 100


def test_B3d_tang_35pct_nhung_chi_2pct_von_chu_khong_bat():
    # cho vay 200 -> 270 (+35%); phần tăng 70 / vốn chủ 3500 = 2% < 5%
    bs = doc_gia(bs_fn=lambda k, i: {"bsa159": 270.0 if i == 34 else 200.0, "bsa162": 0.0, "bsa78": 3500.0,
                                     "bsa53": 9000.0})
    r = BD.B3d(bs, "2026Q3", CFG)
    assert round(r["so_lieu"]["tang_pct"], 6) == 35.0 and r["so_lieu"]["muc_tang_chia_von_chu_pct"] == 2.0
    assert r["dieu_kien_bat"] is False
    # đối chứng: phần tăng 70 / vốn chủ 1000 = 7% -> đạt cả hai điều kiện
    bs = doc_gia(bs_fn=lambda k, i: {"bsa159": 270.0 if i == 34 else 200.0, "bsa162": 0.0, "bsa78": 1000.0,
                                     "bsa53": 9000.0})
    r = BD.B3d(bs, "2026Q3", CFG)
    assert r["dieu_kien_bat"] is True
    assert any("chưa đủ để phân biệt khoản cho vay mới" in v and "Chưa xác nhận nguyên nhân tăng" in v for v in r["vi_sao"])


def test_B7_no_rong_am_he_so_tra_lai_2_94_chi_bat_co_a():
    # Giống NLG: EBITDA 4 quý 652, lãi vay 4 quý 222 (2,94 lần); nợ vay 5052, tiền + đầu tư ngắn hạn 6131 (nợ ròng âm);
    # CFO 4 quý âm 1079 (dưới 10% nợ vay) nhưng không được làm bật cờ đòn bẩy.
    bs = _b7(E_quy=163, lai_quy=55.5, vay_nh=1712, vay_dh=3340, tien=3836, dtnh=2295, cfo_quy=-269.75)
    r = B7(bs, "2026Q3", CFG)
    assert r["so_lieu"]["ebitda_chia_lai_vay"] == 2.94
    assert r["co_a"]["bat"] and r["co_a"]["muc"] == "Vừa"
    assert not r["co_b"]["bat"] and r["so_lieu"]["no_rong_ty"] == -1079
    assert any("không xếp rủi ro đòn bẩy" in s for s in r["co_b"]["nguyen_nhan"])
    assert r["theo_doi_rieng"]["cfo_4q_am_ty"] == -1079


# ---------------------------------------------------------------- B7 phương án 2 (Anh chọn 09/12)
def _vhm(E_quy, vay_nh_moi=50000.0, vay_nh_cu=50000.0):
    """Giống VHM Q3/2026: EBITDA 4 quý 146.357, lãi vay 13.377, nợ ròng 185.170 (1,27 lần);
    trái phiếu dài hạn noc96 35.168 -> 109.323 (+211%), vốn chủ 200.000."""
    cuoi = len(KY) - 1
    def tp(i):
        return 109323.0 if i == cuoi else 35168.0
    def vnh(i):
        return vay_nh_moi if i == cuoi else vay_nh_cu
    return doc_gia(
        bs_fn=lambda k, i: {"bsa56": vnh(i), "bsa71": 100000.0 + tp(i), "bsa2": 74153.0 + (vnh(i) - 50000.0), "bsa5": 0.0,
                            "bsa53": 900000.0, "bsa78": 200000.0},
        is_fn=lambda k, i: {"isa5": E_quy, "isa9": 0, "isa10": 0, "isa8": -3344.25, "isa3": 30000, "isa20": 1},
        cf_fn=lambda k, i: {"cfa2": 0, "cfa18": 5000.0},
        note_fn=lambda k, i: {"noc65": vnh(i), "noc66": vnh(i) - 5000.0, "noc67": 5000.0, "noc93": 100000.0 + tp(i),
                              "noc94": 100000.0, "noc95": 0, "noc96": tp(i), "noc97": 0, "noc98": 0})


def test_B7_vhm_trai_phieu_tang_chi_canh_bao_khong_gan_co_don_bay():
    bs = _vhm(E_quy=36589.25)
    assert KY[-1] == "2026Q3"
    r = B7(bs, "2026Q3", CFG)
    # nợ ròng không cộng trùng trái phiếu: 50.000 + (100.000 + 109.323) - 74.153 = 185.170
    assert r["so_lieu"]["no_rong_ty"] == 185170 and r["so_lieu"]["no_rong_chia_ebitda"] == 1.27
    assert r["so_lieu"]["dang_thuc_no_vay"]["ket_qua"] == "khớp"
    td = r["theo_doi_rieng"]
    assert td["trai_phieu"]["dat_nguong"] and td["trai_phieu"]["tang_pct"] == 210.9
    assert any(c.startswith("Biến động cơ cấu huy động vốn") for c in td["canh_bao"])
    assert any("theo dõi riêng (không kích hoạt B7): Biến động cơ cấu huy động vốn" in v for v in r["vi_sao"])
    assert not r["co_b"]["bat"] and r["co_b"]["danh_gia"] == "Không bật" and r["co_b"]["muc"] is None
    assert not r["co_a"]["bat"] and r["trang_thai"] == "Không bật"
    assert "trai_phieu_tang_tu_pct" not in CFG["B7"]  # ngưỡng trái phiếu đã rời B7


def test_B7_co_b_chi_theo_no_rong_ebitda_tren_3_va_4():
    # cùng trái phiếu tăng như VHM; chỉ đổi EBITDA để nợ ròng/EBITDA vượt ngưỡng
    r = B7(_vhm(E_quy=12000.0), "2026Q3", CFG)  # 185.170 / 48.000 = 3,86
    assert r["so_lieu"]["no_rong_chia_ebitda"] == 3.86 and r["co_b"]["bat"] and r["co_b"]["muc"] == "Vừa"
    r = B7(_vhm(E_quy=10000.0), "2026Q3", CFG)  # 185.170 / 40.000 = 4,63
    assert r["co_b"]["bat"] and r["co_b"]["muc"] == "Lớn" and r["trang_thai"] == "Signal"
    # đúng 3 lần: chưa vượt "trên 3"
    r = B7(_vhm(E_quy=185170.0 / 12), "2026Q3", CFG)
    assert r["so_lieu"]["no_rong_chia_ebitda"] == 3.0 and not r["co_b"]["bat"]


def test_B7_vay_ngan_han_tang_manh_chi_canh_bao_ky_han():
    # vay ngắn hạn 50.000 -> 120.000 (+140%, 60% vốn chủ); nợ ròng/EBITDA vẫn 1,27 vì tiền tăng tương ứng
    r = B7(_vhm(E_quy=36589.25, vay_nh_moi=120000.0), "2026Q3", CFG)
    vn = r["theo_doi_rieng"]["vay_ngan_han"]
    assert vn["dat_nguong"] and vn["tang_pct"] == 140.0 and vn["chia_von_chu_pct"] == 60.0
    assert any(c.startswith("Kỳ hạn và thanh khoản") for c in r["theo_doi_rieng"]["canh_bao"])
    assert not r["co_b"]["bat"] and r["trang_thai"] == "Không bật"


# ---------------------------------------------------------------- hiển thị trên bot và webapp (09/12)
from dau_hieu import hien_thi as HT  # noqa: E402
from dau_hieu import truc_tiep as TT  # noqa: E402
from dau_hieu.dau_hieu import chay  # noqa: E402


def _nlg_gia():
    bs = _b7(E_quy=163, lai_quy=55.5, vay_nh=1712, vay_dh=3340, tien=3836, dtnh=2295, cfo_quy=-269.75)
    bs.doc["raw"]["PROFILE"] = {"icbCodeLv2": "8600"}
    bs.profile = bs.doc["raw"]["PROFILE"]
    return bs


def test_hien_thi_tom_tat_va_dong_telegram():
    bs = _nlg_gia()
    tt = HT.tom_tat(chay(bs, "2026Q3", CFG, "san_xuat"), CFG)
    b7 = [x for x in tt["bat"] if x["ma"].startswith("B7")]
    assert [x["ma"] for x in b7] == ["B7(a)"] and b7[0]["muc"] == "Vừa"  # chỉ cờ a, cờ b không hiện
    assert "2,94" in b7[0]["vi_sao"][0]  # số kiểu Việt
    assert any("-1.079" not in t and "nợ vay" in t for t in tt["theo_doi_rieng"])  # CFO/nợ vay chỉ theo dõi riêng
    ma_td = [g["ma"] for g in tt["thuat_ngu"]]
    assert "B7(a)" in ma_td and "B7(b)" in ma_td and "Signal / Watch" in ma_td
    assert tt["nhan"] == "thử nghiệm, chưa kiểm chứng" and "không tính vào điểm FA" in tt["khong_anh_huong"]
    d = HT.dong_telegram(tt)
    assert d.startswith("🔎") and "B7" not in d and "khả năng trả lãi yếu (lợi nhuận trước lãi vay, thuế và khấu hao (EBITDA) chỉ gấp 2,94 lần lãi vay)" in d
    # Anh 09/12: Telegram ghi chữ đầy đủ kèm viết tắt; mo_rong không ghi lặp lần nữa
    import viet_tat
    assert viet_tat.mo_rong(d) == d
    assert "thử nghiệm, chưa kiểm chứng" in d and "Q3/2026" in d


def test_dong_telegram_an_muc_nho_va_khong_co_gi():
    tt = {"ky": "2026Q3", "bat": [{"ma": "A4", "ten": "x", "trang_thai": "Watch", "muc": "Nhỏ", "vi_sao": []}]}
    assert HT.dong_telegram(tt) is None and HT.dong_telegram(None) is None
    tt["bat"] = [{"ma": m, "ten": m, "trang_thai": "Watch", "muc": "Vừa", "vi_sao": []} for m in ("A4", "B2", "B3a", "B5")]
    d = HT.dong_telegram(tt)
    assert "thêm 1 dấu hiệu trên webapp" in d and "B2" not in d and "phải thu tăng nhanh hơn doanh thu" in d


def test_truc_tiep_lay_raw_cung_dinh_dang_anh_chup():
    bs = _nlg_gia()
    raw = bs.doc["raw"]
    raw["METRICS"] = {}

    def goi(url):
        for s in ("BALANCE_SHEET", "INCOME_STATEMENT", "CASH_FLOW", "NOTE"):
            if url.endswith("section=" + s):
                return {"data": raw[s]}
        return {"data": raw["METRICS"] if url.endswith("/metrics") else raw["PROFILE"]}
    tt = TT.tinh("nlg", goi=goi)
    assert tt["ky"] == "2026Q3" and tt["nhom_nganh"] == "bat_dong_san"
    assert any(x["ma"] == "B7(a)" for x in tt["bat"])
    # VCI không trả số quý: báo lỗi, không tính bừa
    try:
        TT.tinh("NLG", goi=lambda url: {"data": {"quarters": []}})
        assert False, "phải báo lỗi"
    except RuntimeError as e:
        assert "không trả số quý" in str(e)


def test_lay_du_lieu_gan_dau_hieu_va_loi_khong_lam_hong_bao_cao():
    os.environ["CACHE_OFF"] = "1"
    import pandas as pd
    import api
    import fetch_data as fd

    class BE:  # giả nguồn VCI: rỗng mọi phần, chỉ để kiểm đường đi của dấu hiệu
        mode = "vci"

        def __init__(self):
            pass
        ohlcv = lambda self, a, b: pd.DataFrame()  # noqa: E731
        income = balance = cashflow = ratio = profile = lambda self: pd.DataFrame()  # noqa: E731

    goc = TT.tinh
    try:
        TT.tinh = lambda sym: {"ky": "2026Q3", "bat": []}
        out = fd.get_snapshot("ABC", backend=BE())
        assert out["dau_hieu"] == {"ky": "2026Q3", "bat": []} and "dau_hieu_loi" not in out
        def hong(sym):
            raise RuntimeError("VCI lỗi")
        TT.tinh = hong
        out = fd.get_snapshot("ABC", backend=BE())
        assert out["dau_hieu"] is None and "VCI lỗi" in out["dau_hieu_loi"]
        assert "dh" not in (out["meta"].get("errors") or {})  # không tính là lỗi nguồn dữ liệu
        out["fin"] = {"quarters": [{"p": "2026Q3"}]}
        out["dau_hieu"] = {"ky": "2026Q3"}
        code, body = api.to_contract(out)
        assert code == 200 and body["dau_hieu_bao_truoc"] == {"ky": "2026Q3"}
    finally:
        TT.tinh = goc


MA_VCI_TRAN = re.compile(r"\b(?:(?:bs|is|cf|no)[abs]|noc)\d+\b")


def test_khong_de_ma_vci_tran_ra_giao_dien():
    # ba chỗ Anh khoanh trên ảnh webapp 09/12
    assert HT.vn("Tồn kho bất động sản = noc19 + noc24 (VCI chuyển số)") == (
        "Tồn kho bất động sản = chi phí sản xuất, kinh doanh dở dang + hàng hóa bất động sản (VCI chuyển số)")
    assert HT.vn("bsa56 Vay ngắn hạn 915 → 1,712 tỷ") == "Vay ngắn hạn 915 → 1.712 tỷ"
    assert HT.vn("bsa159+bsa162 về 0") == "cho vay ngắn hạn + cho vay dài hạn về 0"
    assert HT.vn("Nguyên giá đầu năm (noc36) = cuối năm (noc35 2025Q4)") == "Nguyên giá đầu năm = cuối năm (2025Q4)"
    assert HT.vn("noc999 lạ") == "khoản mục khác lạ"
    # chạy thật trên số giả bất động sản có biến động lớn (B8 ghi mã): bản hiển thị không còn mã trần
    bs = _nlg_gia()
    kq = chay(bs, "2026Q3", CFG, "bat_dong_san")
    kq["dau_hieu"].append({"ma": "B8", "ten": "x", "trang_thai": "Chỉ ghi chú",
                           "vi_sao": ["bsa56 Vay ngắn hạn 915 → 1,712 tỷ (+87% trong 1 quý)"]})
    tt = HT.tom_tat(kq, CFG, [{"ten": "Nguyên giá đầu năm (noc36)", "ket_qua": "lệch", "chi_tiet": "noc35 lệch"}])
    txt = json.dumps({k: v for k, v in tt.items() if k != "data_version"}, ensure_ascii=False)
    assert not MA_VCI_TRAN.findall(txt), MA_VCI_TRAN.findall(txt)
    assert tt["ghi_chu"][0]["vi_sao"][0].startswith("Vay ngắn hạn")
    assert "A6" in [g["ma"] for g in tt["thuat_ngu"]]  # mã nhắc trong ghi chú nhóm cũng có thuật ngữ


def test_telegram_ghi_chu_day_du_kem_viet_tat_lan_dau():
    import viet_tat
    t = viet_tat.mo_rong("<b>FPT</b> LNST tăng 12% YoY, CFO/LNST 0,8; P/E 8,5. LNST quý sau, EBITDA gấp 3 lần, giá trên HOSE")
    assert t == ("<b>FPT</b> lợi nhuận sau thuế (LNST) tăng 12% so với cùng kỳ năm trước (YoY), dòng tiền kinh doanh chia "
                 "lợi nhuận sau thuế (CFO/LNST) 0,8; giá chia lợi nhuận mỗi cổ phiếu (P/E) 8,5. LNST quý sau, "
                 "lợi nhuận trước lãi vay, thuế và khấu hao (EBITDA) gấp 3 lần, giá trên HOSE"), t


def test_tu_viet_tat_trong_dau_hieu_deu_co_dien_giai():
    import viet_tat
    bs = _nlg_gia()
    tt = HT.tom_tat(chay(bs, "2026Q3", CFG, "bat_dong_san"), CFG)
    txt = json.dumps({k: v for k, v in tt.items() if k not in ("data_version", "nhom_nganh", "da_xet",
                                                             "phien_ban_cong_thuc", "phien_ban_cau_hinh")},
                     ensure_ascii=False)
    toks = set(re.findall(r"(?<![\w/-])[A-ZĐ][A-Z0-9Đ\u00C0-\u1EF9]+(?:-(?:SX|BĐS))?(?:[/:][A-Z][A-Z0-9]*)?(?![\w/])", txt))
    thieu = [t for t in toks if not viet_tat.co(t) and not re.fullmatch(r"[A-D]\d+[a-d]?(?:-(?:SX|BĐS))?(?:\([ab]\))?", t)
             and not re.search(r"[\u00C0-\u1EF9]", t.replace("Đ", ""))]
    assert not thieu, thieu
    assert {"EBITDA", "Signal"} <= {v["tu"] for v in viet_tat.tim(txt)}


# chạy thẳng: đặt cuối file để gom đủ mọi bài kiểm ở trên
if __name__ == "__main__":
    import inspect
    n = 0
    for name, f in list(globals().items()):
        if name.startswith("test_") and inspect.isfunction(f):
            f(); n += 1
    print(f"{n} bài kiểm đạt")
