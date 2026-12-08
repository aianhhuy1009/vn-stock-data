"""Biến số quyết định lợi nhuận theo ngành (Anh chọn 08/12): Python giữ, không phải AI viết.

Dùng khi Vĩ mô chưa có tin kiểm chứng: báo cáo vẫn cho người đọc biết nên theo dõi biến số nào,
nhưng KHÔNG có số liệu, KHÔNG có nhận định chiều hướng và KHÔNG ảnh hưởng nhãn khuyến nghị.
Tra theo từ khóa trên tên ngành ICB (mọi cấp) và tên công ty; bảng xếp từ cụ thể đến chung,
dòng đầu tiên khớp được dùng.
"""
from __future__ import annotations

import re
import unicodedata

GHI_CHU = "chưa có tin kiểm chứng, không ảnh hưởng khuyến nghị"

# (từ khóa không dấu, viết thường) -> biến số cần theo dõi
BANG: list[tuple[tuple[str, ...], list[str]]] = [
    (("ngan hang",), ["tăng trưởng tín dụng", "chênh lệch lãi suất cho vay và huy động (NIM)",
                      "nợ xấu và chi phí dự phòng"]),
    (("chung khoan", "moi gioi"), ["thanh khoản thị trường", "dư nợ cho vay ký quỹ", "diễn biến VN-Index (tự doanh)"]),
    (("bao hiem",), ["tăng trưởng phí bảo hiểm gốc", "lãi suất tiền gửi (thu nhập đầu tư)"]),
    (("van tai bien", "cang bien", "xep do", "hang hai", "container", "logistics", "kho van"),
     ["giá cước vận tải container", "lượng tàu mới đưa vào khai thác (cung tàu)",
      "sản lượng hàng xuất nhập khẩu qua cảng"]),
    (("hang khong",), ["giá nhiên liệu bay", "lượng khách quốc tế", "tỷ giá USD"]),
    (("thep", "kim loai", "ton ma"), ["giá thép cán nóng (HRC)", "giá quặng sắt và than cốc",
                                       "nhu cầu xây dựng trong nước"]),
    (("xi mang", "vat lieu xay dung", "da xay"), ["giải ngân đầu tư công", "giá than và điện đầu vào"]),
    (("khu cong nghiep",), ["dòng vốn FDI vào sản xuất", "giá thuê đất khu công nghiệp"]),
    (("bat dong san",), ["lãi suất cho vay mua nhà", "tiến độ pháp lý và mở bán dự án", "tín dụng bất động sản"]),
    (("xay dung",), ["giải ngân đầu tư công", "giá thép và vật liệu xây dựng"]),
    (("dien, nuoc", "thuy dien", "nhiet dien", "dien luc", "san xuat dien", "nang luong tai tao"),
     ["thủy văn (lượng mưa)", "giá khí và than cho nhiệt điện", "nhu cầu điện"]),
    (("dau khi", "khi dot", "xang dau"), ["giá dầu Brent", "giá khí", "hoạt động thăm dò, khai thác"]),
    (("phan bon", "hoa chat"), ["giá urê và phân bón thế giới", "giá khí, than đầu vào"]),
    (("thuy san",), ["giá và nhu cầu xuất khẩu sang Mỹ, EU", "thuế chống bán phá giá", "tỷ giá USD"]),
    (("det may",), ["đơn hàng xuất khẩu sang Mỹ, EU", "giá bông, sợi"]),
    (("cao su",), ["giá cao su thế giới"]),
    (("cong nghe", "phan mem", "vien thong"), ["chi tiêu công nghệ của khách hàng Mỹ, Nhật, châu Âu",
                                                "tỷ giá USD, JPY"]),
    (("o to", "phu tung"), ["doanh số ô tô trong nước", "chính sách lệ phí trước bạ"]),
    (("duoc", "y te"), ["kênh đấu thầu bệnh viện", "giá nguyên liệu dược nhập khẩu"]),
    (("ban le",), ["sức mua tiêu dùng (doanh thu bán lẻ)", "chi phí thuê mặt bằng"]),
    (("thuc pham", "do uong"), ["giá nguyên liệu đầu vào (sữa bột, đường, ngũ cốc)",
                                                      "sức mua tiêu dùng"]),
]


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn"))


def tra(icb: dict | None, ten: str | None = None) -> list[str]:
    """Trả 2-3 biến số của ngành, hoặc [] khi không nhận ra ngành (không đoán)."""
    txt = " | ".join(_norm(v) for v in [*(icb or {}).values(), ten or ""] if v)
    for tu, bien in BANG:
        if any(re.search(rf"\b{re.escape(t)}\b", txt) for t in tu):
            return bien[:3]
    return []
