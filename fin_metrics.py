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


def _r(x, nd=1):
    return None if x is None else round(x, nd)


def lien_tiep(hist: list[dict]) -> bool:
    """Các quý liền nhau, không trùng, không hở (2026Q3, 2026Q2, ...)."""
    ks = [h["k"] for h in hist]
    for a, b in zip(ks, ks[1:]):
        ya, qa, yb, qb = a // 10, a % 10, b // 10, b % 10
        if not ((ya == yb and qa - qb == 1) or (ya - yb == 1 and qa == 1 and qb == 4)):
            return False
    return True


def _sum(hist, key, start, n=4):
    """Tổng n quý từ vị trí start; thiếu quý nào thì None (không bù)."""
    rows = hist[start:start + n]
    if len(rows) < n:
        return None
    vals = [_n(h.get(key)) for h in rows]
    return None if None in vals else sum(vals)


def _pct(a, b):
    """% thay đổi a so với b; b âm hoặc 0 thì không có ý nghĩa."""
    if a is None or b is None or b <= 0:
        return None
    return (a / b - 1) * 100


def _cagr(a, b, years):
    if a is None or b is None or a <= 0 or b <= 0:
        return None
    return ((a / b) ** (1 / years) - 1) * 100


def _yoy(hist, key, i):
    """Quý i so với cùng quý năm trước (i + 4), chỉ khi chuỗi liền nhau."""
    if i + 4 >= len(hist):
        return None
    return _pct(_n(hist[i].get(key)), _n(hist[i + 4].get(key)))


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
    for i in (0, 1):
        for key in ("rev", "npat"):
            out.setdefault(f"{key}_yoy_q", []).append(_r(_yoy(hist, key, i)))
    if not bank:
        c, p = out.get("cfo_ttm"), out.get("npat_ttm")
        out["cfo_to_npat"] = _r(c / p, 2) if c is not None and p and p > 0 else None
        c8, p8 = _sum(hist, "cfo", 0, 8), _sum(hist, "npat", 0, 8)
        out["cfo_to_npat_8q"] = _r(c8 / p8, 2) if c8 is not None and p8 and p8 > 0 else None
        am = 0
        for h in hist:
            v = _n(h.get("cfo"))
            if v is None or v >= 0:
                break
            am += 1
        out["cfo_am_lien_quy"] = am if _n(hist[0].get("cfo")) is not None else None
        gm = [_gm(h) for h in hist[:8]]
        out["gm_pct_4q"] = [_r(x) for x in gm[:4]]
        g8 = [x for x in gm if x is not None]
        out["gm_pct_tb_8q"] = _r(sum(g8) / len(g8)) if len(g8) >= 4 else None
        d0 = _n(hist[0].get("debt"))
        d4 = _n(hist[4].get("debt")) if n > 4 else None
        e0 = _n(hist[0].get("equity"))
        out["no_vay_4q_pct"] = _r(_pct(d0, d4))
        out["no_vay_vcsh"] = _r(d0 / e0, 2) if d0 is not None and e0 and e0 > 0 else None
    else:
        out["provision_yoy_q"] = [_r(_yoy_abs(hist, "provision", i)) for i in (0, 1)]
        p0, p4 = _sum(hist, "provision", 0), _sum(hist, "provision", 4)
        out["provision_ttm_yoy_pct"] = _r(_pct(abs(p0), abs(p4))) if p0 is not None and p4 else None
    out["vcsh"] = _r(_n(hist[0].get("equity")), 0)
    out["lo_quy_gan_nhat"] = (_n(hist[0].get("npat")) or 0) < 0
    return {k: v for k, v in out.items() if v is not None}


def _gm(h):
    gp, rev = _n(h.get("gp")), _n(h.get("rev"))
    return gp / rev * 100 if gp is not None and rev else None


def _yoy_abs(hist, key, i):
    """Như _yoy nhưng so trị tuyệt đối (chi phí dự phòng có thể mang dấu âm)."""
    if i + 4 >= len(hist):
        return None
    a, b = _n(hist[i].get(key)), _n(hist[i + 4].get(key))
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
        if i + 2 < len(hist):
            g0, g2 = _gm(h), _gm(hist[i + 2])
            if g0 is not None and g2 is not None and abs(g0 - g2) > 3:
                add(2 + abs(g0 - g2) / 10 - i * 0.1, p, "Biên gộp thay đổi mạnh trong 2 quý",
                    f"{g2:.1f}% thành {g0:.1f}%")
        c1 = _n(hist[i + 1].get("cfo")) if i + 1 < len(hist) else None
        c0 = _n(h.get("cfo"))
        if c0 is not None and c1 is not None and c0 < 0 and c1 < 0 and not cfo_da_ghi:
            cfo_da_ghi = True  # chỉ ghi cặp gần nhất
            add(3 - i * 0.1, p, "CFO âm 2 quý liền", f"CFO {c1:,.0f} và {c0:,.0f} tỷ")
    if not bank and len(hist) > 4:
        d0, d4 = _n(hist[0].get("debt")), _n(hist[4].get("debt"))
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
