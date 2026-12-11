"""
Luật cố định tính bằng code (0 token, luôn đúng luật), AI chỉ viết lời. Bản v4.1 (08/12/2026).
  ke_hoach(ta, kt)        chọn TP theo kháng cự gần nhất, tính % cắt lỗ, R:R, độ rộng vùng entry
  kiem_vi_mo(mac, today)  đếm tin có ngày, nguồn, URL; thiếu bằng chứng thì độ tin cậy Thấp
  quyet_dinh(...)         HAI kết luận cho cùng một bộ dữ liệu, nhà đầu tư tự chọn:
      ngan_han       (vài tuần đến 3 tháng): kỹ thuật, dòng tiền, vùng mua, SL tối đa 7%, R:R từ 2
      trung_dai_han  (6-24 tháng): FA, định giá, vĩ mô ngành, điều kiện thoát theo luận điểm bằng số
  Hai kết luận có thể khác nhau, không gộp thành một khuyến nghị.
"""
from __future__ import annotations

import re
from datetime import date, datetime

SL_MAX = 7.0      # % cắt lỗ tối đa tính từ giữa vùng entry
RR_MIN = 2.0      # R:R tối thiểu
RSI_MAX = 70      # trên mức này: hạ một bậc, không mua đuổi
VUNG_MUA = 3.0    # giá cách hỗ trợ gần nhất (phía dưới) không quá 3% = đã về vùng giá mục tiêu

RSI_TRAN = 75     # trên mức này: tối đa Quan sát
ENTRY_RONG = 2.0  # % độ rộng vùng entry tối đa
TIN_TOI_THIEU = 2 # dưới 2 tin có ngày, nguồn, URL trong 30 ngày: độ tin cậy vĩ mô Thấp

# Ngắn hạn. Không biết người dùng có đang giữ cổ phiếu hay không nên không dùng chữ BÁN.
DUNG_NGOAI = "ĐỨNG NGOÀI"
LADDER = [DUNG_NGOAI, "QUAN SÁT", "LƯỚT SÓNG NGẮN", "MUA THĂM DÒ", "MUA CHUẨN VỊ THẾ"]
TY_TRONG = {"MUA CHUẨN VỊ THẾ": "20-30%", "MUA THĂM DÒ": "10-20%", "LƯỚT SÓNG NGẮN": "5-10%",
            "QUAN SÁT": "0%", DUNG_NGOAI: "0%"}
TY_TRONG_MAX = {"MUA CHUẨN VỊ THẾ": 30, "MUA THĂM DÒ": 20, "LƯỚT SÓNG NGẮN": 10}
MUA = {"MUA CHUẨN VỊ THẾ", "MUA THĂM DÒ", "LƯỚT SÓNG NGẮN"}

# Trung-dài hạn (6-24 tháng)
TICH_LUY = "TÍCH LŨY"                 # đáng sở hữu, định giá còn hợp lý: mua dần ở vùng mua kỹ thuật
CHO_GIA = "CHỜ GIÁ HẤP DẪN"           # đáng sở hữu nhưng đang đắt
THEO_DOI = "THEO DÕI"                 # chưa đủ điều kiện sở hữu, theo dõi thêm
CHUA_PHU_HOP = "CHƯA PHÙ HỢP"         # FA yếu
THIEU_DL = "CHƯA ĐỦ DỮ LIỆU"
NGUOI_DANG_GIU = "Nếu đang nắm giữ: quản trị theo giá vốn và kế hoạch cắt lỗ riêng."


def nguoi_dang_giu(act: str, ta: dict | None) -> str:
    """Dòng 👤 chỉ nhắc mốc SL khi có số (08/12, ảnh HAH). 09/12 (ảnh GMD): câu phải tự giải thích, không trỏ
    tới dòng khác ("dòng ⏸", "trong báo cáo") vì dòng đó có thể bị rút gọn mất: nói rõ mốc là gì, nằm ở đâu."""
    ta = ta or {}
    ent, sl = ta.get("entry"), _num(ta.get("sl"))
    if act in MUA and ent and sl:
        vung = (f" (dưới vùng mua {_num(ent[0]):g}–{_num(ent[1]):g})"
                if isinstance(ent, list) and len(ent) == 2 and _num(ent[0]) and _num(ent[1]) else "")
        return NGUOI_DANG_GIU + f" Mốc cắt lỗ kỹ thuật (SL) {sl:g}{vung} chỉ để tham khảo."
    mk = _num(ta.get("moc_ky_thuat"))
    if mk:
        vc = _num(ta.get("vung_cho"))
        vi_tri = f" (dưới hỗ trợ gần nhất {vc:g})" if vc and vc > mk else " (dưới hỗ trợ gần nhất)"
        return NGUOI_DANG_GIU + f" Mốc kỹ thuật {mk:g}{vi_tri} chỉ để tham khảo, không phải lệnh cắt lỗ."
    return NGUOI_DANG_GIU + " Báo cáo này chưa có mốc cắt lỗ kỹ thuật."


# Tên mẫu VSA kèm giải nghĩa ngắn (người đọc không cần biết thuật ngữ)
VSA_NGHIA = {
    "Selling Climax": "bán tháo cao trào", "Stopping Volume": "khối lượng lớn chặn đà giảm",
    "Upthrust": "kéo lên rồi bị bán xuống", "SOS": "lực cầu mạnh", "SOW": "lực cung mạnh",
    "No Demand": "cầu cạn", "No Supply": "cung cạn",
}


def dong_vsa(ta: dict | None) -> str | None:
    """Dòng VSA do Python in: tên đầy đủ, nghĩa, phiên, giá đóng cửa, khối lượng so với TB20."""
    import html
    ta = ta or {}
    uv = ta.get("vsa_gan_nhat")
    if not isinstance(uv, dict) or not uv.get("mau"):
        return None
    ten = str(uv["mau"])
    goc = next((k for k in VSA_NGHIA if ten.startswith(k)), None)
    nghia = f" ({VSA_NGHIA[goc]})" if goc else ""
    gia = f", đóng cửa {_num(uv['gia']):g}" if _num(uv.get("gia")) else ""
    kl = str(uv.get("so_lieu") or "").split(",")[0]
    txt = (f"Mẫu VSA gần nhất: {ten}{nghia}, phiên {uv.get('ngay')}{gia}" + (f", {kl}" if kl else "")
           + f". Tổng hợp 10 phiên: {ta.get('vsa') or 'Chưa rõ'}")
    return "• " + html.escape(txt, quote=False)
# Tin doanh nghiệp (agent Vĩ mô, khóa tin_dn[].loai): rủi ro nặng thì tối đa Quan sát / Theo dõi
RUI_RO_NANG = {"Kiểm toán ngoại trừ", "Vi phạm pháp lý", "Cảnh báo/kiểm soát"}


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
    rong = (hi - lo) / lo * 100
    ta["rr"] = f"1:{rr:.1f}"
    return ta, {"sl_pct": round(sl_pct, 1), "rr": round(rr, 2), "entry_rong_pct": round(rong, 1),
                "dat_sl": sl_pct <= SL_MAX, "dat_rr": rr >= RR_MIN, "dat_entry": rong <= ENTRY_RONG,
                "tp_tu_code": bool(levels)}


def dong_ket_luan(qd: dict) -> list[str]:
    """Hai dòng kết luận chuẩn (code viết, CIO không được đổi)."""
    nh, dh = qd.get("ngan_han") or qd, qd.get("trung_dai_han")
    out = [f"⚡ <b>NGẮN HẠN: {nh['hanh_dong']} ({nh['ty_trong']})</b>"]
    if dh:
        out.append(f"🏛 <b>TRUNG-DÀI HẠN: {dh['hanh_dong']}</b>")
    return out


MIEN_TRU = "<i>Tham khảo, không phải khuyến nghị đầu tư.</i>"


def dong_cuoi(qd: dict, kq: dict | None = None) -> list[str]:
    """Các dòng cố định code tự thêm vào cuối báo cáo (CIO không phải viết, không bị cắt):
    cảnh báo dữ liệu, mức lỗ dự kiến, dòng cho người đang nắm giữ, lời miễn trừ."""
    import html
    out = []
    ctck = any(g.startswith("Công ty chứng khoán") for g in ((qd.get("trung_dai_han") or {}).get("ghi_chu") or []))
    if kq and kq.get("data_quality") == "Cảnh báo" and kq.get("canh_bao"):
        # Anh chốt 11/12: CTCK không chấm CFO nên bỏ cảnh báo thiếu dòng tiền (không còn giá trị phân biệt)
        cb = [x for x in kq["canh_bao"] if not (ctck and x.startswith("bctc.cfo"))]
        if cb:
            out.append("⚙️ <i>Dữ liệu: " + html.escape(cb[0].split(": ", 1)[-1], quote=False) + "</i>")
    nh = qd.get("ngan_han") or {}
    if nh.get("lo_du_kien_pct") is not None:
        out.append(f"💰 Chạm SL: lỗ dự kiến ~{nh['lo_du_kien_pct']:g}% tài khoản (giá có thể gap qua SL)")
    if qd.get("nguoi_dang_giu"):
        out.append("👤 <i>" + qd["nguoi_dang_giu"] + "</i>")
    pv = [g for g in ((qd.get("trung_dai_han") or {}).get("ghi_chu") or []) if g.startswith("Phân tích BĐS")]
    if pv:
        out.append("🏗 <i>" + html.escape(pv[0], quote=False) + "</i>")
    if ctck:
        out.append("🏗 <i>" + DONG_CTCK + "</i>")
    bt = [g for g in ((qd.get("trung_dai_han") or {}).get("ghi_chu") or []) if g.startswith(CANH_BAO_BU_TRU)]
    if bt:
        out.append("⚖️ <i>" + html.escape(bt[0], quote=False) + "</i>")
    moc = (kq or {}).get("moc_du_lieu") or {}
    if moc:
        phan = []
        if moc.get("bctc_ky"):
            phan.append("BCTC " + moc["bctc_ky"] + (f" (công bố {moc['bctc_cong_bo']})" if moc.get("bctc_cong_bo") else ""))
        if moc.get("phien_gia"):
            phan.append("giá phiên " + moc["phien_gia"] + (" (chưa đóng cửa)" if moc.get("phien_dang_giao_dich") else ""))
        if phan:
            out.append("🗓 <i>Dữ liệu: " + html.escape(", ".join(phan), quote=False) + "</i>")
    out.append(MIEN_TRU)
    return out


def ep_khuyen_nghi(text: str, qd: dict) -> str:
    """Nếu CIO viết sai dòng kết luận thì thay bằng quyết định của code; thiếu thì chèn sau tiêu đề.
    Hỗ trợ cả mẫu cũ (một dòng KHUYẾN NGHỊ) và mẫu v4.1 (NGẮN HẠN, TRUNG-DÀI HẠN)."""
    lines = text.splitlines()
    nh, dh = qd.get("ngan_han") or qd, qd.get("trung_dai_han")
    want = dong_ket_luan(qd)
    up = [l.upper() for l in lines]
    if any("NGẮN HẠN:" in u for u in up) or dh:
        tags = [("NGẮN HẠN:", nh["hanh_dong"], want[0])] + ([("TRUNG-DÀI HẠN:", dh["hanh_dong"], want[1])] if dh else [])
        lines = [l for l in lines if "KHUYẾN NGHỊ:" not in l.upper()]
        for tag, act, good in tags:
            idx = [i for i, l in enumerate(lines) if tag in l.upper()]
            if idx:
                if act not in lines[idx[0]]:
                    lines[idx[0]] = good
            else:
                pos = max([i for i, l in enumerate(lines) if "NGẮN HẠN:" in l.upper()] or [0]) + 1
                lines.insert(pos, good)
        return "\n".join(lines)
    want1 = f"KHUYẾN NGHỊ: {nh['hanh_dong']} ({nh['ty_trong']})"
    for i, line in enumerate(lines):
        if "KHUYẾN NGHỊ" in line.upper():
            if nh["hanh_dong"] not in line:
                lines[i] = f"🎯 <b>{want1}</b>"
            return "\n".join(lines)
    return "\n".join([*lines[:1], f"🎯 <b>{want1}</b>", *lines[1:]])


# Cách gọi điều kiện CHƯA xảy ra (thì tương lai), để không bị đọc nhầm là đang có (Anh duyệt 08/12)
_RA_SOAT_SAU_NAY = {
    "Điểm FA dưới 6": "FA xuống dưới 6",
    "Xuất hiện cờ đỏ nặng": "phát sinh cờ đỏ nặng",
    "LNST quý thấp hơn cùng quý năm trước 2 quý báo cáo liên tiếp":
        "LNST quý thấp hơn cùng quý năm trước 2 quý liên tiếp",
}


def dong_ra_soat(qd: dict, toi_da: int = 2) -> str | None:
    """Dòng 🚪 do Python in từ dieu_kien_ra_soat: điều kiện đã xảy ra đứng trước, kèm số; kỹ thuật ghi đúng mức
    cảnh báo, không bao giờ ghi "thoát". Chỉ đổi câu chữ (08/12): chưa xảy ra thì ghi "nếu sau này",
    đã xảy ra thì ghi "Cần rà soát luận điểm" để không lẫn với dòng "Cờ đỏ nặng: Không có"."""
    import html
    import re as _re
    dk = ((qd.get("trung_dai_han") or {}).get("dieu_kien_ra_soat")
          or (qd.get("trung_dai_han") or {}).get("dieu_kien_thoat") or [])
    if not dk:
        return None
    da, chua = [], []
    for x in sorted(dk, key=lambda x: not x.get("da_xay_ra"))[:toi_da]:
        ten = _re.sub(r"\s*\(.*?\)", "", x.get("dieu_kien") or "").replace("Rà soát luận điểm: ", "")
        if x.get("da_xay_ra"):
            da.append(ten + f" ({x.get('muc') or 'đã xảy ra'}" + (f": {x['so_lieu']}" if x.get("so_lieu") else "") + ")")
        else:
            chua.append(_RA_SOAT_SAU_NAY.get(ten, ten))
    e = lambda t: html.escape(t, quote=False)  # noqa: E731
    if not da:
        return "🚪 <b>Rà soát luận điểm nếu sau này:</b> " + e(", hoặc ".join(chua))
    out = "🚪 <b>Cần rà soát luận điểm:</b> " + e("; ".join(da))
    if chua:
        out += ". Theo dõi thêm nếu sau này: " + e(", hoặc ".join(chua))
    return out


def _dong_ke_hoach(ta: dict, chk: dict | None, mua: bool) -> str | None:
    """Dòng 🟢 Entry (khi mua) hoặc ⏸ (khi không mua) do Python in."""
    ent = ta.get("entry")
    if mua and isinstance(ent, list) and len(ent) == 2:
        tp = "/".join(f"{x:g}" for x in ta.get("tp") or [])
        slp = f" (-{chk['sl_pct']:g}%)" if chk and chk.get("sl_pct") is not None else ""
        return (f"• 🟢 Entry: {ent[0]:g}–{ent[1]:g} | 🔴 SL: {ta.get('sl')}{slp} | 🟡 TP: {tp}"
                f" (R:R {ta.get('rr')})")
    if not mua:
        vc, mk = ta.get("vung_cho"), ta.get("moc_ky_thuat")
        return ("• ⏸ Chưa có điểm mua ngắn hạn. Vùng chờ: " + (f"{vc:g}" if vc is not None else "chưa xác định")
                + " | Mốc kỹ thuật: " + (f"{mk:g}" if mk is not None else "chưa xác định"))
    return None


def dong_no_ctck(fa: dict | None) -> str:
    """Anh chốt 11/12: công ty chứng khoán vẫn hiện nợ vay/vốn chủ kèm chú thích ngưỡng 1,5 đang N/A
    (xếp THEO DÕI không có nghĩa đòn bẩy đã được xác nhận an toàn). Không có số thì không in."""
    import re as _re
    if not (fa or {}).get("diem_tam"):
        return ""
    x = fa.get("no_vay_vcsh")
    if not isinstance(x, (int, float)):
        sl = (((fa.get("na_nganh") or {}).get("don_bay") or {}).get("so_lieu") or [])
        m = _re.search(r"(-?\d+(?:\.\d+)?)\s*$", str(sl[0])) if sl else None
        x = float(m.group(1)) if m else None
    if x is None:
        return ""
    return f" · <i>Nợ vay/vốn chủ:</i> {x:.2f}".replace(".", ",") + " lần (ngưỡng 1,5 đang N/A)"


def cac_co_do_nang(fa: dict | None, qd: dict | None = None) -> list[str]:
    """Mọi cờ đỏ nặng định nghĩa sẵn: của bộ chấm (co_do) và tin doanh nghiệp nghiêm trọng đã xác minh văn bản gốc.
    11/12 (kiểm trường hợp xấu nhất): trước đây chỉ in 2 cờ đầu và không in tin đã xác minh."""
    cd = [str(x) for x in ((fa or {}).get("co_do") or [])]
    tin = ((qd or {}).get("vi_mo_kiem_tra") or {}).get("rui_ro_dn_nang") or []
    return cd + [f"tin {x} đã xác minh văn bản gốc" for x in tin]


def dong_co_do(fa: dict | None, qd: dict | None = None) -> str:
    import html
    e = lambda x: html.escape(str(x), quote=False)  # noqa: E731
    cd = [e(x) for x in cac_co_do_nang(fa, qd)]
    tr = [e(x) for x in ((fa or {}).get("tieu_chi_bi_tru") or [])][:1]
    return ("• <i>Cờ đỏ nặng:</i> " + ("; ".join(cd) if cd else "Không có")
            + " · <i>Điểm trừ chính:</i> " + (tr[0] if tr else "Không có") + dong_no_ctck(fa))


def sua_cio(text: str, qd: dict, fa: dict | None = None, ta: dict | None = None, chk: dict | None = None,
            mac: dict | None = None) -> str:
    """Lớp sửa cuối do code, để báo cáo không phụ thuộc AI viết đúng:
    1) hai dòng kết luận đúng quyết định Python (ep_khuyen_nghi);
    2) dòng 🚪 do Python in (dong_ra_soat), không dùng chữ "thoát";
    3) dòng "Cờ đỏ" in đúng hai mục Python tách riêng (vòng 5): "Cờ đỏ nặng" (co_do) và "Điểm trừ chính"
       (tiêu chí FA bị trừ điểm đầu tiên); không có thì "Không có";
    4) dòng ⏸ (không có điểm mua) và dòng 🟢 Entry do Python in từ vung_cho, moc_ky_thuat, entry, sl, tp, rr:
       AI không tự suy ra vùng chờ hay mốc kỹ thuật."""
    import html
    import re as _re
    e = lambda x: html.escape(str(x), quote=False)  # noqa: E731
    # dòng người nắm giữ, mức lỗ, miễn trừ do code tự thêm (dong_cuoi): bỏ bản AI tự viết để không lặp
    lines = [l for l in ep_khuyen_nghi(text, qd).splitlines()
             if not any(k in l.lower() for k in ("người đang nắm giữ", "miễn trừ", "khuyến nghị đầu tư"))]
    nh = qd.get("ngan_han") or qd
    mua = nh.get("hanh_dong") in MUA
    ta = ta or {}
    for i, l in enumerate(lines):
        if l.lstrip().startswith("🚪") or "thoát dài hạn" in l.lower():
            py = dong_ra_soat(qd)
            if py:
                lines[i] = py   # vòng 5: dòng 🚪 do Python in, AI không tự dẫn số (tránh dẫn sai kỳ, sai chiều)
            else:
                l = _re.sub(r"(?i)thoát dài hạn khi", "Rà soát luận điểm khi", l)
                lines[i] = _re.sub(r"\b[Tt]hoát\b", "rà soát", l)
        if fa is not None and "Cờ đỏ" in l:
            lines[i] = dong_co_do(fa, qd)
        if ("⏸" in l or "🟢 Entry" in l) and (ta.get("vung_cho") is not None or ta.get("entry")):
            kh = _dong_ke_hoach(ta, chk, mua)
            if kh:
                lines[i] = kh
    # Anh 11/12: công ty chứng khoán phải hiện nợ vay/vốn chủ kèm ngưỡng 1,5 N/A; AI không viết dòng Cờ đỏ (ví dụ agent
    # FA lỗi) thì Python chèn dòng đó ngay dưới tiêu đề mục 1. Anh 11/12 (phương án a): mọi ngành, có cờ đỏ nặng do
    # code xác định mà AI bỏ sót thì Python cũng chèn; AI thiếu cả tiêu đề mục 1 thì chèn trước mục 2/3 hoặc sau vạch
    # kẻ đầu tiên, để cờ đỏ không bao giờ vắng khỏi báo cáo.
    if fa is not None and (dong_no_ctck(fa) or cac_co_do_nang(fa, qd)) and not any("Cờ đỏ" in l for l in lines):
        h1 = next((i for i, l in enumerate(lines) if "1⃣" in l and not l.lstrip().startswith("•")), None)
        if h1 is not None:
            vt = h1 + 1
        else:
            vt = next((i for i, l in enumerate(lines) if "2⃣" in l or "3⃣" in l), None)
            if vt is None:
                vt = next((i + 1 for i, l in enumerate(lines) if l.startswith("━")), min(len(lines), 4))
        lines.insert(vt, dong_co_do(fa, qd))
    # VSA (08/12, ảnh HAH): AI hay viết tắt "SOS gần...". Viết tên kèm nghĩa; Python in 1 dòng có phiên, giá.
    for i, l in enumerate(lines):
        if l.lstrip().startswith("•") and not l.lstrip().startswith("• <i>"):
            for k, v in VSA_NGHIA.items():
                l = _re.sub(rf"\b{_re.escape(k)}\b(?!\s*\()", f"{k} ({v})", l, count=1)
            lines[i] = l
    bs = (mac or {}).get("bien_so_nganh") or []
    hv = next((i for i, l in enumerate(lines) if "VĨ M" in l and not l.lstrip().startswith("•")), None)
    tv = dong_vi_mo((mac or {}).get("danh_gia_tac_dong"))
    if tv and hv is not None:
        lines[hv] = tv  # v4.2: mức tác động ngắn hạn, trung-dài hạn do Python in từ bảng đã chuẩn hóa
        if hv + 1 >= len(lines) or not lines[hv + 1].lstrip().startswith("•"):
            # 09/12 (ảnh VNM): AI không viết gạch nào dưới mục 2 -> Python in một gạch từ bảng, không để mục trống
            lines.insert(hv + 1, dong_vi_mo_noi_dung((mac or {}).get("danh_gia_tac_dong")))
    elif hv is not None and isinstance(mac, dict) and "loi" in mac:
        # Agent Vĩ mô lỗi: CIO không có gì để dựa, mọi câu AI viết ở mục này là suy đoán -> bỏ, nói rõ không có
        j = hv + 1
        while j < len(lines) and lines[j].lstrip().startswith("•"):
            j += 1
        lines[hv:j] = ["2⃣ <b>VĨ MÔ & NGÀNH (chưa có đánh giá)</b>",
                       "• Agent Vĩ mô lỗi ở lần chạy này: không có đánh giá vĩ mô, không suy đoán."]
    if bs and hv is not None:
        lines.insert(hv + 1, "• " + e(f"Biến số ngành cần theo dõi ({(mac or {}).get('bien_so_nganh_ghi_chu') or 'chưa có tin kiểm chứng'}): "
                                     + "; ".join(bs)))
    h = next((i for i, l in enumerate(lines) if "KỸ THUẬT" in l and not l.lstrip().startswith("•")), None)
    if h is not None:
        # AI bỏ sót dòng ⏸/Entry: Python tự chèn, để mốc kỹ thuật luôn có trong báo cáo
        kh = _dong_ke_hoach(ta, chk, mua) if (ta.get("vung_cho") is not None or ta.get("entry")) else None
        if kh and not any("⏸" in l or "🟢 Entry" in l for l in lines):
            lines.insert(h + 1, kh)
        vsa = dong_vsa(ta)
        if vsa:
            lines.insert(h + 1, vsa)
    # không dùng chữ "thoát" ở bất kỳ dòng nào (dễ đọc thành lệnh bán): "dòng tiền thoát" -> "dòng tiền ra"
    out = "\n".join(lines)
    out = _re.sub(r"(?i)dòng tiền thoát", "dòng tiền ra", out)
    return _re.sub(r"\b[Tt]hoát\b", "rà soát", out)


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


def _down(act: str, diem: float | None = None, n: int = 1) -> str:
    """Hạ n bậc. FA từ 6 thì bỏ qua LƯỚT SÓNG NGẮN (lướt sóng chỉ dành cho FA dưới 6):
    MUA CHUẨN -> MUA THĂM DÒ -> QUAN SÁT."""
    i = LADDER.index(act)
    for _ in range(n):
        i = max(0, i - 1)
        if LADDER[i] == "LƯỚT SÓNG NGẮN" and diem is not None and diem >= 6:
            i -= 1
    return LADDER[i]


def _cap(act: str, tran: str) -> str:
    return act if LADDER.index(act) <= LADDER.index(tran) else tran


def _parse_ngay(s) -> date | None:
    s = str(s or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    return None


def vi_mo_khong_tim_kiem(mac: dict) -> dict:
    """Lượt gọi Vĩ mô không có tìm kiếm thật (429, tắt tìm kiếm, model dự phòng): mọi tin và số liệu
    là AI tự nêu, không kiểm chứng được. Bỏ hết, giữ câu rủi ro chung; hiển thị Chưa đủ bằng chứng."""
    return {"tac_dong": "Chưa đủ bằng chứng", "do_tin_cay": "Thấp", "yeu_to": [], "tin_chinh": [],
            "tin_dn": [], "rui_ro": mac.get("rui_ro") or "", "khong_tim_kiem": True,
            # v4.2: bảng đánh giá vẫn giữ vì kênh chỉ dẫn số chính thức Python điền lại (danh_gia_vi_mo)
            **({"danh_gia_tac_dong": mac["danh_gia_tac_dong"]} if isinstance(mac.get("danh_gia_tac_dong"), dict) else {})}


def _url_bai_viet(url: str) -> bool:
    """URL phải trỏ tới một trang cụ thể, không phải trang chủ (https://cafef.vn)."""
    m = re.match(r"https?://[^/]+(/.*)?$", url)
    return bool(m and m.group(1) and m.group(1).strip("/"))


def kiem_vi_mo(mac: dict, today: str | date | None = None) -> dict:
    """Đếm tin hợp lệ (có ngày trong 30 ngày, nguồn, URL). Không đủ bằng chứng thì độ tin cậy Thấp:
    thiếu tin không có nghĩa là Trung tính."""
    if "loi" in mac:
        return {"tac_dong": None, "do_tin_cay": "Thấp", "so_tin_hop_le": 0, "hien_thi": "Chưa đủ bằng chứng",
                "rui_ro_dn": [], "rui_ro_dn_nang": [], "rui_ro_dn_chua_xac_nhan": []}
    t = date.fromisoformat(str(today)[:10]) if today else date.today()
    # Bằng chứng độc lập: bỏ tin trùng URL, trùng tiêu đề (đăng lại, cùng dẫn một thông cáo),
    # và tin AI tự ghi mức liên quan "Thấp" (không liên quan trực tiếp tới ngành).
    ok, seen_url, seen_td = 0, set(), set()
    for x in mac.get("tin_chinh") or []:
        if not isinstance(x, dict):
            continue
        d = _parse_ngay(x.get("ngay"))
        url = str(x.get("url", "")).strip().lower().split("?")[0].rstrip("/")
        td = " ".join(re.sub(r"[^\w\s]", " ", str(x.get("tieu_de", "")).lower()).split()[:8])
        if not (d and 0 <= (t - d).days <= 30 and x.get("nguon") and _url_bai_viet(url)):
            continue
        if x.get("lien_quan") == "Thấp" or url in seen_url or (td and td in seen_td):
            continue
        seen_url.add(url)
        seen_td.add(td)
        ok += 1
    tin_cay = mac.get("do_tin_cay") if mac.get("do_tin_cay") in ("Cao", "Trung bình", "Thấp") else "Thấp"
    if ok < TIN_TOI_THIEU:
        tin_cay = "Thấp"
    dn = [x for x in (mac.get("tin_dn") or []) if isinstance(x, dict)]
    # Anh 11/12: chỉ tin loại nặng mà Python đã đối chiếu văn bản gốc VÀ tự xếp cấp nặng theo từ khóa mới là cờ đỏ
    # nặng đã xác nhận. Mức "Nghiêm trọng" do AI ghi không quyết định. Còn lại là tín hiệu cần kiểm tra, không ép nhãn.
    nang, chua_xn = [], []
    for x in dn:
        if x.get("loai") not in RUI_RO_NANG:
            continue
        if x.get("xac_minh") is True and x.get("cap") == "nặng":
            nang.append(x)
        else:
            chua_xn.append(x)
    return {"tac_dong": mac.get("tac_dong"), "do_tin_cay": tin_cay, "so_tin_hop_le": ok,
            # hiển thị: thiếu bằng chứng thì không ghi Trung tính
            "hien_thi": "Chưa đủ bằng chứng" if tin_cay == "Thấp" or not mac.get("tac_dong") else mac["tac_dong"],
            "rui_ro_dn": [f"{x.get('ngay', '')} {x.get('loai', '')}: {x.get('tieu_de', '')}".strip() for x in dn],
            "rui_ro_dn_nang": [x.get("loai") for x in nang],
            "rui_ro_dn_chua_xac_nhan": [f"Tín hiệu cần kiểm tra, chưa đủ điều kiện cờ đỏ: {x.get('loai')}: {x.get('tieu_de', '')}"
                                        + (f" ({x['xac_minh_ly_do']})" if x.get("xac_minh_ly_do") else "")
                                        for x in chua_xn]}


def ngan_han(diem, dinh_gia, vm, xh, dt, rsi, chk, kt, co_do_nang, ly_do) -> str:
    """Ma trận v3 (07/12, giữ luật PR 6) + phủ quyết v4.1."""
    bat_loi = vm == "Bất lợi"
    if diem is None or xh is None:
        ly_do.append("thiếu " + ("FA" if diem is None else "Kỹ thuật") + ", tối đa Quan sát")
        return "QUAN SÁT"
    if diem >= 7:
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
        act = {"Tăng": "MUA THĂM DÒ", "Đi ngang": "QUAN SÁT"}.get(xh, DUNG_NGOAI)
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
            act = DUNG_NGOAI
            ly_do.append(f"FA {diem:g} yếu + xu hướng {xh}")

    # Phủ quyết, áp sau ma trận
    if co_do_nang and act in MUA:
        act = "QUAN SÁT"
        ly_do.append("có cờ đỏ nặng: tối đa Quan sát")
    if act in MUA and dt == "Ra":
        act = "QUAN SÁT"
        ly_do.append("dòng tiền đang Ra: chờ xác nhận, tối đa Quan sát")
    if act in MUA and dinh_gia == "Đắt":
        act = _down(act, diem)
        ly_do.append("định giá Đắt: hạ một bậc")
    if act in MUA and not (chk and chk["dat_sl"] and chk["dat_rr"] and chk.get("dat_entry", True)):
        act = "QUAN SÁT"
        if chk is None:
            ly_do.append(f"chưa có điểm mua đạt cắt lỗ ≤{SL_MAX:g}% và R:R ≥{RR_MIN:g}")
        elif not chk.get("dat_entry", True):
            ly_do.append(f"vùng entry rộng {chk['entry_rong_pct']}% (tối đa {ENTRY_RONG:g}%)")
        else:
            ly_do.append(f"R:R {chk['rr']} / cắt lỗ {chk['sl_pct']}% không đạt")
    if act in MUA and rsi is not None and rsi > RSI_TRAN:
        act = "QUAN SÁT"
        ly_do.append(f"RSI {rsi:g} trên {RSI_TRAN}: không mua đuổi, tối đa Quan sát")
    elif act in MUA and rsi is not None and rsi > RSI_MAX:
        act = _down(act, diem)
        ly_do.append(f"RSI {rsi:g} quá mua: hạ một bậc, chỉ mua khi chỉnh về entry")
    return act


TEN_NHOM_FA = {"tang_truong": "tăng trưởng", "hieu_qua": "hiệu quả", "bien_gop": "biên gộp", "dong_tien": "dòng tiền",
               "don_bay": "đòn bẩy", "chat_luong_tai_san": "chất lượng tài sản"}
CANH_BAO_BU_TRU = "Điểm 5 do bù trừ"
# Câu Anh duyệt nguyên văn 11/12
DONG_CTCK = "Công ty chứng khoán: điểm FA tạm (2/5 nhóm); bộ chấm riêng đang kiểm định, chưa phát tín hiệu TÍCH LŨY."


def bu_tru_ctck(fa_c: dict) -> dict | None:
    """Luật nhãn điểm 5 cho công ty chứng khoán (Anh chốt 11/12, PR 32). Chỉ áp khi bản vá chuyển tiếp đang bật
    (diem_tam), điểm tạm đúng 5 và KHÔNG có cờ đỏ nặng (cờ đỏ nặng được xét trước, ở trung_dai_han).
    Nhóm N/A theo ngành đã bị loại khỏi phép tính, không được giả định +1 hay −1. Sau khi loại, điểm 5 là một trong:
      - "trung_tinh": mọi nhóm đang chấm đều 0 (ví dụ HCM: tăng trưởng 0, hiệu quả 0)
      - "bu_tru": có nhóm +1 và nhóm −1 triệt tiêu nhau
    Cả hai xếp THEO DÕI. Trả {"loai", "cong", "tru", "diem_nhom", "thanh_phan"} hoặc None."""
    if not fa_c.get("diem_tam") or fa_c.get("diem_bctc") != 5 or fa_c.get("co_do_nang"):
        return None
    dn = dict(fa_c.get("diem_nhom") or {})
    nh = {k: v for k, v in dn.items() if v}
    if sum(nh.values()) != 0:
        return None
    cong, tru = [k for k, v in nh.items() if v > 0], [k for k, v in nh.items() if v < 0]
    if nh and (not cong or not tru):
        return None
    if nh:
        tp = ", ".join(f"{TEN_NHOM_FA.get(k, k)} {'+' if v > 0 else '−'}{abs(v):g}"
                       for k, v in sorted(nh.items(), key=lambda kv: -kv[1]))
    else:
        dang_cham = [k for k in ("tang_truong", "hieu_qua") if k not in (fa_c.get("na_nganh") or {})]
        dang_cham += [k for k in dn if k not in dang_cham]
        tp = ", ".join(f"{TEN_NHOM_FA.get(k, k)} 0" for k in dang_cham)
    return {"loai": "bu_tru" if nh else "trung_tinh", "cong": cong, "tru": tru, "diem_nhom": dn, "thanh_phan": tp}


def trung_dai_han(fa_c: dict | None, vm, tin_cay, kt, ta, kq, rui_ro_dn_nang) -> dict:
    """Có đáng sở hữu 6-24 tháng không. Xếp nhãn theo MỘT thứ tự ưu tiên (đi từ trên xuống, gặp là dừng):
      1. BCTC không hợp lệ                                  -> CHƯA ĐỦ DỮ LIỆU
      2. Có ít nhất một cờ đỏ nặng ĐÃ XÁC NHẬN, bất kể điểm, mọi ngành -> CHƯA PHÙ HỢP
         (Anh chốt 11/12, phương án (a): cờ đỏ nặng ưu tiên toàn hệ thống). Đã xác nhận = co_do_nang do Python
         tính từ BCTC, hoặc tin doanh nghiệp mà Python đã đối chiếu văn bản gốc và tự xếp cấp nặng theo từ khóa
         (agents/xac_minh.py). Tin AI nghi ngờ nhưng chưa đủ điều kiện chỉ là "tín hiệu cần kiểm tra", không ép nhãn.
      3. Thiếu nhóm tiêu chí cốt lõi                         -> CHƯA ĐỦ DỮ LIỆU
      4. FA dưới 6                                          -> CHƯA PHÙ HỢP
         Công ty chứng khoán (bản vá chuyển tiếp, Anh chốt 11/12): điểm 5 (không cờ đỏ nặng), các nhóm đang
         chấm đều 0 (trung tính) hoặc +1/−1 bù trừ -> THEO DÕI; điểm từ 4 trở xuống -> CHƯA PHÙ HỢP
      5. FA 6 đến dưới 7                                    -> THEO DÕI
      6. FA từ 7 nhưng: lợi nhuận Yếu/chưa đủ, vĩ mô Bất lợi (có bằng chứng),
         hoặc luận điểm tăng trưởng bị phá vỡ (LNST quý giảm 2 quý liền) -> THEO DÕI
      7. FA từ 7, định giá Đắt                              -> CHỜ GIÁ HẤP DẪN
      8. FA từ 7, định giá chưa đủ dữ liệu                  -> THEO DÕI
      9. FA từ 7, Rẻ/Hợp lý, lợi nhuận Tốt/Trung bình       -> TÍCH LŨY
    Điều kiện rà soát luận điểm không ép nhãn: FA dưới 6, cờ đỏ, LNST quý giảm là đầu vào của các bước trên;
    thủng hỗ trợ (kỹ thuật) chỉ là cảnh báo hoặc "rủi ro kỹ thuật tăng", không tự đổi nhãn.
    Vĩ mô "Chưa đủ bằng chứng" không cộng, không loại; chỉ Bất lợi có bằng chứng mới đưa về THEO DÕI."""
    ly_do: list[str] = []
    ghi_chu: list[str] = []
    base = {"dieu_kien_thoat": [], "ky_han": "6-24 tháng", "ghi_chu": ghi_chu}
    if not fa_c or not (kq or {}).get("bctc_valid", True):
        return {"hanh_dong": THIEU_DL, "ly_do": ["BCTC chưa đủ để đánh giá sở hữu dài hạn"], **base}
    nang_ly_do = list(fa_c.get("co_do_nang_ly_do") or []) + [f"tin {x} đã xác minh văn bản gốc" for x in rui_ro_dn_nang]
    nang = bool(fa_c.get("co_do_nang")) or bool(rui_ro_dn_nang)
    if fa_c.get("du_du_lieu") is False and not nang:
        return {"hanh_dong": THIEU_DL,
                "ly_do": ["thiếu nhóm tiêu chí cốt lõi: " + ", ".join(fa_c.get("nhom_thieu") or [])
                          + "; điểm gốc 5 không đủ căn cứ để kết luận"], **base}
    diem, dg, cl = fa_c["diem_bctc"], fa_c["dinh_gia"], fa_c["chat_luong_loi_nhuan"]

    # Điều kiện thoát theo luận điểm, bằng số. da_xay_ra = đã đúng ngay lúc này.
    kt = kt or {}
    q2 = [x for x in (fa_c.get("npat_yoy_q_chi_tiet") or [])[:2] if isinstance(x, dict)]
    ht = _num(kt.get("low_60d"))
    sup = [v for v in map(_num, kt.get("support") or []) if v]
    if sup:
        ht = min(sup + ([ht] if ht else []))
    close = _num(kt.get("close"))
    thoat = [
        {"dieu_kien": "Điểm FA dưới 6", "da_xay_ra": diem < 6, "so_lieu": f"FA {diem:g}/10"},
        {"dieu_kien": "Xuất hiện cờ đỏ nặng (lỗ, LNST giảm trên 30% 2 quý, nợ vay tăng trên 50%, "
                      "tin doanh nghiệp cấp nặng đã xác minh văn bản gốc)", "da_xay_ra": nang},
        _thoat_quy(q2),
    ]
    if ht:
        thoat.append(ra_soat_ky_thuat(ht, kt, ta))
    # Chỉ bằng chứng CƠ BẢN (LNST quý giảm 2 quý liền) mới làm luận điểm bị phá vỡ.
    # Thủng hỗ trợ là điều kiện rà soát: tự nó không đổi nhãn dài hạn.
    pha_vo = [x for x in thoat[2:3] if x["da_xay_ra"]]

    # Thứ tự (Anh chốt 11/12, phương án (a)): cờ đỏ nặng đã xác nhận xét TRƯỚC, bất kể điểm, mọi ngành.
    # Chỉ các điều kiện định nghĩa sẵn: co_do_nang của bộ chấm (Python), rui_ro_dn_nang đã xác minh văn bản gốc.
    bt = None if nang else bu_tru_ctck(fa_c)
    if nang:
        act = CHUA_PHU_HOP
        ly_do.append(f"có cờ đỏ nặng đã xác nhận (FA {diem:g}): " + "; ".join(nang_ly_do)
                     + ". Cờ đỏ nặng ưu tiên hơn điểm tổng")
    elif bt and bt["loai"] == "bu_tru":
        act = THEO_DOI
        ly_do.append(f"FA 5 do bù trừ giữa các nhóm ({bt['thanh_phan']}): điểm tổng không phản ánh đúng; "
                     "xếp THEO DÕI kèm cảnh báo thay vì CHƯA PHÙ HỢP, cần xem từng nhóm")
        ghi_chu.append(f"{CANH_BAO_BU_TRU} giữa các nhóm: {bt['thanh_phan']}. Công ty chứng khoán xếp THEO DÕI kèm "
                       "cảnh báo, không đọc điểm tổng là trung bình")
    elif bt:
        act = THEO_DOI
        ly_do.append(f"FA 5 trung tính ({bt['thanh_phan']}; nhóm N/A theo ngành đã loại, không giả định cộng hay trừ): "
                     "xếp THEO DÕI, không có nghĩa nợ vay đã được xác nhận an toàn")
    elif diem < 6:
        act = CHUA_PHU_HOP
        ly_do.append(f"FA {diem:g} dưới 6: doanh nghiệp chưa đạt chuẩn FA tối thiểu để nắm giữ dài")
    elif diem < 7:
        act = THEO_DOI
        ly_do.append(f"FA {diem:g} trung bình: chờ thêm quý tăng trưởng")
    elif cl in ("Yếu", "Chưa đủ dữ liệu"):
        act = THEO_DOI
        ly_do.append(f"FA {diem:g} nhưng chất lượng lợi nhuận {cl}")
    elif vm == "Bất lợi" and tin_cay != "Thấp":
        act = THEO_DOI
        ly_do.append(f"FA {diem:g} nhưng chu kỳ ngành đang Bất lợi")
    elif pha_vo:
        act = THEO_DOI
        ly_do.append("luận điểm bị phá vỡ: " + "; ".join(x["dieu_kien"] for x in pha_vo))
    elif dg == "Đắt":
        act = CHO_GIA
        ly_do.append(f"FA {diem:g} tốt nhưng định giá Đắt ({fa_c.get('dinh_gia_so_lieu')})")
    elif dg == "Chưa đủ dữ liệu":
        act = THEO_DOI
        ly_do.append(f"FA {diem:g} tốt nhưng chưa đủ dữ liệu định giá ({fa_c.get('dinh_gia_so_lieu')})")
    else:
        act = TICH_LUY
        ly_do.append(f"FA {diem:g}, chất lượng lợi nhuận {cl}, định giá {dg}"
                     + (", ngành Thuận lợi" if vm == "Thuận lợi" and tin_cay != "Thấp" else ""))
    # Bản vá chuyển tiếp CTCK (Anh chốt 09/12): chính sách tạm, KHÔNG phải hệ quả của thang điểm hay kết luận về DN
    if fa_c.get("diem_tam") and act == TICH_LUY:
        act = THEO_DOI
        ly_do.append("bộ chấm công ty chứng khoán đang kiểm định, chưa dùng để phát tín hiệu TÍCH LŨY "
                     "(chính sách tạm thời, không phải kết luận doanh nghiệp không đáng đầu tư)")
    # Ghi chú tách khỏi lý do: không phải nguyên nhân của nhãn
    rs = [x for x in thoat if x.get("loai") == "ra_soat" and x["da_xay_ra"]]
    if rs:
        ghi_chu.append(f"{rs[0]['muc']}: {rs[0]['so_lieu']} (chưa có bằng chứng suy yếu cơ bản thì không đổi nhãn)"
                       if not pha_vo and act in (TICH_LUY, CHO_GIA) else f"{rs[0]['muc']}: {rs[0]['so_lieu']}")
    if fa_c.get("pham_vi_chua_gom"):
        ghi_chu.append(fa_c["pham_vi_chua_gom"])
    if tin_cay == "Thấp":
        ghi_chu.append("vĩ mô chưa đủ bằng chứng (không cộng, không trừ)")
    # dieu_kien_ra_soat: tên mới (anh duyệt vòng 3); dieu_kien_thoat giữ để tương thích code cũ
    if bt:
        base["bu_tru"] = bt
    return {**base, "hanh_dong": act, "ly_do": ly_do, "dieu_kien_thoat": thoat, "dieu_kien_ra_soat": thoat}


def ra_soat_ky_thuat(ht: float, kt: dict, ta: dict | None) -> dict:
    """Điều kiện rà soát luận điểm theo kỹ thuật (không phải lệnh bán dài hạn):
      - 1 phiên đóng cửa dưới hỗ trợ lớn kèm dòng tiền Ra      -> muc "Cảnh báo, cần đánh giá lại"
      - 2 phiên liền đóng dưới hỗ trợ, hoặc 1 phiên kèm VSA phân phối đã xác nhận -> "Rủi ro kỹ thuật tăng"
    da_xay_ra chỉ để hiển thị; nhãn dài hạn chỉ đổi khi có thêm bằng chứng suy yếu cơ bản."""
    closes = [_num(x[1]) for x in (kt.get("chart") or [])[-2:] if isinstance(x, (list, tuple)) and len(x) > 1]
    close = _num(kt.get("close"))
    if not closes and close is not None:
        closes = [close]
    duoi = [c for c in closes if c is not None and c < ht]
    vsa = kt.get("vsa") or {}
    phan_phoi = vsa.get("goi_y") == "Cầu yếu, có dấu hiệu phân phối" and vsa.get("xac_nhan")
    dt_ra = (ta or {}).get("dong_tien") == "Ra"
    muc = None
    if close is not None and close < ht and (len(duoi) >= 2 or phan_phoi):
        muc = "Rủi ro kỹ thuật tăng"
    elif close is not None and close < ht and dt_ra:
        muc = "Cảnh báo, cần đánh giá lại"
    return {"dieu_kien": f"Rà soát luận điểm: đóng cửa dưới hỗ trợ lớn {ht:g} (2 phiên, hoặc kèm dòng tiền Ra, "
                         "hoặc kèm VSA phân phối đã xác nhận)",
            "da_xay_ra": muc is not None, "muc": muc, "loai": "ra_soat",
            "so_lieu": f"đóng cửa {', '.join(f'{c:g}' for c in closes if c is not None)} so với hỗ trợ {ht:g}"}


def _thoat_quy(q2: list[dict]) -> dict:
    """LNST từng quý so với ĐÚNG cùng quý năm trước, 2 quý báo cáo liên tiếp, đều có số hợp lệ.
    Thiếu quý nào thì ghi rõ, không coi là đã xảy ra."""
    dk = "LNST quý thấp hơn cùng quý năm trước 2 quý báo cáo liên tiếp"
    hop_le = len(q2) == 2 and all(_num(x.get("pct")) is not None for x in q2)
    if not hop_le:
        return {"dieu_kien": dk, "da_xay_ra": False,
                "so_lieu": "chưa đủ 2 quý liền có số cùng kỳ để kiểm tra"}
    so = "; ".join(f"{x['ky']}: {x['lnst']:,.0f} so với {x['lnst_cung_ky']:,.0f} tỷ ({x['pct']:+.1f}%)"
                   for x in q2)
    return {"dieu_kien": dk, "da_xay_ra": all(x["pct"] < 0 for x in q2), "so_lieu": so}


def quyet_dinh(fa: dict, mac: dict, ta: dict, chk: dict | None, kt: dict | None = None,
               kq: dict | None = None, fa_code: dict | None = None, today=None) -> dict:
    """Trả {ngan_han{}, trung_dai_han{}, nguoi_dang_giu, hanh_dong, ty_trong, ly_do (= ngắn hạn, giữ tương thích)}.
    fa_code: kết quả cham_fa.cham (Python chấm). Không có thì dùng điểm của agent FA (bản cũ)."""
    ly_do: list[str] = []
    if fa_code:
        diem, dg, nang = fa_code["diem_bctc"], fa_code["dinh_gia"], fa_code["co_do_nang"]
    else:
        diem = None if "loi" in fa else _num(fa.get("diem_bctc"))
        dg, nang = fa.get("dinh_gia"), bool(fa.get("co_do_nang"))
    if kq and not kq.get("bctc_valid", True):
        diem = None
    if fa_code and fa_code.get("du_du_lieu") is False:
        diem = None
        ly_do.append("FA thiếu nhóm cốt lõi (" + ", ".join(fa_code.get("nhom_thieu") or []) + ")")
    vmk = kiem_vi_mo(mac, today)
    vm = vmk["tac_dong"]
    # Thiếu bằng chứng: nhãn của AI (dù Thuận lợi hay Bất lợi) không được dùng để quyết định,
    # báo cáo ghi "Chưa đủ bằng chứng" và luật đọc như vậy (không cộng, không trừ).
    vm_hl = "Chưa đủ bằng chứng" if vmk["do_tin_cay"] == "Thấp" else vm
    if vm in ("Thuận lợi", "Bất lợi") and vm_hl != vm:
        ly_do.append(f"vĩ mô {vm} nhưng chưa đủ bằng chứng: không tính")
    xh = None if "loi" in ta or (kq and not kq.get("technical_valid", True)) else ta.get("xu_huong")
    dt = ta.get("dong_tien")
    rsi = _num(ta.get("rsi"))
    nang_nh = nang or bool(vmk["rui_ro_dn_nang"])
    act = ngan_han(diem, dg, vm_hl, xh, dt, rsi, chk, kt, nang_nh, ly_do)
    if act in MUA and kq and kq.get("gia_cu"):
        act = "QUAN SÁT"
        ly_do.append(f"giá cũ hơn {5} phiên: không đưa tín hiệu mua")
    if vmk.get("rui_ro_dn_chua_xac_nhan"):
        ly_do.append("; ".join(vmk["rui_ro_dn_chua_xac_nhan"][:2]) + " (không đổi nhãn)")
    nh = {"hanh_dong": act, "ty_trong": TY_TRONG[act], "ly_do": ly_do, "ky_han": "vài tuần đến 3 tháng"}
    if act in MUA and chk:
        lo = TY_TRONG_MAX[act] * chk["sl_pct"] / 100
        nh["lo_du_kien_pct"] = round(lo, 1)
        nh["lo_ghi_chu"] = (f"Mức lỗ tài khoản dự kiến nếu chạm SL: {TY_TRONG_MAX[act]}% x {chk['sl_pct']:g}% "
                            f"= {lo:.1f}%. Giá có thể gap qua SL nên lỗ thực có thể lớn hơn.")
    dh = trung_dai_han(fa_code, vm_hl, vmk["do_tin_cay"], kt, ta, kq, vmk["rui_ro_dn_nang"]) if fa_code else None
    out = {"ngan_han": nh, "nguoi_dang_giu": nguoi_dang_giu(act, ta), "vi_mo_kiem_tra": vmk,
           "hanh_dong": act, "ty_trong": TY_TRONG[act], "ly_do": ly_do}
    if dh:
        out["trung_dai_han"] = dh
    if kq:
        out["data_quality"] = kq.get("data_quality")
    return out


# ---------------------------------------------------------------- v4.2: đánh giá tác động vĩ mô (hỗ trợ, không vào nhãn)
MUC_TAC_DONG = ("Rất tích cực", "Tích cực", "Trung tính", "Bất lợi")
CHUA_DU_CO_SO = "Chưa đủ cơ sở"
_TIN_CAY = ("Thấp", "Trung bình", "Cao")


def _so_vn(v: float, unit: str | None) -> str:
    le = 0 if unit == "VND/USD" else 2
    s = f"{v:,.{le}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    s = s.rstrip("0").rstrip(",") if "," in s else s
    if unit == "VND/USD":
        return f"{s} đồng/USD"
    if unit == "%":
        return ("+" if v > 0 else "") + s + "%"
    return s + "%/năm" if unit == "%/năm" else s


def _so_lech(txt: str, v: float) -> bool:
    """Diễn giải có số giá trị (kèm %, đồng, VND: 7.1%, 7,1 %, 25.694 đồng) khác giá trị chỉ tiêu gắn kèm -> True.
    Số chỉ kỳ hạn/thời gian ('6 tháng', '1 tuần', 'năm 2026') không xét. Không có số giá trị -> False."""
    for m in re.findall(r"(\d[\d.,]*)\s*(?=%|đồng|vnđ|vnd)", txt, flags=re.IGNORECASE):
        m = m.rstrip(".,")
        cands = {m.replace(",", "."), m.replace(".", "").replace(",", ".")}
        try:
            if not any(abs(float(c) - v) < 0.005 for c in cands if c):
                return True
        except ValueError:
            continue
    return False


def danh_gia_vi_mo(mac: dict, so_lieu: list[dict] | None, vmk: dict | None) -> dict:
    """Chuẩn hóa bảng danh_gia_tac_dong của Agent Vĩ mô (Anh duyệt 09/12/2026, bản v4.2).
    - Hai loại bằng chứng: dữ liệu chính thức (Python đếm chỉ tiêu AVAILABLE/STALE mà agent dùng) và tin tức
      (số tin hợp lệ do kiem_vi_mo đếm). Quy tắc 2 tin chỉ áp cho tin tức, không phủ nhận dữ liệu chính thức.
    - Số, ngày, nguồn, trạng thái của mỗi kênh do Python điền từ bảng chính thức; kênh dẫn chỉ tiêu không có số bị bỏ.
    - Không có dữ liệu chính thức dùng được VÀ dưới 2 tin: 'Chưa đủ cơ sở', tin cậy Thấp.
    - Chỉ để hỗ trợ đánh giá: KHÔNG dùng trong rules.quyet_dinh, không đổi điểm FA, nhãn, luật khuyến nghị."""
    if "loi" in mac:
        return mac
    dg = mac.get("danh_gia_tac_dong") if isinstance(mac.get("danh_gia_tac_dong"), dict) else {}
    bang = {o.get("indicator"): o for o in so_lieu or []}
    kenh, bo, bo_dg = [], [], []
    for k in (dg.get("kenh") or [])[:3]:
        if not isinstance(k, dict):
            continue
        o = bang.get(k.get("ma"))
        if not o or o.get("value") is None or o.get("status") not in ("AVAILABLE", "STALE"):
            bo.append(str(k.get("ma")))
            continue
        ngay = o.get("effective_date") or o.get("reference_period")
        dg_txt = k.get("dien_giai")
        if dg_txt and _so_lech(dg_txt, o["value"]):
            bo_dg.append(str(k["ma"]))  # agent ghi số khác chỉ tiêu được gắn (vd nói kỳ 1 tháng nhưng gắn qua đêm)
            dg_txt = None
        kenh.append({
            "ma": k["ma"], "chi_tieu": o.get("ten") or k["ma"], "kenh": k.get("kenh"), "dien_giai": dg_txt,
            "ngan_han": k.get("ngan_han") if k.get("ngan_han") in ("Tích cực", "Trung tính", "Bất lợi") else None,
            "trung_dai_han": k.get("trung_dai_han") if k.get("trung_dai_han") in ("Tích cực", "Trung tính", "Bất lợi") else None,
            "so_lieu": _so_vn(o["value"], o.get("unit")), "ky": ngay, "nguon": o.get("source_name"),
            "trang_thai": o.get("status"), "so_cu": o.get("status") == "STALE"})
    so_tin = int((vmk or {}).get("so_tin_hop_le") or 0)
    co_dl = len({k["ma"] for k in kenh})
    nh = dg.get("ngan_han") if dg.get("ngan_han") in MUC_TAC_DONG else CHUA_DU_CO_SO
    dh = dg.get("trung_dai_han") if dg.get("trung_dai_han") in MUC_TAC_DONG else CHUA_DU_CO_SO
    tc = dg.get("do_tin_cay") if dg.get("do_tin_cay") in _TIN_CAY else "Thấp"
    md = dg.get("muc_do") if dg.get("muc_do") in ("Nhỏ", "Trung bình", "Lớn") else None
    ghi = []
    if not dg:
        ghi.append("Agent Vĩ mô không trả bảng đánh giá")
    if bo:
        ghi.append("bỏ kênh dẫn chỉ tiêu chưa có số chính thức: " + ", ".join(bo))
    if bo_dg:
        ghi.append("bỏ diễn giải có số không khớp chỉ tiêu gắn kèm: " + ", ".join(bo_dg))
    if co_dl == 0 and so_tin < TIN_TOI_THIEU:
        nh = dh = CHUA_DU_CO_SO
        tc = "Thấp"
        ghi.append(f"không có dữ liệu chính thức dùng được và dưới {TIN_TOI_THIEU} tin hợp lệ")
    else:
        tran = "Cao"
        if co_dl == 0 or so_tin < TIN_TOI_THIEU:
            tran = "Trung bình"  # chỉ một loại bằng chứng
        if any(k["so_cu"] for k in kenh):
            tran = "Trung bình"
            ghi.append("có chỉ tiêu là số cũ")
        if _TIN_CAY.index(tc) > _TIN_CAY.index(tran):
            tc = tran
    for ten, v in (("ngan_han", nh), ("trung_dai_han", dh)):
        if v == "Rất tích cực" and tc == "Thấp":  # mức mạnh nhất cần bằng chứng tương xứng
            if ten == "ngan_han":
                nh = "Tích cực"
            else:
                dh = "Tích cực"
    out = {"ngan_han": nh, "trung_dai_han": dh, "muc_do": md if (nh, dh) != (CHUA_DU_CO_SO,) * 2 else None,
           "do_tin_cay": tc, "kenh": kenh,
           "tich_cuc": [str(x) for x in (dg.get("tich_cuc") or [])][:2],
           "bat_loi": [str(x) for x in (dg.get("bat_loi") or [])][:2],
           "theo_doi": [str(x) for x in (dg.get("theo_doi") or [])][:2],
           "ket_luan": dg.get("ket_luan") if (nh, dh) != (CHUA_DU_CO_SO,) * 2 else None,
           "bang_chung": {"du_lieu_chinh_thuc": co_dl, "tin_tuc": so_tin},
           "vai_tro": "hỗ trợ đánh giá, không đổi điểm FA hay khuyến nghị"}
    if ghi:
        out["ghi_chu"] = ghi
    return {**mac, "danh_gia_tac_dong": out}


def dong_vi_mo_noi_dung(dg: dict | None) -> str:
    """Gạch nội dung mục 2⃣ khi AI không viết: kênh đầu tiên có số chính thức, không có thì kết luận của bảng."""
    import html
    dg = dg or {}
    k = next((x for x in dg.get("kenh") or [] if x.get("so_lieu")), None)
    if k:
        txt = f"{k.get('chi_tieu')} {k['so_lieu']} ({k.get('ky')}, {k.get('nguon')})"
        if k.get("so_cu"):
            txt += ", số cũ"
        if k.get("dien_giai"):
            txt += ": " + str(k["dien_giai"]).rstrip(".")
        return "• " + html.escape(txt, quote=False)
    if dg.get("ket_luan"):
        return "• " + html.escape(str(dg["ket_luan"]), quote=False)
    return "• Chưa có kênh tác động có số liệu chính thức ở lần chạy này."


def dong_vi_mo(dg: dict | None) -> str | None:
    """Tiêu đề mục 2⃣ do Python in từ bảng đánh giá (AI không tự đổi mức)."""
    if not dg:
        return None
    if dg["ngan_han"] == dg["trung_dai_han"] == CHUA_DU_CO_SO:
        return "2⃣ <b>VĨ MÔ & NGÀNH (chưa đủ cơ sở đánh giá)</b>"
    md = f" · ảnh hưởng {dg['muc_do'].lower()}" if dg.get("muc_do") else ""
    return (f"2⃣ <b>VĨ MÔ & NGÀNH (ngắn hạn {dg['ngan_han'].lower()} · trung-dài hạn {dg['trung_dai_han'].lower()}"
            f"{md} · tin cậy {dg['do_tin_cay'].lower()})</b>")
