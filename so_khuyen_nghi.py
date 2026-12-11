"""
Sổ khuyến nghị bất biến (bước 2, Multi v5.0.1; Anh duyệt nơi lưu 11/12/2026: repo vn-stock-snapshots).

Mỗi khuyến nghị MỚI (bot Telegram hoặc webapp chạy run_pipeline; báo cáo lấy từ đệm không tính) được ghi
thành HAI file mới trong MỘT commit trên nhánh riêng của repo vn-stock-snapshots:

  so_khuyen_nghi/ban_ghi/<YYYY-MM>/<id>.json      bản ghi đọc được: mã, thời điểm, giá tham chiếu, điểm thành
                                                  phần, nhãn, cờ, phiên bản code/luật/cờ bật tắt, mô hình AI
  so_khuyen_nghi/ho_so/<YYYY-MM>/<id>.json.gz     hồ sơ đầy đủ để tái tạo: dữ liệu vào, đầu vào và đầu ra từng
                                                  agent, kết quả Agent 0, chấm FA, quyết định, văn bản CIO

Bất biến: chỉ THÊM file mới, không sửa, không xóa. Trước khi ghi kiểm đường dẫn chưa tồn tại; cập nhật nhánh
bằng fast-forward (force=false), bị lệch thì làm lại từ đầu nhánh mới nhất, không bao giờ ghi đè lịch sử.
Ghi trên nhánh riêng (mặc định so-khuyen-nghi) để không đụng các workflow ảnh chụp đang đẩy lên main.

An toàn cho người dùng: ghi ở luồng nền (1 luồng, tuần tự), mọi lỗi chỉ in log, không bao giờ ném lỗi hay làm
chậm báo cáo. Ghi lỗi thì in dòng "SO_KN_BAN_GHI {json}" vào log Render để còn khôi phục bằng tay.

Biến môi trường (mặc định TẮT, gộp code này không đổi gì cho bot đang chạy):
  SO_KHUYEN_NGHI      1/true/on để bật. Mặc định 0.
  SO_KN_GITHUB_TOKEN  token GitHub chỉ có quyền Contents: Read and write trên repo vn-stock-snapshots. Bí mật.
  SO_KN_REPO          mặc định aianhhuy1009/vn-stock-snapshots
  SO_KN_NHANH         mặc định so-khuyen-nghi (nhánh phải có sẵn)
Chỉ dùng thư viện chuẩn của Python.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

SCHEMA = "so-kn-1"
THU_MUC = "so_khuyen_nghi"
VN_TZ = timezone(timedelta(hours=7))
API = "https://api.github.com"
HTTP_TIMEOUT = 10.0
SO_LAN_THU = 4          # số lần làm lại khi nhánh bị commit khác chen vào (không force)
TOI_DA_CHO = 50         # quá số bản ghi đang chờ thì bỏ (vẫn in log để khôi phục)

# Cờ bật/tắt và thông số KHÔNG bí mật ảnh hưởng kết quả: ghi giá trị (null = không đặt, dùng mặc định trong code).
CO_GHI = ("FA_CTCK_CHUYEN_TIEP", "DAU_HIEU_BAO_TRUOC", "LLM_PROVIDER", "CLAUDE_EFFORT", "MAX_WORDS",
          "SHOW_TIMING", "VI_MO", "VI_MO_CHO", "GEMINI_SEARCH", "GEMINI_THINKING", "GEMINI_FALLBACK_MODELS",
          "CLAUDE_SEARCH_TOOL", "CLAUDE_SEARCH_MAX_USES", "AGENT_TIMEOUT", "CIO_TIMEOUT", "N_QUARTERS",
          "N_STORE", "PRICE_DAYS", "CALL_TIMEOUT", "PYTHON_VERSION", "SO_KHUYEN_NGHI", "SO_KN_REPO", "SO_KN_NHANH")
TIEN_TO_CO = ("CLAUDE_MODEL_", "GEMINI_MODEL_", "CLAUDE_TIMEOUT_")
# Không bao giờ ghi giá trị các biến này (kể cả khi tên khớp tiền tố)
BI_MAT = ("TOKEN", "KEY", "SECRET", "PASSWORD", "REDIS_URL", "ALLOWED_CHAT_IDS", "WEB_ACCESS_CODES")

_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="so-kn")
_cho = 0
_cho_lock = threading.Lock()
_da_bao_thieu_token = False


def bat() -> bool:
    return os.getenv("SO_KHUYEN_NGHI", "0").strip().lower() in ("1", "true", "on", "yes")


def _token() -> str:
    return os.getenv("SO_KN_GITHUB_TOKEN", "").strip()


def _repo() -> str:
    return os.getenv("SO_KN_REPO", "aianhhuy1009/vn-stock-snapshots").strip()


def _nhanh() -> str:
    return os.getenv("SO_KN_NHANH", "so-khuyen-nghi").strip()


def _bi_mat(ten: str) -> bool:
    return any(x in ten.upper() for x in BI_MAT)


def co_bat_tat() -> dict:
    ten = set(CO_GHI) | {k for k in os.environ if k.startswith(TIEN_TO_CO)}
    return {k: os.environ.get(k) for k in sorted(ten) if not _bi_mat(k)}


def _json(o) -> bytes:
    return json.dumps(o, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")).encode("utf-8")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _chon(d: dict | None, keys) -> dict:
    d = d or {}
    return {k: d.get(k) for k in keys if k in d}


def _ai(r: dict | None) -> dict:
    r = r or {}
    return {k: r.get(k) for k in ("ok", "provider", "model", "ms", "error", "tim_kiem") if r.get(k) is not None}


def tao_ban_ghi(sym: str, d: dict, p: dict, *, fa_code: dict | None, kq: dict | None, kenh: str,
                today: str, now: datetime | None = None) -> tuple[dict, dict]:
    """Trả (bản ghi, hồ sơ). Hàm thuần, không gọi mạng."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    vn = now.astimezone(VN_TZ)
    qd, fa, ta, mac = p.get("qd") or {}, p.get("fa") or {}, p.get("ta") or {}, p.get("macro") or {}
    cio, res = p.get("cio") or {}, p.get("res") or {}
    du_lieu_b = _json(d)
    ho_so = {
        "schema": SCHEMA, "ma": sym, "kenh": kenh, "thoi_diem_utc": now.isoformat(timespec="seconds"),
        "du_lieu_vao": d, "dau_vao_agent": p.get("inputs"),
        "ket_qua_agent": {k: (r.get("json") if r.get("ok") else {"loi": r.get("error")}) for k, r in res.items()},
        "fa": fa, "vi_mo": mac, "ky_thuat": ta, "kiem_tra_ta": p.get("chk"), "fa_code": fa_code,
        "kiem_soat": kq, "quyet_dinh": qd, "cio": {"ok": cio.get("ok"), "text": cio.get("text"),
                                                    "error": cio.get("error")},
        "so_lieu_vi_mo_chinh_thuc": p.get("vi_mo"),
    }
    ho_so_b = _json(ho_so)
    ho_so_sha = _sha(ho_so_b)
    rid = f"{now:%Y%m%dT%H%M%SZ}_{sym}_{ho_so_sha[:10]}"
    thang = f"{vn:%Y-%m}"
    try:
        import dau_hieu
        ph_dh = dau_hieu.PHIEN_BAN_CONG_THUC
    except Exception:  # noqa: BLE001
        ph_dh = None
    try:
        import vi_mo
        ph_vm = vi_mo.PHIEN_BAN
    except Exception:  # noqa: BLE001
        ph_vm = None
    fc = fa_code or {}
    price = d.get("price") or {}
    tdh = qd.get("trung_dai_han") or {}
    ban_ghi = {
        "schema": SCHEMA, "id": rid, "kenh": kenh,
        "thoi_diem_utc": now.isoformat(timespec="seconds"), "thoi_diem_vn": vn.isoformat(timespec="seconds"),
        "ngay_phan_tich": today,
        "ma": sym, "ten": d.get("name"), "san": d.get("exchange"), "sector_type": d.get("sector_type"),
        "nganh": fc.get("nhom") or fa.get("nganh") or (d.get("icb") or {}).get("level1"),
        "gia_tham_chieu": {"gia": price.get("close"), "ngay": price.get("date"),
                           "thay_doi_pct": price.get("change_pct"), "don_vi": "nghin_dong",
                           "phien_dang_giao_dich": bool((d.get("ta") or {}).get("phien_dang_giao_dich"))},
        "nhan": {"ngan_han": qd.get("hanh_dong"), "ty_trong": qd.get("ty_trong"),
                 "trung_dai_han": tdh.get("hanh_dong")},
        "diem": {**_chon(fc, ("diem_bctc", "diem_bctc_cu", "diem_tam", "phien_ban_fa", "du_du_lieu", "nhom_thieu",
                              "diem_nhom", "tieu_chi", "khong_cham", "sat_nguong", "chat_luong_loi_nhuan",
                              "dinh_gia", "dinh_gia_so_lieu", "dinh_gia_quy_tac", "na_nganh")),
                 "nguon": "python" if fa_code else "agent_fa"},
        "co_do": {"co_do_nang": fc.get("co_do_nang"), "ly_do": fc.get("co_do_nang_ly_do"),
                  "vi_mo_rui_ro_dn_nang": (qd.get("vi_mo_kiem_tra") or {}).get("rui_ro_dn_nang"),
                  "vi_mo_rui_ro_dn_chua_xac_nhan": (qd.get("vi_mo_kiem_tra") or {}).get("rui_ro_dn_chua_xac_nhan")},
        "ky_thuat": {**_chon(ta, ("xu_huong", "dong_tien", "rsi", "phuong_an", "entry", "sl", "tp")),
                     "kiem_tra": p.get("chk")},
        "quyet_dinh": qd,
        "chat_luong_du_lieu": _chon(kq, ("data_quality", "bctc_valid", "gia_valid", "valuation_valid",
                                         "technical_valid", "gia_cu", "so_quy", "so_quy_hop_le", "loi_du_lieu",
                                         "canh_bao", "khong_cham", "pham_vi_duoc_phan_tich", "moc_du_lieu")),
        "du_lieu_vao": {"sha256": _sha(du_lieu_b),
                        "bctc_ky": ((kq or {}).get("moc_du_lieu") or {}).get("bctc_ky"),
                        "bctc_cong_bo": ((kq or {}).get("moc_du_lieu") or {}).get("bctc_cong_bo"),
                        "nguon": (kq or {}).get("nguon")},
        "ai": {**{k: _ai(r) for k, r in res.items()}, "cio": _ai(cio)},
        "phien_ban": {"commit": os.getenv("RENDER_GIT_COMMIT") or "dev",
                      "dich_vu": os.getenv("RENDER_SERVICE_NAME"),
                      "fa_ctck": fc.get("phien_ban_fa"), "dau_hieu": ph_dh, "vi_mo": ph_vm,
                      "co_bat_tat": co_bat_tat()},
        "ho_so": {"duong_dan": f"{THU_MUC}/ho_so/{thang}/{rid}.json.gz", "sha256": ho_so_sha},
    }
    return ban_ghi, ho_so


# ---------------- ghi lên GitHub (Git Data API) ----------------

class LoiGhi(Exception):
    pass


def _http(method: str, url: str, body: dict | None = None) -> tuple[int, dict]:
    """Thay được trong test. Không bao giờ in token."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {_token()}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "vn-stock-data-so-khuyen-nghi",
        **({"Content-Type": "application/json"} if data else {})})
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:  # noqa: BLE001
            return e.code, {}


def _goi(method: str, path: str, body: dict | None = None, ok=(200, 201)) -> dict:
    code, j = _http(method, f"{API}/repos/{_repo()}{path}", body)
    if code not in ok:
        raise LoiGhi(f"{method} {path.split('?')[0]} -> {code} {str(j.get('message', ''))[:120]}")
    return j


def day_len(ban_ghi: dict, ho_so: dict) -> str:
    """Tạo 1 commit chỉ THÊM 2 file mới trên nhánh sổ. Trả sha commit. Ném LoiGhi khi không ghi được."""
    rid, thang = ban_ghi["id"], ban_ghi["thoi_diem_vn"][:7]
    p_bg = f"{THU_MUC}/ban_ghi/{thang}/{rid}.json"
    p_hs = ban_ghi["ho_so"]["duong_dan"]
    bg_b = json.dumps(ban_ghi, ensure_ascii=False, indent=1, sort_keys=True, default=str).encode() + b"\n"
    hs_b = gzip.compress(_json(ho_so), mtime=0)
    blobs = {}
    for path, b in ((p_bg, bg_b), (p_hs, hs_b)):
        blobs[path] = _goi("POST", "/git/blobs", {"content": base64.b64encode(b).decode(), "encoding": "base64"})["sha"]
    ref = "heads/" + urllib.parse.quote(_nhanh(), safe="/")
    for lan in range(1, SO_LAN_THU + 1):
        dau = _goi("GET", f"/git/ref/{ref}")["object"]["sha"]
        cay = _goi("GET", f"/git/commits/{dau}")["tree"]["sha"]
        for path in (p_bg, p_hs):  # bất biến: không bao giờ ghi đè file đã có
            code, _ = _http("GET", f"{API}/repos/{_repo()}/contents/{urllib.parse.quote(path)}?ref={dau}")
            if code != 404:
                raise LoiGhi(f"{path} đã tồn tại hoặc không kiểm được ({code}): không ghi đè")
        cay_moi = _goi("POST", "/git/trees", {"base_tree": cay, "tree": [
            {"path": path, "mode": "100644", "type": "blob", "sha": sha} for path, sha in blobs.items()]})["sha"]
        cm = _goi("POST", "/git/commits", {
            "message": f"Sổ khuyến nghị: {ban_ghi['ma']} {ban_ghi['nhan'].get('ngan_han')} "
                       f"/ {ban_ghi['nhan'].get('trung_dai_han')} ({ban_ghi['kenh']}, {ban_ghi['thoi_diem_vn']})",
            "tree": cay_moi, "parents": [dau]})["sha"]
        code, j = _http("PATCH", f"{API}/repos/{_repo()}/git/refs/{ref}", {"sha": cm, "force": False})
        if code == 200:
            return cm
        if code not in (409, 422):
            raise LoiGhi(f"PATCH ref -> {code} {str(j.get('message', ''))[:120]}")
        time.sleep(0.5 * lan)  # có commit khác vừa vào nhánh: làm lại trên đầu nhánh mới, không force
    raise LoiGhi(f"nhánh liên tục bị lệch sau {SO_LAN_THU} lần")


def _in_ban_ghi(ban_ghi: dict, ly_do: str) -> None:
    print(f"SO_KN_LOI {ban_ghi.get('id')}: {ly_do}", flush=True)
    print("SO_KN_BAN_GHI " + json.dumps(ban_ghi, ensure_ascii=False, sort_keys=True, default=str), flush=True)


def _viec(ban_ghi: dict, ho_so: dict) -> None:
    global _cho
    try:
        cm = day_len(ban_ghi, ho_so)
        print(f"SO_KN_OK {ban_ghi['id']} commit {cm[:10]}", flush=True)
    except Exception as e:  # noqa: BLE001
        _in_ban_ghi(ban_ghi, str(e)[:200])
    finally:
        with _cho_lock:
            _cho -= 1


def ghi(sym: str, d: dict, p: dict, *, fa_code: dict | None = None, kq: dict | None = None,
        kenh: str = "khac", today: str | None = None) -> str | None:
    """Gọi sau khi có khuyến nghị. Không bao giờ ném lỗi, không chờ mạng. Trả id bản ghi (hoặc None khi tắt)."""
    global _cho, _da_bao_thieu_token
    if not bat():
        return None
    try:
        today = today or datetime.now(VN_TZ).strftime("%Y-%m-%d")
        ban_ghi, ho_so = tao_ban_ghi(sym, d, p, fa_code=fa_code, kq=kq, kenh=kenh, today=today)
    except Exception as e:  # noqa: BLE001
        print(f"SO_KN_LOI {sym}: không tạo được bản ghi ({str(e)[:200]})", flush=True)
        return None
    try:
        if not _token():
            if not _da_bao_thieu_token:
                print("SO_KN_LOI: SO_KHUYEN_NGHI bật nhưng thiếu SO_KN_GITHUB_TOKEN, chỉ in bản ghi ra log", flush=True)
                _da_bao_thieu_token = True
            _in_ban_ghi(ban_ghi, "thiếu token")
            return ban_ghi["id"]
        with _cho_lock:
            if _cho >= TOI_DA_CHO:
                day = True
            else:
                day, _cho = False, _cho + 1
        if day:
            _in_ban_ghi(ban_ghi, f"quá {TOI_DA_CHO} bản ghi đang chờ")
            return ban_ghi["id"]
        _pool.submit(_viec, ban_ghi, ho_so)
    except Exception as e:  # noqa: BLE001
        print(f"SO_KN_LOI {sym}: {str(e)[:200]}", flush=True)
    return ban_ghi["id"]


def cho_xong(timeout: float = 30.0) -> bool:
    """Chờ luồng nền ghi hết (dùng trong test và công cụ, không dùng trong luồng phục vụ người dùng)."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        with _cho_lock:
            if _cho <= 0:
                return True
        time.sleep(0.02)
    return False
