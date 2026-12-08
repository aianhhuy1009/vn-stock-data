"""
Agent 0: kiểm soát dữ liệu bằng Python (0 token), chạy ngay sau khi lấy dữ liệu, trước 3 agent AI.

kiem_tra(d, today) -> {
  data_quality: "Đạt" | "Cảnh báo" | "Không đạt",
  bctc_valid, gia_valid, valuation_valid, technical_valid, so_quy,
  loi_du_lieu[]   lỗi làm dừng phân tích (Không đạt),
  canh_bao[]      lỗi không chặn, phần liên quan không được chấm,
  khong_cham[]    tiêu chí không được chấm vì thiếu dữ liệu (rules.py và prompt đọc khóa này),
  pham_vi_duoc_phan_tich[], nguon{}
}
Không sửa dữ liệu gốc. Mỗi lỗi ghi tên trường và lý do.
"""
from __future__ import annotations

from datetime import date

SAN = {"HOSE", "HNX", "UPCOM"}
MIN_QUY = 4        # dưới mức này: Không đạt
DU_QUY_TTM = 8     # từ mức này mới so được TTM với TTM trước
QUY_LICH_SU = 12   # cần ít nhất 12 quý P/E để có trung bình lịch sử (mục tiêu 20 quý = 5 năm)
GIA_CU_NGAY = 5    # phiên giá cuối cũ hơn 5 ngày làm việc: Cảnh báo


def _n(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def _ngay_lam_viec(a: date, b: date) -> int:
    """Số ngày làm việc (thứ 2-6) từ a tới b, không tính a."""
    if b <= a:
        return 0
    n, d = 0, a
    from datetime import timedelta
    while d < b:
        d += timedelta(days=1)
        n += d.weekday() < 5
    return n


def kiem_tra(d: dict, today: str | date | None = None) -> dict:
    today = date.fromisoformat(str(today)[:10]) if today else date.today()
    loi: list[str] = []
    cb: list[str] = []
    kc: list[str] = []
    fa = d.get("fa") or {}
    cs = fa.get("chi_so") or {}
    r = fa.get("ratios") or {}
    v = d.get("valuation") or {}
    kt = d.get("ta") or {}
    bank = d.get("sector_type") == "bank"
    q = fa.get("quarters") or []
    so_quy = int(fa.get("so_quy") or cs.get("so_quy") or len(q))
    # số quý liền nhau từ quý mới nhất có đủ doanh thu và LNST (khác số quý nguồn trả, số quý lưu)
    hop_le = int(fa.get("so_quy_hop_le") if fa.get("so_quy_hop_le") is not None
                 else cs.get("so_quy_hop_le") if cs.get("so_quy_hop_le") is not None else so_quy)

    # 1. Mã, sàn, tên, ngành
    if d.get("exchange") not in SAN:
        loi.append(f"exchange: '{d.get('exchange')}' không thuộc HOSE/HNX/UPCOM")
    if not d.get("name"):
        loi.append("name: thiếu tên công ty")
    if not (d.get("icb") or {}).get("level1"):
        cb.append("icb: thiếu nhóm ngành, FA dùng tiêu chí chung")

    # 2. Số quý, thứ tự, liên tiếp
    bctc_valid = so_quy >= MIN_QUY
    if not bctc_valid:
        loi.append(f"bctc: chỉ có {so_quy} quý, cần ít nhất {MIN_QUY}")
    elif min(so_quy, hop_le) < DU_QUY_TTM:
        cb.append(f"bctc: {hop_le} quý liền nhau hợp lệ, chưa đủ 8 quý để so TTM với TTM trước")
        kc.append("tang_truong_ttm")
    if fa.get("lien_tiep") is False or cs.get("quy_thieu"):
        thieu = ", ".join((cs.get("quy_thieu") or [])[:4])
        cb.append("bctc: chuỗi quý bị hở" + (f" ({thieu})" if thieu else "")
                  + "; TTM, CAGR chỉ tính trên đoạn liền nhau, đoạn hở không tính")
    if bctc_valid and cs.get("npat_ttm_yoy_pct") is None:
        kc.append("tang_truong_ttm")

    # 3. Số riêng quý hay lũy kế (vci_client đối chiếu với số cả năm)
    loai = fa.get("loai_so")
    if loai == "luy_ke":
        cb.append("bctc: nguồn trả số lũy kế, đã tính số riêng từng quý bằng phép trừ hai kỳ")
    elif loai == "chua_xac_nhan":
        cb.append("bctc: chưa xác nhận số riêng quý hay lũy kế (không có số cả năm để đối chiếu),"
                  " không chấm tăng trưởng TTM")
        kc.append("tang_truong_ttm")

    # 4. Đơn vị
    roe = _n(r.get("roe"))
    if roe is not None and abs(roe) > 200:
        cb.append(f"roe: {roe} ngoài khoảng hợp lý, có thể sai đơn vị")
        kc.append("roe")
    close = _n(kt.get("close"))
    if close is not None and not (0.1 <= close <= 5000):
        cb.append(f"ta.close: {close} nghìn đồng ngoài khoảng hợp lý, có thể sai đơn vị")

    # 5 + 6. Giá và chỉ báo
    gia_valid = close is not None and "loi" not in kt
    if not gia_valid:
        loi.append("ta.close: không có giá đóng cửa")
    thieu_tk = [k for k in ("ema9", "wma45", "rsi14") if _n(kt.get(k)) is None]
    nhay = kt.get("gia_nhay_bat_thuong") or []
    # Giá phải là chuỗi đã điều chỉnh sự kiện quyền. Nguồn không khai báo đã điều chỉnh thì không phân tích kỹ thuật.
    dc = kt.get("gia_dieu_chinh")
    chua_dc = dc is not None and dc != "da_dieu_chinh"
    if gia_valid and chua_dc:
        cb.append(f"ta.gia_dieu_chinh: {dc}, không đưa tín hiệu kỹ thuật")
    # Khối lượng chưa điều chỉnh: trong 20 phiên sau sự kiện cổ phiếu không dùng khối lượng (VSA, dòng tiền);
    # giá, xu hướng, RSI, EMA9, WMA45 vẫn tính bình thường nên technical_valid không đổi.
    if gia_valid and kt.get("khoi_luong_ghi_chu"):
        cb.append("ta.khoi_luong: " + kt["khoi_luong_ghi_chu"])
    technical_valid = gia_valid and not thieu_tk and not nhay and not chua_dc
    if gia_valid and nhay:
        x = nhay[-1]
        cb.append(f"ta.gia: phiên {x['ngay']} giá đổi {x['pct']:+.0f}%, vượt biên độ sàn: có thể chưa điều chỉnh "
                  "chia tách/cổ tức, không phân tích kỹ thuật")
    if gia_valid and thieu_tk:
        cb.append("ta: thiếu " + ", ".join(thieu_tk) + ", không phân tích kỹ thuật")
    ngay = kt.get("date") or (d.get("price") or {}).get("date")
    gia_cu = False
    if gia_valid and ngay:
        try:
            cu = _ngay_lam_viec(date.fromisoformat(str(ngay)[:10]), today)
            if cu > GIA_CU_NGAY:
                gia_cu = True
                cb.append(f"ta.date: phiên cuối {ngay} cũ {cu} ngày làm việc, không đưa tín hiệu mua")
        except ValueError:
            gia_cu = True
            cb.append(f"ta.date: '{ngay}' sai định dạng, không đưa tín hiệu mua")

    q0 = q[0] if q else {}
    if q and q0.get("revenue") is None and q0.get("net_profit") is None:
        loi.append("bctc: thiếu cả doanh thu và LNST quý gần nhất")
    elif q and q0.get("net_profit") is None:
        cb.append("bctc.net_profit: thiếu LNST quý gần nhất")
        kc.append("tang_truong_ttm")
    if cs.get("vcsh") is None and q0.get("equity") is None:
        cb.append("bctc.equity: thiếu vốn chủ sở hữu")
        kc.append("no_vay")
    if not bank and cs.get("cfo_ttm") is None:
        cb.append("bctc.cfo: thiếu dòng tiền kinh doanh 4 quý, không chấm dòng tiền")
        kc.append("dong_tien")

    # 7. Hợp lý
    vcsh = _n(cs.get("vcsh") if cs.get("vcsh") is not None else q0.get("equity"))
    tts = _n(q0.get("assets"))
    if vcsh is not None and vcsh <= 0:
        cb.append(f"bctc.equity: vốn chủ âm ({vcsh:,.0f} tỷ), là cờ đỏ")
    if vcsh and tts and tts < vcsh:
        cb.append("bctc.assets: tổng tài sản nhỏ hơn vốn chủ, số liệu bất thường")
    use_pb = bank or "bất động sản" in str(d.get("icb") or {}).lower()
    k, k5, kn, ten = ("pb", "pb_5y_avg", "pb_5y_n", "P/B") if use_pb else ("pe", "pe_5y_avg", "pe_5y_n", "P/E")
    cur, avg, nq = _n(r.get(k)), _n(v.get(k5)), int(_n(v.get(kn)) or 0)
    valuation_valid = cur is not None and cur > 0 and avg is not None and nq >= QUY_LICH_SU
    if cur is None or cur <= 0:
        cb.append(f"{k}: {ten} không có hoặc âm, không có ý nghĩa để định giá")
    elif avg is None or nq < QUY_LICH_SU:
        cb.append(f"{k5}: chỉ có {nq} quý {ten} lịch sử, chưa đủ để định giá")
    if not valuation_valid:
        kc.append("dinh_gia")

    if loi:
        dq = "Không đạt"
    elif cb:
        dq = "Cảnh báo"
    else:
        dq = "Đạt"
    pv = (["FA"] if bctc_valid else []) + ["Vĩ mô"] + (["Kỹ thuật"] if technical_valid else [])
    return {"data_quality": dq, "bctc_valid": bctc_valid, "gia_valid": gia_valid,
            "valuation_valid": valuation_valid, "technical_valid": technical_valid, "so_quy": so_quy,
            "so_quy_hop_le": hop_le, "so_quy_nguon": fa.get("so_quy_nguon"), "so_quy_luu": fa.get("so_quy_luu"),
            "loi_du_lieu": loi, "canh_bao": cb, "khong_cham": sorted(set(kc)),
            "pham_vi_duoc_phan_tich": pv, "nguon": (d.get("meta") or {}).get("nguon") or {},
            "gia_cu": gia_cu,
            # mốc dữ liệu để in cuối báo cáo: kỳ BCTC mới nhất, ngày công bố, phiên giá
            "moc_du_lieu": {k: x for k, x in (("bctc_ky", cs.get("den_ky")), ("bctc_cong_bo", fa.get("cong_bo")),
                                               ("phien_gia", str(ngay)[:10] if ngay else None),
                                               ("phien_dang_giao_dich", kt.get("phien_dang_giao_dich")))
                            if x is not None}}


def thong_bao_dung(sym: str, kq: dict) -> str:
    """2 dòng gửi người dùng khi Không đạt (không gọi AI, không tốn token)."""
    import html
    ly_do = "; ".join(kq["loi_du_lieu"][:3])
    return (f"⚠️ Dữ liệu {sym} chưa đủ để phân tích: {html.escape(ly_do, quote=False)}\n"
            "Không gọi AI để tránh kết luận sai. Thử lại sau hoặc chọn mã khác.")
