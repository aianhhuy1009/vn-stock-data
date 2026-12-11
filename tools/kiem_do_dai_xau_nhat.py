"""Kiểm độ dài báo cáo Telegram trường hợp xấu nhất (không gọi mạng, không gửi Telegram)."""
import os, sys, re
os.environ.setdefault("VI_MO", "off")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot, agents.rules as R, vi_mo
from dau_hieu import hien_thi as DH

W = lambda t: len(t.split())
CTCK_GC = "Công ty chứng khoán: bản vá chuyển tiếp"
DAI = os.environ.get("DAI") == "1"

def lam_p(them_cuoi=0, so_co=3, dai_than=True, tin=False, canh_bao=True):
    qd = {"ngan_han": {"hanh_dong": "ĐỨNG NGOÀI", "ty_trong": "0%"},
          "trung_dai_han": {"hanh_dong": "CHƯA PHÙ HỢP", "ghi_chu": [CTCK_GC],
                            "dieu_kien_thoat": [{"dieu_kien": "Điểm FA dưới 6", "da_xay_ra": True, "so_lieu": "FA 4/10"},
                                                {"dieu_kien": "Xuất hiện cờ đỏ nặng", "da_xay_ra": True}]},
          "nguoi_dang_giu": "Nếu đang nắm giữ: quản trị theo giá vốn và kế hoạch cắt lỗ riêng. Mốc kỹ thuật 123.450 (dưới hỗ trợ gần nhất 125.600) chỉ để tham khảo, không phải lệnh cắt lỗ."}
    if tin:
        qd["vi_mo_kiem_tra"] = {"rui_ro_dn_nang": ["Kiểm toán ngoại trừ", "Vi phạm pháp lý", "Cảnh báo/kiểm soát"]}
    co = ["quý gần nhất lỗ", "LNST giảm trên 30% YoY 2 quý liền (-1.234%, -987%)", "nợ vay tăng trên 50% trong 4 quý",
          "LNST tăng trên 100% khi doanh thu không tăng tương ứng", "vốn chủ sở hữu âm"][:so_co]
    fa = {"diem_bctc": 4, "dinh_gia": "Đắt", "diem_tam": True, "no_vay_vcsh": 12.34, "co_do": co,
          "tieu_chi_bi_tru": ["Tăng trưởng LNST 4 quý (TTM) -1.234,5% so với cùng kỳ, thấp hơn ngưỡng 0%"]}
    ta = {"vung_cho": 125.6, "moc_ky_thuat": 123.45, "xu_huong": "Giảm"}
    mac = {"bien_so_nganh": ["thanh khoản thị trường", "dư nợ cho vay ký quỹ", "diễn biến VN-Index (tự doanh)"]}
    vs = ("• <b>Vì sao:</b> Ngắn hạn đứng ngoài vì xu hướng giảm và dòng tiền ra; trung-dài hạn chưa phù hợp vì "
          "phân tích cơ bản (FA) 4 điểm, có cờ đỏ nặng: quý gần nhất lỗ, lợi nhuận sau thuế giảm mạnh hai quý liền, "
          "nợ vay tăng mạnh trong bốn quý, vốn chủ sở hữu âm, cần chờ báo cáo tài chính quý tới.")
    than = [f"📊 <b>ABCDE</b> <i>(Dịch vụ tài chính)</i> · Giá 123.450",
            "⚡ <b>NGẮN HẠN: ĐỨNG NGOÀI (0%)</b>", "🏛 <b>TRUNG-DÀI HẠN: CHƯA PHÙ HỢP</b>", vs, "━━━━━━━━━━━━━━━",
            "1⃣ <b>CƠ BẢN (4/10 · Đắt · lợi nhuận Yếu)</b>",
            "• <i>Cờ đỏ nặng:</i> x",
            "• Tăng trưởng lợi nhuận sau thuế 4 quý gần nhất giảm 1.234,5% so với cùng kỳ; doanh thu môi giới giảm 45,6%, "
            "lãi cho vay ký quỹ giảm 23,4%, tự doanh lỗ 1.234 tỷ đồng do cổ phiếu niêm yết giảm giá mạnh trong quý.",
            "• ROE 4 quý -12,34%, thấp hơn ngưỡng 15%; vốn chủ sở hữu giảm từ 12.345 tỷ xuống 9.876 tỷ đồng.",
            "2⃣ <b>VĨ MÔ & NGÀNH (ngắn hạn bất lợi · trung-dài hạn bất lợi · ảnh hưởng lớn · tin cậy trung bình)</b>",
            "• Lãi suất liên ngân hàng qua đêm tăng lên 6,78% (ngày 10/12) và thanh khoản thị trường giảm 34,5% so với "
            "tháng trước làm giảm doanh thu môi giới, lãi cho vay ký quỹ của công ty chứng khoán trong ngắn hạn.",
            "• Tỷ giá trung tâm 26.789 đồng/USD, tăng 4,5% từ đầu năm; khối ngoại bán ròng 12.345 tỷ đồng trong tháng 11.",
            "3⃣ <b>KỸ THUẬT (Giảm, dòng tiền Ra)</b>",
            "• Giá thủng hỗ trợ 125.600 với khối lượng 2,3 lần trung bình 20 phiên; RSI 23,4, chưa có dấu hiệu tạo đáy.",
            "• Mẫu phân tích giá và khối lượng (VSA) gần nhất: Sign of Weakness, phiên 2026-12-10, đóng cửa 123.450, KL 2.3 lần TB20.",
            "• ⏸ x",
            "🚪 x"]
    if not dai_than:
        than = [l for l in than if not l.startswith(("• Tăng trưởng", "• ROE", "• Tỷ giá", "• Giá thủng"))]
    kq = {"data_quality": "Cảnh báo" if canh_bao else "Tốt",
          "canh_bao": ["bctc.quy_thieu: Báo cáo tài chính thiếu 2 quý trong 8 quý gần nhất (2025Q1, 2025Q2), số TTM có thể lệch"],
          "moc_du_lieu": {"bctc_ky": "2026Q3", "bctc_cong_bo": "2026-10-20", "phien_gia": "2026-12-11", "phien_dang_giao_dich": True}}
    return {"qd": qd, "cio": {"ok": True, "text": "\n".join(than)}, "fa": fa, "ta": ta, "macro": mac, "chk": None, "kq": kq,
            "dh": None, "vi_mo": None}, them_cuoi

DONG_DH = ("🔎 <i>Dấu hiệu báo cáo tài chính quý 3/2026 (thử nghiệm, không tính vào điểm): phải thu tăng nhanh hơn doanh thu "
           "trong 4 quý; chi phí lãi vay tăng mạnh so với nợ vay bình quân; tài sản tài chính ghi nhận theo giá trị hợp lý tăng đột biến; "
           "thêm 2 dấu hiệu trên webapp.</i>")
DONG_VM = ("🌐 <i>Vĩ mô chính thức: tỷ giá trung tâm 25.689 đồng/USD (Ngân hàng Nhà nước, áp dụng 11/12); Chỉ số giá tiêu dùng (lạm phát) "
           "(CPI) 11/2026 +3,14% so với cùng kỳ (Cục Thống kê, công bố 03/12); lãi suất tái cấp vốn 4,5% (từ 19/06/2023); "
           "lãi suất liên ngân hàng qua đêm 4,08% (ngày 08/12)</i>")

def chay(them_cuoi=0, so_co=3, dai_than=True, in_ra=False, tin=False, canh_bao=True, dh=True, vm=True, phu=True):
    p, _ = lam_p(them_cuoi, so_co, dai_than, tin, canh_bao)
    o_dh, o_vm, o_dc = DH.dong_telegram, vi_mo.dong_telegram, R.dong_cuoi
    DH.dong_telegram = lambda tt: DONG_DH if dh else None
    vi_mo.dong_telegram = lambda b: DONG_VM if vm else None
    R.dong_cuoi = lambda qd, kq=None: o_dc(qd, kq)[:-1] + (["➕ " + "x " * them_cuoi] if them_cuoi else []) + [R.MIEN_TRU]
    try:
        t = bot.bao_cao("ABCDE", p)
    finally:
        DH.dong_telegram, vi_mo.dong_telegram, R.dong_cuoi = o_dh, o_vm, o_dc
    if phu:  # Anh 11/12: dòng ⚙️ agent lỗi và ⏱ thời gian tính trong 360 từ, ưu tiên thấp nhất
        t = bot.them_dong_phu(t, [("Vĩ mô", "timeout"), ("Kỹ thuật", "timeout")], "20.7s")
    L = t.splitlines()
    i2 = next((i for i, l in enumerate(L) if "2⃣" in l), None)
    kiem = {
        "Vì sao": any("Vì sao" in l for l in L),
        "Cờ đỏ đủ mọi cờ": any("quý gần nhất lỗ" in l and ("giảm trên 30%" in l or so_co < 2) and ("nợ vay tăng trên 50%" in l or so_co < 3)
                              and ("vốn chủ sở hữu âm" in l or so_co < 5) and ("Vi phạm pháp lý" in l or not tin) and not l.endswith("…") for l in L)
                           if so_co or tin else True,
        "nợ vay/vốn chủ": any("12,34 lần (ngưỡng 1,5 đang N/A)" in l for l in L),
        "mục 2 có gạch": i2 is not None and i2 + 1 < len(L) and L[i2 + 1].lstrip().startswith("•"),
        "mục 3": any("3⃣" in l for l in L),
        "⏸ đủ câu": any("⏸" in l and not l.endswith("…") for l in L),
        "🚪": any(l.startswith("🚪") for l in L),
        "dòng cuối bắt buộc đủ": all(any(l.startswith(k) and not l.startswith("⚙️ Thiếu") for l in L) for k in (("⚙️",) if canh_bao else ()) + ("🏗", "🗓", "<i>Tham")),
        "cả tin ≤ giới hạn": W(t) <= bot.MAX_WORDS,
        "👤 còn": any(l.startswith("👤") for l in L),
        "⚙️ agent lỗi còn": any(l.startswith("⚙️ Thiếu") for l in L) or not phu, "⏱ còn": any(l.startswith("⏱") for l in L) or not phu,
        "🔎 còn": any(l.startswith("🔎") for l in L) or not dh, "🌐 còn": any(l.startswith("🌐") for l in L),
    }
    cuoi = sum(W(l) for l in L if l.startswith(("⚙️", "👤", "🏗", "🗓", "🔎", "🌐", "➕", "<i>Tham", "⏱")))
    if in_ra:
        print(t)
    return W(t), cuoi, kiem

if __name__ == "__main__":
    ca = {"A. Giống báo cáo thật dài nhất (không 🔎, không ⚙️ dữ liệu, 1 cờ)": dict(so_co=1, canh_bao=False, dh=False),
          "B. 3 cờ đỏ + ⚙️ dữ liệu + 🔎 + 🌐": dict(so_co=3),
          "C. 8 cờ đỏ (5 cờ BCTC + 3 tin đã xác minh) + ⚙️ + 🔎 + 🌐": dict(so_co=5, tin=True)}
    for ten, kw in ca.items():
        n, cuoi, k = chay(in_ra=os.environ.get("IN") == ten[0], **kw)
        mat = [a for a, b in k.items() if not b]
        diem_gay = None
        for x in range(0, 400, 1):
            _, c2, k2 = chay(them_cuoi=x, **kw)
            m2 = [a for a, b in k2.items() if not b and "còn" not in a]
            if m2:
                diem_gay = (x, m2); break
        print(f"{ten}\n   tổng {n} từ, dòng cuối {cuoi}; mất: {', '.join(mat) or 'không'}; "
              f"dư trước khi mất phần cốt lõi: {diem_gay[0]} từ (mất đầu tiên: {diem_gay[1][0]})")
