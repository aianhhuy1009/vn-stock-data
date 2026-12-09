"""Lãi suất điều hành từ file cấu hình config/lai_suat_dieu_hanh.json (nhập tay, có nguồn xác nhận).

- Mỗi mã lãi suất quản lý riêng; quyết định cũ giữ nguyên trong file để tra lại mức đã áp dụng.
- Nguồn có 3 loại: ORIGINAL_SBV_DOCUMENT (văn bản gốc NHNN), OFFICIAL_GOVERNMENT_CONFIRMATION (Cổng/Báo Chính phủ
  xác nhận), REFERENCE_TEXT (bản đăng lại, chỉ tham chiếu). Mỗi quyết định phải có ít nhất một nguồn thuộc hai loại
  đầu; source_status của quan sát là loại nguồn tốt nhất hiện có (không ghi là đã có văn bản gốc khi chưa có).
- Chống giữ mức cũ mãi: chuỗi quyết định phải nối nhau (thay_the = số quyết định trước, ngày hiệu lực tăng dần),
  và phải rà soát định kỳ (ra_soat). Quá NGUONG_RA_SOAT ngày chưa rà soát thì số là STALE kèm lý do.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from . import mo_hinh as M

FILE = Path(__file__).resolve().parent.parent / "config" / "lai_suat_dieu_hanh.json"
NGUONG_RA_SOAT = 60  # ngày
THU_TU_NGUON = ("ORIGINAL_SBV_DOCUMENT", "OFFICIAL_GOVERNMENT_CONFIRMATION", "SBV_WEBPAGE_CROSSCHECK", "REFERENCE_TEXT")


def doc(path: Path | None = None) -> dict:
    return json.loads(Path(path or FILE).read_text(encoding="utf-8"))


def nguon_tot_nhat(q: dict) -> dict | None:
    ds = [n for n in q.get("nguon") or [] if n.get("loai") in THU_TU_NGUON[:2] and n.get("url")]
    return min(ds, key=lambda n: THU_TU_NGUON.index(n["loai"])) if ds else None


def kiem_cau_hinh(cfg: dict) -> list[str]:
    """Lỗi cấu hình: thiếu trường, mức không hợp lệ, không có nguồn chính thức, chuỗi quyết định đứt đoạn."""
    loi = []
    qds = cfg.get("quyet_dinh") or []
    for i, q in enumerate(qds):
        ten = q.get("document_number") or f"quyết định {i + 1}"
        for k in ("document_number", "ngay_ky", "effective_date", "muc", "nguon"):
            if not q.get(k):
                loi.append(f"{ten}: thiếu {k}")
        for n in q.get("nguon") or []:
            if n.get("loai") not in THU_TU_NGUON or not n.get("url"):
                loi.append(f"{ten}: nguồn sai loại hoặc thiếu url")
        if q.get("nguon") and not nguon_tot_nhat(q):
            loi.append(f"{ten}: chỉ có bản tham chiếu, chưa có nguồn chính thức")
        for ma, v in (q.get("muc") or {}).items():
            if ma not in cfg["chi_tieu"]:
                loi.append(f"{ten}: mã lạ {ma}")
            if not isinstance(v, (int, float)) or not 0 <= v <= 30:
                loi.append(f"{ten}: {ma} không hợp lệ ({v})")
        if q.get("ngay_ky") and q.get("effective_date") and q["effective_date"] < q["ngay_ky"]:
            loi.append(f"{ten}: hiệu lực trước ngày ký")
        if i > 0:
            truoc = qds[i - 1]
            if q.get("effective_date", "") <= truoc.get("effective_date", ""):
                loi.append(f"{ten}: ngày hiệu lực phải sau quyết định trước ({truoc.get('document_number')})")
            if truoc.get("document_number", "~") not in (q.get("thay_the") or ""):
                loi.append(f"{ten}: thay_the phải ghi quyết định trước {truoc.get('document_number')}")
    return loi


def ngay_ra_soat(cfg: dict) -> dt.date | None:
    ds = [r["ngay"] for r in cfg.get("ra_soat") or [] if r.get("ngay")]
    return dt.date.fromisoformat(max(ds)) if ds else None


def tai_ngay(ngay: dt.date | str, cfg: dict | None = None, retrieved_at=None) -> list[dict]:
    """Mức có hiệu lực tại ngày `ngay` cho từng mã. Không có quyết định nào hiệu lực -> NOT_AVAILABLE.
    Quá NGUONG_RA_SOAT ngày (tính tới `ngay`) chưa rà soát -> STALE (vẫn kèm số, ghi rõ cần rà soát)."""
    cfg = cfg or doc()
    ngay = dt.date.fromisoformat(ngay) if isinstance(ngay, str) else ngay
    retrieved_at = retrieved_at or M.bay_gio()
    loi = kiem_cau_hinh(cfg)
    rs = ngay_ra_soat(cfg)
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
        n = nguon_tot_nhat(q)
        st, gc = M.AVAILABLE, None
        if rs is None or (ngay - rs).days > NGUONG_RA_SOAT:
            st = M.STALE
            gc = (f"cần rà soát: lần rà soát quyết định mới gần nhất {rs.strftime('%d/%m/%Y')}" if rs
                  else "cần rà soát: chưa có lần rà soát quyết định mới nào")
        out.append(M.quan_sat(ma, float(q["muc"][ma]), "%/năm", q["effective_date"], q["ngay_ky"], retrieved_at,
                              M.NHNN, n["url"], status=st, effective_date=q["effective_date"],
                              document_number=q["document_number"], ten=ten, nhap_tay=True,
                              source_status=n["loai"], nguon_xac_nhan=n.get("ten"),
                              ngay_ra_soat=rs.isoformat() if rs else None, ghi_chu=gc))
    return out


def doi_chieu(ds: list[dict], nhnn: dict | None) -> list[dict]:
    """Đối chiếu mức trong cấu hình với trang 'Lãi suất NHNN quy định' (Anh duyệt 09/12/2026).
    Khớp mức và số quyết định -> doi_chieu_nhnn KHOP. Lệch -> STALE 'cần rà soát' (giữ số cấu hình, không tự đổi
    theo trang web). Trang không đăng mã đó (vd. cho vay qua đêm) -> NHNN_KHONG_DANG. Không lấy được -> CHUA_DOI_CHIEU.
    Trang NHNN ghi ngày áp dụng khác ngày hiệu lực của quyết định -> chỉ ghi chú, dùng ngày của quyết định."""
    out = []
    for o in ds:
        if o.get("value") is None or o.get("indicator") not in ("refinancing_rate", "rediscount_rate",
                                                                "overnight_lending_rate"):
            out.append(o)
            continue
        o = dict(o)
        if not nhnn or nhnn.get("_loi"):
            o["doi_chieu_nhnn"] = "CHUA_DOI_CHIEU"
            o["ghi_chu_doi_chieu"] = (nhnn or {}).get("_loi") or "chưa lấy trang NHNN"
        elif o["indicator"] not in nhnn:
            o["doi_chieu_nhnn"] = "NHNN_KHONG_DANG"
        else:
            t = nhnn[o["indicator"]]
            so_qd = (o.get("document_number") or "").split("/")[0]
            khop = t.get("gia_tri") is not None and abs(t["gia_tri"] - o["value"]) < 1e-9 \
                and so_qd and (t.get("van_ban") or "").startswith(so_qd + "/")
            o["doi_chieu_nhnn"] = "KHOP" if khop else "LECH"
            o["nhnn_trang"] = {"gia_tri": t.get("gia_tri"), "van_ban": t.get("van_ban"), "url": nhnn.get("url"),
                               "ngay_ap_dung_trang": nhnn.get("ngay_ap_dung_trang"), "lay_luc": nhnn.get("retrieved_at")}
            if not khop:
                o["status"] = M.STALE
                o["ghi_chu"] = "; ".join(x for x in (
                    f"cần rà soát: trang NHNN ghi {t.get('gia_tri')}% theo {t.get('van_ban')}, khác cấu hình",
                    o.get("ghi_chu")) if x)
            elif nhnn.get("ngay_ap_dung_trang") and nhnn["ngay_ap_dung_trang"] != o.get("effective_date"):
                o["ghi_chu_doi_chieu"] = (f"trang NHNN ghi ngày áp dụng {nhnn['ngay_ap_dung_trang']} "
                                          f"(tiêu đề '{nhnn.get('tieu_de')}'), khác ngày hiệu lực {o.get('effective_date')} "
                                          "của quyết định; dùng ngày của quyết định")
        out.append(o)
    return out
