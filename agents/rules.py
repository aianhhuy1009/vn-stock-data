"""
Luật cố định tính bằng code (0 token, luôn đúng luật), AI chỉ viết lời:
  ke_hoach(ta, kt)               chọn TP theo kháng cự gần nhất, tính % cắt lỗ và R:R
  quyet_dinh(fa, mac, ta, chk)   ma trận FA x Vĩ mô x Kỹ thuật + luật hạ bậc -> hành động, tỷ trọng
"""
from __future__ import annotations

SL_MAX = 7.0      # % cắt lỗ tối đa tính từ giữa vùng entry
RR_MIN = 2.0      # R:R tối thiểu
RSI_MAX = 70      # trên mức này: hạ một bậc, không mua đuổi
VUNG_MUA = 3.0    # giá cách hỗ trợ gần nhất (phía dưới) không quá 3% = đã về vùng giá mục tiêu

LADDER = ["ĐỨNG NGOÀI / BÁN", "QUAN SÁT", "LƯỚT SÓNG NGẮN", "MUA THĂM DÒ", "MUA CHUẨN VỊ THẾ"]
TY_TRONG = {"MUA CHUẨN VỊ THẾ": "20-30%", "MUA THĂM DÒ": "10-20%", "LƯỚT SÓNG NGẮN": "5-10%",
            "QUAN SÁT": "0%", "ĐỨNG NGOÀI / BÁN": "0%"}
MUA = {"MUA CHUẨN VỊ THẾ", "MUA THĂM DÒ", "LƯỚT SÓNG NGẮN"}


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def ke_hoach(ta: dict, kt: dict | None) -> tuple[dict, dict | None]:
    """Trả (ta đã sửa tp/rr, kiem_tra_ta). TP1 = mức kháng cự gần nhất trên vùng entry
    (resistance, đỉnh 20 và 60 phiên), TP2 = mức kế tiếp. Không có entry/sl thì kiem_tra_ta = None."""
    ta = dict(ta)
    en = ta.get("entry")
    en = [_num(x) for x in (en if isinstance(en, list) else [en])] if en is not None else []
    sl = _num(ta.get("sl"))
    if not en or None in en or sl is None:
        return ta, None
    lo, hi = min(en), max(en)
    mid = (lo + hi) / 2
    if not (0 < sl < mid):
        return ta, None
    kt = kt or {}
    levels = [*(kt.get("resistance") or []), kt.get("high_20d"), kt.get("high_60d")]
    levels = sorted({round(v, 2) for v in map(_num, levels) if v is not None and v > hi})
    if levels:
        ta["tp"] = levels[:2]
    tp = ta.get("tp")
    tp1 = _num(tp[0] if isinstance(tp, list) and tp else tp)
    if tp1 is None or tp1 <= mid:
        return ta, None
    sl_pct = (mid - sl) / mid * 100
    rr = (tp1 - mid) / (mid - sl)
    ta["rr"] = f"1:{rr:.1f}"
    return ta, {"sl_pct": round(sl_pct, 1), "rr": round(rr, 2),
                "dat_sl": sl_pct <= SL_MAX, "dat_rr": rr >= RR_MIN, "tp_tu_code": bool(levels)}


def ep_khuyen_nghi(text: str, qd: dict) -> str:
    """Nếu CIO viết sai dòng KHUYẾN NGHỊ thì thay bằng quyết định của code."""
    want = f"KHUYẾN NGHỊ: {qd['hanh_dong']} ({qd['ty_trong']})"
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if "KHUYẾN NGHỊ" in line.upper():
            if qd["hanh_dong"] not in line:
                lines[i] = f"🎯 <b>{want}</b>"
            return "\n".join(lines)
    return "\n".join([*lines[:1], f"🎯 <b>{want}</b>", *lines[1:]])  # thiếu dòng: chèn sau tiêu đề


def ve_vung_mua(kt: dict | None) -> float | None:
    """Trả mức hỗ trợ nếu giá đang nằm trong VUNG_MUA % phía trên hỗ trợ gần nhất (support, đáy 20 phiên)."""
    kt = kt or {}
    close = _num(kt.get("close"))
    if not close:
        return None
    ht = [v for v in map(_num, [*(kt.get("support") or []), kt.get("low_20d")]) if v and v <= close]
    if not ht:
        return None
    h = max(ht)
    return h if (close - h) / h * 100 <= VUNG_MUA else None


def _down(act: str, n: int = 1) -> str:
    return LADDER[max(0, LADDER.index(act) - n)]


def quyet_dinh(fa: dict, mac: dict, ta: dict, chk: dict | None, kt: dict | None = None) -> dict:
    """Ma trận v3 (đã duyệt 07/12/2026). Trả {hanh_dong, ty_trong, ly_do[]}."""
    ly_do: list[str] = []
    diem = None if "loi" in fa else _num(fa.get("diem_bctc"))
    vm = None if "loi" in mac else mac.get("tac_dong")
    xh = None if "loi" in ta else ta.get("xu_huong")
    dt = ta.get("dong_tien")
    bat_loi = vm == "Bất lợi"

    if diem is None or xh is None:
        act = "QUAN SÁT"
        ly_do.append("thiếu " + ("FA" if diem is None else "Kỹ thuật") + ", tối đa Quan sát")
    elif diem >= 7:
        if xh == "Tăng":
            act = "MUA THĂM DÒ" if bat_loi else "MUA CHUẨN VỊ THẾ"
            ly_do.append(f"FA {diem:g} + xu hướng Tăng" + (" nhưng vĩ mô Bất lợi" if bat_loi else ""))
        elif xh == "Đi ngang":
            if vm == "Thuận lợi" and dt != "Ra":
                act = "MUA THĂM DÒ"
                ly_do.append(f"FA {diem:g} + vĩ mô Thuận lợi + đi ngang")
            else:
                act = "QUAN SÁT"
                ly_do.append(f"FA {diem:g} + đi ngang, vĩ mô chưa Thuận lợi")
        else:
            act = "QUAN SÁT"
            ly_do.append(f"FA {diem:g} nhưng xu hướng Giảm: không bắt dao rơi")
    elif diem >= 6:
        act = {"Tăng": "MUA THĂM DÒ", "Đi ngang": "QUAN SÁT"}.get(xh, "ĐỨNG NGOÀI / BÁN")
        ly_do.append(f"FA {diem:g} (trung bình) + xu hướng {xh}")
        ht = ve_vung_mua(kt) if xh == "Giảm" else None
        if ht:  # luật anh chốt 07/12: giá giảm nhưng đã về vùng giá mục tiêu thì Quan sát
            act = "QUAN SÁT"
            ly_do.append(f"giá đã về vùng hỗ trợ {ht:g} (cách dưới {VUNG_MUA:g}%): theo dõi tín hiệu tạo đáy")
    else:
        if xh == "Tăng" and not bat_loi and dt == "Vào":
            act = "LƯỚT SÓNG NGẮN"
            ly_do.append(f"FA {diem:g} yếu, chỉ lướt vì xu hướng Tăng có dòng tiền Vào")
        else:
            act = "ĐỨNG NGOÀI / BÁN"
            ly_do.append(f"FA {diem:g} yếu + xu hướng {xh}")

    if act == "MUA CHUẨN VỊ THẾ" and fa.get("dinh_gia") == "Đắt":
        act = "MUA THĂM DÒ"
        ly_do.append("định giá Đắt: hạ xuống thăm dò")
    if act in MUA and not (chk and chk["dat_sl"] and chk["dat_rr"]):
        act = "QUAN SÁT"
        ly_do.append("chưa có điểm mua đạt cắt lỗ ≤7% và R:R ≥2" if chk is None else
                     f"R:R {chk['rr']} / cắt lỗ {chk['sl_pct']}% không đạt")
    rsi = _num(ta.get("rsi"))
    if act in MUA and rsi is not None and rsi > RSI_MAX:
        act = _down(act)
        ly_do.append(f"RSI {rsi:g} quá mua: hạ một bậc, chỉ mua khi chỉnh về entry")
    return {"hanh_dong": act, "ty_trong": TY_TRONG[act], "ly_do": ly_do}
