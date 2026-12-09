"""Từ viết tắt, ký hiệu dùng trong báo cáo bot và webapp, kèm diễn giải cho người mới (Anh yêu cầu 09/12:
mọi thuật ngữ, ký hiệu mới phải có diễn giải).

tim(text) trả các mục có trong văn bản, theo thứ tự trong từ điển. Webapp hiện chúng ngay dưới từng tab.
Thêm ký hiệu mới vào báo cáo thì thêm vào VIET_TAT; test_web.py chặn từ viết tắt chưa có diễn giải.
"""
from __future__ import annotations

import re

# (ký hiệu, tên đầy đủ, ý nghĩa ngắn)
VIET_TAT = [
    ("BCTC", "Báo cáo tài chính", "bảng cân đối, kết quả kinh doanh, lưu chuyển tiền tệ và thuyết minh doanh nghiệp công bố mỗi quý."),
    ("FA", "Phân tích cơ bản", "đánh giá doanh nghiệp qua số liệu tài chính, định giá, ngành."),
    ("TA", "Phân tích kỹ thuật", "đánh giá qua giá và khối lượng giao dịch."),
    ("CIO", "Giám đốc đầu tư (agent tổng hợp)", "bước AI tổng hợp kết quả các phần thành báo cáo cuối."),
    ("LNST", "Lợi nhuận sau thuế", "lãi còn lại sau khi trừ mọi chi phí và thuế."),
    ("LNTT", "Lợi nhuận trước thuế", "lãi trước khi trừ thuế thu nhập doanh nghiệp."),
    ("CFO", "Dòng tiền từ hoạt động kinh doanh", "tiền thực thu trừ tiền thực chi của hoạt động kinh doanh chính trong kỳ."),
    ("CFO/LNST", "Dòng tiền kinh doanh chia lợi nhuận sau thuế", "gần 1 hoặc cao hơn là lãi ra tiền thật; thấp hoặc âm là lãi chủ yếu trên giấy."),
    ("EBIT", "Lợi nhuận trước lãi vay và thuế", "ở đây lấy từ hoạt động cốt lõi: lợi nhuận gộp trừ chi phí bán hàng và quản lý."),
    ("EBITDA", "Lợi nhuận trước lãi vay, thuế và khấu hao", "EBIT cộng khấu hao: ước lượng tiền kinh doanh tạo ra để trả lãi và nợ."),
    ("YoY", "So với cùng kỳ năm trước", "ví dụ quý 3 năm nay so với quý 3 năm trước."),
    ("QoQ", "So với quý liền trước", ""),
    ("TTM", "Cộng 4 quý gần nhất", "trailing twelve months, thay cho số cả năm khi năm chưa kết thúc."),
    ("CAGR", "Tăng trưởng kép bình quân mỗi năm", "tốc độ tăng đều mỗi năm để đi từ số đầu đến số cuối."),
    ("P/E", "Giá chia lợi nhuận mỗi cổ phiếu", "trả bao nhiêu đồng cho 1 đồng lãi; thấp là rẻ hơn so với lãi."),
    ("P/B", "Giá chia giá trị sổ sách mỗi cổ phiếu", "trả bao nhiêu đồng cho 1 đồng vốn chủ."),
    ("P/S", "Giá chia doanh thu mỗi cổ phiếu", ""),
    ("EV/EBITDA", "Giá trị doanh nghiệp chia EBITDA", "giá trị doanh nghiệp = vốn hóa + nợ vay ròng."),
    ("EPS", "Lợi nhuận trên mỗi cổ phiếu", ""),
    ("BVPS", "Giá trị sổ sách mỗi cổ phiếu", ""),
    ("ROE", "Lợi nhuận trên vốn chủ sở hữu", "100 đồng vốn chủ tạo ra bao nhiêu đồng lãi mỗi năm."),
    ("ROA", "Lợi nhuận trên tổng tài sản", ""),
    ("ROIC", "Lợi nhuận trên vốn đầu tư", ""),
    ("VCSH", "Vốn chủ sở hữu", "phần tài sản thuộc về cổ đông."),
    ("D/E", "Nợ chia vốn chủ sở hữu", "đòn bẩy tài chính."),
    ("NIM", "Biên lãi thuần (ngân hàng)", "chênh lệch lãi cho vay và lãi huy động trên tài sản sinh lãi."),
    ("CASA", "Tiền gửi không kỳ hạn", "tỷ lệ cao giúp ngân hàng có vốn rẻ."),
    ("NPL", "Nợ xấu (nhóm 3-5)", "tỷ lệ khoản vay khó thu hồi trên tổng dư nợ."),
    ("LLR", "Tỷ lệ bao phủ nợ xấu", "dự phòng đã trích chia nợ xấu."),
    ("CAR", "Hệ số an toàn vốn (ngân hàng)", ""),
    ("CIR", "Chi phí hoạt động chia thu nhập (ngân hàng)", "thấp là vận hành hiệu quả."),
    ("LDR", "Dư nợ cho vay chia tiền gửi", ""),
    ("Capex", "Chi đầu tư tài sản", "tiền chi mua sắm, xây dựng tài sản cố định và tài sản dài hạn."),
    ("capex", "Chi đầu tư tài sản", "tiền chi mua sắm, xây dựng tài sản cố định và tài sản dài hạn."),
    ("TSCĐ", "Tài sản cố định", "nhà xưởng, máy móc, phương tiện dùng lâu dài."),
    ("XDCB", "Xây dựng cơ bản dở dang", "công trình, dự án đang xây chưa xong."),
    ("BĐS", "Bất động sản", ""),
    ("CNTT", "Công nghệ thông tin", ""),
    ("CTCK", "Công ty chứng khoán", ""),
    ("DSO", "Số ngày thu tiền khách hàng", "phải thu chia doanh thu bình quân mỗi ngày."),
    ("DIO", "Số ngày tồn kho", ""),
    ("DPO", "Số ngày trả tiền nhà cung cấp", ""),
    ("MAD", "Độ lệch tuyệt đối trung vị", "thước đo độ dao động thường ngày của một chỉ số, ít bị số lạ kéo lệch."),
    ("P90", "Phân vị 90%", "90% số quan sát trước đây thấp hơn mức này."),
    ("P10", "Phân vị 10%", "chỉ 10% số quan sát trước đây thấp hơn mức này."),
    ("Signal", "Tín hiệu", "đạt điều kiện, bất thường so với lịch sử riêng và đủ lớn: đáng lưu ý."),
    ("Watch", "Theo dõi", "đạt điều kiện nhưng còn thiếu căn cứ hoặc quy mô nhỏ: chỉ theo dõi."),
    ("RSI", "Chỉ số sức mạnh tương đối", "trên 70 là mua nhiều (quá mua), dưới 30 là bán nhiều (quá bán)."),
    ("EMA9", "Đường trung bình giá 9 phiên (lũy thừa)", "xu hướng ngắn hạn."),
    ("WMA45", "Đường trung bình giá 45 phiên (có trọng số)", "xu hướng trung hạn."),
    ("MA20", "Trung bình 20 phiên", ""),
    ("TB20", "Trung bình 20 phiên", ""),
    ("VSA", "Phân tích giá và khối lượng", "đọc dấu vết dòng tiền lớn qua biên độ giá và khối lượng."),
    ("SL", "Giá cắt lỗ", "bán ra nếu giá chạm mức này để giới hạn thua lỗ."),
    ("TP", "Giá chốt lời", ""),
    ("R:R", "Tỷ lệ lãi kỳ vọng so với lỗ", ""),
    ("KL", "Khối lượng giao dịch", ""),
    ("TB", "Trung bình", ""),
    ("AI", "Trí tuệ nhân tạo", "mô hình ngôn ngữ viết phần diễn giải; luật mua bán và điểm số do Python tính."),
    ("API", "Giao diện lấy dữ liệu tự động", ""),
    ("ĐHĐCĐ", "Đại hội đồng cổ đông", ""),
    ("NHNN", "Ngân hàng Nhà nước", ""),
    ("QĐ", "Quyết định", "văn bản của cơ quan nhà nước, ví dụ quyết định lãi suất của Ngân hàng Nhà nước."),
    ("GDP", "Tổng sản phẩm quốc nội", ""),
    ("CPI", "Chỉ số giá tiêu dùng (lạm phát)", "Cục Thống kê công bố đầu mỗi tháng; tăng so với cùng kỳ năm trước là mức lạm phát."),
    ("FDI", "Vốn đầu tư trực tiếp nước ngoài", ""),
    ("VN-Index", "Chỉ số chung sàn HOSE", ""),
    ("HOSE", "Sở giao dịch chứng khoán TP.HCM", ""),
    ("HNX", "Sở giao dịch chứng khoán Hà Nội", ""),
    ("UPCOM", "Sàn giao dịch cổ phiếu chưa niêm yết", ""),
    ("VCI", "Vietcap (nguồn dữ liệu)", "dữ liệu lấy từ API công khai của Vietcap, không chính thức."),
    ("VN", "Việt Nam", ""),
    ("VD", "Ví dụ", ""),
    ("EU", "Liên minh châu Âu", ""),
    ("HRC", "Thép cuộn cán nóng", "giá HRC là biến số chính của ngành thép."),
    ("SOS", "Lực cầu mạnh (VSA)", "phiên tăng mạnh, khối lượng lớn."),
    ("SOW", "Lực cung mạnh (VSA)", "phiên giảm mạnh, khối lượng lớn."),
    ("USD", "Đô la Mỹ", ""),
    ("USD/VND", "Tỷ giá đô la Mỹ so với đồng Việt Nam", "số đồng đổi được 1 đô la Mỹ."),
    # Thuật ngữ vĩ mô (không phải viết tắt): chỉ để webapp kê diễn giải, Telegram không mở rộng
    ("tỷ giá trung tâm", "Tỷ giá trung tâm", "mức USD/VND Ngân hàng Nhà nước công bố mỗi ngày làm mốc; ngân hàng chỉ được giao dịch trong biên độ quanh mức này."),
    ("lạm phát cơ bản", "Lạm phát cơ bản", "CPI đã bỏ lương thực, thực phẩm tươi sống, năng lượng và giá do nhà nước quản lý (y tế, giáo dục); phản ánh xu hướng giá nền."),
    ("tái cấp vốn", "Lãi suất tái cấp vốn", "lãi suất Ngân hàng Nhà nước cho ngân hàng thương mại vay; là lãi suất điều hành chính."),
    ("tái chiết khấu", "Lãi suất tái chiết khấu", "lãi suất Ngân hàng Nhà nước chiết khấu giấy tờ có giá cho ngân hàng; thường là mức sàn."),
    ("liên ngân hàng", "Thị trường liên ngân hàng", "nơi các ngân hàng cho nhau vay ngắn hạn; lãi suất ở đây cho biết hệ thống thừa hay thiếu tiền."),
    ("JPY", "Yên Nhật", ""),
    ("EUR", "Đồng euro", ""),
    ("CNY", "Nhân dân tệ (Trung Quốc)", ""),
]
_TU = {k: (ten, y) for k, ten, y in VIET_TAT}


def _mau(k: str) -> re.Pattern:
    return re.compile(r"(?<![\w/])" + re.escape(k) + r"(?![\w/])")


_MAU = [(k, _mau(k)) for k, _, _ in VIET_TAT]


def tim(text: str) -> list[dict]:
    """Các ký hiệu có trong văn bản: [{tu, ten, nghia}]. CFO/LNST có mục riêng nên CFO, LNST vẫn được kê nếu đứng một mình."""
    t = str(text or "")
    return [{"tu": k, "ten": _TU[k][0], "nghia": _TU[k][1]} for k, m in _MAU if m.search(t)]


def co(k: str) -> bool:
    return k in _TU


# Telegram (Anh 09/12): ghi chữ đầy đủ kèm viết tắt ở lần xuất hiện đầu, ví dụ
# "lợi nhuận trước lãi vay, thuế và khấu hao (EBITDA)". Bỏ qua tên riêng, đơn vị tiền, từ nội bộ.
KHONG_MO_RONG_TELEGRAM = {"HOSE", "HNX", "UPCOM", "VN-Index", "VCI", "USD", "JPY", "EUR", "CNY", "VN", "VD", "AI", "API",
                          "CIO", "Signal", "Watch", "capex", "MA20", "TB20", "KL", "TB", "USD/VND",
                          "tỷ giá trung tâm", "lạm phát cơ bản", "tái cấp vốn", "tái chiết khấu", "liên ngân hàng"}
GIAI_NGHIA_SAN = {"SOS", "SOW"}  # dòng VSA do Python in đã kèm nghĩa trong ngoặc
GIU_HOA = {"NHNN", "GDP", "CPI", "FDI", "EU", "ĐHĐCĐ"}  # tên riêng: giữ chữ hoa đầu


def _ten_trong_cau(k: str) -> str:
    ten = _TU[k][0]
    return ten if k in GIU_HOA else ten[:1].lower() + ten[1:]


def mo_rong(text: str, bo_qua: set | None = None) -> str:
    """Lần đầu mỗi ký hiệu xuất hiện: 'tên đầy đủ (KÝ HIỆU)'. Không đụng thẻ HTML; không lặp khi tên đã đứng ngay trước."""
    bo_qua = KHONG_MO_RONG_TELEGRAM | (bo_qua or set())
    phan = re.split(r"(<[^>]+>)", str(text))
    dau = {}  # ký hiệu -> (đoạn, vị trí) lần đầu
    for i, p in enumerate(phan):
        if i % 2:
            continue
        for k, m in _MAU:
            if k not in bo_qua and k not in dau:
                mm = m.search(p)
                if mm:
                    dau[k] = (i, mm.start(), mm.end())
    for k, (i, a, b) in sorted(dau.items(), key=lambda x: (x[1][0], -x[1][1])):  # cuối đoạn trước, giữ vị trí
        p = phan[i]
        ten = _ten_trong_cau(k)
        if p[:a].rstrip(" (").lower().endswith(ten.lower()):
            continue
        if p[:a].endswith("(") and p[b:].startswith(")"):  # "(NIM)" đứng sau phần diễn giải: không lồng ngoặc
            continue
        if p[b:].startswith(" (") and k in GIAI_NGHIA_SAN:  # đã có nghĩa ngay sau, vd "SOW (lực cung mạnh)"
            continue
        truoc = re.sub(r"<[^>]+>", "", "".join(phan[:i])) + p[:a]
        if re.search(r"(?:^|[\n.!?:•])[^\w(]*$", truoc):  # đầu câu, đầu dòng: viết hoa
            ten = ten[:1].upper() + ten[1:]
        phan[i] = p[:a] + f"{ten} ({k})" + p[b:]
    return "".join(phan)
