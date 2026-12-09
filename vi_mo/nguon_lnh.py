"""Lãi suất bình quân liên ngân hàng và trang lãi suất điều hành của Ngân hàng Nhà nước (Anh duyệt 09/12/2026).

Đã dò 09/12/2026 từ máy chủ Mỹ: trang mới https://sbv.gov.vn/vi/lãi-suất-thị-trường-liên-ngân-hàng tự gọi một
JSON công khai (Liferay headless-delivery, không cần đăng nhập):
  /o/headless-delivery/v1.0/content-structures/3450260/structured-contents   (liên ngân hàng, từ 02/01/2014)
  /o/headless-delivery/v1.0/content-structures/3450482/structured-contents   (lãi suất NHNN quy định)
Mỗi bản ghi liên ngân hàng: ngayApDung (ngày giao dịch), datePublished (giờ NHNN đăng, thường trễ ~1 ngày làm
việc), các dòng laiSuatThiTruongNganHangs {thoihan, laiSuatBQLienNganHang "4,05", doanhSo (tỷ đồng)}.
Gọi ít (NHNN chặn 403 khi gọi dồn): mỗi lần lấy 10 bản ghi mới nhất, bot đệm 6 giờ. Kèm so sánh với bản ghi
5 phiên trước trong cùng lượt tải (thay_doi_diem_pct) để agent thấy xu hướng; không đủ bản ghi thì không so sánh.

Quy tắc: chỉ dùng bản ghi đã đăng trước thời điểm phân tích (point-in-time); kỳ hạn NHNN không đăng hôm đó thì
NOT_PUBLISHED, không lấy ngày khác bù vào; số ngoài 0-30%/năm thì INVALID. Tỷ giá USD/VND liên ngân hàng vẫn
NOT_AVAILABLE (chưa có nguồn chính thức có cấu trúc).
"""
from __future__ import annotations

import datetime as dt
import json

from . import mo_hinh as M

API = "https://sbv.gov.vn/o/headless-delivery/v1.0/content-structures/{}/structured-contents"
MA_LNH, MA_LSDH = 3450260, 3450482
URL_LNH = API.format(MA_LNH) + "?pageSize=10&sort=datePublished:desc"
URL_LSDH = API.format(MA_LSDH) + "?pageSize=5&sort=datePublished:desc"
TRANG_LNH = "https://sbv.gov.vn/vi/l%C3%A3i-su%E1%BA%A5t-th%E1%BB%8B-tr%C6%B0%E1%BB%9Dng-li%C3%AAn-ng%C3%A2n-h%C3%A0ng"
TRANG_LSDH = "https://sbv.gov.vn/vi/l%C3%A3i-su%E1%BA%A5t-nhnn-quy-%C4%91%E1%BB%8Bnh"
KY_HAN = {  # chữ NHNN ghi (thường) -> (mã, tên)
    "qua đêm": ("interbank_on", "qua đêm"), "1 tuần": ("interbank_1w", "1 tuần"), "2 tuần": ("interbank_2w", "2 tuần"),
    "1 tháng": ("interbank_1m", "1 tháng"), "3 tháng": ("interbank_3m", "3 tháng"),
    "6 tháng": ("interbank_6m", "6 tháng"), "9 tháng": ("interbank_9m", "9 tháng"),
}
LOAI_LSDH = {"lãi suất tái cấp vốn": "refinancing_rate", "lãi suất tái chiết khấu": "rediscount_rate"}


def _ten(ten: str) -> str:
    return f"Lãi suất bình quân liên ngân hàng kỳ hạn {ten}"


def _so(s) -> float | None:
    if s is None:
        return None
    s = str(s).strip().replace("%", "").replace(" ", "")
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _gio_vn(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(M.VN)


def _truong(it: dict) -> dict:
    """contentFields -> {tên: giá trị} cho trường đơn, {tên: [dict]} cho trường lặp lồng nhau."""
    out: dict = {}
    for f in it.get("contentFields") or []:
        if f.get("nestedContentFields"):
            out.setdefault(f["name"], []).append(
                {n.get("name"): (n.get("contentFieldValue") or {}).get("data") for n in f["nestedContentFields"]})
        else:
            out[f.get("name")] = (f.get("contentFieldValue") or {}).get("data")
    return out


def _thieu_tat_ca(status: str, ly: str, retrieved_at) -> list[dict]:
    return [M.thieu(ma, "%/năm", status, M.NHNN, ly, retrieved_at, _ten(ten)) for ma, ten in KY_HAN.values()]


def doc_lnh(b: bytes | str, retrieved_at=None, now: dt.datetime | None = None) -> list[dict]:
    """JSON liên ngân hàng -> 7 quan sát (kỳ hạn) của ngày giao dịch mới nhất đã đăng trước `now`."""
    retrieved_at = retrieved_at or M.bay_gio()
    now = now or retrieved_at
    try:
        items = json.loads(b).get("items") or []
    except (ValueError, AttributeError):
        return _thieu_tat_ca(M.INVALID, "NHNN trả về không phải JSON đúng cấu trúc", retrieved_at)
    ung = []
    for it in items:
        f = _truong(it)
        ngay, dang = _gio_vn(f.get("ngayApDung")), _gio_vn(it.get("datePublished"))
        if ngay is None or dang is None or dang > now:
            continue  # chưa đăng tại thời điểm phân tích thì không dùng
        ung.append((ngay.date(), dang, it, f))
    if not ung:
        return _thieu_tat_ca(M.INVALID if not items else M.NOT_PUBLISHED,
                             "không có bản ghi liên ngân hàng nào đã đăng trước thời điểm phân tích", retrieved_at)
    ung.sort(key=lambda x: (x[0], x[1]), reverse=True)
    ngay, dang, it, f = ung[0]
    truoc = _ban_ghi_truoc(ung, PHIEN_SO_SANH)
    dong = {}
    for r in f.get("laiSuatThiTruongNganHangs") or []:
        k = " ".join(str(r.get("thoihan") or "").lower().split())
        if k in KY_HAN:
            dong[KY_HAN[k][0]] = r
    out = []
    for k, (ma, ten) in KY_HAN.items():
        r = dong.get(ma)
        if r is None:
            out.append(M.thieu(ma, "%/năm", M.NOT_PUBLISHED, M.NHNN,
                               f"NHNN không đăng kỳ hạn {ten} cho ngày {ngay.strftime('%d/%m/%Y')}", retrieved_at, _ten(ten)))
            continue
        v = _so(r.get("laiSuatBQLienNganHang"))
        status, ghi_chu = M.AVAILABLE, None
        if v is None or not 0 < v <= 30:
            status, ghi_chu = M.INVALID, f"giá trị '{r.get('laiSuatBQLienNganHang')}' không hợp lệ"
        out.append(M.quan_sat(
            ma, v if status == M.AVAILABLE else None, "%/năm", ngay.isoformat(), M.iso(dang), retrieved_at,
            M.NHNN, TRANG_LNH, status=status, effective_date=ngay.isoformat(), ten=_ten(ten), ghi_chu=ghi_chu,
            doanh_so_ty_dong=_so(r.get("doanhSo")), ma_ban_ghi_nhnn=it.get("id"),
            ngay_sua_nhnn=M.iso(_gio_vn(it.get("dateModified"))), api_url=API.format(MA_LNH),
            **_so_sanh(truoc, k, v if status == M.AVAILABLE else None)))
    return out


PHIEN_SO_SANH = 5  # so với bản ghi 5 phiên trước (khoảng 1 tuần) để agent thấy xu hướng, không chỉ một con số


def _ban_ghi_truoc(ung: list, n: int):
    """Bản ghi thứ n tính từ mới nhất (mỗi ngày giao dịch một bản ghi). Không đủ thì None (không đoán)."""
    ngay_khac = []
    for x in ung:
        if not ngay_khac or x[0] != ngay_khac[-1][0]:
            ngay_khac.append(x)
    return ngay_khac[n] if len(ngay_khac) > n else None


def _so_sanh(truoc, ky_han: str, v: float | None) -> dict:
    if truoc is None or v is None:
        return {}
    for r in truoc[3].get("laiSuatThiTruongNganHangs") or []:
        if " ".join(str(r.get("thoihan") or "").lower().split()) == ky_han:
            cu = _so(r.get("laiSuatBQLienNganHang"))
            if cu is None or not 0 < cu <= 30:
                return {}
            return {"so_sanh_ngay": truoc[0].isoformat(), "so_sanh_gia_tri": cu,
                    "thay_doi_diem_pct": round(v - cu, 2)}
    return {}


def lay_lnh(get, now: dt.datetime | None = None) -> list[dict]:
    t = M.bay_gio()
    try:
        b = get(URL_LNH)
    except Exception as e:  # noqa: BLE001
        return _thieu_tat_ca(M.SOURCE_UNAVAILABLE, f"không truy cập được dữ liệu liên ngân hàng NHNN ({str(e)[:80]})", t)
    return doc_lnh(b, t, now)


# ------------------------------------------------------------------ trang lãi suất NHNN quy định (đối chiếu)
def doc_lsdh(b: bytes | str, retrieved_at=None) -> dict:
    """JSON trang 'Lãi suất NHNN quy định' -> {mã: {gia_tri, van_ban, ngay_ap_dung_trang, tieu_de}}.
    Chỉ dùng để ĐỐI CHIẾU với file cấu hình, không thay thế file cấu hình."""
    retrieved_at = retrieved_at or M.bay_gio()
    try:
        items = json.loads(b).get("items") or []
    except (ValueError, AttributeError):
        return {"_loi": "NHNN trả về không phải JSON đúng cấu trúc", "retrieved_at": M.iso(retrieved_at)}
    if not items:
        return {"_loi": "trang lãi suất NHNN quy định không có bản ghi", "retrieved_at": M.iso(retrieved_at)}
    it = max(items, key=lambda x: x.get("datePublished") or "")
    f = _truong(it)
    out = {"retrieved_at": M.iso(retrieved_at), "url": TRANG_LSDH, "tieu_de": it.get("title"),
           "ngay_ap_dung_trang": (_gio_vn(f.get("ngayApDung")).date().isoformat() if f.get("ngayApDung") else None),
           "ngay_sua_nhnn": M.iso(_gio_vn(it.get("dateModified")))}
    for r in f.get("banglaiSuats") or []:
        ma = LOAI_LSDH.get(" ".join(str(r.get("loaiLaiSuat") or "").lower().split()))
        if ma:
            out[ma] = {"gia_tri": _so(r.get("giaTri")), "van_ban": r.get("vanBanQuyetDinh")}
    return out


def lay_lsdh(get) -> dict:
    t = M.bay_gio()
    try:
        return doc_lsdh(get(URL_LSDH), t)
    except Exception as e:  # noqa: BLE001
        return {"_loi": f"không truy cập được trang lãi suất NHNN ({str(e)[:80]})", "retrieved_at": M.iso(t)}
