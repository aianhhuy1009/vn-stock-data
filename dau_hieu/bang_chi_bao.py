"""Bảng chỉ báo kèm lớp 1 (P90/P10/MAD) để đối chiếu tay. Mỗi chỉ báo một loại quan sát, không trộn quý với TTM."""
from __future__ import annotations

from .chi_so import cfo_ttm, ebitda_ttm, ebit_loi_ttm, lai_vay_ttm, no_rong, no_vay, so_ngay
from .du_lieu import BoSo, lui
from .thong_ke import lop1


def _ng(bs, k):
    vs = [bs.get(f, k) for f in ("noc35", "noc43", "noc51")]
    return None if vs[0] is None else sum(v or 0 for v in vs)


def _bien_gop(bs, k):
    lg, dt = bs.ttm("isa5", k), bs.ttm("isa3", k)
    return None if lg is None or not dt else lg / dt * 100


def _e_l(bs, k):
    e, l = ebitda_ttm(bs, k)["gia_tri"], lai_vay_ttm(bs, k)["gia_tri"]
    return e / l if e is not None and l is not None and l > 0 else None


def _nr_e(bs, k):
    e, n = ebitda_ttm(bs, k)["gia_tri"], no_rong(bs, k)["gia_tri"]
    return n / e if e is not None and n is not None and e > 0 and n > 0 else None


def _cf_n(bs, k):
    c, n = cfo_ttm(bs, k)["gia_tri"], no_vay(bs, k)["gia_tri"]
    return c / n * 100 if c is not None and n else None


# tên -> (hàm giá trị kỳ k, kiểu so: 'pct' tăng trưởng % hoặc 'hieu' chênh lệch, đơn vị hiển thị)
CHI_BAO = {
    "ton_kho": (lambda bs, k: bs.get("bsa16", k), "pct", "tỷ"),
    "xdcb": (lambda bs, k: bs.get("bsa188", k), "pct", "tỷ"),
    "nguyen_gia_tscd": (_ng, "pct", "tỷ"),
    "no_vay": (lambda bs, k: no_vay(bs, k)["gia_tri"], "pct", "tỷ"),
    "cfo_ttm": (lambda bs, k: cfo_ttm(bs, k)["gia_tri"], "pct", "tỷ"),
    "ebit_loi_ttm": (lambda bs, k: ebit_loi_ttm(bs, k)["gia_tri"], "pct", "tỷ"),
    "ebitda_ttm": (lambda bs, k: ebitda_ttm(bs, k)["gia_tri"], "pct", "tỷ"),
    "bien_gop_ttm": (_bien_gop, "hieu", "%"),
    "dio": (lambda bs, k: so_ngay(bs, k)["dio"], "hieu", "ngày"),
    "ebitda_lai_vay": (_e_l, "hieu", "lần"),
    "no_rong_ebitda": (_nr_e, "hieu", "lần"),
    "cfo_no_vay": (_cf_n, "hieu", "%"),
}


def quan_sat(bs: BoSo, ten: str, k: str):
    fn, kieu, _ = CHI_BAO[ten]
    a, b = fn(bs, k), fn(bs, lui(k, 4))
    if a is None or b is None:
        return None
    if kieu == "pct":
        return None if b <= 0 else (a - b) / b * 100
    return a - b


def bang(bs: BoSo, p: str, cfg: dict) -> list[dict]:
    out = []
    for ten, (fn, kieu, dv) in CHI_BAO.items():
        h = cfg["huong_chi_bao"][ten]
        ls = [(k, quan_sat(bs, ten, k)) for k in bs.ky_list if k < p]
        ls = [(k, v) for k, v in ls if v is not None]
        gt = quan_sat(bs, ten, p)
        l1 = lop1(ls, gt, h["phia_kiem"], h["don_vi"], cfg, h["loai_quan_sat"])
        out.append({"chi_bao": ten, "hien_tai": fn(bs, p), "cung_ky": fn(bs, lui(p, 4)), "don_vi": dv,
                    "kieu_so": "tăng trưởng %" if kieu == "pct" else f"chênh lệch ({dv})", "thay_doi": gt,
                    "tot_khi": h["tot_khi"], "lop1": l1})
    return out
