"""Cấu trúc một quan sát vĩ mô và 6 trạng thái dữ liệu (Anh duyệt 09/12/2026).

Mỗi quan sát là một dict phẳng, lưu được thẳng thành một dòng JSON:
  indicator, value, unit, reference_period, published_at, retrieved_at, source_name, source_url,
  status, revision_version
  + effective_date, document_number (tỷ giá, lãi suất)  + base_period (CPI: năm gốc)  + ten, ghi_chu.
Thiếu số thì value = None và status khác AVAILABLE: KHÔNG BAO GIỜ thay bằng 0.
"""
from __future__ import annotations

import datetime as dt

VN = dt.timezone(dt.timedelta(hours=7))

AVAILABLE = "AVAILABLE"                    # có số liệu chính thức, còn mới
STALE = "STALE"                            # có số nhưng đã cũ
NOT_PUBLISHED = "NOT_PUBLISHED"            # cơ quan chưa công bố kỳ này
SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"  # không truy cập được nguồn
NOT_AVAILABLE = "NOT_AVAILABLE"            # chưa có nguồn dữ liệu đáng tin cậy
INVALID = "INVALID"                        # dữ liệu lỗi hoặc không hợp lệ
TRANG_THAI = (AVAILABLE, STALE, NOT_PUBLISHED, SOURCE_UNAVAILABLE, NOT_AVAILABLE, INVALID)

# Diễn giải tiếng Việt cho hiển thị
TEN_TRANG_THAI = {
    AVAILABLE: "có số chính thức",
    STALE: "số cũ",
    NOT_PUBLISHED: "chưa công bố",
    SOURCE_UNAVAILABLE: "không truy cập được nguồn",
    NOT_AVAILABLE: "chưa có dữ liệu",
    INVALID: "dữ liệu lỗi",
}

TRUONG = ("indicator", "value", "unit", "reference_period", "published_at", "retrieved_at",
          "source_name", "source_url", "status", "revision_version")

NHNN = "Ngân hàng Nhà nước"
CTK = "Cục Thống kê"


def bay_gio() -> dt.datetime:
    return dt.datetime.now(VN)


def iso(t: dt.datetime | dt.date | None) -> str | None:
    if t is None:
        return None
    if isinstance(t, dt.datetime):
        return t.astimezone(VN).isoformat(timespec="seconds")
    return t.isoformat()


def thoi_diem(s: str | dt.date | dt.datetime | None) -> dt.datetime | None:
    """Chuỗi ngày (yyyy-mm-dd) hoặc ngày giờ ISO -> datetime giờ VN. Ngày trơn = 00:00 giờ VN của ngày đó."""
    if s is None:
        return None
    if isinstance(s, dt.datetime):
        return s if s.tzinfo else s.replace(tzinfo=VN)
    if isinstance(s, dt.date):
        return dt.datetime(s.year, s.month, s.day, tzinfo=VN)
    s = str(s)
    if len(s) == 10:
        return dt.datetime.fromisoformat(s).replace(tzinfo=VN)
    t = dt.datetime.fromisoformat(s)
    return t if t.tzinfo else t.replace(tzinfo=VN)


def quan_sat(indicator: str, value, unit: str, reference_period: str | None, published_at,
             retrieved_at, source_name: str, source_url: str | None, status: str = AVAILABLE,
             revision_version: int = 1, **them) -> dict:
    assert status in TRANG_THAI, status
    if status != AVAILABLE and status != STALE:
        value = None  # thiếu số không có nghĩa là 0
    o = {"indicator": indicator, "value": value, "unit": unit, "reference_period": reference_period,
         "published_at": iso(published_at) if not isinstance(published_at, str) else published_at,
         "retrieved_at": iso(retrieved_at) if not isinstance(retrieved_at, str) else retrieved_at,
         "source_name": source_name, "source_url": source_url, "status": status,
         "revision_version": revision_version}
    o.update({k: v for k, v in them.items() if v is not None})
    return o


def thieu(indicator: str, unit: str, status: str, source_name: str | None, ly_do: str,
          retrieved_at=None, ten: str | None = None) -> dict:
    """Quan sát không có số (NOT_AVAILABLE, SOURCE_UNAVAILABLE, NOT_PUBLISHED, INVALID)."""
    return quan_sat(indicator, None, unit, None, None, retrieved_at or bay_gio(), source_name, None,
                    status=status, revision_version=0, ten=ten, ghi_chu=ly_do)
