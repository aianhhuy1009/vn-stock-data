"""Tính dấu hiệu báo trước ngay khi bot/webapp lấy dữ liệu một mã (không cần repo ảnh chụp, không gọi AI).

Lấy nguyên văn từ VCI đúng như tools/snapshot_vci.py của repo ảnh chụp (4 phần BCTC kể cả thuyết minh NOTE,
nhãn trường, hồ sơ công ty), dựng cùng định dạng ảnh chụp rồi chạy dau_hieu.chay. Kết quả chỉ để hiển thị.
"""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from .dau_hieu import chay, doc_cau_hinh, nhom_nganh
from .du_lieu import SECTIONS, BoSo
from .hien_thi import tom_tat
from .kiem_du_lieu import kiem

VN = timezone(timedelta(hours=7))


def lay_raw(sym: str, goi=None, timeout: float = 7.0) -> dict:
    """{section: data} như ảnh chụp. goi(url) -> json; mặc định vci_client._req (đã có header, thử lại)."""
    import vci_client as vc
    goi = goi or (lambda url: vc._req(url, timeout=timeout, retries=1))
    urls = {s: f"{vc.IQ}/company/{sym}/financial-statement?section={s}" for s in SECTIONS}
    urls["METRICS"] = f"{vc.IQ}/company/{sym}/financial-statement/metrics"
    urls["PROFILE"] = f"{vc.IQ}/company/details?ticker={sym}"
    with ThreadPoolExecutor(max_workers=len(urls)) as ex:
        fut = {k: ex.submit(goi, u) for k, u in urls.items()}
        raw = {k: ((f.result() or {}).get("data")) for k, f in fut.items()}
    for s in SECTIONS:
        if not isinstance(raw[s], dict) or not raw[s].get("quarters"):
            raise RuntimeError(f"{sym} {s}: VCI không trả số quý")
    return raw


def dung_anh_chup(sym: str, raw: dict) -> dict:
    """Cùng định dạng snapshot-v1 (thiếu bảng kỳ chính thức như bản lưu repo)."""
    ky = {}
    for sec in SECTIONS:
        for r in raw[sec].get("quarters") or []:
            y, q = int(r.get("yearReport") or 0), int(r.get("lengthReport") or 0)
            if 1 <= q <= 4:
                k = ky.setdefault(f"{y}Q{q}", {"report_period": f"{y}Q{q}", "public_date_vci": {}})
                k["public_date_vci"][sec] = r.get("publicDate")
    ver = hashlib.sha256(json.dumps(raw, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return {"schema": "snapshot-v1", "symbol": sym, "fetched_at": datetime.now(VN).isoformat(timespec="seconds"),
            "data_version": ver, "periods": list(ky.values()), "raw": raw}


def tinh_tu_anh_chup(doc: dict, cfg: dict | None = None) -> dict:
    cfg = cfg or doc_cau_hinh()
    bs = BoSo(doc)
    p = bs.ky_list[-1]
    nhom = nhom_nganh(bs)
    return tom_tat(chay(bs, p, cfg, nhom), cfg, kiem(bs, p, nhom, cfg))


def tinh(sym: str, goi=None) -> dict:
    sym = sym.strip().upper()
    return tinh_tu_anh_chup(dung_anh_chup(sym, lay_raw(sym, goi)))
