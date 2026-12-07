"""
Bot Telegram phân tích cổ phiếu VN, chạy ngay trong dịch vụ api.py (không cần n8n).

Luồng: Telegram webhook -> kiểm tra mã -> lấy dữ liệu (fetch_data, cùng tiến trình)
       -> 3 agent Gemini song song (FA, Vĩ mô + Google Search, Kỹ thuật)
       -> agent CIO (Gemini) -> gửi báo cáo <= 220 từ về Telegram.

Biến môi trường bắt buộc:
  TELEGRAM_BOT_TOKEN   token lấy từ @BotFather
  GEMINI_API_KEY       khóa lấy ở aistudio.google.com/apikey
  ALLOWED_CHAT_IDS     chat id được dùng bot, cách nhau bằng dấu phẩy.
                       Để trống: bot chỉ trả lời "chat id của bạn là ..." để bạn điền vào.
Tùy chọn (đổi model không cần sửa code):
  GEMINI_MODEL_FA / _MACRO / _TA / _CIO, GEMINI_THINKING (low), GEMINI_SEARCH (true), AGENT_TIMEOUT (12), CIO_TIMEOUT (15),
  MAX_WORDS (220), SHOW_TIMING (true), PUBLIC_URL (mặc định RENDER_EXTERNAL_URL do Render tự đặt).
Chỉ dùng thư viện chuẩn của Python.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "").strip()
ALLOWED = {s.strip() for s in os.getenv("ALLOWED_CHAT_IDS", "").split(",") if s.strip()}

MODEL = {
    "fa": os.getenv("GEMINI_MODEL_FA", "gemini-3.5-flash-lite"),
    "macro": os.getenv("GEMINI_MODEL_MACRO", "gemini-3.5-flash-lite"),
    "ta": os.getenv("GEMINI_MODEL_TA", "gemini-3.5-flash-lite"),
    "cio": os.getenv("GEMINI_MODEL_CIO", "gemini-3.5-flash-lite"),
}
THINKING = os.getenv("GEMINI_THINKING", "low").strip()
# Model dự phòng khi model chính quá tải (503), lỗi máy chủ, hết hạn mức riêng của model hoặc không tồn tại
# Lần lượt thử khi model chính quá tải (503), lỗi máy chủ, hết hạn mức riêng của model hoặc không tồn tại.
FALLBACK_MODELS = [m.strip() for m in os.getenv(
    "GEMINI_FALLBACK_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash").split(",") if m.strip()]
RETRY_CODES = (404, 429, 500, 502, 503, 504)
SEARCH = os.getenv("GEMINI_SEARCH", "true").lower() != "false"
AGENT_TIMEOUT = float(os.getenv("AGENT_TIMEOUT", "12"))
CIO_TIMEOUT = float(os.getenv("CIO_TIMEOUT", "15"))
MAX_WORDS = int(os.getenv("MAX_WORDS", "220"))
SHOW_TIMING = os.getenv("SHOW_TIMING", "true").lower() != "false"

# Đường dẫn webhook và secret suy ra từ token: không cần thêm biến môi trường nào.
_h = hashlib.sha256(f"tg-webhook:{TOKEN}".encode()).hexdigest()
WEBHOOK_PATH = f"/telegram/{_h[:24]}"
WEBHOOK_SECRET = _h[24:56]

_PROMPT_DIR = Path(__file__).resolve().parent / "prompts"
PROMPTS = {k: (_PROMPT_DIR / f"{k}.txt").read_text(encoding="utf-8").strip()
           for k in ("fa", "macro", "ta", "cio")}

VN_TZ = timezone(timedelta(hours=7))
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9]{2}$")
HELP = ("Gửi mã cổ phiếu 3 ký tự (VD: FPT, VCB, HPG) để nhận báo cáo phân tích trong khoảng 15 giây.\n"
        "/kiemtra: kiểm tra khóa Gemini và model nào dùng được.")

_search_off_until = 0.0              # tạm tắt Google Search sau khi bị 429
_seen: dict[int, float] = {}          # chống xử lý trùng khi Telegram gửi lại
_seen_lock = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=8)


def enabled() -> bool:
    return bool(TOKEN)


# ---------------------------------------------------------------- HTTP tiện ích
def _post_json(url: str, body: dict, headers: dict | None = None, timeout: float = 10) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:  # noqa: BLE001
            return e.code, {}


def tg(method: str, **params) -> tuple[int, dict]:
    return _post_json(f"https://api.telegram.org/bot{TOKEN}/{method}", params, timeout=10)


def send(chat_id: int, text: str) -> None:
    code, res = tg("sendMessage", chat_id=chat_id, text=text, parse_mode="HTML",
                   disable_web_page_preview=True)
    if code != 200:  # HTML lỗi thì gửi lại dạng thuần
        tg("sendMessage", chat_id=chat_id, text=re.sub(r"</?(b|i|u|code)>", "", html.unescape(text)))


def set_webhook() -> None:
    base = (os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")
    if not (TOKEN and base):
        print("Bot: thiếu TELEGRAM_BOT_TOKEN hoặc PUBLIC_URL, bỏ qua đăng ký webhook", flush=True)
        return
    code, res = tg("setWebhook", url=base + WEBHOOK_PATH, secret_token=WEBHOOK_SECRET,
                   allowed_updates=["message"], drop_pending_updates=False, max_connections=10)
    print(f"Bot: setWebhook -> {code} {res.get('description', '')}", flush=True)


# ---------------------------------------------------------------- văn bản
def safe_html(t: str) -> str:
    """Escape mọi thứ trừ thẻ <b> <i> <u> <code> (để 'RSI < 30' không làm Telegram lỗi)."""
    parts = re.split(r"(</?(?:b|i|u|code)>)", str(t))
    return "".join(p if i % 2 else html.escape(p, quote=False) for i, p in enumerate(parts))


def clip(text: str, limit: int = MAX_WORDS) -> str:
    out, n = [], 0
    for line in str(text).strip().split("\n"):
        w = line.split()
        if n + len(w) <= limit:
            out.append(line); n += len(w); continue
        if limit - n > 5:
            out.append(" ".join(w[: limit - n]) + "…")
        break
    return "\n".join(out)


def parse_symbol(raw: str) -> str | None:
    words = re.sub(r"^/\w+\s*", "", raw.strip()).lstrip("$").split()
    if len(words) != 1:
        return None
    s = words[0].upper()
    return s if SYMBOL_RE.match(s) else None


def parse_json(text: str) -> dict | None:
    t = re.sub(r"```(?:json)?", "", text or "", flags=re.I)
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        return json.loads(t[a: b + 1])
    except ValueError:
        return None


# ---------------------------------------------------------------- Gemini
def quota_reason(res: dict) -> str:
    """Rút gọn thông báo 429 của Google, VD: 'free tier = 0 cho gemini-x' hoặc 'hết lượt/ngày'."""
    msg = str((res.get("error") or {}).get("message", ""))
    model = re.search(r"model:\s*([\w.\-]+)", msg)
    model = f" ({model.group(1)})" if model else ""
    if re.search(r"limit:\s*0\b", msg):
        return f"model không có hạn mức miễn phí{model}"
    if re.search(r"per_?day|PerDay|requests_per_day", msg, re.I):
        return f"hết lượt trong ngày{model}"
    if re.search(r"exceeded your current quota", msg, re.I):
        return f"không có trong gói miễn phí hoặc đã hết hạn mức{model}"
    if re.search(r"per_?minute|PerMinute", msg, re.I):
        return f"quá số lượt mỗi phút{model}"
    return ("vượt hạn mức " + msg[:100]).strip()


def _gemini_call(model: str, body: dict, timeout: float) -> tuple[int, dict]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    return _post_json(url, body, {"x-goog-api-key": GEMINI_KEY}, timeout=timeout)


def gemini(agent: str, payload: dict, *, search: bool = False, want_json: bool = True,
           timeout: float = AGENT_TIMEOUT) -> dict:
    """Trả về {"ok", "text"/"json", "error", "ms", "quota"?}. Không bao giờ ném lỗi."""
    t0 = time.time()
    model = MODEL[agent]
    gen: dict = {"maxOutputTokens": 4096}
    if THINKING:
        gen["thinkingConfig"] = {"thinkingLevel": THINKING}
    if want_json and not search:
        gen["responseMimeType"] = "application/json"
    body = {"systemInstruction": {"parts": [{"text": PROMPTS[agent]}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(payload, ensure_ascii=False, default=str)}]}],
            "generationConfig": gen}
    global _search_off_until
    if search and SEARCH and time.time() > _search_off_until:
        body["tools"] = [{"google_search": {}}]
    left = lambda: max(3.0, timeout - (time.time() - t0))  # noqa: E731
    try:
        code, res = _gemini_call(model, body, timeout)
        if code == 400 and "thinking" in json.dumps(res).lower():  # model không nhận thinkingLevel
            gen.pop("thinkingConfig", None)
            code, res = _gemini_call(model, body, left())
        if code == 429 and "tools" in body:
            # Tìm kiếm Google trên Gemini 3+ không có trong gói miễn phí: chạy lại không tìm kiếm
            print(f"Bot: {agent} 429 khi dùng Google Search ({quota_reason(res)}), chạy lại không tìm kiếm", flush=True)
            _search_off_until = time.time() + 3600  # tạm tắt 1 giờ để khỏi tốn lượt gọi hỏng
            body.pop("tools")
            body["contents"][0]["parts"][0]["text"] = json.dumps(
                {**payload, "ghi_chu": "Không tìm kiếm được tin mới: chỉ đánh giá vĩ mô chung, "
                                       "để tin_chinh rỗng, không bịa tin."}, ensure_ascii=False, default=str)
            code, res = _gemini_call(model, body, left())
        # Quá tải/lỗi: thử lại model chính sau 1 giây (chỉ với 5xx), rồi lần lượt các model dự phòng
        tried = {model}
        queue = ([model] if code >= 500 else []) + [m for m in FALLBACK_MODELS if m != model]
        for nxt in queue:
            if code not in RETRY_CODES or timeout - (time.time() - t0) < 4:
                break
            if nxt == model:
                time.sleep(1)
            elif nxt in tried:
                continue
            print(f"Bot: {agent} {model} lỗi HTTP {code}, thử {nxt}", flush=True)
            model = nxt
            tried.add(nxt)
            if THINKING:
                gen["thinkingConfig"] = {"thinkingLevel": THINKING}
            code, res = _gemini_call(model, body, left())
            if code == 400 and "thinking" in json.dumps(res).lower():
                gen.pop("thinkingConfig", None)
                code, res = _gemini_call(model, body, left())
    except Exception as e:  # noqa: BLE001  (timeout, mất mạng)
        msg = "timeout" if "timed out" in str(e).lower() else str(e)[:80]
        return {"ok": False, "error": msg, "ms": int((time.time() - t0) * 1000)}
    ms = int((time.time() - t0) * 1000)
    if code != 200:
        if code == 429:
            return {"ok": False, "error": quota_reason(res), "quota": True, "ms": ms}
        if code == 503:
            return {"ok": False, "error": f"{model} quá tải (503)", "ms": ms}
        return {"ok": False, "error": f"HTTP {code} {str(res.get('error', {}).get('message', ''))[:80]}", "ms": ms}
    parts = ((res.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not want_json:
        return {"ok": bool(text.strip()), "text": text, "error": "trả rỗng", "ms": ms}
    j = parse_json(text)
    if not j:
        fin = ((res.get("candidates") or [{}])[0].get("finishReason") or "")
        print(f"Bot: {agent} JSON lỗi (finish={fin}): {text[:300]!r}", flush=True)
        return {"ok": False, "error": f"JSON lỗi{' ' + fin if fin and fin != 'STOP' else ''}", "ms": ms}
    return {"ok": True, "json": j, "ms": ms}


def diagnose() -> str:
    """Lệnh /kiemtra: gọi thử từng model với 1 câu ngắn, báo model nào dùng được."""
    lines = ["🔧 Kiểm tra khóa Gemini:"]
    tests = [(m, False) for m in dict.fromkeys([*MODEL.values(), *FALLBACK_MODELS])] + \
            ([(MODEL["macro"], True)] if SEARCH else [])
    def one(model, search):
        body = {"contents": [{"role": "user", "parts": [{"text": "Trả lời đúng 1 chữ: OK"}]}],
                "generationConfig": {"maxOutputTokens": 256}}
        if search:
            body["tools"] = [{"google_search": {}}]
        t0 = time.time()
        try:
            code, res = _gemini_call(model, body, 15)
        except Exception as e:  # noqa: BLE001
            return f"❌ {model}{' + Search' if search else ''}: {str(e)[:60]}"
        tag = f"{model}{' + Google Search' if search else ''}"
        if code == 200:
            return f"✅ {tag}: OK ({time.time() - t0:.1f}s)"
        if code == 429:
            return f"❌ {tag}: {quota_reason(res)}"
        if code == 503:
            return f"⏳ {tag}: đang quá tải (503), thử lại sau"
        return f"❌ {tag}: HTTP {code} {str((res.get('error') or {}).get('message', ''))[:80]}"
    for line in _pool.map(lambda t: one(*t), tests):
        lines.append(html.escape(line, quote=False))
    lines.append("Mỗi báo cáo dùng 4 lượt. Đổi model bằng biến GEMINI_MODEL_FA/_MACRO/_TA/_CIO trên Render.")
    return "\n".join(lines)


def ta_check(ta: dict) -> dict | None:
    """Kỷ luật giao dịch tính bằng code: SL <= 7%, R:R >= 1:2."""
    try:
        en = ta.get("entry")
        en = [float(x) for x in (en if isinstance(en, list) else [en])]
        e = (en[0] + en[-1]) / 2
        sl = float(ta["sl"])
        tp = ta.get("tp")
        tp = float(tp[0] if isinstance(tp, list) else tp)
    except (TypeError, ValueError, KeyError, IndexError):
        return None
    if not (e > 0 and 0 < sl < e and tp > 0):
        return None
    sl_pct, rr = (e - sl) / e * 100, (tp - e) / (e - sl)
    return {"sl_pct": round(sl_pct, 1), "rr": round(rr, 2), "dat_sl": sl_pct <= 7, "dat_rr": rr >= 2}


def fallback_report(sym: str, fa: dict, mac: dict, ta: dict, chk: dict | None, reason: str) -> str:
    e = lambda v: html.escape(str("?" if v is None else v), quote=False)  # noqa: E731
    lst = lambda v: "; ".join(str(i) for i in (v or [])[:2])  # noqa: E731
    lines = [f"<b>📊 {sym}</b> – báo cáo nhanh (dự phòng: {e(reason)})"]
    if "loi" not in fa:
        lines.append(f"🏢 FA: điểm {e(fa.get('diem_bctc'))}/10, định giá {e(fa.get('dinh_gia'))}. {e(lst(fa.get('co_do')))}")
    if "loi" not in mac:
        lines.append(f"🌏 Vĩ mô: {e(mac.get('tac_dong'))}. {e(lst(mac.get('yeu_to')))}")
    if "loi" not in ta:
        ent = "–".join(str(x) for x in ta.get("entry") or ["?"]) if isinstance(ta.get("entry"), list) else e(ta.get("entry"))
        tp = "/".join(str(x) for x in ta.get("tp") or ["?"]) if isinstance(ta.get("tp"), list) else e(ta.get("tp"))
        extra = f" (SL -{chk['sl_pct']}%, R:R 1:{chk['rr']})" if chk else ""
        lines.append(f"📈 TA: {e(ta.get('xu_huong'))}, dòng tiền {e(ta.get('dong_tien'))}. "
                     f"Entry {e(ent)} | SL {e(ta.get('sl'))} | TP {e(tp)}{extra}")
    lines.append("⚠️ Chỉ mang tính tham khảo, không phải khuyến nghị đầu tư.")
    return clip("\n".join(lines))


# ---------------------------------------------------------------- phân tích
def analyze_symbol(sym: str, data_fn) -> str:
    """data_fn(sym) -> (http_code, body) như api.analyze. Trả về văn bản HTML gửi Telegram."""
    t0 = time.time()
    try:
        code, d = data_fn(sym)
    except Exception as e:  # noqa: BLE001
        return f"⚠️ Lỗi khi lấy dữ liệu {sym}: {html.escape(str(e)[:80])}. Thử lại sau."
    if code == 404:
        return f"❌ Không tìm thấy mã {sym} trên HOSE/HNX/UPCOM. Kiểm tra lại mã giúp mình nhé."
    if code != 200 or not d.get("ok", True):
        return f"⚠️ Nguồn dữ liệu đang lỗi ({html.escape(str(d.get('message') or code)[:80])}). Thử lại sau ít phút."

    today = datetime.now(VN_TZ).strftime("%Y-%m-%d")
    meta = {"ma": sym, "san": d.get("exchange"), "ten": d.get("name"), "nganh": d.get("icb"),
            "loai": d.get("sector_type"), "gia": d.get("price")}
    fa_ = d.get("fa") or {}
    inputs = {
        "fa": {**meta, "bctc": fa_.get("quarters"), "npat_ttm": fa_.get("npat_ttm"),
               "dinh_gia": {**(fa_.get("ratios") or {}), **(d.get("valuation") or {})}},
        "macro": {**meta, "ngay": today},
        "ta": {**meta, "ky_thuat": d.get("ta")},
    }
    futs = {
        "fa": _pool.submit(gemini, "fa", inputs["fa"]),
        "macro": _pool.submit(gemini, "macro", inputs["macro"], search=True),
        "ta": _pool.submit(gemini, "ta", inputs["ta"]),
    }
    res = {k: f.result() for k, f in futs.items()}
    out = {k: (r["json"] if r["ok"] else {"loi": r["error"]}) for k, r in res.items()}
    fa, mac, ta = out["fa"], out["macro"], out["ta"]
    print(f"Bot {sym}: agent ms " + ", ".join(f"{k}={r['ms']}{'' if r['ok'] else '!' + r['error']}"
                                              for k, r in res.items()), flush=True)

    if not any(r["ok"] for r in res.values()):
        if any(r.get("quota") for r in res.values()):
            why = "; ".join(dict.fromkeys(r["error"] for r in res.values()))
            return ("⚠️ Gemini báo vượt hạn mức: " + html.escape(why, quote=False) +
                    "\nGõ /kiemtra để xem model nào dùng được. Hạn mức ngày reset khoảng 15h giờ VN.")
        return f"⚠️ Cả 3 agent phân tích {sym} đều lỗi ({html.escape(res['fa']['error'])}). Thử lại sau ít phút."

    chk = ta_check(ta) if "loi" not in ta else None
    payload = {"ma": sym, "ten": d.get("name"), "san": d.get("exchange"), "gia": d.get("price"),
               "fa": fa, "vi_mo": mac, "ky_thuat": ta, "kiem_tra_ta": chk}
    left = max(5.0, CIO_TIMEOUT)
    cio = gemini("cio", payload, want_json=False, timeout=left)
    if cio["ok"]:
        text = clip(safe_html(cio["text"]))
    else:
        text = fallback_report(sym, fa, mac, ta, chk, "CIO " + cio["error"])
    names = {"fa": "FA", "macro": "Vĩ mô", "ta": "Kỹ thuật"}
    failed = [f"{names[k]}: {r['error']}" for k, r in res.items() if not r["ok"]]
    if failed:  # để biết vì sao thiếu phần nào mà không cần đọc log Render
        text += "\n⚙️ Thiếu " + html.escape("; ".join(failed), quote=False)[:200]
    if SHOW_TIMING:
        text += f"\n⏱ {time.time() - t0:.1f}s"
    return text


def handle_update(update: dict, data_fn) -> None:
    uid = update.get("update_id")
    with _seen_lock:
        now = time.time()
        for k in [k for k, t in _seen.items() if now - t > 600]:
            _seen.pop(k, None)
        if uid in _seen:
            return
        _seen[uid] = now
    msg = update.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    raw = (msg.get("text") or "").strip()
    if not chat_id:
        return
    if not ALLOWED:
        send(chat_id, f"Chat id của bạn là <code>{chat_id}</code>.\nĐặt nó vào biến ALLOWED_CHAT_IDS "
                      "trên Render để bật bot (bot đang tắt với mọi người để giữ hạn mức Gemini).")
        return
    if str(chat_id) not in ALLOWED:
        return
    if re.match(r"^/\s*kiemtra\b", raw, re.I):
        send(chat_id, diagnose() if GEMINI_KEY else "⚠️ Chưa đặt GEMINI_API_KEY trên Render.")
        return
    if not raw or re.match(r"^/(start|help)\b", raw, re.I):
        send(chat_id, HELP)
        return
    sym = parse_symbol(raw)
    if not sym:
        send(chat_id, f"❌ \"{html.escape(raw[:20], quote=False)}\" không phải mã cổ phiếu hợp lệ.\n{HELP}")
        return
    if not GEMINI_KEY:
        send(chat_id, "⚠️ Chưa đặt GEMINI_API_KEY trên Render.")
        return
    tg("sendChatAction", chat_id=chat_id, action="typing")
    try:
        text = analyze_symbol(sym, data_fn)
    except Exception as e:  # noqa: BLE001
        text = f"⚠️ Lỗi không mong muốn khi phân tích {sym}: {html.escape(str(e)[:80])}"
    send(chat_id, text)


def submit_update(update: dict, data_fn) -> None:
    """Gọi từ handler HTTP: trả 200 cho Telegram ngay, xử lý ở luồng nền."""
    threading.Thread(target=handle_update, args=(update, data_fn), daemon=True).start()
