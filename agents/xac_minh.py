"""
Xác minh tin doanh nghiệp bằng Python trước khi cho phép bật cờ đỏ nặng (v4.1, góp ý 08/12; Anh chốt 11/12).

Một tin chỉ thành CỜ ĐỎ NẶNG ĐÃ XÁC NHẬN khi đủ cả bốn điều kiện, tất cả do Python kiểm:
  1. URL nguồn thuộc tên miền chính thức: HOSE, HNX, SSC, VSDC hoặc website của chính doanh nghiệp.
  2. Python tải được nội dung trang (HTML hoặc văn bản; PDF chưa đọc được thì coi là chưa xác minh).
  3. Nội dung trang có đúng mã cổ phiếu, có từ khóa của loại sự kiện, và không có dấu hiệu sự kiện đã chấm
     dứt (ra khỏi diện cảnh báo, hủy bỏ, thu hồi quyết định...).
  4. Python tự xếp CẤP NẶNG theo từ khóa trong văn bản gốc (TU_KHOA_NANG). Mức "Nghiêm trọng" do AI ghi
     KHÔNG còn quyết định (Anh 11/12: không để AI tự quyết định một tin là nghiêm trọng rồi đổi nhãn).
Văn bản chỉ có từ khóa cấp cảnh báo (TU_KHOA_CANH_BAO), hoặc thiếu bất kỳ điều kiện nào: không bật cờ, tin chỉ
hiển thị là "tín hiệu cần kiểm tra", không đổi nhãn.
Mọi tin thuộc ba loại nặng đều được kiểm, bất kể AI ghi mức nào (để AI ghi nhẹ không làm sót cờ).
"""
from __future__ import annotations

import html
import re
import urllib.request
from urllib.parse import urlparse

MIEN_CHINH_THUC = ("hsx.vn", "hose.vn", "hnx.vn", "ssc.gov.vn", "vsd.vn", "vsdc.com.vn")
LOAI_NANG = ("Kiểm toán ngoại trừ", "Vi phạm pháp lý", "Cảnh báo/kiểm soát")
# Cấp nặng: bật cờ. Cấp cảnh báo: chỉ hiển thị, không bật cờ. Không còn từ khóa "vi phạm" đứng riêng (quá rộng).
TU_KHOA_NANG = {
    "Kiểm toán ngoại trừ": ("từ chối đưa ra ý kiến", "ý kiến trái ngược", "không chấp nhận"),
    "Vi phạm pháp lý": ("khởi tố", "truy tố"),
    "Cảnh báo/kiểm soát": ("diện kiểm soát", "tạm ngừng giao dịch", "hủy niêm yết"),
}
TU_KHOA_CANH_BAO = {
    "Kiểm toán ngoại trừ": ("ngoại trừ",),
    "Vi phạm pháp lý": ("xử phạt", "điều tra"),
    "Cảnh báo/kiểm soát": ("diện cảnh báo", "hạn chế giao dịch"),
}
TU_KHOA = {k: TU_KHOA_NANG[k] + TU_KHOA_CANH_BAO[k] for k in TU_KHOA_NANG}  # mọi từ khóa đúng loại sự kiện
CAP_NANG, CAP_CANH_BAO = "nặng", "cảnh báo"
DA_CHAM_DUT = ("ra khỏi diện", "đưa ra khỏi", "hủy bỏ quyết định", "thu hồi quyết định", "chấm dứt hạn chế")
TIMEOUT = 5
MAX_BYTES = 400_000


def _mien(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def mien_hop_le(url: str, website: str | None = None) -> bool:
    host = _mien(url)
    cho_phep = list(MIEN_CHINH_THUC)
    if website:
        w = _mien(website if "://" in website else "https://" + website)
        if w:
            cho_phep.append(w.removeprefix("www."))
    return any(host == m or host.endswith("." + m) for m in cho_phep)


def tai(url: str) -> tuple[str | None, str]:
    """Trả (văn bản, lý do lỗi). Chỉ đọc HTML hoặc text."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (vn-stock-data verifier)"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            ct = (r.headers.get("Content-Type") or "").lower()
            if "html" not in ct and "text" not in ct:
                return None, f"không đọc được nội dung ({ct or 'không rõ loại'})"
            raw = r.read(MAX_BYTES).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception as e:  # noqa: BLE001  (mọi lỗi mạng đều là "chưa xác minh")
        return None, f"không tải được trang ({type(e).__name__})"
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s+", " ", text), ""


def kiem_tin(x: dict, sym: str, website: str | None = None, fetch=tai) -> tuple[bool, str]:
    url = str(x.get("nguon_xac_nhan") or x.get("url") or "")
    if not url.startswith("http"):
        return False, "không có URL văn bản gốc"
    if not mien_hop_le(url, website):
        return False, f"URL không thuộc tên miền chính thức ({_mien(url) or 'không rõ'})"
    text, loi = fetch(url)
    if not text:
        return False, loi or "trang rỗng"
    t = text.lower()
    if not re.search(rf"\b{re.escape(sym.lower())}\b", t):
        return False, f"văn bản không nhắc mã {sym}"
    if not any(k in t for k in TU_KHOA.get(x.get("loai"), ())):
        return False, "văn bản không có nội dung đúng sự kiện"
    if any(k in t for k in DA_CHAM_DUT):
        return False, "văn bản cho thấy sự kiện có thể đã chấm dứt"
    return True, "đã đối chiếu văn bản gốc"


def xep_cap(x: dict, text: str) -> str:
    """Cấp do Python xếp theo từ khóa trong văn bản gốc: "nặng" hoặc "cảnh báo"."""
    t = text.lower()
    return CAP_NANG if any(k in t for k in TU_KHOA_NANG.get(x.get("loai"), ())) else CAP_CANH_BAO


def kiem_tin_cap(x: dict, sym: str, website: str | None = None, fetch=tai) -> tuple[bool, str, str | None]:
    """(đã xác minh nguồn, lý do, cấp do Python xếp). Tải trang một lần."""
    nho: dict = {}

    def f(url):
        nho["t"] = fetch(url)
        return nho["t"]
    ok, ly = kiem_tin(x, sym, website, f)
    if not ok:
        return False, ly, None
    cap = xep_cap(x, nho["t"][0] or "")
    return True, ly if cap == CAP_NANG else "văn bản gốc chỉ có nội dung cấp cảnh báo", cap


def xac_minh(mac: dict, sym: str, website: str | None = None, fetch=tai) -> dict:
    """Trả bản sao mac, mỗi tin thuộc loại nặng (bất kể AI ghi mức nào) có thêm xac_minh, xac_minh_ly_do, cap.
    Không sửa mac gốc."""
    if not isinstance(mac, dict) or "loi" in mac or not mac.get("tin_dn"):
        return mac
    out = []
    for x in mac.get("tin_dn") or []:
        if isinstance(x, dict) and x.get("loai") in LOAI_NANG:
            ok, ly, cap = kiem_tin_cap(x, sym, website, fetch)
            x = {**x, "xac_minh": ok, "xac_minh_ly_do": ly, "cap": cap}
        out.append(x)
    return {**mac, "tin_dn": out}
