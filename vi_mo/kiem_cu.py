"""Cảnh báo số cũ theo lịch công bố (Anh duyệt 09/12/2026, quy tắc 3). Ngưỡng là quy tắc vận hành ban đầu,
không phải khẳng định cơ quan nhà nước bắt buộc công bố trước mốc đó.

- Tỷ giá trung tâm: quá 3 ngày làm việc (thứ Hai-thứ Sáu, trừ ngày nghỉ trong config/ngay_nghi_vn.json)
  kể từ ngày áp dụng mà chưa có số mới -> STALE. Cuối tuần, ngày nghỉ không tính.
- CPI: từ ngày 11 mà kỳ mới nhất vẫn cũ hơn tháng trước -> STALE. Trước ngày đó, tháng trước chưa có
  thì ghi "chưa công bố" (NOT_PUBLISHED) cho kỳ đó, số cũ vẫn AVAILABLE kèm kỳ của nó.
- Nguồn lỗi (SOURCE_UNAVAILABLE) được ghi riêng, không gộp với "chưa công bố".
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from . import mo_hinh as M

FILE_NGHI = Path(__file__).resolve().parent.parent / "config" / "ngay_nghi_vn.json"
NGUONG_TY_GIA_NGAY_LV = 3
NGAY_KIEM_CPI = 10


def ngay_nghi(path: Path | None = None) -> set[dt.date]:
    try:
        d = json.loads(Path(path or FILE_NGHI).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    out = set()
    for nam, ds in (d.get("ngay_nghi") or {}).items():
        if isinstance(ds, dict):  # dạng có nguồn: {"ngay": [...], "nguon": [...]}
            ds = ds.get("ngay") or []
        out |= {dt.date.fromisoformat(x) for x in ds}
    for nam in range(2024, 2031):  # ngày lễ dương lịch cố định (Bộ luật Lao động 2019, Điều 112)
        out |= {dt.date(nam, 1, 1), dt.date(nam, 4, 30), dt.date(nam, 5, 1), dt.date(nam, 9, 2)}
    return out


def nam_chua_co_lich(now: dt.datetime, path: Path | None = None) -> int | None:
    """Từ tháng 10, nếu năm sau chưa có lịch nghỉ trong config thì trả về năm đó để nhắc cập nhật."""
    d = now.astimezone(M.VN).date()
    if d.month < 10:
        return None
    try:
        cfg = json.loads(Path(path or FILE_NGHI).read_text(encoding="utf-8")).get("ngay_nghi") or {}
    except FileNotFoundError:
        cfg = {}
    return None if str(d.year + 1) in cfg else d.year + 1


def ngay_lam_viec_giua(tu: dt.date, den: dt.date, nghi: set[dt.date] | None = None) -> int:
    """Số ngày làm việc sau `tu` đến hết `den` (không tính `tu`)."""
    nghi = ngay_nghi() if nghi is None else nghi
    n, d = 0, tu
    while d < den:
        d += dt.timedelta(days=1)
        if d.weekday() < 5 and d not in nghi:
            n += 1
    return n


def danh_gia_ty_gia(o: dict, now: dt.datetime, nghi: set[dt.date] | None = None) -> dict:
    if o.get("value") is None or not o.get("effective_date"):
        return o
    ap = dt.date.fromisoformat(o["effective_date"])
    tre = ngay_lam_viec_giua(ap, now.astimezone(M.VN).date(), nghi)
    if tre > NGUONG_TY_GIA_NGAY_LV:
        return {**o, "status": M.STALE,
                "ghi_chu": f"số cũ: áp dụng {ap.strftime('%d/%m/%Y')}, đã {tre} ngày làm việc chưa có số mới"
                           + (f"; {o['ghi_chu']}" if o.get("ghi_chu") else "")}
    return {**o, "status": M.AVAILABLE if o.get("status") in (M.AVAILABLE, M.STALE) else o["status"]}


def ky_cpi_mong_doi(now: dt.datetime) -> str:
    d = now.astimezone(M.VN).date()
    y, m = (d.year, d.month - 1) if d.month > 1 else (d.year - 1, 12)
    return f"{y}-{m:02d}"


def danh_gia_cpi(ds: list[dict], now: dt.datetime) -> tuple[list[dict], dict | None]:
    """Gắn STALE cho các quan sát CPI khi quá ngày kiểm. Trả (danh sách, quan sát NOT_PUBLISHED cho kỳ còn thiếu|None)."""
    co_so = [o for o in ds if o.get("value") is not None and o.get("reference_period")]
    if not co_so:
        return ds, None
    ky = max(o["reference_period"] for o in co_so)
    can = ky_cpi_mong_doi(now)
    if ky >= can:
        return [{**o, "status": M.AVAILABLE} if o.get("value") is not None else o for o in ds], None
    ngay = now.astimezone(M.VN).day
    if ngay > NGAY_KIEM_CPI:
        gc = f"số cũ: kỳ mới nhất {ky}, đã qua ngày {NGAY_KIEM_CPI} mà chưa có CPI {can}"
        return [{**o, "status": M.STALE, "ghi_chu": gc} if o.get("value") is not None else o for o in ds], None
    np = M.thieu("cpi_yoy", "%", M.NOT_PUBLISHED, M.CTK,
                 f"Cục Thống kê chưa đăng CPI {can} (thường công bố đầu tháng)", ten="CPI so với cùng kỳ năm trước")
    np["reference_period"] = can
    return ds, np
