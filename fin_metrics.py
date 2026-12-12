"""
Chỉ số tổng hợp từ chuỗi BCTC nhiều quý (0 token). AI chỉ nhận kết quả ở đây, không nhận quý thô.

Đầu vào `hist`: list quý, MỚI NHẤT TRƯỚC, mỗi quý là dict
  {p: "2026Q3", k: 20263, rev, npat, gp, cfo, debt, equity, assets, provision, nii}
  (tỷ đồng; trường nào thiếu thì không có hoặc None).

tong_hop(hist, bank)   TTM, TTM trước, tăng trưởng TTM, CAGR 3 và 5 năm, CFO/LNST, biên gộp
bat_thuong(hist, bank) các quý lệch lớn kèm số liệu để AI giải thích
Chỉ dùng thư viện chuẩn.
"""
from __future__ import annotations


def _n(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def _r(x, nd=2):
    """Làm tròn 2 chữ số: đủ để so ngưỡng (14,8% không bị làm tròn thành 15%)."""
    return None if x is None else round(x, nd)


def _idx(k: int) -> int:
    """Mã kỳ 20263 -> số thứ tự quý liên tục (năm*4 + quý - 1)."""
    return (k // 10) * 4 + (k % 10) - 1


def _ky(idx: int) -> str:
    return f"{idx // 4}Q{idx % 4 + 1}"


def lien_tiep(hist: list[dict]) -> bool:
    """Các quý liền nhau, không trùng, không hở (2026Q3, 2026Q2, ...)."""
    ks = [_idx(h["k"]) for h in hist]
    return all(a - b == 1 for a, b in zip(ks, ks[1:]))


def _map(hist):
    """Tra quý theo số thứ tự lịch; quý trùng thì giữ bản đứng trước (mới nhất)."""
    m: dict = {}
    for h in hist:
        m.setdefault(_idx(h["k"]), h)
    return m


def so_quy_hop_le(hist: list[dict]) -> int:
    """Số quý LIỀN NHAU tính từ quý mới nhất, mỗi quý có cả doanh thu và LNST."""
    if not hist:
        return 0
    m, top, n = _map(hist), _idx(hist[0]["k"]), 0
    while True:
        h = m.get(top - n)
        if not h or _n(h.get("rev")) is None or _n(h.get("npat")) is None:
            return n
        n += 1


def quy_thieu(hist: list[dict]) -> list[str]:
    """Các quý bị hở nằm giữa quý cũ nhất và mới nhất."""
    if not hist:
        return []
    m = _map(hist)
    hi, lo = max(m), min(m)
    return [_ky(i) for i in range(hi, lo, -1) if i not in m]


def _sum(hist, key, start, n=4):
    """Tổng n quý LIỀN NHAU theo lịch, bắt đầu cách quý mới nhất `start` quý.
    Thiếu hoặc hở bất kỳ quý nào thì None (không bù, không ghép quý không liền)."""
    if not hist:
        return None
    m, top = _map(hist), _idx(hist[0]["k"])
    vals = []
    for j in range(start, start + n):
        h = m.get(top - j)
        v = _n(h.get(key)) if h else None
        if v is None:
            return None
        vals.append(v)
    return sum(vals)


def _pct(a, b):
    """% thay đổi a so với b; b âm hoặc 0 thì không có ý nghĩa."""
    if a is None or b is None or b <= 0:
        return None
    return (a / b - 1) * 100


def _cagr(a, b, years):
    if a is None or b is None or a <= 0 or b <= 0:
        return None
    return ((a / b) ** (1 / years) - 1) * 100


def _cung_ky(hist, i, lui=4):
    """Quý ở vị trí i và quý cách nó đúng `lui` quý theo lịch (tra theo mã kỳ, không theo vị trí)."""
    if i >= len(hist):
        return None, None
    h = hist[i]
    return h, _map(hist).get(_idx(h["k"]) - lui)


def _yoy(hist, key, i):
    """Quý ở vị trí i so với ĐÚNG cùng quý năm trước (tra theo mã kỳ)."""
    h, g = _cung_ky(hist, i)
    if h is None or g is None:
        return None
    return _pct(_n(h.get(key)), _n(g.get(key)))


def _yoy_lich(hist, key, j):
    """Quý cách quý mới nhất j quý THEO LỊCH so với cùng quý năm trước.
    Trả (pct, ky, so_nay, so_cu); thiếu quý nào thì pct None."""
    if not hist:
        return None, None, None, None
    m, top = _map(hist), _idx(hist[0]["k"])
    h, g = m.get(top - j), m.get(top - j - 4)
    a = _n(h.get(key)) if h else None
    b = _n(g.get(key)) if g else None
    return _pct(a, b), _ky(top - j), a, b


def tong_hop(hist: list[dict], bank: bool = False) -> dict:
    n = len(hist)
    out: dict = {"so_quy": n}
    if not n:
        return out
    out["tu_ky"], out["den_ky"] = hist[-1]["p"], hist[0]["p"]
    keys = ("rev", "npat") + (() if bank else ("cfo",))
    for key in keys:
        cur, prev = _sum(hist, key, 0), _sum(hist, key, 4)
        out[f"{key}_ttm"] = _r(cur, 0)
        out[f"{key}_ttm_prev"] = _r(prev, 0)  # 4 quý liền trước 4 quý gần nhất (cần 8 quý)
        if key != "cfo":
            out[f"{key}_ttm_yoy_pct"] = _r(_pct(cur, prev))
            # TTM kết thúc quý trước, so với cùng kỳ: để biết "giảm hai kỳ liên tiếp"
            out[f"{key}_ttm_yoy_pct_ky_truoc"] = _r(_pct(_sum(hist, key, 1), _sum(hist, key, 5)))
            # CAGR theo năm, tính trên TTM (khác tăng trưởng TTM: đo tốc độ bình quân nhiều năm)
            out[f"{key}_cagr_3y_pct"] = _r(_cagr(cur, _sum(hist, key, 12), 3))
            out[f"{key}_cagr_5y_pct"] = _r(_cagr(cur, _sum(hist, key, 20), 5))
    # Tăng trưởng từng quý so với cùng quý năm trước, quý gần nhất và quý liền trước theo lịch.
    for j in (0, 1):
        for key in ("rev", "npat"):
            pct, ky, a, b = _yoy_lich(hist, key, j)
            out.setdefault(f"{key}_yoy_q", []).append(_r(pct))
            if key == "npat":
                out.setdefault("npat_yoy_q_chi_tiet", []).append(
                    {"ky": ky, "lnst": _r(a, 0), "lnst_cung_ky": _r(b, 0), "pct": _r(pct, 2)})
    thieu = quy_thieu(hist)
    if thieu:
        out["quy_thieu"] = thieu
    if not bank:
        c, p = out.get("cfo_ttm"), out.get("npat_ttm")
        out["cfo_to_npat"] = _r(c / p, 2) if c is not None and p and p > 0 else None
        c8, p8 = _sum(hist, "cfo", 0, 8), _sum(hist, "npat", 0, 8)
        out["cfo_to_npat_8q"] = _r(c8 / p8, 2) if c8 is not None and p8 and p8 > 0 else None
        am, mp, top = 0, _map(hist), _idx(hist[0]["k"])
        while True:
            h = mp.get(top - am)
            v = _n(h.get("cfo")) if h else None
            if v is None or v >= 0:
                break
            am += 1
        out["cfo_am_lien_quy"] = am if _n(hist[0].get("cfo")) is not None else None
        gm = [_gm(h) for h in hist[:8]]
        out["gm_pct_4q"] = [_r(x) for x in gm[:4]]
        # Biên gộp: bình quân 2 quý gần nhất so với bình quân 2 quý liền trước, theo lịch, số chưa làm tròn.
        mp_, top_ = _map(hist), _idx(hist[0]["k"])
        g4 = [_gm(mp_[top_ - j]) if (top_ - j) in mp_ else None for j in range(4)]
        if None not in g4:
            a2, b2 = (g4[0] + g4[1]) / 2, (g4[2] + g4[3]) / 2
            out["bien_gop_2q"] = {"tb_2q_gan": round(a2, 4), "tb_2q_truoc": round(b2, 4),
                                  "doi_diem": round(a2 - b2, 4), "ky": [_ky(top_ - j) for j in range(4)]}
        g8 = [x for x in gm if x is not None]
        out["gm_pct_tb_8q"] = _r(sum(g8) / len(g8)) if len(g8) >= 4 else None
        d0 = _n(hist[0].get("debt"))
        _, h4 = _cung_ky(hist, 0)
        d4 = _n(h4.get("debt")) if h4 else None
        e0 = _n(hist[0].get("equity"))
        out["no_vay_4q_pct"] = _r(_pct(d0, d4))
        out["no_vay_vcsh"] = _r(d0 / e0, 2) if d0 is not None and e0 and e0 > 0 else None
    else:
        out["provision_yoy_q"] = [_r(_yoy_abs(hist, "provision", i)) for i in (0, 1)]
        p0, p4 = _sum(hist, "provision", 0), _sum(hist, "provision", 4)
        out["provision_ttm_yoy_pct"] = _r(_pct(abs(p0), abs(p4))) if p0 is not None and p4 else None
    out["vcsh"] = _r(_n(hist[0].get("equity")), 0)
    out["lo_quy_gan_nhat"] = (_n(hist[0].get("npat")) or 0) < 0
    # Số quý LIỀN NHAU mỗi phép tính cần; tách khỏi số quý nguồn trả về (so_quy).
    out["quy_can"] = QUY_CAN
    khong = [k for k in (["rev_ttm", "npat_ttm", "npat_ttm_yoy_pct", "npat_cagr_3y_pct", "npat_cagr_5y_pct"]
                         + ([] if bank else ["cfo_ttm", "cfo_to_npat", "cfo_to_npat_8q"]))
             if out.get(k) is None]
    if khong:
        out["khong_tinh"] = khong
    return {k: v for k, v in out.items() if v is not None}


# ---------------------------------------------------------------- CIR ngân hàng 4 quý (PR 35, Anh chốt 12-12-2026)
CIR_KHOANG_HOP_LY = (5.0, 200.0)   # %: ngoài khoảng này coi là số lỗi, không dùng


def cir_ttm(hist: list[dict], loai_so: str | None = None) -> dict:
    """CIR ngân hàng 4 quý gần nhất (TTM) từ báo cáo kết quả kinh doanh, để chấm FA.

    CIR TTM = tổng chi phí hoạt động 4 quý / tổng thu nhập hoạt động 4 quý (KHÔNG lấy trung bình 4 tỷ lệ quý).
    Chi phí hoạt động từng quý = tổng thu nhập hoạt động (toi) - lợi nhuận thuần hoạt động trước dự phòng (ppop),
    nên không gồm dự phòng (khớp định nghĩa VCI đã đối chiếu tay 11 ngân hàng).
    Cần đủ 4 quý LIỀN NHAU tính từ quý mới nhất, mỗi quý có cả toi và ppop. Thiếu hay hở một quý thì MISSING,
    không tính bằng 3 quý. Số quý nguồn chưa xác nhận là số riêng từng quý (có thể là lũy kế) thì INVALID.
    Trả {trang_thai, gia_tri, ky, chi_phi_4q, thu_nhap_4q, cir_quy_tinh, ly_do}; chỉ VALID mới được dùng chấm."""
    out = {"trang_thai": None, "gia_tri": None, "ky": [], "chi_phi_4q": None, "thu_nhap_4q": None,
           "cir_quy_tinh": None, "ly_do": None, "loai_so": loai_so,
           "cach_tinh": "tổng chi phí hoạt động 4 quý / tổng thu nhập hoạt động 4 quý, không gồm dự phòng"}
    if not hist:
        return {**out, "trang_thai": "MISSING", "ly_do": "không có số quý"}
    m, top = _map(hist), _idx(hist[0]["k"])
    out["ky"] = [_ky(top - j) for j in range(4)]
    toi, cp = [], []
    for j in range(4):
        h = m.get(top - j)
        if h is None:
            return {**out, "trang_thai": "MISSING", "ly_do": f"thiếu quý {_ky(top - j)}"}
        a, b = _n(h.get("toi")), _n(h.get("ppop"))
        if a is None or b is None or a != a or b != b:
            ten = "tổng thu nhập hoạt động" if a is None or a != a else "lợi nhuận trước dự phòng"
            return {**out, "trang_thai": "MISSING", "ly_do": f"quý {_ky(top - j)} thiếu {ten}"}
        toi.append(a)
        cp.append(a - b)
    if toi[0] > 0:
        out["cir_quy_tinh"] = _r(cp[0] / toi[0] * 100)
    out["thu_nhap_4q"], out["chi_phi_4q"] = _r(sum(toi), 0), _r(sum(cp), 0)
    if loai_so == "chua_xac_nhan":
        return {**out, "trang_thai": "INVALID", "ly_do": "chưa xác nhận số quý là số riêng từng quý"}
    if sum(toi) <= 0:
        return {**out, "trang_thai": "INVALID", "ly_do": "tổng thu nhập hoạt động 4 quý không dương"}
    if sum(cp) <= 0:
        return {**out, "trang_thai": "INVALID", "ly_do": "chi phí hoạt động 4 quý không dương"}
    x = sum(cp) / sum(toi) * 100
    lo, hi = CIR_KHOANG_HOP_LY
    if not lo <= x <= hi:
        return {**out, "trang_thai": "INVALID", "ly_do": f"CIR 4 quý {x:.2f}% ngoài khoảng {lo:g}-{hi:g}%"}
    return {**out, "trang_thai": "VALID", "gia_tri": _r(x)}


QUY_CAN = {"ttm": 4, "ttm_yoy": 8, "cfo_to_npat_8q": 8, "cagr_3y": 16, "cagr_5y": 24}


def _gm(h):
    """Biên gộp %; doanh thu không dương thì không có ý nghĩa (dữ liệu không đồng nhất)."""
    gp, rev = _n(h.get("gp")), _n(h.get("rev"))
    return gp / rev * 100 if gp is not None and rev and rev > 0 else None


def _yoy_abs(hist, key, i):
    """Như _yoy nhưng so trị tuyệt đối (chi phí dự phòng có thể mang dấu âm)."""
    h, g = _cung_ky(hist, i)
    if h is None or g is None:
        return None
    a, b = _n(h.get(key)), _n(g.get(key))
    return _pct(abs(a), abs(b)) if a is not None and b else None


def bat_thuong(hist: list[dict], bank: bool = False, toi_da: int = 4) -> list[dict]:
    """Quét 8 quý gần nhất, trả tối đa `toi_da` điểm lệch lớn nhất (đã sắp theo mức độ)."""
    out: list[tuple[float, dict]] = []

    def add(muc, ky, loai, so_lieu):
        out.append((muc, {"ky": ky, "loai": loai, "so_lieu": so_lieu}))

    cfo_da_ghi = False
    for i, h in enumerate(hist[:8]):
        p = h["p"]
        ry, ny = _yoy(hist, "rev", i), _yoy(hist, "npat", i)
        npat = _n(h.get("npat"))
        if npat is not None and npat < 0:
            add(5 - i * 0.1, p, "Quý lỗ", f"LNST {npat:,.0f} tỷ")
        if ny is not None and ny > 100 and (ry is None or ry < 10):
            add(4 - i * 0.1, p, "LNST tăng đột biến khi doanh thu không tăng tương ứng",
                f"LNST {ny:+.0f}% YoY, doanh thu {'?' if ry is None else f'{ry:+.0f}%'}")
        if ny is not None and ry is not None and ry > 5 and ny < -10:
            add(3 - i * 0.1, p, "Doanh thu tăng nhưng LNST giảm", f"doanh thu {ry:+.0f}%, LNST {ny:+.0f}% YoY")
        if bank:
            pv = _yoy_abs(hist, "provision", i)
            if pv is not None and ny is not None and pv < -30 and ny > 0:
                add(4 - i * 0.1, p, "Lãi tăng nhờ giảm trích lập dự phòng",
                    f"dự phòng {pv:+.0f}%, LNST {ny:+.0f}% YoY")
            continue
        _, h2 = _cung_ky(hist, i, 2)
        if h2 is not None:
            g0, g2 = _gm(h), _gm(h2)
            if g0 is not None and g2 is not None and abs(g0 - g2) > 3:
                add(2 + abs(g0 - g2) / 10 - i * 0.1, p, "Biên gộp thay đổi mạnh trong 2 quý",
                    f"{g2:.1f}% thành {g0:.1f}%")
        _, h1 = _cung_ky(hist, i, 1)
        c1 = _n(h1.get("cfo")) if h1 else None
        c0 = _n(h.get("cfo"))
        if c0 is not None and c1 is not None and c0 < 0 and c1 < 0 and not cfo_da_ghi:
            cfo_da_ghi = True  # chỉ ghi cặp gần nhất
            add(3 - i * 0.1, p, "CFO âm 2 quý liền", f"CFO {c1:,.0f} và {c0:,.0f} tỷ")
    _, h4 = _cung_ky(hist, 0)
    if not bank and h4 is not None:
        d0, d4 = _n(hist[0].get("debt")), _n(h4.get("debt"))
        e0 = _n(hist[0].get("equity"))
        g = _pct(d0, d4)
        if g is not None and g > 50 and e0 and d0 / e0 > 0.3:
            add(3.5, hist[0]["p"], "Nợ vay tăng trên 50% trong 4 quý", f"{d4:,.0f} thành {d0:,.0f} tỷ ({g:+.0f}%)")
    seen, res = set(), []
    for _, x in sorted(out, key=lambda t: -t[0]):
        if x["loai"] not in seen:  # mỗi loại chỉ giữ lần gần nhất, nặng nhất
            seen.add(x["loai"])
            res.append(x)
    return res[:toi_da]
