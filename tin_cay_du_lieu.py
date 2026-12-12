"""Đo độ đầy đủ dữ liệu và mức Data Confidence ĐỀ XUẤT (bước 3, Multi v5.0.1). Python, 0 token.

TRẠNG THÁI: nghiên cứu / shadow. Module này KHÔNG được bot, webapp hay sổ khuyến nghị gọi. Nó chỉ dùng cho
tools/do_du_lieu.py (đo baseline) và test. Mọi ngưỡng dưới đây là ĐỀ XUẤT chờ Anh duyệt (v5.0.1 mục 3.1),
không phải luật đang chạy. Không đổi điểm FA, không đổi nhãn, không ghi đè dữ liệu.

Nguyên tắc (v5.0 mục 4-5, v5.0.1 mục 3.1):
- Thiếu là thiếu, không điền 0. Mỗi trường có trạng thái VALID / MISSING / ZERO / INVALID / STALE.
- Mức tin cậy theo LUẬT (đếm trường trọng yếu), không dùng trọng số tự đặt khi chưa kiểm thử.

danh_gia(d, kq, fa, bs, today) -> {nhom_do, truong: {ten: {...}}, muc, ly_do[], ...}
  d   : hợp đồng dữ liệu như api.to_contract (cái bot dùng)
  kq  : Agent 0 (agents.kiem_soat.kiem_tra)
  fa  : điểm FA Python (agents.cham_fa.cham), chỉ để ghi nhóm bị bỏ chấm
  bs  : dau_hieu.du_lieu.BoSo dựng từ số thô VCI (có thể None nếu không lấy được)
"""
from __future__ import annotations

from datetime import date, timedelta

PHIEN_BAN = "tin-cay-du-lieu-de-xuat-2 (2026-12-12, CAR gộp một chỉ tiêu bậc B)"

# ---------------------------------------------------------------- ngưỡng ĐỀ XUẤT (chờ Anh duyệt)
NGAY_SAU_QUY = 45      # kỳ BCTC "kỳ vọng" = quý gần nhất đã qua ngày cuối quý + 45 ngày
QUY_TTM = 8            # đủ so TTM với TTM trước (Agent 0 đang dùng 8)
QUY_5_NAM = 20         # đủ 5 năm lịch sử
TRE_THIEU = 2          # BCTC trễ từ 2 quý so với kỳ kỳ vọng: coi như thiếu (v5.0 mục ngân hàng: "cũ hơn 2 quý")

MUC = ("Cao", "Trung bình", "Thấp", "Không đủ")

# Trần khuyến nghị trung-dài hạn ĐỀ XUẤT theo mức (chỉ ghi ra để đối chiếu, shadow, KHÔNG áp vào nhãn thật).
# Anh chốt 12-12: thiếu CAR từ nguồn không được tự hạ trần xuống THEO DÕI. CAR là bậc B nên thiếu CAR
# chỉ đưa mã xuống "Trung bình", mức này không có trần.
TRAN_DE_XUAT = {"Cao": None, "Trung bình": None, "Thấp": "THEO DÕI", "Không đủ": "dừng như Agent 0"}

# CAR ngân hàng (Anh chốt 12-12): một chỉ tiêu logic, gộp hai nguồn, bậc B trong Data Confidence.
# Thiếu CAR là thiếu bằng chứng về an toàn vốn, không phải bằng chứng ngân hàng yếu, nên luôn kèm cảnh báo riêng.
CANH_BAO_THIEU_CAR = ("Chưa xác minh được hệ số an toàn vốn CAR từ dữ liệu hiện có. "
                      "Chưa đủ cơ sở kết luận đầy đủ về mức độ an toàn vốn của ngân hàng.")
CAR_NGUON = (("chi_so_vci", "VCI statistics-financial (car_pct)"), ("thuyet_minh", "VCI thuyết minh BCTC (nob151)"))


def _n(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def ky_ky_vong(today: date) -> str:
    """Quý gần nhất mà ngày cuối quý + NGAY_SAU_QUY đã qua (hạn công bố BCTC quý 20-30 ngày, cộng biên trễ)."""
    y, q = today.year, (today.month - 1) // 3 + 1
    for _ in range(8):
        q -= 1
        if q == 0:
            y, q = y - 1, 4
        cuoi = date(y, 3 * q, 31 if q in (1, 4) else 30)
        if cuoi + timedelta(days=NGAY_SAU_QUY) <= today:
            return f"{y}Q{q}"
    raise ValueError("không xác định được kỳ kỳ vọng")


def tre_quy(ky: str | None, ky_vong: str) -> int | None:
    if not ky or len(ky) != 6 or ky[4] != "Q":
        return None
    a = int(ky[:4]) * 4 + int(ky[5])
    b = int(ky_vong[:4]) * 4 + int(ky_vong[5])
    return b - a


def nhom_do(d: dict) -> str:
    """Nhóm đo theo đúng cách pipeline xếp ngành (agents.cham_fa.nhom_nganh)."""
    from agents.cham_fa import nhom_nganh
    return {"Ngân hàng": "ngan_hang", "Chứng khoán": "ctck", "Bất động sản": "bds"}.get(nhom_nganh(d), "thuong")


# ---------------------------------------------------------------- trường thô VCI theo nhóm
# (tên đo, [mã trường], cách gộp, bậc, ghi chú). Bậc A = trọng yếu, B = bổ trợ (đề xuất).
# Cách gộp: "tong" = cộng (thiếu hết mới thiếu), "du" = phải có đủ từng trường, "mot" = có ít nhất một trường.
RAW = {
    "ngan_hang": [
        ("no_nhom_1_5", ["nob40", "nob41", "nob42", "nob43", "nob44"], "du", "A", "nợ nhóm 1-5 (thuyết minh)"),
        ("cho_vay_kh", ["bsb104"], "mot", "B", "cho vay khách hàng"),
        ("tien_gui_kh", ["bsb113"], "mot", "B", "tiền gửi khách hàng"),
        ("tien_gui_khong_ky_han", ["nob66"], "mot", "B", "tiền gửi không kỳ hạn (tính CASA)"),
        ("thu_chi_lai", ["isb25", "isb26"], "du", "B", "thu nhập lãi, chi phí lãi"),
    ],
    "ctck": [
        ("lntt", ["isa16"], "mot", "A", "lợi nhuận trước thuế"),
        ("von_chu", ["bsa78"], "mot", "A", "vốn chủ sở hữu"),
        ("du_no_cho_vay", ["nos445", "nos446"], "mot", "A", "dư nợ cho vay/margin (v2.5 nhóm 5)"),
        ("tu_doanh_fvtpl", ["iss115", "iss124"], "du", "A", "lãi, lỗ FVTPL (v2.5 nhóm 3)"),
        ("cho_vay_cdkt", ["bss215"], "mot", "B", "các khoản cho vay trên bảng cân đối (đối chiếu nos445)"),
        ("da_thuc_hien_danh_gia_lai", ["iss116", "iss117"], "du", "B", "lãi bán và đánh giá lại FVTPL"),
    ],
    "bds": [
        ("ton_kho_bds", ["noc19", "noc24"], "tong", "A", "dở dang + hàng hóa BĐS (v5.0 trần BĐS)"),
        ("nguoi_mua_tra_truoc", ["bsa58", "bsa170"], "tong", "A", "người mua trả trước (v5.0 trần BĐS)"),
        ("no_den_han", ["noc66", "noc67"], "tong", "A", "vay ngắn hạn + vay dài hạn đến hạn (thuyết minh, v5.0 trần BĐS)"),
        ("trai_phieu", ["noc96"], "mot", "B", "trái phiếu phát hành (thuyết minh)"),
        ("dt_chua_thuc_hien", ["bsa167", "bsa76"], "tong", "B", "doanh thu chưa thực hiện"),
        ("cfo_tho", ["cfa18"], "mot", "B", "dòng tiền kinh doanh (số thô)"),
    ],
    "thuong": [
        ("ton_kho", ["bsa16"], "mot", "B", "hàng tồn kho"),
        ("phai_thu", ["bsa9"], "mot", "B", "phải thu khách hàng"),
        ("cfo_tho", ["cfa18"], "mot", "B", "dòng tiền kinh doanh (số thô)"),
        ("thuyet_minh_no_vay", ["noc65", "noc93"], "tong", "B", "thuyết minh nợ vay"),
    ],
}

# Chỉ số pipeline đọc từ bảng chỉ số VCI (statistics-financial), theo nhóm: (tên, khóa ratios, bậc)
CHI_SO = {
    "ngan_hang": [("npl", "npl_pct", "A"), ("roe", "roe", "A"),
                  ("bao_phu_no_xau", "llr_pct", "B"), ("nim", "nim_pct", "B"), ("casa", "casa_pct", "B"),
                  ("cir", "cir_pct", "B")],
    "ctck": [("roe", "roe", "A")],
    "bds": [("roe", "roe", "A")],
    "thuong": [("roe", "roe", "A")],
}


def _gop(bs, fields, cach, p):
    vs = [bs.get(f, p) for f in fields]
    if cach == "du":
        return None if any(v is None for v in vs) else vs
    if all(v is None for v in vs):
        return None
    return vs


# Trường không thể bằng 0 khi doanh nghiệp đang hoạt động: số 0 ở đây là lỗi nguồn (INVALID), không phải số thật.
KHONG_THE_BANG_0 = {"cho_vay_kh", "tien_gui_kh", "von_chu", "no_nhom_1_5", "thu_chi_lai"}
CO_THE_BANG_0 = "ZERO"
KHONG_AP_DUNG = "KHONG_AP_DUNG"  # có số nhưng chỉ tiêu không có nghĩa (P/E âm, LNST năm trước âm): không phải thiếu  # số 0 thật (không có trái phiếu, không có tồn kho...): là dữ liệu, không phải thiếu


def _khong_no_vay(bs, p) -> bool:
    """Bảng cân đối ghi vay ngắn hạn và dài hạn đều bằng 0: không có thuyết minh nợ vay là đúng, không phải thiếu."""
    a, b = bs.get("bsa56", p), bs.get("bsa71", p)
    return (a is not None or b is not None) and not (a or 0) and not (b or 0)


def do_raw(bs, p: str, fields, cach, ten: str = "") -> dict:
    """Trạng thái kỳ p và số quý có số trong 8/20 quý gần nhất."""
    from dau_hieu.du_lieu import lui
    v = _gop(bs, fields, cach, p)
    ly = None
    if v is None:
        tt = "MISSING"
        if any(f in bs.NO_VAY_NOTE for f in fields) and _khong_no_vay(bs, p):
            tt, ly = "ZERO", "bảng cân đối không có nợ vay"
    elif not any(x for x in v if x is not None):
        tt = "INVALID" if ten in KHONG_THE_BANG_0 else "ZERO"
        ly = "nguồn ghi 0 cho trường không thể bằng 0" if tt == "INVALID" else None
    else:
        tt = "VALID"
    co = [_gop(bs, fields, cach, lui(p, i)) is not None for i in range(QUY_5_NAM)]
    return {"trang_thai": tt, "ky": p, "co_8q": sum(co[:8]), "co_20q": sum(co), "nguon": "VCI financial-statement",
            "truong": fields, **({"ly_do": ly} if ly else {})}


def _car_mot_nguon(v) -> str:
    """Trạng thái CAR của một nguồn: không có số -> MISSING; 0 hoặc âm -> INVALID (CAR không thể bằng 0 khi
    ngân hàng đang hoạt động, số 0 là lỗi nguồn, không phải dữ liệu); dương -> VALID."""
    v = _n(v)
    return "MISSING" if v is None else "INVALID" if v <= 0 else "VALID"


def do_car(r: dict, bs, p: str | None, stale_bctc: bool) -> dict:
    """CAR gộp hai nguồn thành MỘT chỉ tiêu (không tính thiếu hai lần):
    - có ít nhất một nguồn hợp lệ -> VALID, ghi nguồn nào cung cấp;
    - không nguồn nào hợp lệ, có nguồn trả 0/âm -> INVALID;
    - cả hai không có -> MISSING.
    Số thuyết minh lấy ở kỳ BCTC mới nhất; nếu BCTC cũ (STALE) mà chỉ thuyết minh có CAR thì CAR là STALE."""
    gia_tri = {"chi_so_vci": _n(r.get("car_pct")),
               "thuyet_minh": _n(bs.get("nob151", p)) if bs is not None and p else None}
    tt_nguon = {k: _car_mot_nguon(v) for k, v in gia_tri.items()}
    hop_le = [k for k, _ in CAR_NGUON if tt_nguon[k] == "VALID"]
    if hop_le:
        tt = "VALID"
        if hop_le == ["thuyet_minh"] and stale_bctc:
            tt = "STALE"
        ly = None
    elif "INVALID" in tt_nguon.values():
        tt, ly = "INVALID", "nguồn ghi 0 hoặc âm cho CAR (không thể bằng 0)"
    else:
        tt, ly = "MISSING", "cả bảng chỉ số VCI và thuyết minh đều không có CAR"
    mo_ta = dict(CAR_NGUON)
    return {"trang_thai": tt, "gia_tri": gia_tri[hop_le[0]] if hop_le else None,
            "nguon": mo_ta[hop_le[0]] if hop_le else None, "nguon_hop_le": hop_le,
            "trang_thai_nguon": tt_nguon, "gia_tri_nguon": gia_tri, "ky": p,
            **({"ly_do": ly} if ly else {})}


def _tt(ok, missing_if_none=None, ly=None):
    return {"trang_thai": "VALID" if ok else "MISSING", **({"ly_do": ly} if ly else {})}


def danh_gia(d: dict, kq: dict, fa: dict | None, bs, today) -> dict:
    today = date.fromisoformat(str(today)[:10])
    kv = ky_ky_vong(today)
    nhom = nhom_do(d)
    fad = d.get("fa") or {}
    cs = fad.get("chi_so") or {}
    r = fad.get("ratios") or {}
    q0 = (fad.get("quarters") or [{}])[0] if fad.get("quarters") else {}
    cb = " | ".join(kq.get("canh_bao") or [])
    T: dict[str, dict] = {}

    def dat(ten, bac, tt, **kw):
        T[ten] = {"bac": bac, "trang_thai": tt, **kw}

    # --- chung: giá
    if not kq.get("gia_valid"):
        dat("gia", "A", "MISSING", nguon="VCI ohlcv")
    else:
        dat("gia", "A", "STALE" if kq.get("gia_cu") else "VALID", ngay=(d.get("price") or {}).get("date"),
            nguon="VCI ohlcv")
    ta = d.get("ta") or {}
    kl = ta.get("khoi_luong_dieu_chinh")
    dat("khoi_luong_dieu_chinh", "B", "VALID" if kl in ("chua_dieu_chinh",) and not ta.get("vsa_volume_unreliable")
        else "MISSING" if kl in (None, "chua_xac_nhan") else "INVALID", gia_tri=kl,
        ly_do=ta.get("khoi_luong_ghi_chu"))
    dat("ky_thuat", "B", "VALID" if kq.get("technical_valid") else "INVALID" if kq.get("gia_valid") else "MISSING")

    # --- chung: BCTC
    den = cs.get("den_ky")
    tre = tre_quy(den, kv)
    if den is None:
        dat("bctc_ky", "A", "MISSING", ky_vong=kv)
    else:
        dat("bctc_ky", "A", "VALID" if tre is not None and tre <= 0 else "STALE", ky=den, ky_vong=kv, tre_quy=tre,
            cong_bo=fad.get("cong_bo"), nguon="VCI financial-statement")
    hl = int(_n(fad.get("so_quy_hop_le")) or 0)
    dat("so_quy_ttm", "A", "VALID" if hl >= QUY_TTM else "MISSING", gia_tri=hl, can=QUY_TTM)
    dat("so_quy_5_nam", "B", "VALID" if hl >= QUY_5_NAM else "MISSING", gia_tri=hl, can=QUY_5_NAM,
        so_quy_nguon=fad.get("so_quy_nguon"), lien_tiep=fad.get("lien_tiep"))
    loai = fad.get("loai_so")
    dat("loai_so", "A", "VALID" if loai in ("rieng_quy", "luy_ke") else "MISSING", gia_tri=loai)
    stale_bctc = tre is not None and tre >= TRE_THIEU
    for ten, val in (("doanh_thu", q0.get("revenue")), ("lnst", q0.get("net_profit"))):
        dat(ten, "A", "STALE" if val is not None and stale_bctc else "VALID" if val is not None else "MISSING",
            ky=den)
    vc = _n(cs.get("vcsh") if cs.get("vcsh") is not None else q0.get("equity"))
    dat("vcsh", "A", "MISSING" if vc is None else "INVALID" if vc <= 0 or "tổng tài sản nhỏ hơn vốn chủ" in cb
        else "VALID", gia_tri=vc)
    # Định giá: thiếu lịch sử là thiếu dữ liệu; P/E hoặc P/B âm (đang lỗ, vốn âm) là có số nhưng không dùng được
    # để định giá -> KHONG_AP_DUNG, ghi riêng, không hạ mức tin cậy dữ liệu (luật kinh doanh xử lý ở chỗ khác).
    k_dg = "pb" if nhom in ("ngan_hang", "bds") else "pe"
    cur = _n(r.get(k_dg))
    n_ls = int(_n((d.get("valuation") or {}).get(k_dg + "_5y_n")) or 0)
    dat("dinh_gia", "A", "VALID" if kq.get("valuation_valid") else
        KHONG_AP_DUNG if cur is not None and cur <= 0 and n_ls >= 12 else "MISSING",
        chi_so=k_dg, gia_tri=cur, so_quy_lich_su=n_ls, nguon="VCI statistics-financial")
    dat("icb", "B", "VALID" if (d.get("icb") or {}).get("level1") else "MISSING")

    # --- chung: chỉ số pipeline dùng để chấm (ngoài ngân hàng)
    if nhom != "ngan_hang":
        if nhom == "thuong":
            bg = _n((cs.get("bien_gop_2q") or {}).get("doi_diem"))
            dat("bien_gop", "A", "VALID" if bg is not None else "MISSING")
        if nhom in ("thuong", "bds"):
            dat("cfo_ttm", "A" if nhom == "thuong" else "B", "VALID" if cs.get("cfo_ttm") is not None else "MISSING")
            dat("no_vay_vcsh", "A", "VALID" if cs.get("no_vay_vcsh") is not None else "MISSING",
                gia_tri=cs.get("no_vay_vcsh"))
        kc_tt = "tang_truong_ttm" in (kq.get("khong_cham") or [])
        prev = _n(cs.get("npat_ttm_prev"))
        # Agent 0 bỏ chấm tăng trưởng cả khi % không tính được vì LNST 4 quý trước không dương: số vẫn đủ.
        du_so = hl >= QUY_TTM and loai in ("rieng_quy", "luy_ke")
        dat("tang_truong_ttm", "A", "VALID" if not kc_tt and cs.get("npat_ttm_yoy_pct") is not None else
            KHONG_AP_DUNG if du_so and prev is not None and prev <= 0 else "MISSING",
            ly_do="LNST 4 quý trước không dương, % tăng trưởng không có nghĩa" if prev is not None and prev <= 0 else None)
    else:
        ny = [x for x in (cs.get("npat_yoy_q") or [])[:2] if x is not None]
        dat("tang_truong_2q", "A", "VALID" if len(ny) == 2 else "MISSING")

    for ten, k, bac in CHI_SO[nhom]:
        v = _n(r.get(k))
        tt = "MISSING" if v is None else "VALID"
        if ten == "roe" and v is not None and "roe: " in cb:
            tt = "INVALID"
        dat(ten, bac, tt, gia_tri=v, ky=r.get("period"), nguon="VCI statistics-financial")

    # --- số thô VCI theo nhóm
    if bs is None:
        for ten, fields, cach, bac, gc in RAW[nhom]:
            dat(ten, bac, "MISSING", ly_do="không lấy được số thô VCI", truong=fields, ghi_chu=gc)
    else:
        p = bs.ky_list[-1]
        for ten, fields, cach, bac, gc in RAW[nhom]:
            x = do_raw(bs, p, fields, cach, ten)
            if x["trang_thai"] in ("VALID", "ZERO") and stale_bctc:
                x["trang_thai"] = "STALE"
            dat(ten, bac, x.pop("trang_thai"), ghi_chu=gc, **x)

    # --- CAR ngân hàng: một chỉ tiêu logic gộp hai nguồn, bậc B (Anh chốt 12-12, phương án 1 có điều kiện)
    canh_bao: list[str] = []
    an_toan_von = None
    if nhom == "ngan_hang":
        x = do_car(r, bs, bs.ky_list[-1] if bs is not None else None, stale_bctc)
        dat("car", "B", x.pop("trang_thai"), **x)
        if T["car"]["trang_thai"] == "VALID":
            an_toan_von = {"trang_thai": "co_so_lieu", "car": T["car"]["gia_tri"], "nguon": T["car"]["nguon"]}
        else:
            # Không có CAR dùng được: cảnh báo riêng, và cấm suy diễn ngân hàng có an toàn vốn tốt.
            canh_bao.append(CANH_BAO_THIEU_CAR)
            an_toan_von = {"trang_thai": "chua_xac_minh", "car": None, "duoc_suy_dien_tot": False,
                           "ly_do": T["car"].get("ly_do")}

    m = muc_tin_cay(T, kq)
    return {"phien_ban": PHIEN_BAN, "nhom_do": nhom, "ky_ky_vong": kv, "truong": T, **m,
            "tran_de_xuat": TRAN_DE_XUAT[m["muc"]], "canh_bao": canh_bao, "an_toan_von": an_toan_von,
            "fa_khong_cham": (fa or {}).get("khong_cham"), "fa_diem": (fa or {}).get("diem_bctc"),
            "data_quality": kq.get("data_quality")}


def muc_tin_cay(T: dict, kq: dict) -> dict:
    """Mức ĐỀ XUẤT theo luật (chờ Anh duyệt):
    Không đủ: Agent 0 'Không đạt'.
    Thấp: ít nhất 1 trường bậc A thiếu (MISSING), sai (INVALID) hoặc cũ (STALE). Số 0 thật (ZERO) tính là có.
    Trung bình: đủ bậc A, thiếu ít nhất 1 trường bậc B.
    Cao: đủ cả A và B.
    CAR ngân hàng là MỘT trường bậc B gộp hai nguồn (do_car): thiếu CAR không đưa mã xuống Thấp, nhưng luôn
    kèm cảnh báo an toàn vốn ở danh_gia()["canh_bao"].
    Kèm tỷ lệ đầy đủ A, B (chỉ để báo cáo, KHÔNG dùng làm điểm)."""
    a = {k: v for k, v in T.items() if v["bac"] == "A"}
    b = {k: v for k, v in T.items() if v["bac"] == "B"}
    co = ("VALID", CO_THE_BANG_0, KHONG_AP_DUNG)  # số 0 thật, chỉ tiêu không có nghĩa: vẫn là có dữ liệu
    thieu_a = sorted(k for k, v in a.items() if v["trang_thai"] not in co)
    thieu_b = sorted(k for k, v in b.items() if v["trang_thai"] not in co)
    if kq.get("data_quality") == "Không đạt":
        muc, ly = "Không đủ", ["Agent 0 Không đạt: " + "; ".join(kq.get("loi_du_lieu") or [])]
    elif thieu_a:
        muc, ly = "Thấp", ["thiếu/không dùng được trường trọng yếu: " + ", ".join(thieu_a)]
    elif thieu_b:
        muc, ly = "Trung bình", ["thiếu trường bổ trợ: " + ", ".join(thieu_b)]
    else:
        muc, ly = "Cao", []
    pct = lambda d_, t: round(100 * sum(v["trang_thai"] in co for v in d_.values()) / len(d_), 1) if d_ else None
    return {"muc": muc, "ly_do": ly, "thieu_a": thieu_a, "thieu_b": thieu_b,
            "day_du_a_pct": pct(a, "A"), "day_du_b_pct": pct(b, "B")}
