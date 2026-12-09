"""Tỷ giá trung tâm USD/VND từ trang tỷ giá của Ngân hàng Nhà nước (sbv.gov.vn).

Đã dò 09/12/2026 từ máy chủ Mỹ: trang trả HTML khoảng 3 giây, có câu
"công bố tỷ giá trung tâm ... áp dụng cho ngày dd/mm/yyyy ... 1 Đô la Mỹ = 25.694 VND ... Số văn bản 508/TB-NHNN
Ngày ban hành 09/12/2026". NHNN tự chặn tạm (403) khi bị gọi dồn khoảng 10 lần: luôn đệm, gọi ít.
Trang lãi suất cũ (dttktt.sbv.gov.vn) không trả lời máy chủ nước ngoài, nên lãi suất không lấy ở đây.
"""
from __future__ import annotations

import datetime as dt
import html as H
import re

from . import mo_hinh as M

URL_TY_GIA = "https://sbv.gov.vn/t%E1%BB%B7-gi%C3%A1"
KHOANG_HOP_LE = (15000, 40000)  # VND/USD; ngoài khoảng này coi là đọc sai trang


def _chu(html: str) -> str:
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _ngay(s: str) -> dt.date:
    d, m, y = (int(x) for x in s.split("/"))
    return dt.date(y, m, d)


def doc_ty_gia(html: str, retrieved_at=None) -> dict:
    """HTML trang tỷ giá -> quan sát usd_vnd_central. Không đọc được thì status INVALID (value None)."""
    retrieved_at = retrieved_at or M.bay_gio()
    s = _chu(html)
    i = s.find("công bố tỷ giá trung tâm")
    if i < 0:
        return M.thieu("usd_vnd_central", "VND/USD", M.INVALID, M.NHNN, "trang không có đoạn tỷ giá trung tâm",
                       retrieved_at, "Tỷ giá trung tâm USD/VND")
    doan = s[i:i + 600]
    m_ap = re.search(r"áp dụng cho ngày (\d{1,2}/\d{1,2}/\d{4})", doan)
    m_gia = re.search(r"1 Đô la Mỹ\s*=\s*([\d.,]+)\s*VND", doan)
    m_so = re.search(r"Số văn bản\s+([\w/.-]+)", doan)
    m_bh = re.search(r"Ngày ban hành\s+(\d{1,2}/\d{1,2}/\d{4})", doan)
    if not (m_ap and m_gia):
        return M.thieu("usd_vnd_central", "VND/USD", M.INVALID, M.NHNN, "không đọc được số hoặc ngày áp dụng",
                       retrieved_at, "Tỷ giá trung tâm USD/VND")
    gia = float(m_gia.group(1).replace(".", "").replace(",", "."))
    ap = _ngay(m_ap.group(1))
    bh = _ngay(m_bh.group(1)) if m_bh else None
    status, ghi_chu = M.AVAILABLE, None
    if not KHOANG_HOP_LE[0] <= gia <= KHOANG_HOP_LE[1]:
        status, ghi_chu = M.INVALID, f"giá trị {gia:g} ngoài khoảng hợp lý"
    o = M.quan_sat("usd_vnd_central", gia, "VND/USD", ap.isoformat(), bh.isoformat() if bh else None,
                   retrieved_at, M.NHNN, URL_TY_GIA, status=status,
                   effective_date=ap.isoformat(), document_number=m_so.group(1) if m_so else None,
                   ten="Tỷ giá trung tâm USD/VND", ghi_chu=ghi_chu)
    if status == M.INVALID:
        o["value"] = None
    return o


def lay_ty_gia(get) -> dict:
    """get(url) -> bytes. Lỗi mạng thì SOURCE_UNAVAILABLE."""
    t = M.bay_gio()
    try:
        b = get(URL_TY_GIA)
    except Exception as e:  # noqa: BLE001
        return M.thieu("usd_vnd_central", "VND/USD", M.SOURCE_UNAVAILABLE, M.NHNN,
                       f"không truy cập được trang tỷ giá NHNN ({str(e)[:80]})", t, "Tỷ giá trung tâm USD/VND")
    return doc_ty_gia(b.decode("utf-8", "ignore"), t)


def chua_co_nguon(retrieved_at=None) -> list[dict]:
    """Chỉ tiêu Anh muốn có nhưng chưa có nguồn chính thức có cấu trúc: luôn NOT_AVAILABLE, không suy diễn."""
    ly = "chưa có nguồn chính thức có cấu trúc truy cập được từ máy chủ bot"
    out = [M.thieu("usd_vnd_interbank", "VND/USD", M.NOT_AVAILABLE, M.NHNN, ly, retrieved_at,
                   "Tỷ giá USD/VND liên ngân hàng")]
    for ma, ten in (("interbank_on", "qua đêm"), ("interbank_1w", "1 tuần"), ("interbank_2w", "2 tuần"),
                    ("interbank_1m", "1 tháng")):
        out.append(M.thieu(ma, "%/năm", M.NOT_AVAILABLE, M.NHNN, ly, retrieved_at,
                           f"Lãi suất liên ngân hàng kỳ hạn {ten}"))
    return out
