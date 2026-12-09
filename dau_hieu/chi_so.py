"""Công thức (thiết kế v9 mục 6 nhóm A, B). Mỗi hàm trả dict có giá trị và thành phần để đối chiếu tay.

Dấu VCI: giá vốn, chi phí bán hàng, quản lý, lãi vay mang dấu âm; tiền chi capex (cfa19) âm.
"""
from __future__ import annotations

from .du_lieu import BoSo, lui, kiem_luy_ke_truong, phat_sinh_cua_so

TONG_TSCD_NGUYEN_GIA = [("noc35", "noc36", "noc37", "noc38", "TSCĐ hữu hình"),
                        ("noc43", "noc44", "noc45", "noc46", "TSCĐ thuê tài chính"),
                        ("noc51", "noc52", "noc53", "noc54", "TSCĐ vô hình")]


def _sum(vs):
    return None if any(v is None for v in vs) else sum(vs)


def ebit_loi_quy(bs: BoSo, p: str):
    """EBIT lõi = LN gộp isa5 − CP bán hàng − CP quản lý (isa9, isa10 âm trên VCI nên cộng)."""
    return _sum([bs.get("isa5", p), bs.get("isa9", p), bs.get("isa10", p)])


def ebit_loi_ttm(bs: BoSo, p: str):
    vs = [ebit_loi_quy(bs, lui(p, i)) for i in range(4)]
    return {"gia_tri": _sum(vs), "theo_quy": {lui(p, i): vs[i] for i in range(4)},
            "cong_thuc": "Σ4 quý (isa5 + isa9 + isa10)"}


def ebitda_ttm(bs: BoSo, p: str):
    e = ebit_loi_ttm(bs, p)
    kh = bs.ttm("cfa2", p)
    return {"gia_tri": _sum([e["gia_tri"], kh]), "ebit_loi": e["gia_tri"], "khau_hao": kh,
            "cong_thuc": "EBIT lõi 4 quý + khấu hao cfa2 4 quý"}


def lai_vay_ttm(bs: BoSo, p: str):
    """Chi phí lãi vay ghi nhận vào kết quả kinh doanh (isa8, đổi sang số dương). Chưa gồm lãi vay được vốn hóa."""
    v = bs.ttm("isa8", p, dau=-1.0)
    return {"gia_tri": v, "cong_thuc": "−Σ4 quý isa8", "ghi_chu": "chưa gồm lãi vay vốn hóa vào tài sản (cần PDF)"}


def no_vay(bs: BoSo, p: str):
    a, b = bs.get("bsa56", p), bs.get("bsa71", p)
    return {"gia_tri": _sum([a, b]), "vay_ngan_han_bsa56": a, "vay_dai_han_bsa71": b,
            "cong_thuc": "bsa56 + bsa71 (không cộng thêm noc67, noc96)"}


def no_rong(bs: BoSo, p: str):
    nv = no_vay(bs, p)
    tien, dtnh = bs.get("bsa2", p), bs.get("bsa5", p)
    tp = {"tien_bsa3": bs.get("bsa3", p), "tuong_duong_tien_bsa4": bs.get("bsa4", p)}
    # các dòng con của bsa5 theo nhãn VCI (chứng khoán kinh doanh, nắm giữ đến ngày đáo hạn...)
    con_dtnh = {f: bs.get(f, p) for f in _con(bs, "BSA5")}
    con_dtnh["phan_chua_tach"] = None if dtnh is None else dtnh - sum(v or 0 for v in con_dtnh.values())
    return {"gia_tri": _sum([nv["gia_tri"], None if tien is None else -tien, None if dtnh is None else -dtnh]),
            "no_vay": nv["gia_tri"], "tien_va_tuong_duong_bsa2": tien, "dau_tu_ngan_han_bsa5": dtnh,
            "thanh_phan_tien": tp, "thanh_phan_dau_tu_ngan_han": {(k if k == "phan_chua_tach" else f"{k} {bs.nhan(k)}"): v
                                           for k, v in con_dtnh.items()},
            "tien_han_che": None,
            "ten_goi": "nợ vay ròng theo bảng cân đối",
            "ghi_chu": "tiền bị hạn chế, ký quỹ, cầm cố chưa tách được từ VCI (cần PDF); chưa gồm nợ thuê hoạt động",
            "cong_thuc": "bsa56 + bsa71 − bsa2 − bsa5"}


def _con(bs: BoSo, parent: str) -> list[str]:
    raw = bs.doc["raw"].get("METRICS") or {}
    out = []
    for items in raw.values():
        for it in items:
            if str(it.get("parent") or "").upper() == parent and str(it.get("field") or "").startswith(parent[:3].lower()):
                out.append(it["field"])
    return out


def cfo_ttm(bs: BoSo, p: str):
    return {"gia_tri": bs.ttm("cfa18", p), "theo_quy": {lui(p, i): bs.get("cfa18", lui(p, i)) for i in range(4)},
            "loai_so_luu_chuyen_tien": bs.loai_so.get("CASH_FLOW"), "cong_thuc": "Σ4 quý cfa18 (số riêng quý)"}


def binh_quan(bs: BoSo, field: str, p: str, lui_ky: int = 4):
    a, b = bs.get(field, p), bs.get(field, lui(p, lui_ky))
    return None if a is None or b is None else (a + b) / 2


def so_ngay(bs: BoSo, p: str):
    """DIO, DSO, DPO theo số dư bình quân đầu và cuối kỳ 4 quý (cuối kỳ p và cuối kỳ p−4)."""
    gv = bs.ttm("isa4", p, dau=-1.0)
    dt = bs.ttm("isa3", p)
    tk, pt, ptr = binh_quan(bs, "bsa16", p), binh_quan(bs, "bsa9", p), binh_quan(bs, "bsa57", p)
    dio = None if not gv or tk is None else tk / gv * 365
    dso = None if not dt or pt is None else pt / dt * 365
    dpo = None if not gv or ptr is None else ptr / gv * 365
    ccc = _sum([dio, dso, None if dpo is None else -dpo])
    return {"dio": dio, "dso": dso, "dpo": dpo, "ccc": ccc, "gia_von_4q": gv, "doanh_thu_4q": dt,
            "ton_kho_bq": tk, "phai_thu_bq": pt, "phai_tra_bq": ptr}


def dang_thuc_no_vay(bs: BoSo, p: str, lech_toi_da_pct: float):
    """bsa56 = noc66 + noc67 ; bsa71 = noc94 + noc95 + noc96 + noc97 + noc98. Chỉ kiểm kỳ có thuyết minh."""
    if not bs.co_thuyet_minh_no_vay(p):
        return {"co_thuyet_minh": False, "ket_qua": "không có thuyết minh nợ vay kỳ này (số 0 trên VCI là thiếu số)"}
    nh = _sum([bs.get("noc66", p), bs.get("noc67", p)])
    dh = _sum([bs.get(f, p) for f in ("noc94", "noc95", "noc96", "noc97", "noc98")])
    a, b = bs.get("bsa56", p), bs.get("bsa71", p)

    def lech(x, y):
        if x is None or y is None:
            return None
        return 0.0 if x == y else abs(x - y) / max(abs(x), 1.0) * 100
    l1, l2 = lech(a, nh), lech(b, dh)
    ok = l1 is not None and l2 is not None and l1 <= lech_toi_da_pct and l2 <= lech_toi_da_pct
    return {"co_thuyet_minh": True, "bsa56": a, "noc66+noc67": nh, "lech_ngan_han_pct": l1,
            "bsa71": b, "noc94..noc98": dh, "lech_dai_han_pct": l2,
            "vay_dai_han_den_han_noc67": bs.get("noc67", p), "trai_phieu_dai_han_noc96": bs.get("noc96", p),
            "ket_qua": "khớp" if ok else "cấu trúc nợ vay chưa đối chiếu được"}


def ky_thuyet_minh_no_vay_gan_nhat(bs: BoSo, p: str, toi_da: int = 4):
    for i in range(toi_da):
        if bs.co_thuyet_minh_no_vay(lui(p, i)):
            return lui(p, i)
    return None


def kiem_dinh_nghia_nguyen_gia(bs: BoSo, p: str, nhom=("noc35", "noc36", "noc37", "noc38")):
    """Xác minh định nghĩa noc37 'tăng trong kỳ': cuối kỳ = đầu năm + tăng lũy kế + giảm lũy kế (noc38 âm),
    và 'đầu kỳ' (noc36) không đổi trong năm. Trả kết quả kiểm từng kỳ."""
    cuoi, dau, tang, giam = nhom
    v = {k: bs.raw(k, p) for k in nhom}
    if any(x is None for x in v.values()):
        return {"ky": p, "ket_qua": "thiếu số"}
    lech = v[cuoi] - (v[dau] + v[tang] + v[giam])
    return {"ky": p, "cuoi_ky": v[cuoi], "dau_nam": v[dau], "tang_luy_ke": v[tang], "giam_luy_ke": v[giam],
            "lech": lech, "khop": abs(lech) <= max(1e9, 0.005 * abs(v[cuoi]))}


def nguyen_gia_cua_so(bs: BoSo, p_dau: str, p_cuoi: str):
    """Tăng, giảm nguyên giá TSCĐ trong cửa sổ (p_dau, p_cuoi], cộng các loại TSCĐ.
    Ưu tiên số 'tăng trong kỳ' (gộp) khi trường đã xác minh là lũy kế từ đầu năm; luôn ghi kèm thay đổi ròng
    để đối chiếu. Thay đổi ròng KHÔNG dùng để khẳng định XDCB đã chuyển hết."""
    chi_tiet, tang_tong, giam_tong, rong_tong, ok = [], 0.0, 0.0, 0.0, True
    for cuoi, dau, tang, giam, ten in TONG_TSCD_NGUYEN_GIA:
        c1, c0 = bs.raw(cuoi, p_cuoi), bs.raw(cuoi, p_dau)
        if not c1 and not c0:
            continue
        lt, lg = kiem_luy_ke_truong(bs, tang), kiem_luy_ke_truong(bs, giam)
        if lt == "luy_ke":
            t, cach = phat_sinh_cua_so(bs, tang, p_dau, p_cuoi)
        elif lt == "rieng_quy":
            t = _sum([bs.raw(tang, lui(p_cuoi, i)) for i in range(_khoang(p_dau, p_cuoi))]); cach = "cộng số riêng quý"
        else:
            t, cach = None, f"chưa xác nhận số riêng quý hay lũy kế ({lt})"
        if lg == "luy_ke":
            g, _ = phat_sinh_cua_so(bs, giam, p_dau, p_cuoi)
        elif lg == "rieng_quy":
            g = _sum([bs.raw(giam, lui(p_cuoi, i)) for i in range(_khoang(p_dau, p_cuoi))])
        else:
            g = None
        rong = None if c1 is None or c0 is None else c1 - c0
        chi_tiet.append({"loai": ten, "truong_tang": tang, "kieu_so_tang": lt, "cach_tinh": cach,
                         "tang_trong_cua_so": t, "giam_trong_cua_so": g, "nguyen_gia_dau": c0,
                         "nguyen_gia_cuoi": c1, "thay_doi_rong": rong})
        if t is None:
            ok = False
        else:
            tang_tong += t
        giam_tong += g or 0
        rong_tong += rong or 0
    return {"tang": tang_tong if ok else None, "giam": giam_tong, "thay_doi_rong": rong_tong,
            "chi_tiet": chi_tiet}


def _khoang(p_dau: str, p_cuoi: str) -> int:
    from .du_lieu import tach_ky
    a, b = tach_ky(p_dau), tach_ky(p_cuoi)
    return (b[0] * 4 + b[1]) - (a[0] * 4 + a[1])
