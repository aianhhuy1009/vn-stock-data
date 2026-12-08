"""Bài kiểm công thức dấu hiệu báo trước (thiết kế v9 mục 6A). Dữ liệu giả lập, số tính tay ghi trong từng bài.
Chạy: python3 -m pytest -q test_dau_hieu.py  (hoặc python3 test_dau_hieu.py)"""
import copy
import sys

sys.path.insert(0, ".")
from dau_hieu.bang_chi_bao import quan_sat  # noqa: E402
from dau_hieu.chi_so import dang_thuc_no_vay, no_rong, nguyen_gia_cua_so  # noqa: E402
from dau_hieu.dau_hieu import A3, B7, doc_cau_hinh, tang_truong  # noqa: E402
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
    assert r["so_lieu"]["cfo_chia_no_vay_pct"] == 4.0 and r["co_b"]["bat"]  # 200/5000 < 10%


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
    assert r["so_lieu"]["cfo_chia_no_vay_pct"] is None and not r["co_b"]["bat"]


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


if __name__ == "__main__":
    import inspect
    n = 0
    for name, f in list(globals().items()):
        if name.startswith("test_") and inspect.isfunction(f):
            f(); n += 1
    print(f"{n} bài kiểm đạt")
