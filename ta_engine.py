"""
Engine kỹ thuật bằng Python (0 token, cùng dữ liệu luôn ra cùng kết quả). v4.1 giai đoạn 3.

  xu_huong(kt), dong_tien(kt)   nhãn theo luật (trước đây AI đọc)
  vsa_ung_vien(px)              ứng viên mẫu VSA trên 20 phiên gần nhất (AI chỉ chọn và diễn giải)
  phuong_an(kt)                 các phương án Entry/SL lập từ hỗ trợ, EMA9, WMA45, đỉnh 20 phiên
AI không tự tạo mức giá: chỉ chọn một phương án Python đã kiểm (SL tối đa 7%, R:R từ 2, vùng rộng tối đa 2%).
"""
from __future__ import annotations

VSA_PHIEN = 20
SAT_HO_TRO = 3.0    # % giá cách mức hỗ trợ tối đa để lập phương án mua chỉnh
RONG = 1.5          # % độ rộng vùng entry lập sẵn (luật cho phép tối đa 2%)
DUOI_HO_TRO = 1.5   # % đặt SL dưới mức hỗ trợ


def _n(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def xu_huong(kt: dict) -> str | None:
    c, e, w = _n(kt.get("close")), _n(kt.get("ema9")), _n(kt.get("wma45"))
    if None in (c, e, w):
        return None
    if c > w and e > w:
        return "Tăng"
    if c < w and e < w:
        return "Giảm"
    return "Đi ngang"


CHUA_XAC_NHAN = "Chưa xác nhận"


def dong_tien(kt: dict) -> str | None:
    """Phiên chưa đóng cửa (trước 15h): khối lượng mới một phần, không kết luận dòng tiền."""
    if kt.get("phien_dang_giao_dich"):
        return CHUA_XAC_NHAN
    if kt.get("vsa_volume_unreliable"):  # 20 phiên sau sự kiện cổ phiếu: khối lượng chưa điều chỉnh
        return CHUA_XAC_NHAN
    vr, ch = _n(kt.get("vol_ratio")), _n(kt.get("chg_1d_pct"))
    if vr is None or ch is None:
        return None
    if vr >= 1.5 and ch > 0:
        return "Vào"
    if vr >= 1.5 and ch < 0:
        return "Ra"
    return "Trung tính"


# ---------------------------------------------------------------- VSA
TANG = {"No Supply", "Stopping Volume", "Selling Climax", "SOS"}
GIAM = {"No Demand", "Upthrust", "SOW"}


def vsa_ung_vien(px, n: int = VSA_PHIEN, toi_da: int = 5, su_kien: list[str] | None = None) -> dict:
    """px: DataFrame cột time, open, high, low, close, volume (tăng dần theo thời gian).
    Trả {ung_vien[{ngay, mau, huong, so_lieu}], goi_y}. goi_y chỉ khi có ít nhất 2 phiên cùng chiều
    trong 10 phiên gần nhất, không kết luận từ một cây nến. "Cùng chiều" = cùng nhóm tăng (No Supply,
    Stopping Volume, Selling Climax đã xác nhận, SOS) hoặc cùng nhóm giảm (No Demand, Upthrust, SOW);
    tín hiệu "Chưa xác nhận" không được đếm vào nhóm nào."""
    # Cửa sổ (vòng 5, đã kiểm): cần n + 20 = 40 phiên ĐÃ ĐÓNG CỬA (người gọi bỏ phiên đang giao dịch).
    # n = 20 phiên gần nhất để dò mẫu; mỗi phiên mẫu i so với TB của 20 phiên TRƯỚC nó (i-20..i-1), không tính chính nó.
    # su_kien: ngày sự kiện cổ phiếu (khối lượng chưa điều chỉnh). Phiên mẫu mà cửa sổ [i-20, i] vắt qua ngày
    # sự kiện thì bỏ, vì TB20 trộn khối lượng trước và sau sự kiện.
    if px is None or len(px) < n + 20:
        return {"ung_vien": [], "goi_y": "Chưa đủ dữ liệu"}
    d = px.tail(n + 20).reset_index(drop=True)
    ngay_d = [str(x)[:10] for x in d["time"]] if "time" in d.columns else None
    moc = []
    for s in su_kien or []:
        if ngay_d:
            k = next((j for j, x in enumerate(ngay_d) if x >= str(s)[:10]), None)
            if k is not None:
                moc.append(k)
    hi, lo, cl, vo = (d[c].astype(float).tolist() for c in ("high", "low", "close", "volume"))
    sp = [h - l for h, l in zip(hi, lo)]
    out = []
    for i in range(len(d) - n, len(d)):
        if any(i - 20 < k <= i for k in moc):
            continue  # cửa sổ khối lượng vắt qua sự kiện cổ phiếu
        vma = sum(vo[i - 20:i]) / 20
        spa = sum(sp[i - 20:i]) / 20
        if not vma or not spa or not sp[i]:
            continue
        pos = (cl[i] - lo[i]) / sp[i]          # 0 = đóng ở đáy nến, 1 = ở đỉnh
        up, rv, rs = cl[i] > cl[i - 1], vo[i] / vma, sp[i] / spa
        thap_hon_2 = vo[i] < vo[i - 1] and vo[i] < vo[i - 2]
        day20 = lo[i] <= min(lo[i - 20:i])
        dinh10 = hi[i] > max(hi[i - 10:i])
        giam5 = cl[i - 1] < cl[i - 6]
        mau = None
        if not up and rs > 1.5 and rv > 2 and pos > 0.4 and day20:
            mau = "Selling Climax"
        elif not up and rv > 1.8 and pos > 0.5 and giam5:
            mau = "Stopping Volume"
        elif dinh10 and pos < 0.3 and rv > 1.3:
            mau = "Upthrust"
        elif up and rs > 1.3 and pos > 0.7 and rv > 1.5:
            mau = "SOS"
        elif not up and rs > 1.3 and pos < 0.3 and rv > 1.5:
            mau = "SOW"
        elif up and rs < 0.7 and thap_hon_2 and rv < 0.8:
            mau = "No Demand"
        elif not up and rs < 0.7 and thap_hon_2 and rv < 0.8:
            mau = "No Supply"
        if mau:
            ngay = str(d["time"].iloc[i])[:10] if "time" in d.columns else str(i)
            huong = "Tăng" if mau in TANG else "Giảm"
            if mau == "Selling Climax":
                # Bán tháo chỉ thành tín hiệu hấp thụ cung khi có phiên xác nhận trong 3 phiên sau:
                # có phiên đóng cửa trên giá đóng cửa phiên climax và giá không thủng đáy phiên climax.
                sau = range(i + 1, min(i + 4, len(d)))
                if not len(sau):
                    huong, mau = "Chưa xác nhận", "Selling Climax (chưa có phiên xác nhận)"
                elif min(lo[j] for j in sau) < lo[i]:
                    huong, mau = "Chưa xác nhận", "Selling Climax (giá tiếp tục giảm)"
                elif not any(cl[j] > cl[i] for j in sau):
                    huong, mau = "Chưa xác nhận", "Selling Climax (chưa có phiên xác nhận)"
            out.append({"ngay": ngay, "mau": mau, "huong": huong, "gia": round(float(cl[i]), 2),
                        "so_lieu": f"KL {rv:.1f} lần TB20, biên độ {rs:.1f} lần TB, đóng cửa {pos * 100:.0f}% thân nến",
                        "_i": i})
    gan = [x for x in out if x["_i"] >= len(d) - 10]
    t, g = sum(x["huong"] == "Tăng" for x in gan), sum(x["huong"] == "Giảm" for x in gan)
    if t >= 2 and t > g:
        goi_y = VSA_TANG
    elif g >= 2 and g > t:
        goi_y = VSA_GIAM
    else:
        goi_y = "Chưa rõ"
    for x in out:
        x.pop("_i")
    gan_nhat = out[-1]["mau"] if out else None
    return {"ung_vien": out[::-1][:toi_da], "goi_y": goi_y,
            # xác nhận: đủ 2 phiên cùng chiều trong 10 phiên VÀ phiên khớp mẫu gần nhất cùng chiều đó
            "xac_nhan": goi_y in (VSA_TANG, VSA_GIAM) and gan_nhat is not None
            and ((gan_nhat in TANG) == (goi_y == VSA_TANG)),
            "so_phien_tang": t, "so_phien_giam": g}


VSA_TANG, VSA_GIAM = "Cung cạn, cầu hấp thụ", "Cầu yếu, có dấu hiệu phân phối"


def vi_tri(kt: dict) -> str | None:
    """Vị trí giá: sát hỗ trợ, sát kháng cự (cách tối đa 3%) hoặc giữa vùng."""
    c = _n(kt.get("close"))
    if not c:
        return None
    sup = [v for v in map(_n, kt.get("support") or []) if v and v <= c]
    res = [v for v in map(_n, kt.get("resistance") or []) if v and v >= c]
    if sup and (c - max(sup)) / max(sup) * 100 <= SAT_HO_TRO:
        return "Sát hỗ trợ"
    if res and (min(res) - c) / c * 100 <= SAT_HO_TRO:
        return "Sát kháng cự"
    return "Giữa vùng"


# ---------------------------------------------------------------- phương án Entry/SL
def phuong_an(kt: dict) -> list[dict]:
    """Lập phương án từ các mức hợp lệ. TP và R:R do rules.ke_hoach tính sau. Xu hướng Giảm: không lập."""
    if xu_huong(kt) in (None, "Giảm"):
        return []
    close = _n(kt.get("close"))
    low20 = _n(kt.get("low_20d"))
    muc = []
    for ten, v in [*(("hỗ trợ", s) for s in (kt.get("support") or [])),
                   ("EMA9", kt.get("ema9")), ("WMA45", kt.get("wma45"))]:
        v = _n(v)
        if v and v <= close and (close - v) / v * 100 <= SAT_HO_TRO:
            muc.append((ten, v))
    out, seen = [], []
    for ten, v in sorted(muc, key=lambda t: -t[1]):
        if any(abs(v - s) / s * 100 < 1 for s in seen):
            continue  # gộp các mức sát nhau
        seen.append(v)
        lo, hi = round(v, 2), round(min(close, v * (1 + RONG / 100)), 2)
        san = min([x for x in (v, low20) if x and x <= v * 1.0001 and (v - x) / v * 100 <= 3] or [v])
        sl = round(san * (1 - DUOI_HO_TRO / 100), 2)
        out.append({"id": f"A{len(out) + 1}", "loai": "Mua chỉnh về " + ten, "entry": [lo, max(lo, hi)], "sl": sl,
                    "co_so": f"{ten} {v:g}, SL dưới {'đáy 20 phiên' if san != v else ten} {DUOI_HO_TRO:g}%"})
    h20, vr, ch = _n(kt.get("high_20d")), _n(kt.get("vol_ratio")), _n(kt.get("chg_1d_pct"))
    # bứt phá cần khối lượng cả phiên: phiên chưa đóng cửa thì không lập phương án B
    if not kt.get("phien_dang_giao_dich") and not kt.get("vsa_volume_unreliable") and h20 and vr and ch and vr >= 1.5 and ch > 0 and close >= h20 * 0.99:
        nen = max([x for x in (_n(kt.get("ema9")), *(_n(s) for s in kt.get("support") or [])) if x and x < close] or [close * 0.95])
        out.append({"id": "B1", "loai": "Mua bứt phá đỉnh 20 phiên", "entry": [round(close * 0.99, 2), round(close, 2)],
                    "sl": round(nen * (1 - DUOI_HO_TRO / 100), 2),
                    "co_so": f"vượt đỉnh 20 phiên {h20:g} với KL {vr:.1f} lần TB20"})
    return out


def vung_cho(kt: dict) -> dict:
    """Khi chưa có phương án: vùng chờ (hỗ trợ gần nhất dưới giá) và mốc kỹ thuật tham khảo."""
    close = _n(kt.get("close")) or 0
    sup = sorted([v for v in (_n(s) for s in kt.get("support") or []) if v and v < close], reverse=True)
    low = _n(kt.get("low_60d"))
    ht = sup[0] if sup else low
    return {"vung_cho": ht, "moc_ky_thuat": round(ht * (1 - DUOI_HO_TRO / 100), 2) if ht else None}
