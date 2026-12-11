"""
Chấm FA và định giá bằng Python (0 token, mỗi lần chạy ra cùng một kết quả).
AI (agent FA) chỉ giải thích bất thường, nêu điểm mạnh, cờ đỏ; không đổi điểm và nhãn ở đây.

cham(d, kq) -> {
  nhom, diem_bctc (1-10), tieu_chi[{ten, diem: +1|-1, so_lieu}], khong_cham[],
  chat_luong_loi_nhuan: Tốt|Trung bình|Yếu|Chưa đủ dữ liệu,
  dinh_gia: Rẻ|Hợp lý|Đắt|Chưa đủ dữ liệu, dinh_gia_so_lieu,
  co_do_nang (bool), co_do_nang_ly_do[]
}
Luật: bắt đầu 5 điểm, mỗi NHÓM tiêu chí cộng hoặc trừ RÒNG tối đa 1 điểm (một rủi ro chỉ tính một lần;
NPL và bao phủ nợ xấu cùng một nhóm). Thiếu từ 2 nhóm cốt lõi: du_du_lieu=False, không dùng điểm để kết luận.
Cờ đỏ nặng: điểm tối đa 6. Ngưỡng chép từ prompt v4 anh đã duyệt.
"""
from __future__ import annotations

import os

DIEM_GOC = 5.0
# Bản vá chuyển tiếp cho công ty chứng khoán (Anh duyệt lộ trình 09/12/2026): biên gộp và CFO/LNST không phù hợp
# đặc thù ngành nên N/A; ngưỡng nợ vay/vốn chủ 1,5 chưa chuẩn hóa cho ngành nên cũng N/A (Anh chốt 09/12, không đổi
# sang 2,5). Không cộng, không trừ, KHÔNG phân bổ lại trọng số, KHÔNG quy đổi điểm: điểm = 5 + các nhóm còn chấm. Tắt bằng FA_CTCK_CHUYEN_TIEP=0 để quay
# lại cách chấm cũ. Bộ chấm riêng (v2.x) đang kiểm định, chưa đưa vào đây.
PHIEN_BAN_CTCK = "ctck-chuyen-tiep-2 (2026-12-09)"
NA_CTCK = "N/A: không phù hợp đặc thù ngành"
NA_NO_CTCK = ("N/A: tiêu chí nợ/vốn chủ theo ngưỡng 1,5 lần chưa được chuẩn hóa cho ngành chứng khoán; tạm thời không "
              "dùng để chấm điểm, đang được đánh giá lại trong v2.5 (không phải kết luận nợ an toàn)")
GHI_CHU_CTCK = ("Công ty chứng khoán: biên gộp, dòng tiền kinh doanh và ngưỡng nợ vay/vốn chủ 1,5 chưa phù hợp đặc thù "
                "ngành nên không chấm (không cộng, không trừ, không dồn điểm sang nhóm khác, không quy đổi). Điểm tạm "
                "trên {n}/5 nhóm, chưa phải điểm FA chuẩn hóa; bộ chấm riêng cho công ty chứng khoán đang kiểm định, "
                "chưa dùng độc lập để ra quyết định mua và chưa dùng để phát tín hiệu TÍCH LŨY")


def ctck_chuyen_tiep() -> bool:
    return os.environ.get("FA_CTCK_CHUYEN_TIEP", "1") != "0"
TRAN_CO_DO = 6.0
RE_PCT = -15.0    # thấp hơn TB 5 năm ít nhất 15% (và LNST TTM còn tăng) = Rẻ
DAT_PCT = 20.0    # cao hơn TB 5 năm trên 20% mà LNST không tăng tương ứng = Đắt


def _n(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def nhom_nganh(d: dict) -> str:
    if d.get("sector_type") == "bank":
        return "Ngân hàng"
    icb = " ".join(str(x) for x in (d.get("icb") or {}).values() if x).lower()
    for key, ten in (("bất động sản", "Bất động sản"), ("xây dựng", "Xây dựng"),
                     ("chứng khoán", "Chứng khoán"), ("dịch vụ tài chính", "Chứng khoán"),
                     ("công nghệ", "Công nghệ"), ("bán lẻ", "Bán lẻ")):
        if key in icb:
            return ten
    return "Sản xuất" if icb else "Khác"


BIEN_NHIEU = 0.3     # điểm %: dao động biên gộp nhỏ hơn mức này coi là đi ngang
SAT_NGUONG = {"%": 1.5, "x": 0.1}   # cách ngưỡng trong khoảng này: ghi "sát ngưỡng", không đổi điểm
# Nhóm cốt lõi RIÊNG từng loại ngành (chỉ gồm nhóm thật sự được chấm ở ngành đó).
# Đủ dữ liệu khi có ít nhất 2/3 số nhóm cốt lõi (làm tròn lên): 5 nhóm thiếu tối đa 1,
# 3 nhóm thiếu tối đa 1, 2 nhóm (BĐS, Xây dựng) không được thiếu nhóm nào.
NHOM_COT_LOI = {"bank": ("tang_truong", "chat_luong_tai_san", "hieu_qua"),
                "bds": ("tang_truong", "don_bay"),
                "khac": ("tang_truong", "bien_gop", "hieu_qua", "dong_tien", "don_bay"),
                # Công ty chứng khoán khi bật bản vá: bỏ 2 nhóm N/A theo ngành (không phải thiếu dữ liệu)
                "ctck": ("tang_truong", "hieu_qua")}


def can_co(n: int) -> int:
    return -(-2 * n // 3)


def cham(d: dict, kq: dict | None = None) -> dict:
    kq = kq or {}
    kc = set(kq.get("khong_cham") or [])
    fa = d.get("fa") or {}
    cs = fa.get("chi_so") or {}
    r = fa.get("ratios") or {}
    v = d.get("valuation") or {}
    nhom = nhom_nganh(d)
    bank = nhom == "Ngân hàng"
    ctck = nhom == "Chứng khoán" and ctck_chuyen_tiep()
    tc: list[dict] = []
    khong: list[str] = []
    co_dl: set[str] = set()     # nhóm có dữ liệu (đã xét, kể cả khi không cộng trừ)
    sat: list[dict] = []

    def add(nh, ten, diem, so_lieu):
        tc.append({"nhom": nh, "ten": ten, "diem": diem, "so_lieu": so_lieu})

    def xet(nh, ten, gia_tri, *nguong, dv="%"):
        """Ghi nhận nhóm có dữ liệu; nếu giá trị sát một ngưỡng thì ghi lại cả số thật và ngưỡng."""
        co_dl.add(nh)
        for ng in nguong:
            if gia_tri is not None and abs(gia_tri - ng) <= SAT_NGUONG[dv]:
                sat.append({"chi_tieu": ten, "gia_tri": gia_tri, "nguong": ng})

    npat_g = _n(cs.get("npat_ttm_yoy_pct")) if "tang_truong_ttm" not in kc else None
    rev_g = _n(cs.get("rev_ttm_yoy_pct")) if "tang_truong_ttm" not in kc else None
    ny = [_n(x) for x in (cs.get("npat_yoy_q") or [])]
    ry = [_n(x) for x in (cs.get("rev_yoy_q") or [])]
    roe = _n(r.get("roe")) if "roe" not in kc else None
    bt = fa.get("bat_thuong") or []
    loai_bt = {x.get("loai") for x in bt}

    # ---------------------------------------------------------------- tiêu chí theo ngành
    if bank:
        # Chất lượng tài sản: NPL và bao phủ là MỘT nhóm (cùng một rủi ro nợ xấu)
        npl, llr, cir = _n(r.get("npl_pct")), _n(r.get("llr_pct")), _n(r.get("cir_pct") or v.get("cir_pct"))
        if npl is None and llr is None:
            khong.append("nợ xấu")
        else:
            xet("chat_luong_tai_san", "NPL", npl, 1.5, 2.5)
            xet("chat_luong_tai_san", "LLR", llr, 80, 100)
            if npl is not None and npl < 1.5:
                add("chat_luong_tai_san", "Nợ xấu thấp", +1, f"NPL {npl:g}%")
            elif npl is not None and npl > 2.5:
                add("chat_luong_tai_san", "Nợ xấu cao", -1, f"NPL {npl:g}%")
            if llr is not None and llr > 100:
                add("chat_luong_tai_san", "Bao phủ nợ xấu tốt", +1, f"LLR {llr:.0f}%")
            elif llr is not None and llr < 80:
                add("chat_luong_tai_san", "Bao phủ nợ xấu mỏng", -1, f"LLR {llr:.0f}%")
        # Hiệu quả: ROE và CIR là một nhóm
        if roe is None and cir is None:
            khong.append("ROE")
        else:
            xet("hieu_qua", "ROE", roe, 10, 15)
            if cir is not None and abs(cir) < 35:
                add("hieu_qua", "Chi phí hoạt động thấp", +1, f"CIR {abs(cir):.0f}%")
            if roe is not None and roe > 15:
                add("hieu_qua", "ROE cao", +1, f"ROE {roe:.1f}%")
            elif roe is not None and roe < 10:
                add("hieu_qua", "ROE thấp", -1, f"ROE {roe:.1f}%")
        # Tăng trưởng: lãi nhờ giảm trích lập thì chỉ trừ, không cộng phần tăng trưởng đó
        if giam_trich_lap(cs, kc):
            co_dl.add("tang_truong")
            add("tang_truong", "Lãi tăng nhờ giảm trích lập", -1,
                f"dự phòng 4 quý {cs['provision_ttm_yoy_pct']:+.0f}%, LNST 4 quý {cs['npat_ttm_yoy_pct']:+.0f}%")
        elif len(ny) >= 2 and None not in ny[:2]:
            co_dl.add("tang_truong")
            if ny[0] > 0 and ny[1] > 0:
                add("tang_truong", "LNST tăng 2 quý liền", +1, f"{ny[1]:+.0f}%, {ny[0]:+.0f}% YoY")
            elif ny[0] < 0 and ny[1] < 0:
                add("tang_truong", "LNST giảm 2 quý liền", -1, f"{ny[1]:+.0f}%, {ny[0]:+.0f}% YoY")
        else:
            khong.append("tăng trưởng LNST")
    else:
        if npat_g is None:
            khong.append("tăng trưởng LNST TTM")
        elif nhom in ("Bất động sản", "Xây dựng"):
            xet("tang_truong", "LNST TTM", npat_g, 0)
            if npat_g > 0:
                add("tang_truong", "LNST 4 quý tăng", +1, f"TTM {npat_g:+.1f}%")
            if len(ry) >= 2 and None not in ry[:2] and ry[0] < -30 and ry[1] < -30:
                add("tang_truong", "Doanh thu giảm sâu 2 quý", -1, f"{ry[1]:+.0f}%, {ry[0]:+.0f}% YoY")
        else:
            xet("tang_truong", "LNST TTM", npat_g, 15, -15)
            if npat_g > 15:
                add("tang_truong", "LNST 4 quý tăng mạnh", +1, f"TTM {npat_g:+.1f}%")
            elif rev_g is not None and rev_g > 0 and npat_g < 0:
                add("tang_truong", "Doanh thu tăng nhưng LNST giảm", -1,
                    f"doanh thu {rev_g:+.1f}%, LNST {npat_g:+.1f}% (TTM)")
            elif npat_g < -15:
                add("tang_truong", "LNST 4 quý giảm", -1, f"TTM {npat_g:+.1f}%")
        if nhom not in ("Bất động sản", "Xây dựng"):
            # Biên gộp: bình quân 2 quý gần nhất so với 2 quý liền trước (giảm nhiễu mùa vụ), số chưa làm tròn.
            # Lệch từ 1 điểm % mới cộng/trừ; dưới 0,3 điểm coi như không đổi; thiếu quý thì không chấm.
            bg = cs.get("bien_gop_2q") or {}
            d2 = _n(bg.get("doi_diem"))
            if d2 is not None:
                xet("bien_gop", "Biên gộp TB 2 quý so với 2 quý trước (điểm %)", d2, 1, -1)
                so = (f"TB {bg['ky'][3]}-{bg['ky'][2]} {bg['tb_2q_truoc']:.2f}% thành "
                      f"TB {bg['ky'][1]}-{bg['ky'][0]} {bg['tb_2q_gan']:.2f}% ({d2:+.2f} điểm)")
                if abs(d2) < BIEN_NHIEU:
                    pass
                elif d2 >= 1:
                    add("bien_gop", "Biên gộp mở rộng", +1, so)
                elif d2 <= -1:
                    add("bien_gop", "Biên gộp co lại", -1, so)
            if roe is None:
                khong.append("ROE")
            else:
                xet("hieu_qua", "ROE", roe, 15)
                if roe > 15:
                    add("hieu_qua", "ROE cao", +1, f"ROE {roe:.1f}%")
        else:
            if roe is None:
                khong.append("ROE")
            else:
                co_dl.add("hieu_qua")
        # đòn bẩy
        dv = _n(cs.get("no_vay_vcsh")) if "no_vay" not in kc else None
        if dv is None:
            khong.append("nợ vay/VCSH")
        else:
            xet("don_bay", "Nợ vay/VCSH", dv, 1.5, dv="x")
            if dv > 1.5:
                add("don_bay", "Đòn bẩy cao", -1, f"nợ vay/VCSH {dv:.2f}")
            elif dv < 0.8 and nhom in ("Bất động sản", "Xây dựng"):
                add("don_bay", "Đòn bẩy thấp", +1, f"nợ vay/VCSH {dv:.2f}")
        # dòng tiền: một nhóm, không kết luận từ một quý; thiếu số 8 quý thì KHÔNG trừ điểm
        cr, cr8, am = _n(cs.get("cfo_to_npat")), _n(cs.get("cfo_to_npat_8q")), _n(cs.get("cfo_am_lien_quy"))
        if "dong_tien" in kc or cr is None:
            khong.append("dòng tiền")
        else:
            xet("dong_tien", "CFO/LNST", cr, 0.5, 1, dv="x")
            if cr > 1:
                add("dong_tien", "Dòng tiền kinh doanh tốt", +1, f"CFO/LNST {cr:.2f}")
            elif (am or 0) >= 2 or (cr < 0.5 and cr8 is not None and cr8 < 0.5):
                add("dong_tien", "Dòng tiền yếu", -1, f"CFO/LNST {cr:.2f} (8 quý {cr8 if cr8 is not None else 'chưa đủ'})"
                    + (f", âm {am:.0f} quý liền" if am and am >= 2 else ""))

    # ---------------------------------------------------------------- cờ đỏ nặng
    nang: list[str] = []
    if cs.get("lo_quy_gan_nhat"):
        nang.append("quý gần nhất lỗ")
    if len(ny) >= 2 and None not in ny[:2] and ny[0] < -30 and ny[1] < -30:
        nang.append(f"LNST giảm trên 30% YoY 2 quý liền ({ny[1]:+.0f}%, {ny[0]:+.0f}%)")
    if "Nợ vay tăng trên 50% trong 4 quý" in loai_bt:
        nang.append("nợ vay tăng trên 50% trong 4 quý")
    if not bank and "LNST tăng đột biến khi doanh thu không tăng tương ứng" in loai_bt:
        x = next(b for b in bt if b["loai"].startswith("LNST tăng đột biến"))
        if x["ky"] == (cs.get("den_ky") or x["ky"]):
            nang.append("LNST tăng trên 100% khi doanh thu không tăng tương ứng")
    vcsh = _n(cs.get("vcsh"))
    if vcsh is not None and vcsh <= 0:
        nang.append("vốn chủ sở hữu âm")

    # Mỗi nhóm cộng trừ ròng tối đa 1 điểm
    rong: dict[str, int] = {}
    for t in tc:
        rong[t["nhom"]] = rong.get(t["nhom"], 0) + t["diem"]
    rong = {k: max(-1, min(1, x)) for k, x in rong.items()}
    na_nganh: dict[str, dict] = {}
    if ctck:
        # Vẫn tính để đối chiếu với cách cũ (diem_bctc_cu), nhưng không đưa vào điểm
        for nh, ten, tt in (("bien_gop", "biên gộp", NA_CTCK), ("dong_tien", "dòng tiền kinh doanh (CFO/LNST)", NA_CTCK),
                            ("don_bay", "nợ vay/vốn chủ ngưỡng 1,5", NA_NO_CTCK)):
            na_nganh[nh] = {"ten": ten, "trang_thai": tt, "diem_neu_cham_cach_cu": rong.pop(nh, None),
                            "so_lieu": [t["so_lieu"] for t in tc if t["nhom"] == nh]}
        tc = [t for t in tc if t["nhom"] not in na_nganh]
        co_dl -= set(na_nganh)
        khong = [x for x in khong if x not in ("dòng tiền", "nợ vay/VCSH")] + [
            f"{v['ten']} ({v['trang_thai'].split(';')[0]})" for v in na_nganh.values()]
        sat = [x for x in sat if not x["chi_tieu"].startswith(("Biên gộp", "CFO", "Nợ vay/VCSH"))]
    diem_cu = DIEM_GOC + sum(rong.values()) + sum(v["diem_neu_cham_cach_cu"] or 0 for v in na_nganh.values())
    diem = DIEM_GOC + sum(rong.values())
    diem = max(1.0, min(10.0, diem))
    diem_cu = max(1.0, min(10.0, diem_cu))
    if nang:
        diem = min(diem, TRAN_CO_DO)
        diem_cu = min(diem_cu, TRAN_CO_DO)
    diem = int(diem) if float(diem).is_integer() else diem  # in "6/10" thay vì "6.0/10"
    diem_cu = int(diem_cu) if float(diem_cu).is_integer() else diem_cu

    loai_nganh = ("bank" if bank else "bds" if nhom in ("Bất động sản", "Xây dựng")
                  else "ctck" if ctck else "khac")
    cot_loi = NHOM_COT_LOI[loai_nganh]
    thieu_nhom = [x for x in cot_loi if x not in co_dl]
    du = len(cot_loi) - len(thieu_nhom) >= can_co(len(cot_loi))

    # Chỉ số tham khảo (không chấm điểm, chưa có ngưỡng anh duyệt): đưa cho AI giải thích
    tham_khao = []
    if bank:
        for key, ten_tk in (("nim_pct", "NIM"), ("casa_pct", "CASA"), ("car_pct", "CAR")):
            x = _n(r.get(key) if r.get(key) is not None else v.get(key))
            if x is not None:
                tham_khao.append(f"{ten_tk} {x:g}%")
    pham_vi = ("Phân tích BĐS/Xây dựng chưa gồm tồn kho, chi phí dở dang, người mua trả tiền trước, "
               "nợ vay đến hạn: chưa phải đánh giá FA đầy đủ") if nhom in ("Bất động sản", "Xây dựng") else None
    if ctck:
        pham_vi = GHI_CHU_CTCK.format(n=len(NHOM_COT_LOI["ctck"]))
        # CFO bỏ khỏi điểm nhưng vẫn hiển thị để phân tích khi có số
        dv_ = _n(cs.get("no_vay_vcsh"))
        if dv_ is not None:
            tham_khao.append(f"Nợ vay/vốn chủ {dv_:.2f} lần (hiển thị, không chấm: {NA_NO_CTCK[5:]})")
        cfo, cr = _n(cs.get("cfo_ttm")), _n(cs.get("cfo_to_npat"))
        if cfo is not None:
            tham_khao.append(f"CFO 4 quý {cfo:,.0f} tỷ" + (f" (CFO/LNST {cr:.2f})" if cr is not None else "")
                             + ", chỉ để phân tích, không chấm điểm")
    ctck_out = ({"phien_ban_fa": PHIEN_BAN_CTCK, "diem_tam": True, "so_nhom_cham": len(NHOM_COT_LOI["ctck"]),
                 "diem_bctc_cu": diem_cu, "na_nganh": na_nganh, "no_vay_vcsh": _n(cs.get("no_vay_vcsh"))} if ctck else {})
    return {**ctck_out, "nhom": nhom, "diem_bctc": diem, "tieu_chi": tc, "tham_khao": tham_khao, "pham_vi_chua_gom": pham_vi, "diem_nhom": rong, "khong_cham": khong,
            "du_du_lieu": du, "nhom_thieu": thieu_nhom, "sat_nguong": sat,
            "chat_luong_loi_nhuan": "Chưa đủ dữ liệu" if ctck else chat_luong(cs, bt, bank, kc, r),
            **dinh_gia(d, kq, npat_g),
            "co_do_nang": bool(nang), "co_do_nang_ly_do": nang,
            "npat_ttm_yoy_pct": npat_g,
            "npat_ttm_yoy_pct_ky_truoc": _n(cs.get("npat_ttm_yoy_pct_ky_truoc")) if "tang_truong_ttm" not in kc else None,
            "npat_yoy_q_chi_tiet": cs.get("npat_yoy_q_chi_tiet") or []}


def giam_trich_lap(cs: dict, kc: set) -> bool:
    """Ngân hàng: lãi 4 quý tăng trong khi trích lập 4 quý giảm trên 30% (một quý lệch không đủ kết luận)."""
    pv, g = _n(cs.get("provision_ttm_yoy_pct")), _n(cs.get("npat_ttm_yoy_pct"))
    return "tang_truong_ttm" not in kc and pv is not None and g is not None and pv < -30 and g > 0


def chat_luong(cs: dict, bt: list, bank: bool, kc: set, r: dict) -> str:
    """Tốt: lợi nhuận tăng, CFO hỗ trợ, biên ổn định. Trung bình: tăng nhưng dòng tiền chưa đồng thuận.
    Yếu: CFO âm kéo dài hoặc bất thường lớn. Không kết luận Yếu chỉ vì CFO một quý thấp."""
    g = _n(cs.get("npat_ttm_yoy_pct")) if "tang_truong_ttm" not in kc else None
    loai = {x.get("loai") for x in bt}
    if bank:
        # Ngân hàng KHÔNG dùng CFO/LNST (dòng tiền ngân hàng là tiền gửi, cho vay): xét lãi tăng
        # có nhờ giảm trích lập không và chất lượng tài sản (NPL, bao phủ nợ xấu).
        # Thứ tự ưu tiên cố định (vòng 4), xét từ trên xuống, gặp dòng nào đúng thì dừng, nên không thể
        # vừa Yếu vừa Tốt: 1) thiếu tăng trưởng LNST -> Chưa đủ dữ liệu; 2) lãi tăng chủ yếu nhờ giảm trích lập
        # hoặc NPL trên 2,5% -> Yếu (kể cả khi LLR cao); 3) thiếu NPL hoặc LLR -> Chưa đủ dữ liệu;
        # 4) lãi tăng, NPL không vượt 2,5%, LLR từ 80% -> Tốt; 5) còn lại -> Trung bình.
        npl, llr = _n(r.get("npl_pct")), _n(r.get("llr_pct"))
        if g is None:
            return "Chưa đủ dữ liệu"
        if giam_trich_lap(cs, kc) or (npl is not None and npl > 2.5):
            return "Yếu"
        if npl is None or llr is None:
            return "Chưa đủ dữ liệu"
        if g > 0 and llr >= 80:
            return "Tốt"
        return "Trung bình"
    cr, cr8, am = _n(cs.get("cfo_to_npat")), _n(cs.get("cfo_to_npat_8q")), _n(cs.get("cfo_am_lien_quy")) or 0
    if g is None or cr is None or "dong_tien" in kc:
        return "Chưa đủ dữ liệu"
    if am >= 3 or (cr < 0 and cr8 is not None and cr8 < 0.3) or \
            "LNST tăng đột biến khi doanh thu không tăng tương ứng" in loai:
        return "Yếu"
    gm = [x for x in (_n(v) for v in (cs.get("gm_pct_4q") or [])) if x is not None]
    tb = _n(cs.get("gm_pct_tb_8q"))
    bien_on = not gm or tb is None or abs(gm[0] - tb) <= 3
    if g > 0 and cr >= 0.8 and bien_on:
        return "Tốt"
    return "Trung bình"


def dinh_gia(d: dict, kq: dict, npat_g: float | None) -> dict:
    """Ngân hàng, BĐS dùng P/B; còn lại P/E. So với TRUNG VỊ lịch sử của chính doanh nghiệp (VCI, từng quý,
    đã loại kỳ âm và ngoại lai). Không suy P/B từ P/E, không lấy số ngành thay thế.
    Tên mốc theo số năm thực có: đủ 20 quý hợp lệ mới gọi "5 năm". Thiếu thì 'Chưa đủ dữ liệu'."""
    nhom = nhom_nganh(d)
    r, v = (d.get("fa") or {}).get("ratios") or {}, d.get("valuation") or {}
    k, ten = ("pb", "P/B") if nhom in ("Ngân hàng", "Bất động sản") else ("pe", "P/E")
    cur = _n(r.get(k))
    med = _n(v.get(f"{k}_hist_med"))
    base = med if med is not None else _n(v.get(f"{k}_5y_avg"))   # bản dữ liệu cũ chỉ có trung bình
    n, tong = int(_n(v.get(f"{k}_5y_n")) or 0), int(_n(v.get(f"{k}_hist_tong")) or 0)
    if "dinh_gia" in set(kq.get("khong_cham") or []) or not cur or cur <= 0 or not base:
        why = f"{ten} không có ý nghĩa" if not cur or cur <= 0 else f"thiếu {ten} lịch sử của doanh nghiệp"
        return {"dinh_gia": "Chưa đủ dữ liệu", "dinh_gia_so_lieu": why}
    nam = "5 năm" if n >= 20 else f"{n / 4:g} năm"
    loai = "trung vị" if med is not None else "TB"
    lech = (cur / base - 1) * 100
    so = (f"{ten} {cur:g} so với {loai} {nam} {base:g} ({lech:+.0f}%)"
          + (f"; {n}/{tong} quý hợp lệ" if tong else ""))
    out = {"dinh_gia_so_lieu": so, "dinh_gia_lech_pct": round(lech, 1), "dinh_gia_moc": loai + " " + nam,
           "dinh_gia_quan_sat": n}
    # Vòng 5: định nghĩa đủ, không có khoảng trống. "LNST tăng" = npat_ttm_yoy_pct, tức LNST 4 quý gần nhất
    # (TTM) so với 4 quý liền trước (TTM trước), không phải một quý so cùng kỳ.
    #   Rẻ:  thấp hơn mốc ít nhất 15% VÀ LNST TTM tăng (trên 0%).
    #   Đắt: cao hơn mốc trên 20% VÀ LNST TTM tăng ít hơn mức chênh (hoặc không có số tăng trưởng).
    #   Hợp lý: mọi trường hợp còn lại, gồm: thấp hơn mốc nhưng LNST TTM giảm, đi ngang hoặc chưa tính được
    #   (rẻ có thể là bẫy giá trị); cao hơn mốc trên 20% nhưng LNST TTM tăng bằng hoặc hơn mức chênh.
    g_txt = f"LNST TTM {npat_g:+.1f}%" if npat_g is not None else "LNST TTM chưa tính được"
    if lech <= RE_PCT and npat_g is not None and npat_g > 0:
        return {"dinh_gia": "Rẻ", **out, "dinh_gia_quy_tac": f"thấp hơn mốc từ 15% và {g_txt}"}
    if lech > DAT_PCT and (npat_g is None or npat_g < lech):
        return {"dinh_gia": "Đắt", **out, "dinh_gia_quy_tac": f"cao hơn mốc trên 20%, {g_txt} không bù được mức chênh"}
    if lech <= RE_PCT:
        qt = f"thấp hơn mốc nhưng {g_txt}, chưa đủ để gọi Rẻ"
    elif lech > DAT_PCT:
        qt = f"cao hơn mốc nhưng {g_txt} bù được mức chênh"
    else:
        qt = "chênh với mốc trong khoảng -15% đến +20%"
    return {"dinh_gia": "Hợp lý", **out, "dinh_gia_quy_tac": qt}
