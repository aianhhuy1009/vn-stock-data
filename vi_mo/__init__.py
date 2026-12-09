"""Số vĩ mô chính thức cho bot (Anh duyệt 09/12/2026): tỷ giá trung tâm (NHNN), CPI (Cục Thống kê),
lãi suất điều hành (file cấu hình có nguồn xác nhận, đối chiếu tự động với trang NHNN), lãi suất bình quân liên ngân
hàng (JSON công khai của NHNN). Python lấy số, AI chỉ diễn giải. 0 token.

Không lấy từ Vietstock, CafeF hay ngân hàng thương mại. Thiếu số thì ghi rõ trạng thái, không thay bằng 0.
Chỉ dùng thư viện chuẩn (chạy trên Render và trong repo vn-stock-snapshots).
"""
from __future__ import annotations

import datetime as dt
import html as H
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import kho, kiem_cu, lai_suat, nguon_lnh, nguon_nhnn, nguon_nso
from . import mo_hinh as M

PHIEN_BAN = "vi-mo-1"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
TIMEOUT = 10.0


def http_get(url: str, timeout: float = TIMEOUT) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "vi,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def thu_thap(get=http_get, now: dt.datetime | None = None) -> list[dict]:
    """Lấy mới toàn bộ (không đệm). Dùng cho lượt chạy hằng ngày và khi đệm của bot hết hạn."""
    now = now or M.bay_gio()
    with ThreadPoolExecutor(4) as ex:
        f_tg = ex.submit(nguon_nhnn.lay_ty_gia, get)
        f_cpi = ex.submit(nguon_nso.lay_cpi, get)
        f_lnh = ex.submit(nguon_lnh.lay_lnh, get, now)
        f_ls = ex.submit(nguon_lnh.lay_lsdh, get)
        tg, (cpi, _bai), lnh, lsdh = f_tg.result(), f_cpi.result(), f_lnh.result(), f_ls.result()
    return ghep([tg], cpi, lnh, lsdh, now)


def ghep(ty_gia: list[dict], cpi: list[dict], lnh: list[dict], lsdh: dict | None, now: dt.datetime) -> list[dict]:
    """Bảng đầy đủ: tỷ giá, CPI, liên ngân hàng, lãi suất điều hành (đã đối chiếu trang NHNN), chỉ tiêu chưa có nguồn."""
    return (danh_gia(ty_gia, cpi, now) + danh_gia_lnh(lnh, now)
            + lai_suat.doi_chieu(lai_suat.tai_ngay(now.date()), lsdh) + nguon_nhnn.chua_co_nguon(now))


def danh_gia_lnh(lnh: list[dict], now: dt.datetime) -> list[dict]:
    """Point-in-time (chỉ số đã đăng trước lúc phân tích) và số cũ: quá 3 ngày làm việc từ ngày giao dịch -> STALE."""
    out = []
    for o in lnh:
        if o.get("value") is not None and o.get("published_at") and M.thoi_diem(o["published_at"]) > now:
            o = M.thieu(o["indicator"], o["unit"], M.NOT_PUBLISHED, M.NHNN,
                        "số liên ngân hàng mới nhất đăng sau thời điểm phân tích", o.get("retrieved_at"), o.get("ten"))
        out.append(kiem_cu.danh_gia_ty_gia(o, now))
    return out


def danh_gia(ty_gia: list[dict], cpi: list[dict], now: dt.datetime) -> list[dict]:
    """Áp quy tắc số cũ và point-in-time (chỉ giữ số đã công bố trước thời điểm phân tích)."""
    out = []
    for o in ty_gia:
        out.append(kiem_cu.danh_gia_ty_gia(o, now))
    cpi = [o for o in cpi if not o.get("published_at") or M.thoi_diem(o["published_at"]) <= now]
    cpi, chua = kiem_cu.danh_gia_cpi(cpi, now)
    out += cpi + ([chua] if chua else [])
    return out


# ------------------------------------------------------------------ đệm cho bot (Render Key Value)
_KHOA = "vimo:" + PHIEN_BAN
_TTL = {"ty_gia": 6 * 3600, "cpi": 24 * 3600, "lnh": 6 * 3600, "lsdh": 24 * 3600}
_TTL_CUOI = 45 * 86400  # bản tốt gần nhất: dùng khi nguồn lỗi, vẫn bị đánh giá số cũ
_khoa_lam_moi = threading.Lock()


def _phan(ten: str, ham, store, get) -> list[dict]:
    k = f"{_KHOA}:{ten}"
    try:
        v = store.get_json(k)
        if v:
            return v
    except Exception:  # noqa: BLE001
        pass
    ds = ham(get)
    ok = any(o.get("value") is not None or (o.get("du_lieu") and not o["du_lieu"].get("_loi")) for o in ds)
    try:
        if ok:
            store.set_json(k, ds, _TTL[ten])
            store.set_json(k + ":cuoi", ds, _TTL_CUOI)
        else:
            cuoi = store.get_json(k + ":cuoi")
            if cuoi:  # nguồn lỗi: dùng bản tốt gần nhất, ghi rõ, đánh giá số cũ bình thường
                ly = "; ".join(o.get("ghi_chu", "") for o in ds if o.get("ghi_chu"))[:120]
                ds = [{**o, "ghi_chu": f"lần lấy {M.iso(M.bay_gio())[:16]} lỗi ({ly}); dùng số đã lưu"} for o in cuoi]
            store.set_json(k, ds, 900)  # nguồn lỗi: thử lại sau 15 phút, không gọi dồn
    except Exception:  # noqa: BLE001
        pass
    return ds


def bang_hien_tai(store=None, get=http_get, now: dt.datetime | None = None) -> list[dict]:
    """Bảng số dùng cho báo cáo lúc này, có đệm. Không bao giờ ném lỗi."""
    now = now or M.bay_gio()
    if store is None:
        import store as store  # noqa: PLW0127  (module store.py của bot)
    try:
        with ThreadPoolExecutor(4) as ex:
            f1 = ex.submit(_phan, "ty_gia", lambda g: [nguon_nhnn.lay_ty_gia(g)], store, get)
            f2 = ex.submit(_phan, "cpi", lambda g: nguon_nso.lay_cpi(g)[0], store, get)
            f3 = ex.submit(_phan, "lnh", lambda g: nguon_lnh.lay_lnh(g), store, get)
            f4 = ex.submit(_phan, "lsdh", lambda g: [_goi_lsdh(nguon_lnh.lay_lsdh(g))], store, get)
            tg, cpi, lnh, ls = f1.result(), f2.result(), f3.result(), f4.result()
        return ghep(tg, cpi, lnh, _mo_lsdh(ls), now)
    except Exception as e:  # noqa: BLE001
        return [M.thieu("vi_mo", "", M.SOURCE_UNAVAILABLE, None, f"lỗi lấy số vĩ mô ({str(e)[:80]})")]


def _goi_lsdh(d: dict) -> dict:
    return {"indicator": "_lsdh", "value": None, "du_lieu": d}


def _mo_lsdh(ds: list[dict] | None) -> dict | None:
    return next((o.get("du_lieu") for o in ds or [] if o.get("indicator") == "_lsdh"), None)


def bang_tu_dem(store, now: dt.datetime | None = None) -> list[dict]:
    """Chỉ đọc đệm (không gọi mạng): bản còn hạn, không có thì bản tốt gần nhất. Dùng khi không kịp chờ tải."""
    now = now or M.bay_gio()
    phan = {}
    for ten in ("ty_gia", "cpi", "lnh", "lsdh"):
        v = None
        for k in (f"{_KHOA}:{ten}", f"{_KHOA}:{ten}:cuoi"):
            try:
                v = store.get_json(k)
            except Exception:  # noqa: BLE001
                v = None
            if v:
                break
        if v:
            phan[ten] = v
            continue
        ly = "đang tải lần đầu, chưa có số trong bộ nhớ đệm"
        phan[ten] = {
            "ty_gia": lambda: [M.thieu("usd_vnd_central", "VND/USD", M.SOURCE_UNAVAILABLE, M.NHNN, ly)],
            "cpi": lambda: [M.thieu("cpi_yoy", "%", M.SOURCE_UNAVAILABLE, M.CTK, ly)],
            "lnh": lambda: nguon_lnh._thieu_tat_ca(M.SOURCE_UNAVAILABLE, ly, None),
            "lsdh": lambda: [_goi_lsdh({"_loi": ly})],
        }[ten]()
    return ghep(phan["ty_gia"], phan["cpi"], phan["lnh"], _mo_lsdh(phan["lsdh"]), now)


def lam_moi_nen(store=None) -> None:
    """Gọi từ /health: làm ấm đệm ở luồng nền để báo cáo không phải chờ tải trang NHNN."""
    if not _khoa_lam_moi.acquire(blocking=False):
        return

    def chay():
        try:
            bang_hien_tai(store)
        finally:
            _khoa_lam_moi.release()
    threading.Thread(target=chay, daemon=True).start()


# ------------------------------------------------------------------ trình bày
def _tim(bang: list[dict], ma: str) -> dict | None:
    return next((o for o in bang if o.get("indicator") == ma), None)


def _so(v: float, le: int = 2) -> str:
    s = f"{v:,.{le}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s.rstrip("0").rstrip(",") if "," in s else s


def _dau(v: float) -> str:
    return ("+" if v > 0 else "") + _so(v)


def _ngay(s: str | None) -> str:
    return dt.date.fromisoformat(s[:10]).strftime("%d/%m") if s else "?"


def _ky(ref: str | None) -> str:
    return f"{ref[5:7]}/{ref[:4]}" if ref and len(ref) == 7 else (ref or "?")


def dong_telegram(bang: list[dict]) -> str | None:
    """Một dòng ngắn cho Telegram (do Python viết, CIO không sửa)."""
    if not bang:
        return None
    p = []
    tg = _tim(bang, "usd_vnd_central")
    if tg and tg.get("value") is not None:
        cu = " (số cũ)" if tg["status"] == M.STALE else ""
        p.append(f"tỷ giá trung tâm {_so(tg['value'], 0)} đồng/USD (Ngân hàng Nhà nước, áp dụng {_ngay(tg['effective_date'])}){cu}")
    elif tg:
        p.append("tỷ giá trung tâm: " + M.TEN_TRANG_THAI[tg["status"]])
    cy = _tim(bang, "cpi_yoy")
    if cy and cy.get("value") is not None:
        cu = " (số cũ)" if cy["status"] == M.STALE else ""
        p.append(f"CPI {_ky(cy['reference_period'])} {_dau(cy['value'])}% so với cùng kỳ "
                 f"(Cục Thống kê, công bố {_ngay(cy['published_at'])}){cu}")
    elif cy:
        p.append("CPI: " + M.TEN_TRANG_THAI[cy["status"]])
    rf = _tim(bang, "refinancing_rate")
    if rf and rf.get("value") is not None:
        cu = " (cần rà soát)" if rf["status"] == M.STALE else ""
        p.append(f"lãi suất tái cấp vốn {_so(rf['value'])}% (từ {dt.date.fromisoformat(rf['effective_date']).strftime('%d/%m/%Y')}){cu}")
    on = _tim(bang, "interbank_on")
    if on and on.get("value") is not None:
        cu = " (số cũ)" if on["status"] == M.STALE else ""
        p.append(f"lãi suất liên ngân hàng qua đêm {_so(on['value'])}% (ngày {_ngay(on['effective_date'])}){cu}")
    else:
        p.append("lãi suất liên ngân hàng: " + M.TEN_TRANG_THAI[on["status"] if on else M.NOT_AVAILABLE])
    return "🌐 <i>Vĩ mô chính thức: " + H.escape("; ".join(p), quote=False) + "</i>"


def cho_agent(bang: list[dict]) -> list[dict]:
    """Bảng gọn cho Agent Vĩ mô (không gửi 11 nhóm hàng để tiết kiệm token, trừ khi có số)."""
    giu = ("usd_vnd_central", "usd_vnd_interbank", "cpi_mom", "cpi_yoy", "cpi_vs_dec", "cpi_ytd_avg",
           "core_inflation_yoy", "core_inflation_ytd_avg", "refinancing_rate", "rediscount_rate",
           "overnight_lending_rate", "interbank_on", "interbank_1w", "interbank_1m")
    out = []
    for o in bang:
        if o.get("indicator") not in giu:
            continue
        out.append({k: v for k, v in {
            "chi_tieu": o.get("ten") or o["indicator"], "gia_tri": o.get("value"), "don_vi": o.get("unit"),
            "ky": o.get("reference_period"), "ngay_cong_bo": (o.get("published_at") or "")[:10] or None,
            "ngay_ap_dung": o.get("effective_date"), "van_ban": o.get("document_number"),
            "nguon": o.get("source_name"), "loai_nguon": o.get("source_status"), "trang_thai": o.get("status"),
            "doanh_so_ty_dong": o.get("doanh_so_ty_dong"), "doi_chieu_nhnn": o.get("doi_chieu_nhnn"),
            "so_voi_truoc": (f"{'+' if o['thay_doi_diem_pct'] > 0 else ''}{o['thay_doi_diem_pct']:g} điểm % so với "
                             f"{o['so_sanh_ngay']} ({o['so_sanh_gia_tri']:g}%)") if o.get("thay_doi_diem_pct") is not None
            and o.get("value") is not None else None,
            "ghi_chu": o.get("ghi_chu")}.items()
            if v is not None})
    return out


def bang_hien_thi(bang: list[dict]) -> list[dict]:
    """Cho webapp và lệnh /vimo: mỗi dòng có tên, giá trị chữ, kỳ, ngày, nguồn, trạng thái."""
    out = []
    for o in bang:
        v = o.get("value")
        if v is None:
            gt = M.TEN_TRANG_THAI.get(o.get("status"), "")
        elif o.get("unit") == "VND/USD":
            gt = f"{_so(v, 0)} đồng/USD"
        elif o.get("unit") == "%":
            gt = f"{_dau(v)}%"
        elif o.get("unit") == "%/năm":
            gt = f"{_so(v)}%/năm"
        else:
            gt = _so(v, 2)
        out.append({"ma": o["indicator"], "ten": o.get("ten") or o["indicator"], "gia_tri": gt,
                    "ky": o.get("reference_period"), "ngay_cong_bo": (o.get("published_at") or "")[:10] or None,
                    "ngay_ap_dung": o.get("effective_date"), "van_ban": o.get("document_number"),
                    "nguon": o.get("source_name"), "url": o.get("source_url"), "trang_thai": o.get("status"),
                    "loai_nguon": o.get("source_status"), "nguon_xac_nhan": o.get("nguon_xac_nhan"),
                    "trang_thai_chu": M.TEN_TRANG_THAI.get(o.get("status")), "ghi_chu": o.get("ghi_chu"),
                    "doanh_so": (f"{_so(o['doanh_so_ty_dong'], 0)} tỷ đồng" if o.get("doanh_so_ty_dong") is not None else None),
                    "doi_chieu_nhnn": {"KHOP": "khớp trang NHNN", "LECH": "lệch trang NHNN, cần rà soát",
                                       "NHNN_KHONG_DANG": "trang NHNN không đăng mức này",
                                       "CHUA_DOI_CHIEU": "chưa đối chiếu được trang NHNN"}.get(o.get("doi_chieu_nhnn")),
                    "ghi_chu_doi_chieu": o.get("ghi_chu_doi_chieu")})
    return out
