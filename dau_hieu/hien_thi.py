"""Đưa kết quả dấu hiệu báo trước vào báo cáo bot Telegram và webapp (Anh duyệt 09/12, sau nghiệm thu giai đoạn 1).

Quy tắc:
- Chỉ hiển thị. Không đổi điểm FA, nhãn khuyến nghị, không gửi cho agent AI (0 token).
- Luôn ghi "thử nghiệm, chưa kiểm chứng".
- Telegram: một dòng 🔎 bằng lời thường, không ghi mã dấu hiệu (không "B7(a)"); chỉ Signal và Watch có trọng yếu
  từ Vừa (trọng yếu Nhỏ chỉ lưu Watch trên webapp, thiết kế v9 mục 5).
- Webapp: đủ từng dấu hiệu kèm mã, lý do, mục theo dõi riêng, và bảng thuật ngữ (mã là gì, cách tính).
"""
from __future__ import annotations

import html
import re

from . import PHIEN_BAN_CONG_THUC

NHAN = "thử nghiệm, chưa kiểm chứng"
TEN_NHOM = {"san_xuat": "Sản xuất", "bat_dong_san": "Bất động sản", "dich_vu": "Dịch vụ, CNTT",
            "ngan_hang": "Ngân hàng", "chung_khoan": "Công ty chứng khoán", "bao_hiem": "Bảo hiểm"}

# Cụm từ ngắn cho Telegram (lời thường, không mã)
TEN_NGAN = {
    "A1-SX": "khách trả trước tăng mạnh", "A1-BĐS": "người mua trả trước tăng mạnh",
    "A2": "tồn kho dự án tăng mạnh, có thể sắp ra hàng", "A3": "dự án xây dựng chuyển thành tài sản",
    "A4": "đang đầu tư mở rộng lớn", "A5": "đã thu tiền nhưng chưa ghi doanh thu tăng mạnh",
    "A6": "hợp đồng đang làm chưa nghiệm thu tăng", "B1": "vay ngắn hạn lớn hơn tiền, dòng tiền kinh doanh âm",
    "B2": "phải thu tăng nhanh hơn doanh thu", "B3a": "ứng trước nhà cung cấp tăng mạnh",
    "B3b": "phải thu khác tăng mạnh", "B3d": "khoản cho vay tăng mạnh", "B4": "tồn kho phình mà bán chậm",
    "B5": "lợi nhuận dựa nhiều vào thu nhập ngoài kinh doanh chính", "B6": "lãi nhưng không ra tiền nhiều quý",
    "C1": "lãi dự thu tăng, thu tiền lãi chậm", "C2": "nợ nhóm 2 tăng", "C3": "lãi dựa nhiều vào thu nợ đã xóa",
    "C4": "tiền gửi không kỳ hạn giảm, chi phí vốn có thể tăng",
}
THU_TU = {"Signal": 0, "Watch": 1}


def vn(s) -> str:
    """Số kiểu Anh (1,234.5) sang kiểu Việt (1.234,5) trong câu."""
    return re.sub(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+",
                  lambda m: m.group(0).replace(",", "X").replace(".", ",").replace("X", "."), str(s))


def _so(x, nd=2) -> str:
    return vn(f"{x:,.{nd}f}") if isinstance(x, (int, float)) else "—"


def _ky_viet(p: str | None) -> str:
    return f"Q{p[-1]}/{p[:4]}" if p and len(p) == 6 else (p or "")


# ---------------------------------------------------------------- thuật ngữ (webapp)
def tu_dien(cfg: dict) -> dict:
    """Mã -> (là gì, cách tính). Ngưỡng đọc từ config/nguong_thu_nghiem.json, không viết cứng."""
    c = cfg
    g = lambda k, f: f"{c[k][f]:g}"  # noqa: E731
    b7, td = c["B7"], c["chi_bao_theo_doi_rieng"]
    return {
        "A1-SX": ("Người mua trả trước tăng mạnh: khách đặt tiền trước nhiều hơn, có thể là đơn hàng tăng.",
                  f"Số dư người mua trả tiền trước cuối quý so cùng kỳ năm trước tăng từ {g('A1_SX', 'tra_truoc_tang_tu_pct')}% "
                  "và tỷ lệ trên doanh thu quý cao hơn cùng kỳ."),
        "A1-BĐS": ("Người mua nhà trả trước tăng mạnh: dấu hiệu bán hàng dự án tốt, doanh thu có thể ghi nhận sau.",
                   f"Trả trước ngắn + dài hạn tăng từ {g('A1_BDS', 'tra_truoc_tang_tu_pct')}% so cùng kỳ và bằng từ "
                   f"{g('A1_BDS', 'tra_truoc_tu_pct_doanh_thu_4q')}% doanh thu 4 quý."),
        "A2": ("Dự án bất động sản có thể sắp ra hàng.",
               f"Tồn kho bất động sản (chi phí dở dang + hàng hóa bất động sản) tăng từ {g('A2', 'do_dang_tang_tu_pct')}% "
               "so cùng kỳ, đồng thời người mua trả trước cũng tăng."),
        "A3": ("Công trình xây dựng dở dang đã chuyển thành tài sản cố định: dự án có thể đã chạy.",
               f"Xây dựng cơ bản dở dang giảm từ {g('A3', 'xdcb_giam_tu_pct')}% trong {c['A3']['cua_so_quy']} quý, và nguyên giá "
               f"tài sản cố định tăng bằng từ {g('A3', 'nguyen_gia_tang_toi_thieu_pct_phan_giam')}% phần giảm đó."),
        "A4": ("Doanh nghiệp đang đầu tư mở rộng lớn.",
               f"Tiền chi mua tài sản 4 quý gấp từ {g('A4', 'capex_chia_khau_hao_tu')} lần khấu hao, hoặc xây dựng dở dang "
               f"bằng từ {g('A4', 'xdcb_tu_pct_tong_tai_san')}% tổng tài sản."),
        "A5": ("Đã thu tiền khách nhưng chưa ghi doanh thu: doanh thu tương lai có thể tăng.",
               f"Doanh thu chưa thực hiện tăng từ {g('A5', 'dt_chua_thuc_hien_tang_tu_pct')}% so cùng kỳ và bằng từ "
               f"{g('A5', 'tu_pct_doanh_thu_4q')}% doanh thu 4 quý."),
        "A6": ("Hợp đồng đang làm chưa nghiệm thu (CNTT, xây lắp) tăng.",
               f"Chi phí sản xuất dở dang tăng từ {g('A6', 'do_dang_tang_tu_pct')}% so cùng kỳ và bằng từ "
               f"{g('A6', 'tu_pct_doanh_thu_4q')}% doanh thu 4 quý."),
        "B1": ("Vay ngắn hạn lớn so với tiền trong khi kinh doanh không tạo ra tiền: áp lực trả nợ gần.",
               f"Vay ngắn hạn (gồm vay dài hạn đến hạn) gấp từ {g('B1', 'vay_nh_chia_tien_tu')} lần tiền + đầu tư ngắn hạn, "
               "và dòng tiền kinh doanh 4 quý âm."),
        "B2": ("Phải thu khách hàng tăng nhanh hơn doanh thu: bán chịu nhiều hơn, rủi ro khó thu tiền.",
               f"Tăng trưởng phải thu cao hơn tăng trưởng doanh thu 4 quý từ {g('B2', 'chenh_tang_truong_tu_diem')} điểm % "
               f"và số ngày thu tiền tăng từ {g('B2', 'dso_tang_tu_ngay')} ngày."),
        "B3a": ("Ứng trước nhà cung cấp tăng bất thường: tiền đi ra ngoài hoạt động, cần xem đối tượng nhận.",
                f"Trả trước người bán tăng từ {g('B3a', 'tang_tu_pct')}% so cùng kỳ và bằng từ {g('B3a', 'tu_pct_von_chu')}% vốn chủ."),
        "B3b": ("Phải thu khác tăng mạnh.",
                f"Phải thu khác ngắn + dài hạn tăng từ {g('B3b', 'tang_tu_pct')}% so cùng kỳ và bằng từ {g('B3b', 'tu_pct_von_chu')}% vốn chủ."),
        "B3d": ("Khoản cho vay tăng; dữ liệu chưa phân biệt được cho vay mới với phân loại lại.",
                f"Phải thu về cho vay ngắn + dài hạn tăng từ {g('B3d', 'tang_tu_pct')}% so cùng kỳ và phần tăng thêm bằng từ "
                f"{g('B3d', 'tu_pct_von_chu')}% vốn chủ."),
        "B4": ("Tồn kho phình mà không bán được.",
               f"Sản xuất: thành phẩm tăng nhanh hơn doanh thu 4 quý từ {g('B4_SX', 'chenh_thanh_pham_doanh_thu_tu_diem')} điểm %. "
               f"Bất động sản: tồn kho tăng từ {g('B4_BDS', 'do_dang_tang_tu_pct')}% trong khi người mua trả trước giảm."),
        "B5": ("Lợi nhuận dựa nhiều vào thu nhập ngoài kinh doanh chính (cổ tức, tỷ giá, thanh lý đầu tư, doanh thu tài chính khác, liên doanh, thu nhập khác), không đều.",
               f"Các khoản này cộng 4 quý bằng từ {g('B5', 'tu_pct_ln_truoc_thue')}% lợi nhuận trước thuế 4 quý."),
        "B6": ("Có lãi nhưng không thu được tiền trong nhiều quý.",
               f"Dòng tiền kinh doanh 8 quý dưới {g('B6', 'cfo_chia_ln_8q_duoi_pct')}% lợi nhuận sau thuế 8 quý "
               "(bất động sản: chỉ khi dòng tiền kinh doanh 8 quý âm)."),
        "B7(a)": ("Khả năng trả lãi: lợi nhuận từ kinh doanh có đủ trả tiền lãi vay không.",
                  f"EBITDA 4 quý chia chi phí lãi vay 4 quý. Dưới {b7['ebitda_lai_vay_duoi']:g} lần thì bật; dưới "
                  f"{c['trong_yeu']['ebitda_lai_vay_lan']['rui_ro_lon_duoi']:g} lần là mức Lớn, còn lại mức Vừa. "
                  "EBITDA âm khi đang có lãi vay cũng bật."),
        "B7(b)": ("Đòn bẩy nợ ròng: nợ thực sự phải trả có nặng so với sức tạo tiền không.",
                  f"Nợ vay ròng (vay ngắn + dài hạn, đã gồm trái phiếu, trừ tiền và đầu tư ngắn hạn) chia EBITDA 4 quý. "
                  f"Chỉ xét khi nợ vay ròng và EBITDA đều dương. Trên {b7['no_rong_ebitda_theo_doi_tren']:g} lần mức Vừa, "
                  f"trên {b7['no_rong_ebitda_nghiem_trong_tren']:g} lần mức Lớn. EBITDA không dương thì ghi Chưa kết luận."),
        "B8": ("Khoản mục lớn đổi mạnh trong một quý: chỉ ghi chú để đọc thuyết minh, không phải dấu hiệu.",
               "Khoản mục chính đổi từ 40% trong 1 quý và phần đổi bằng từ 2% tổng tài sản."),
        "C1": ("Ngân hàng ghi lãi nhưng chưa thu được tiền.",
               f"Lãi dự thu / dư nợ bình quân tăng từ {g('C1', 'lai_du_thu_tren_du_no_tang_tu_diem')} điểm % so cùng kỳ và tiền "
               f"lãi thực thu 4 quý dưới {g('C1', 'thuc_thu_chia_ghi_so_duoi_pct')}% thu nhập lãi ghi sổ."),
        "C2": ("Nợ nhóm 2 (nợ cần chú ý) tăng: có thể thành nợ xấu sau này.",
               f"Tỷ lệ nợ nhóm 2 / tổng dư nợ tăng từ {g('C2', 'ty_le_nhom2_tang_tu_diem')} điểm % so cùng kỳ."),
        "C3": ("Lãi nhờ thu hồi nợ đã xử lý: khoản này không đều.",
               f"Tiền thu nợ đã xử lý 4 quý bằng từ {g('C3', 'thu_no_xu_ly_tu_pct_ln_truoc_thue')}% lợi nhuận trước thuế 4 quý."),
        "C4": ("Tiền gửi không kỳ hạn (CASA) giảm: chi phí vốn có thể tăng.",
               f"Tỷ lệ tiền gửi không kỳ hạn / tổng tiền gửi giảm từ {g('C4', 'casa_giam_tu_diem')} điểm % so cùng kỳ."),
        "Theo dõi riêng": ("Chỉ báo hiển thị kèm, không bật dấu hiệu nào.",
                           f"Trái phiếu tăng (biến động cơ cấu huy động vốn): tăng từ {td['trai_phieu_tang']['tang_tu_pct']:g}% "
                           f"so cùng kỳ và bằng từ {td['trai_phieu_tang']['du_no_tu_pct_von_chu']:g}% vốn chủ. Vay ngắn hạn tăng "
                           f"(kỳ hạn và thanh khoản): tăng từ {td['vay_ngan_han_tang']['tang_tu_pct']:g}% và bằng từ "
                           f"{td['vay_ngan_han_tang']['du_no_tu_pct_von_chu']:g}% vốn chủ. Dòng tiền kinh doanh / nợ vay: mốc tham khảo "
                           f"{td['cfo_chia_no_vay']['duoi_pct']:g}%."),
        "Signal / Watch": ("Signal: đạt điều kiện, bất thường so với lịch sử riêng của mã và đủ trọng yếu. "
                           "Watch: đạt điều kiện nhưng còn thiếu điều kiện bản chất hoặc quy mô nhỏ, chỉ để theo dõi.",
                           "Bất thường: so với phân vị 90%/10% và 3 lần độ lệch trung vị của chính mã đó qua các quý trước. "
                           "Mọi ngưỡng là thử nghiệm, chưa kiểm chứng khả năng dự báo."),
    }


# ---------------------------------------------------------------- tóm tắt cho hợp đồng dữ liệu
def _muc(d):
    return d.get("trong_yeu")


def _mot(d: dict) -> list[dict]:
    """Một dấu hiệu -> một hay hai dòng hiển thị (B7 tách cờ a, b)."""
    if d["ma"] == "B7":
        out = []
        for k, ten in (("co_a", "Khả năng trả lãi"), ("co_b", "Đòn bẩy nợ ròng")):
            co = d.get(k) or {}
            if co.get("bat"):
                out.append({"ma": "B7(a)" if k == "co_a" else "B7(b)", "ten": ten, "trang_thai": d["trang_thai"],
                            "muc": co.get("muc"), "vi_sao": [vn(x) for x in co.get("nguyen_nhan") or []],
                            "pham_vi": d.get("pham_vi")})
        return out
    return [{"ma": d["ma"], "ten": d["ten"], "trang_thai": d["trang_thai"], "muc": _muc(d),
             "vi_sao": [vn(x) for x in d.get("vi_sao") or []], "pham_vi": d.get("pham_vi")}]


def tom_tat(kq: dict, cfg: dict, kiem_du_lieu: list | None = None) -> dict:
    """Bản gọn của kết quả dau_hieu.chay cho webapp và bot (không có số trung gian)."""
    bat, ghi_chu, theo_doi = [], [], []
    for d in kq["dau_hieu"]:
        if d.get("trang_thai") in THU_TU:
            bat += _mot(d)
        elif d.get("trang_thai") == "Chỉ ghi chú":
            ghi_chu.append({"ma": d["ma"], "ten": d["ten"], "vi_sao": [vn(x) for x in d.get("vi_sao") or []]})
        tdr = d.get("theo_doi_rieng") or {}
        for cb in tdr.get("canh_bao") or []:
            theo_doi.append(vn(cb))
        if tdr.get("duoi_moc") and tdr.get("cfo_chia_no_vay_pct") is not None:
            theo_doi.append(vn(f"Dòng tiền kinh doanh 4 quý bằng {tdr['cfo_chia_no_vay_pct']:.1f}% nợ vay "
                               f"(dưới mốc tham khảo {tdr['moc_tham_khao_pct']:g}%)"))
    bat.sort(key=lambda x: (THU_TU[x["trang_thai"]], 0 if x.get("muc") == "Lớn" else 1 if x.get("muc") == "Vừa" else 2))
    da_xet = [d["ma"] for d in kq["dau_hieu"]]
    td = tu_dien(cfg)
    ma_td = []
    for m in da_xet:
        ma_td += ["B7(a)", "B7(b)"] if m == "B7" else [m]
    ma_td = list(dict.fromkeys(ma_td))
    thuat_ngu = [{"ma": m, "la_gi": td[m][0], "cach_tinh": td[m][1]} for m in ma_td if m in td]
    thuat_ngu += [{"ma": m, "la_gi": td[m][0], "cach_tinh": td[m][1]} for m in ("Signal / Watch", "Theo dõi riêng")]
    lech = [k for k in (kiem_du_lieu or []) if k.get("ket_qua") == "lệch"]
    return {"nhan": NHAN, "ky": kq["ky"], "nhom_nganh": kq["nhom_nganh"], "ten_nhom": TEN_NHOM.get(kq["nhom_nganh"]),
            "ghi_chu_nhom": kq.get("ghi_chu_nhom"), "so_dau_hieu_da_xet": len(da_xet), "da_xet": da_xet,
            "bat": bat, "ghi_chu": ghi_chu, "theo_doi_rieng": theo_doi,
            "du_lieu_lech": [f"{k['ten']}: {vn(k.get('chi_tiet') or '')}" for k in lech],
            "thuat_ngu": thuat_ngu, "phien_ban_cong_thuc": kq.get("phien_ban_cong_thuc") or PHIEN_BAN_CONG_THUC,
            "phien_ban_cau_hinh": kq.get("phien_ban_cau_hinh"), "data_version": kq.get("data_version"),
            "khong_anh_huong": "Chỉ để theo dõi: không tính vào điểm FA, không đổi khuyến nghị."}


# ---------------------------------------------------------------- Telegram
def _cum_telegram(x: dict) -> str:
    if x["ma"] == "B7(a)":
        m = re.search(r"gấp (\d+(?:,\d+)?) lần lãi vay", " ".join(x["vi_sao"]))
        return f"khả năng trả lãi yếu (EBITDA chỉ gấp {m.group(1)} lần lãi vay)" if m else "khả năng trả lãi yếu"
    if x["ma"] == "B7(b)":
        m = re.search(r"gấp (\d+(?:,\d+)?) lần EBITDA", " ".join(x["vi_sao"]))
        return f"nợ vay ròng cao (gấp {m.group(1)} lần EBITDA)" if m else "nợ vay ròng cao so với EBITDA"
    return TEN_NGAN.get(x["ma"], x["ten"].lower())


def dong_telegram(tt: dict | None, toi_da: int = 3) -> str | None:
    """Một dòng 🔎, lời thường, không mã dấu hiệu. None khi không có gì đáng báo."""
    if not tt:
        return None
    hien = [x for x in tt.get("bat") or [] if x.get("muc") != "Nhỏ"]
    if not hien:
        return None
    cum = list(dict.fromkeys(_cum_telegram(x) for x in hien))
    them = len(cum) - toi_da
    txt = "; ".join(cum[:toi_da]) + (f"; thêm {them} dấu hiệu trên webapp" if them > 0 else "")
    return ("🔎 <i>Dấu hiệu BCTC " + html.escape(_ky_viet(tt.get("ky")), quote=False) + f" ({NHAN}, không tính vào điểm): "
            + html.escape(txt, quote=False) + ".</i>")
