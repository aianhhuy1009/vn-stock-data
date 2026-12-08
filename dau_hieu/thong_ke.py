"""Lớp 1 (thiết kế v9 mục 4): biến động có bất thường so với lịch sử riêng doanh nghiệp không.

- Phân vị: nội suy tuyến tính (giống numpy.percentile mặc định), tính trên quan sát LỊCH SỬ (không gồm kỳ đang xét).
- MAD = trung vị của |x − trung vị| (không nhân hệ số 1,4826). Phép kiểm: |giá trị − trung vị| > k × MAD.
- Phía kiểm theo chỉ báo: 'tang' (P90, MAD chỉ tính khi giá trị cao hơn trung vị), 'giam' (P10, MAD khi thấp hơn),
  'hai_phia' (cả hai). Vượt một trong hai phép (phân vị hoặc MAD) là qua lớp 1.
- Số quan sát: <8 không kết luận theo lịch sử; 8-11 chỉ MAD ("độ tin cậy hạn chế"); 12-19 phân vị hoặc MAD
  ("ngưỡng thử nghiệm"); từ 20 phân vị là chính, MAD bổ trợ.
- MAD dưới mức tối thiểu của đơn vị -> không dùng MAD; khi đó dùng phân vị nếu đủ 12 quan sát, chưa đủ thì
  dùng ngưỡng biến động tuyệt đối tối thiểu.
"""
from __future__ import annotations


def trung_vi(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def phan_vi(xs: list[float], p: float) -> float:
    s = sorted(xs)
    if len(s) == 1:
        return s[0]
    h = (len(s) - 1) * p
    lo = int(h)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (h - lo)


def mad(xs: list[float]) -> float:
    m = trung_vi(xs)
    return trung_vi([abs(x - m) for x in xs])


def lop1(lich_su: list[tuple[str, float]], gia_tri: float, phia: str, don_vi: str, cfg: dict,
         loai_quan_sat: str) -> dict:
    """lich_su: [(kỳ, quan sát)] cùng MỘT loại quan sát, không gồm kỳ đang xét."""
    c = cfg["lop1"]
    moc = c["moc_quan_sat"]
    xs = [v for _, v in lich_su if v is not None]
    n = len(xs)
    out = {"loai_quan_sat": loai_quan_sat, "phia_kiem": phia, "don_vi": don_vi, "gia_tri": gia_tri,
           "so_quan_sat": n, "quan_sat": [(k, round(v, 2)) for k, v in lich_su if v is not None],
           "kich_hoat": [], "ghi_chu": []}
    if gia_tri is None:
        out["ket_luan"] = "Chưa đủ dữ liệu"
        out["ghi_chu"].append("không tính được giá trị kỳ này")
        return out
    nguong_abs = c["bien_dong_tuyet_doi_toi_thieu"][don_vi]
    if n >= 1:
        out["trung_vi"] = round(trung_vi(xs), 4)
    if n < moc["toi_thieu"]:
        out["muc_lich_su"] = f"dưới {moc['toi_thieu']} quan sát: không kết luận theo lịch sử"
        if _vuot_abs(gia_tri, phia, nguong_abs):
            out["kich_hoat"].append(f"ngưỡng tuyệt đối {nguong_abs}")
            out["ket_luan"] = "Có theo quy mô (chưa đủ lịch sử)"
        else:
            out["ket_luan"] = "Không"
        return out
    m = trung_vi(xs)
    d = mad(xs)
    p_tren, p_duoi = phan_vi(xs, c["phan_vi_tren"]), phan_vi(xs, c["phan_vi_duoi"])
    out.update({"mad": round(d, 4), "p_tren": round(p_tren, 4), "p_duoi": round(p_duoi, 4),
                "nguong_mad": round(c["so_lan_mad"] * d, 4)})
    mad_dung = d >= c["mad_toi_thieu"][don_vi]
    if not mad_dung:
        out["ghi_chu"].append(f"MAD {d:.2f} dưới mức tối thiểu {c['mad_toi_thieu'][don_vi]}: không dùng phép MAD")
    dung_phan_vi = n >= moc["phan_vi"]
    if n < moc["phan_vi"]:
        out["muc_lich_su"] = "8-11 quan sát: chỉ dùng trung vị và MAD, độ tin cậy hạn chế"
    elif n < moc["chinh"]:
        out["muc_lich_su"] = "12-19 quan sát: phân vị hoặc MAD, ngưỡng thử nghiệm"
    else:
        out["muc_lich_su"] = "từ 20 quan sát: phân vị là chính, MAD bổ trợ"
    if dung_phan_vi:
        if phia in ("tang", "hai_phia") and gia_tri > p_tren:
            out["kich_hoat"].append(f"P{round(c['phan_vi_tren']*100)} (>{p_tren:.2f})")
        if phia in ("giam", "hai_phia") and gia_tri < p_duoi:
            out["kich_hoat"].append(f"P{round(c['phan_vi_duoi']*100)} (<{p_duoi:.2f})")
    if mad_dung and abs(gia_tri - m) > c["so_lan_mad"] * d:
        cao = gia_tri > m
        if phia == "hai_phia" or (phia == "tang" and cao) or (phia == "giam" and not cao):
            out["kich_hoat"].append(f"{c['so_lan_mad']:g} MAD, {'cao hơn' if cao else 'thấp hơn'} trung vị")
    if not mad_dung and not dung_phan_vi:
        if _vuot_abs(gia_tri, phia, nguong_abs):
            out["kich_hoat"].append(f"ngưỡng tuyệt đối {nguong_abs} (MAD quá nhỏ, chưa đủ 12 quan sát)")
            out["ket_luan"] = "Có theo quy mô (chưa đủ lịch sử)"
            return out
    out["ket_luan"] = "Có theo lịch sử" if out["kich_hoat"] else "Không"
    return out


def _vuot_abs(v: float, phia: str, nguong: float) -> bool:
    return (phia in ("tang", "hai_phia") and v >= nguong) or (phia in ("giam", "hai_phia") and v <= -nguong)
