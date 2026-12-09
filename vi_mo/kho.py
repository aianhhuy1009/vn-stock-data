"""Lịch sử quan sát: chỉ thêm, không ghi đè (Anh duyệt 09/12/2026, quy tắc 2) và tra theo thời điểm (point-in-time).

- Khóa một số liệu = (indicator, reference_period). Lần đầu thấy -> revision_version 1.
- Lần sau cùng giá trị -> không ghi thêm. Khác giá trị (cơ quan điều chỉnh số) -> thêm dòng mới, revision_version + 1,
  dòng cũ giữ nguyên. Quan sát không có số (value None) không ghi vào lịch sử.
- tai_thoi_diem(ds, indicator, at): chỉ xét dòng có published_at <= at (nhà đầu tư đã biết), mỗi kỳ lấy phiên bản
  mới nhất đã công bố trước at, rồi lấy kỳ gần nhất. Tỷ giá còn phải có effective_date <= ngày at.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import mo_hinh as M


def _khoa(o: dict) -> tuple:
    return o["indicator"], o["reference_period"]


def ghi_them(lich_su: list[dict], moi: list[dict]) -> list[dict]:
    """Trả các dòng MỚI cần nối vào cuối lịch sử (không đụng dòng cũ)."""
    cuoi: dict[tuple, dict] = {}
    for o in lich_su:
        k = _khoa(o)
        if k not in cuoi or o.get("revision_version", 0) >= cuoi[k].get("revision_version", 0):
            cuoi[k] = o
    them = []
    for o in moi:
        if o.get("value") is None or o.get("status") not in (M.AVAILABLE, M.STALE) or not o.get("published_at"):
            continue
        k = _khoa(o)
        cu = cuoi.get(k)
        if cu is not None and cu.get("value") == o["value"] and cu.get("unit") == o.get("unit"):
            continue
        dong = {**o, "status": M.AVAILABLE, "revision_version": (cu or {}).get("revision_version", 0) + 1}
        if cu is not None:
            dong["thay_the_gia_tri"] = cu["value"]
            dong["ghi_chu"] = "cơ quan điều chỉnh số liệu; bản cũ vẫn giữ trong lịch sử"
        them.append(dong)
        cuoi[k] = dong
    return them


def doc_file(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def noi_file(path: str | Path, dong: list[dict]) -> None:
    if not dong:
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        for o in dong:
            f.write(json.dumps(o, ensure_ascii=False, sort_keys=True) + "\n")


def _biet_tu(o: dict):
    """Thời điểm nhà đầu tư biết số này: ngày công bố. Bản điều chỉnh mang ngày công bố của tài liệu chứa nó."""
    return M.thoi_diem(o.get("published_at"))


def tai_thoi_diem(lich_su: list[dict], indicator: str, at) -> dict | None:
    at = M.thoi_diem(at)
    ung = []
    for o in lich_su:
        if o.get("indicator") != indicator or o.get("value") is None:
            continue
        t = _biet_tu(o)
        if t is None or t > at:
            continue
        if o.get("effective_date") and M.thoi_diem(o["effective_date"]) > at:
            continue
        ung.append(o)
    if not ung:
        return None
    theo_ky: dict[str, dict] = {}
    for o in ung:
        k = o["reference_period"]
        cu = theo_ky.get(k)
        if cu is None or (_biet_tu(o), o.get("revision_version", 0)) > (_biet_tu(cu), cu.get("revision_version", 0)):
            theo_ky[k] = o
    return theo_ky[max(theo_ky)]


def cac_phien_ban(lich_su: list[dict], indicator: str, reference_period: str) -> list[dict]:
    return sorted((o for o in lich_su if o.get("indicator") == indicator and o.get("reference_period") == reference_period),
                  key=lambda o: o.get("revision_version", 0))
