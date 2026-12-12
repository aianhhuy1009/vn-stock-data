#!/usr/bin/env python3
"""
API dữ liệu cho n8n, đúng hợp đồng trong /n8n/HUONG_DAN.md:

    GET /analyze?symbol=FPT     header X-API-Key: <DATA_API_KEY>
    GET /health                 (không cần khóa, dùng để ping giữ Render không ngủ)
    POST /telegram/<bí mật>     webhook bot Telegram (bot.py), tự đăng ký khi có TELEGRAM_BOT_TOKEN
    GET  /  và /web/...         webapp cho nhóm nhỏ (web.py, thư mục web/)

Chạy:   DATA_API_KEY=xxx python api.py         (PORT mặc định 8000, Render tự đặt PORT)
Chỉ dùng thư viện chuẩn của Python, khởi động nhanh, không cần FastAPI.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import bot
import fetch_data as fd
import vi_mo
import web

API_KEY = os.getenv("DATA_API_KEY", "")
CACHE_TTL = int(os.getenv("RESULT_CACHE_TTL", "600"))   # 10 phút
SYMBOL_RE = re.compile(r"^[A-Z0-9]{3,4}$")

_cache: dict[str, tuple[float, int, dict]] = {}
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


# ---------------------------------------------------------------- CIR ngân hàng (PR riêng, 12-12-2026)
# Hợp đồng cũ không đưa CIR sang fa.ratios, nên chấm FA và webapp luôn thấy CIR thiếu. Đây CHỈ sửa bước chuyển
# dữ liệu: không đổi ngưỡng hay công thức chấm FA. Anh chốt 12-12-2026: CIR dùng chấm là CIR 4 quý (TTM) =
# tổng chi phí hoạt động 4 quý / tổng thu nhập hoạt động 4 quý, không gồm dự phòng (fin_metrics.cir_ttm).
# CIR của bảng chỉ số VCI (nhãn TTM nhưng thực chất là số MỘT quý) chỉ để hiển thị xu hướng, không chấm.
# Có thể đổi điểm FA ngân hàng (nhóm hiệu quả), nên theo D12 v5.0.1 để sau cờ, mặc định TẮT:
# CIR_HOP_DONG=1 mới đưa CIR sang. Tắt cờ là quay về đúng hợp đồng cũ (rollback).
CIR_KHOANG_HOP_LY = (5.0, 200.0)   # %: ngoài khoảng này coi là sai đơn vị hoặc số lỗi, không dùng


def cir_hop_dong_bat() -> bool:
    return os.environ.get("CIR_HOP_DONG", "0") == "1"


def cir_mot_quy(raw) -> dict:
    """Kiểm và quy đổi CIR một quý của bảng chỉ số VCI (CHỈ để hiển thị). Trả {trang_thai, gia_tri, ly_do}.
    - MISSING: thiếu hoặc không đọc được số.  - INVALID: bằng 0, hoặc ngoài 5-200% sau quy đổi (nghi sai đơn vị,
      ví dụ 3157 vì đã nhân 100 hai lần); không đoán lại số.
    - VALID: dạng thập phân (|x| <= 1,5, ví dụ 0,3157) quy ra % (31,57); số âm lấy trị tuyệt đối (quy ước dấu)."""
    try:
        x = None if raw is None or isinstance(raw, bool) else float(raw)
    except (TypeError, ValueError):
        x = None
    if x is None or x != x:
        return {"trang_thai": "MISSING", "gia_tri": None, "ly_do": "bảng chỉ số VCI không có CIR"}
    x = abs(x)
    if x == 0:
        return {"trang_thai": "INVALID", "gia_tri": None, "ly_do": "CIR bằng 0"}
    if x <= 1.5:
        x *= 100
    lo, hi = CIR_KHOANG_HOP_LY
    if not lo <= x <= hi:
        return {"trang_thai": "INVALID", "gia_tri": None,
                "ly_do": f"CIR {x:g}% ngoài khoảng {lo:g}-{hi:g}%, nghi sai đơn vị"}
    return {"trang_thai": "VALID", "gia_tri": round(x, 2), "ly_do": None}


def chuan_hoa_cir(s: dict) -> dict:
    """CIR đưa vào hợp đồng. Trả {trang_thai, gia_tri, ky, chi_phi_4q, thu_nhap_4q, ly_do, cir_quy_pct, ...};
    chỉ trang_thai VALID mới được đưa sang fa.ratios.cir_pct (là CIR 4 quý).
    - KHONG_AP_DUNG: không phải ngân hàng, kể cả khi nguồn có cột CIR.
    - MISSING: chưa tính được CIR 4 quý (thiếu quý, thiếu dòng BCTC). Không thay bằng CIR một quý hay 3 quý.
    - INVALID: số 4 quý lỗi (xem fin_metrics.cir_ttm).
    cir_quy_pct: CIR một quý của VCI, chỉ hiển thị xu hướng, không bao giờ dùng chấm."""
    raw = (s.get("valuation") or {}).get("cir_pct")
    if s.get("sector_type") != "bank":
        return {"trang_thai": "KHONG_AP_DUNG", "gia_tri": None, "ly_do": "không phải ngân hàng",
                "gia_tri_nguon": raw}
    q = cir_mot_quy(raw)
    t = (s.get("fin") or {}).get("cir") or {"trang_thai": "MISSING", "ly_do": "chưa tính được CIR 4 quý"}
    out = {k: t.get(k) for k in ("trang_thai", "gia_tri", "ky", "chi_phi_4q", "thu_nhap_4q", "ly_do",
                                 "cach_tinh")}
    if out["trang_thai"] != "VALID":
        out["gia_tri"] = None
    out.update(cir_quy_pct=q["gia_tri"], cir_quy_trang_thai=q["trang_thai"], gia_tri_nguon=raw)
    return out


def to_contract(s: dict, cir: bool | None = None) -> tuple[int, dict]:
    """Đổi output của fetch_data sang đúng hợp đồng n8n. cir=None: theo cờ CIR_HOP_DONG (mặc định tắt)."""
    ta, fin, val = s.get("ta", {}), s.get("fin", {}), s.get("valuation", {})
    has_price = "close" in ta
    if not has_price and not fin.get("quarters"):
        errs = s.get("meta", {}).get("errors", {})
        # Không có giá lẫn BCTC: nếu các nguồn đều trả rỗng (không lỗi mạng) thì coi là mã không tồn tại
        net_err = any(re.search(r"timeout|connection|http|ssl|max retries", str(e), re.I)
                      for e in errs.values())
        if net_err:
            return 502, {"ok": False, "error": "SOURCE_ERROR",
                         "message": "Nguồn dữ liệu không phản hồi", "detail": errs}
        return 404, {"ok": False, "error": "SYMBOL_NOT_FOUND",
                     "message": f"Không tìm thấy mã {s.get('symbol')}"}

    icb = s.get("icb", {})
    levels = [icb[k] for k in ("l2", "l3", "l4") if k in icb]
    quarters = [{"q": q.pop("p"), "revenue": q.pop("rev", None), "net_profit": q.pop("npat", None), **q}
                for q in (dict(x) for x in fin.get("quarters", []))]
    ratio_keys = ("pe", "pb", "ps", "ev_ebitda", "roe_pct", "roa_pct", "eps", "bvps", "mcap_bn",
                  "de", "net_margin_pct", "current_ratio", "nim_pct", "casa_pct", "npl_pct",
                  "llr_pct", "car_pct", "period")
    ratios = {("roe" if k == "roe_pct" else "roa" if k == "roa_pct" else k): val[k]
              for k in ratio_keys if k in val}
    meta = s.get("meta", {})
    if cir if cir is not None else cir_hop_dong_bat():
        kq_cir = chuan_hoa_cir(s)
        if kq_cir["trang_thai"] == "VALID":
            ratios["cir_pct"] = kq_cir["gia_tri"]
        if kq_cir["trang_thai"] != "KHONG_AP_DUNG":
            meta = {**meta, "cir_chuyen_doi": kq_cir}   # truy vết, không sửa dict meta của snapshot
    body = {
        "ok": True,
        "symbol": s["symbol"],
        "exchange": s.get("company", {}).get("exchange"),
        "name": s.get("company", {}).get("name"),
        "sector_type": s.get("sector_type"),
        "icb": {"level1": levels[0] if levels else None,
                "level2": levels[1] if len(levels) > 1 else None,
                "level3": levels[2] if len(levels) > 2 else None},
        "price": {"close": ta.get("close"), "change_pct": ta.get("chg_1d_pct"),
                  "date": ta.get("date")} if has_price else None,
        "fa": {"unit": "ty_dong", "quarters": quarters, "npat_ttm": fin.get("npat_ttm"),
               "cfo_ttm": fin.get("cfo_ttm"), "cfo_to_npat": fin.get("cfo_to_npat"),
               "ratios": ratios,
               # v4.1: chỉ số tổng hợp nhiều quý (Python tính), quý bất thường, kiểm tra dữ liệu
               "chi_so": fin.get("chi_so") or {}, "bat_thuong": fin.get("bat_thuong") or [],
               "so_quy": fin.get("so_quy", 0), "lien_tiep": fin.get("lien_tiep"),
               "so_quy_nguon": fin.get("so_quy_nguon"), "so_quy_luu": fin.get("so_quy_luu"),
               "so_quy_hop_le": fin.get("so_quy_hop_le"),
               "loai_so": fin.get("loai_so"), "cong_bo": fin.get("cong_bo")},
        "valuation": {
            "pe_5y_avg": val.get("pe_5y_avg"), "pb_5y_avg": val.get("pb_5y_avg"),
            "pe_5y_n": val.get("pe_5y_n"), "pb_5y_n": val.get("pb_5y_n"),
            # v4.1: trung vị lịch sử (dùng để so), số quan sát hợp lệ / tổng, nguồn
            **{k: val.get(k) for k in ("pe_hist_med", "pb_hist_med", "pe_hist_tong", "pb_hist_tong",
                                       "pe_hist_nguon", "pb_hist_nguon")},
            "pe_industry": None,  # [GĐ] chưa có nguồn P/E ngành, để null
            "vci_view": s.get("vci_view") or None,  # khuyến nghị + giá mục tiêu của VCI
        },
        "ta": ({"date": ta.get("date"), "close": ta["close"], "ema9": ta["ema9"], "wma45": ta["wma45"],
                "chg_1d_pct": ta.get("chg_1d_pct"), "rsi14": ta["rsi14"], "volume": ta["vol"], "vol_avg20": ta["vol_ma20"],
                "vol_ratio": ta["vol_ratio"], "support": ta["support"],
                "resistance": ta["resistance"], "trend": ta["trend"], "cross_5d": ta["cross_5d"],
                "chg_20d_pct": ta["chg_20d_pct"], "gia_nhay_bat_thuong": ta.get("gia_nhay_bat_thuong") or [],
                "nguon_gia": ta.get("nguon_gia"), "gia_dieu_chinh": ta.get("gia_dieu_chinh"),
                "khoi_luong_dieu_chinh": ta.get("khoi_luong_dieu_chinh"),
                "vsa_volume_unreliable": ta.get("vsa_volume_unreliable"),
                "khoi_luong_ghi_chu": ta.get("khoi_luong_ghi_chu"), "su_kien_co_phieu": ta.get("su_kien_co_phieu") or [],
                "high_20d": ta["high_20d"], "low_20d": ta["low_20d"],
                "high_60d": ta["high_60d"], "low_60d": ta["low_60d"], "high_52w": ta["high_52w"],
                "low_52w": ta["low_52w"], "vsa": ta.get("vsa"),
                "phien_dang_giao_dich": ta.get("phien_dang_giao_dich")} if has_price else {"loi": ta.get("error")}),
        "chart": ta.get("chart"),  # chỉ webapp dùng; agents.build_inputs không gửi cho AI
        # dấu hiệu báo trước (thử nghiệm, chưa kiểm chứng): chỉ hiển thị; không gửi AI, không vào điểm FA
        "dau_hieu_bao_truoc": s.get("dau_hieu"),
        "meta": meta,
    }
    return 200, body


def analyze(symbol: str) -> tuple[int, dict]:
    now = time.time()
    hit = _cache.get(symbol)
    if hit and now - hit[0] < CACHE_TTL:
        return hit[1], {**hit[2], "cached": True}
    with _locks_guard:
        lock = _locks.setdefault(symbol, threading.Lock())
    with lock:  # 2 người hỏi cùng mã cùng lúc chỉ gọi nguồn 1 lần
        hit = _cache.get(symbol)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return hit[1], {**hit[2], "cached": True}
        code, body = to_contract(fd.get_snapshot(symbol))
        if code in (200, 404):
            _cache[symbol] = (time.time(), code, body)
        return code, body


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: dict):
        raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"), default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        if u.path == "/health":
            if os.getenv("VI_MO", "on").lower() != "off":
                vi_mo.lam_moi_nen()  # làm ấm đệm số vĩ mô ở luồng nền (lượt ping 10 phút)
            return self._send(200, {"ok": True})
        if web.handle_get(self, u.path):  # webapp: trang + /web/api/*
            return
        if u.path == "/":
            return self._send(200, {"ok": True})
        if u.path == "/vimo":  # bảng số vĩ mô chính thức (cần khóa như /analyze)
            if not API_KEY or not hmac.compare_digest(self.headers.get("X-API-Key", ""), API_KEY):
                return self._send(401, {"ok": False, "error": "UNAUTHORIZED"})
            return self._send(200, {"ok": True, "vi_mo": vi_mo.bang_hien_thi(bot.vi_mo_bang())})
        if u.path != "/analyze":
            return self._send(404, {"ok": False, "error": "NOT_FOUND"})
        if not API_KEY or not hmac.compare_digest(self.headers.get("X-API-Key", ""), API_KEY):
            return self._send(401, {"ok": False, "error": "UNAUTHORIZED"})
        sym = (parse_qs(u.query).get("symbol", [""])[0]).strip().upper()
        if not SYMBOL_RE.match(sym):
            return self._send(400, {"ok": False, "error": "INVALID_SYMBOL",
                                    "message": "Mã phải gồm 3-4 ký tự"})
        try:
            code, body = analyze(sym)
        except Exception as e:  # noqa: BLE001
            code, body = 500, {"ok": False, "error": "INTERNAL", "message": str(e)[:150]}
        self._send(code, body)

    def do_HEAD(self):  # noqa: N802  (dịch vụ ping như cron-job.org, UptimeRobot hay dùng HEAD)
        self.send_response(200 if urlparse(self.path).path in ("/", "/health") else 404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_OPTIONS(self):  # noqa: N802  (CORS cho webapp đặt ở tên miền khác)
        if not web.handle_options(self, urlparse(self.path).path):
            self._send(404, {"ok": False, "error": "NOT_FOUND"})

    def do_POST(self):  # noqa: N802  (webhook Telegram + API webapp)
        if web.handle_post(self, urlparse(self.path).path):
            return
        if not bot.enabled() or urlparse(self.path).path != bot.WEBHOOK_PATH:
            return self._send(404, {"ok": False, "error": "NOT_FOUND"})
        if not hmac.compare_digest(self.headers.get("X-Telegram-Bot-Api-Secret-Token", ""),
                                   bot.WEBHOOK_SECRET):
            return self._send(401, {"ok": False, "error": "UNAUTHORIZED"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            update = json.loads(self.rfile.read(min(n, 1_000_000)) or b"{}")
        except ValueError:
            return self._send(400, {"ok": False})
        bot.submit_update(update, analyze)
        self._send(200, {"ok": True})

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} {fmt % args}", flush=True)


if __name__ == "__main__":
    if not API_KEY:
        print("CẢNH BÁO: chưa đặt DATA_API_KEY, mọi lệnh /analyze sẽ bị từ chối (401).")
    port = int(os.getenv("PORT", "8000"))
    print(f"Data API chạy ở cổng {port}", flush=True)
    if bot.enabled():
        threading.Timer(3, bot.set_webhook).start()  # đợi server mở cổng rồi đăng ký webhook
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
