"""Lãi suất điều hành từ file cấu hình config/lai_suat_dieu_hanh.json (nhập tay, có văn bản gốc).
Mỗi mã lãi suất quản lý riêng; quyết định cũ giữ nguyên trong file để truy xuất lại số đã áp dụng."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from . import mo_hinh as M

FILE = Path(__file__).resolve().parent.parent / "config" / "lai_suat_dieu_hanh.json"


def doc(path: Path | None = None) -> dict:
    return json.loads(Path(path or FILE).read_text(encoding="utf-8"))


def kiem_cau_hinh(cfg: dict) -> list[str]:
    """Lỗi cấu hình: thiếu số quyết định, ngày hiệu lực, đường dẫn, hoặc mức không phải số."""
    loi = []
    for i, q in enumerate(cfg.get("quyet_dinh") or []):
        for k in ("document_number", "ngay_ky", "effective_date", "source_url", "muc"):
            if not q.get(k):
                loi.append(f"quyết định {i + 1}: thiếu {k}")
        for ma, v in (q.get("muc") or {}).items():
            if ma not in cfg["chi_tieu"]:
                loi.append(f"{q.get('document_number')}: mã lạ {ma}")
            if not isinstance(v, (int, float)) or not 0 <= v <= 30:
                loi.append(f"{q.get('document_number')}: {ma} không hợp lệ ({v})")
    return loi


def tai_ngay(ngay: dt.date | str, cfg: dict | None = None, retrieved_at=None) -> list[dict]:
    """Mức có hiệu lực tại ngày `ngay` cho từng mã. Không có quyết định nào hiệu lực -> NOT_AVAILABLE."""
    cfg = cfg or doc()
    ngay = dt.date.fromisoformat(ngay) if isinstance(ngay, str) else ngay
    retrieved_at = retrieved_at or M.bay_gio()
    loi = kiem_cau_hinh(cfg)
    out = []
    for ma, ten in cfg["chi_tieu"].items():
        ung = [q for q in cfg.get("quyet_dinh") or []
               if ma in (q.get("muc") or {}) and dt.date.fromisoformat(q["effective_date"]) <= ngay]
        if loi:
            out.append(M.thieu(ma, "%/năm", M.INVALID, M.NHNN, "file cấu hình lỗi: " + "; ".join(loi)[:150],
                               retrieved_at, ten))
            continue
        if not ung:
            out.append(M.thieu(ma, "%/năm", M.NOT_AVAILABLE, M.NHNN, "chưa nhập quyết định có hiệu lực tại ngày này",
                               retrieved_at, ten))
            continue
        q = max(ung, key=lambda x: (x["effective_date"], x["ngay_ky"]))
        out.append(M.quan_sat(ma, float(q["muc"][ma]), "%/năm", q["effective_date"], q["ngay_ky"], retrieved_at,
                              M.NHNN, q["source_url"], effective_date=q["effective_date"],
                              document_number=q["document_number"], ten=ten, nhap_tay=True))
    return out
