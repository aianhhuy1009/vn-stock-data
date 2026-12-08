"""
Xác minh tin doanh nghiệp nghiêm trọng bằng Python trước khi cho phép phủ quyết (v4.1, góp ý 08/12).

Một tin chỉ được coi là ĐÃ XÁC MINH (xac_minh = True) khi đủ cả ba điều kiện:
  1. URL nguồn xác nhận thuộc tên miền chính thức: HOSE, HNX, SSC, VSDC hoặc website của chính doanh nghiệp.
  2. Python tải được nội dung trang (HTML hoặc văn bản; PDF chưa đọc được thì coi là chưa xác minh).
  3. Nội dung trang có đúng mã cổ phiếu, có từ khóa của sự kiện, và không có dấu hiệu sự kiện đã chấm dứt
     (ra khỏi diện cảnh báo, hủy bỏ, thu hồi quyết định...).
Thiếu bất kỳ điều kiện nào: xac_minh = False, ghi lý do; tin chỉ hiển thị "Đáng chú ý, chưa xác nhận văn bản gốc".
Chỉ kiểm các tin có loại nặng và muc_do "Nghiêm trọng" (tin khác không thể phủ quyết nên không cần tải).
"""
from __future__ import annotations

import html
import re
import urllib.request
from urllib.parse import urlparse

MIEN_CHINH_THUC = ("hsx.vn", "hose.vn", "hnx.vn", "ssc.gov.vn", "vsd.vn", "vsdc.com.vn")
LOAI_NANG = ("Kiểm toán ngoại trừ", "Vi phạm pháp lý", "Cảnh báo/kiểm soát")
TU_KHOA = {
    "Kiểm toán ngoại trừ": ("ngoại trừ", "từ chối đưa ra ý kiến", "không chấp nhận"),
    "Vi phạm pháp lý": ("xử phạt", "vi phạm", "khởi tố", "truy tố", "điều tra"),
    "Cảnh báo/kiểm soát": ("diện cảnh báo", "diện kiểm soát", "hạn chế giao dịch", "tạm ngừng giao dịch"),
}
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


def xac_minh(mac: dict, sym: str, website: str | None = None, fetch=tai) -> dict:
    """Trả bản sao mac, mỗi tin nặng-nghiêm trọng có thêm xac_minh, xac_minh_ly_do. Không sửa mac gốc."""
    if not isinstance(mac, dict) or "loi" in mac or not mac.get("tin_dn"):
        return mac
    out = []
    for x in mac.get("tin_dn") or []:
        if isinstance(x, dict) and x.get("loai") in LOAI_NANG and x.get("muc_do") == "Nghiêm trọng":
            ok, ly = kiem_tin(x, sym, website, fetch)
            x = {**x, "xac_minh": ok, "xac_minh_ly_do": ly}
        out.append(x)
    return {**mac, "tin_dn": out}
