"""
Bot Telegram phân tích cổ phiếu VN, chạy ngay trong dịch vụ api.py (không cần n8n).

Luồng: Telegram webhook -> kiểm tra mã -> lấy dữ liệu (fetch_data, cùng tiến trình)
       -> 3 agent song song (FA, Vĩ mô + tìm tin, Kỹ thuật): Claude Haiku nếu có ANTHROPIC_API_KEY,
          lỗi thì lùi về Gemini (llm_claude.py)
       -> agent CIO (Claude Sonnet, dự phòng Gemini) -> gửi báo cáo <= 360 từ về Telegram.

Biến môi trường bắt buộc:
  TELEGRAM_BOT_TOKEN   token lấy từ @BotFather
  ANTHROPIC_API_KEY    khóa Claude lấy ở platform.claude.com (có thì dùng Claude trước)
  GEMINI_API_KEY       khóa lấy ở aistudio.google.com/apikey (dự phòng; cần ít nhất 1 trong 2 khóa)
  LLM_PROVIDER         auto (mặc định) | claude | gemini
  ALLOWED_CHAT_IDS     chat id được dùng bot, cách nhau bằng dấu phẩy.
                       Để trống: bot chỉ trả lời "chat id của bạn là ..." để bạn điền vào.
Prompt và thông số từng agent (model, thinking, số token, timeout, Search) nằm trong agents/<ten>/.
Tùy chọn (ghi đè agents/<ten>/config.json, không cần sửa code):
  GEMINI_MODEL_FA / _MACRO / _TA / _CIO, GEMINI_THINKING (low), GEMINI_SEARCH (true), AGENT_TIMEOUT (12), CIO_TIMEOUT (15),
  MAX_WORDS (360), SHOW_TIMING (true), PUBLIC_URL (mặc định RENDER_EXTERNAL_URL do Render tự đặt).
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
from concurrent.futures import TimeoutError as FutTimeout
from datetime import datetime, timedelta, timezone

import agents
import llm_claude
import so_khuyen_nghi
import store
from dau_hieu import hien_thi as dau_hieu_hien_thi
import viet_tat
import vi_mo

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "").strip()
ALLOWED = {s.strip() for s in os.getenv("ALLOWED_CHAT_IDS", "").split(",") if s.strip()}

AGENTS = agents.load_all()            # agents/<ten>/: prompt.txt, config.json, schema
MODEL = {k: a["model"] for k, a in AGENTS.items()}
PROMPTS = {k: a["prompt"] for k, a in AGENTS.items()}
# Lần lượt thử khi model chính quá tải (503), lỗi máy chủ, hết hạn mức riêng của model hoặc không tồn tại.
FALLBACK_MODELS = [m.strip() for m in os.getenv(
    "GEMINI_FALLBACK_MODELS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash").split(",") if m.strip()]
RETRY_CODES = (404, 429, 500, 502, 503, 504)
SEARCH = os.getenv("GEMINI_SEARCH", "true").lower() != "false"
# auto: dùng Claude khi có ANTHROPIC_API_KEY, lỗi thì lùi về Gemini. claude | gemini: ép một bên.
PROVIDER = os.getenv("LLM_PROVIDER", "auto").strip().lower()
MAX_WORDS = int(os.getenv("MAX_WORDS", "360"))  # Anh 09/12: nới từ 220 để mục 1-3 không bị cắt khi dòng cuối dài
SHOW_TIMING = os.getenv("SHOW_TIMING", "true").lower() != "false"

# Đường dẫn webhook và secret suy ra từ token: không cần thêm biến môi trường nào.
_h = hashlib.sha256(f"tg-webhook:{TOKEN}".encode()).hexdigest()
WEBHOOK_PATH = f"/telegram/{_h[:24]}"
WEBHOOK_SECRET = _h[24:56]

VN_TZ = timezone(timedelta(hours=7))
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9]{2}$")
HELP = ("Gửi mã cổ phiếu 3 ký tự (VD: FPT, VCB, HPG) để nhận báo cáo phân tích trong khoảng 15 giây.\n"
        "/kiemtra: kiểm tra khóa Claude/Gemini và model nào dùng được.\n"
        "/vimo: tỷ giá trung tâm, CPI, lãi suất điều hành kèm nguồn và ngày.")

KHONG_TIM_KIEM = ("Không tìm kiếm được tin mới: chỉ đánh giá vĩ mô chung, "
                  "để tin_chinh rỗng, không bịa tin.")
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


def _giu(l: str) -> bool:
    """Dòng không được bỏ khi rút gọn: tiêu đề, kết luận, Vì sao, Cờ đỏ, dòng do Python in (⏸, Entry, VSA, 🚪)."""
    t = l.lstrip()
    return (not t.startswith("•")) or any(k in t for k in ("Vì sao", "Cờ đỏ", "⏸", "🟢", "Mẫu VSA", "Biến số ngành"))


def rut_gon(text: str, limit: int = MAX_WORDS) -> str:
    """Rút gọn theo DÒNG (08/12, ảnh HAH): bỏ cả gạch đầu dòng diễn giải dài nhất của AI cho tới khi vừa,
    không cắt giữa câu. Chỉ khi vẫn quá dài mới dùng clip."""
    lines = str(text).strip().split("\n")
    n = lambda: sum(len(l.split()) for l in lines)  # noqa: E731
    while n() > limit:
        bo = [i for i, l in enumerate(lines) if not _giu(l) and not _gach_cuoi_cua_muc(lines, i)]
        if not bo:
            break
        lines.pop(max(bo, key=lambda i: (len(lines[i].split()), i)))
    # 09/12 (ảnh ORS): vẫn dài thì mới bỏ gạch cuối cùng của một mục (trước đây mục 2 bị bỏ sạch, chỉ còn tiêu đề)
    # Anh 11/12: mục 2 (vĩ mô) phải còn trong mọi trường hợp: gạch cuối của mục 2 không bao giờ bị bỏ
    while n() > limit:
        bo = [i for i, l in enumerate(lines) if not _giu(l) and not _gach_cuoi_muc_vi_mo(lines, i)]
        if not bo:
            break
        lines.pop(max(bo, key=lambda i: (len(lines[i].split()), i)))
    # 09/12 (ảnh GMD): các dòng cuối (vĩ mô chính thức, dấu hiệu BCTC...) dài nên phần CIO còn ít chỗ, clip cắt
    # theo thứ tự dòng làm mất cả mục 1-3 lẫn dòng ⏸/Entry. Bỏ tiếp theo thứ tự ưu tiên thấp trước, luôn giữ
    # phần đầu (tiêu đề, kết luận, Vì sao) và dòng kế hoạch ⏸/🟢 Entry.
    while n() > limit:
        # 11/12: tiêu đề mục 1 giữ khi ngay dưới là dòng cờ đỏ được giữ (cờ đỏ nặng thật hoặc nợ vay/vốn chủ)
        bo = [i for i, l in enumerate(lines) if _uu_tien(l) is not None and not _gach_cuoi_muc_vi_mo(lines, i)
              and not ("1⃣" in l and i + 1 < len(lines) and "Cờ đỏ" in lines[i + 1] and _uu_tien(lines[i + 1]) is None)]
        if not bo:
            break
        lines.pop(min(bo, key=lambda i: (_uu_tien(lines[i]), -i)))
    # Anh 11/12: vẫn quá dài thì rút ngắn gạch mục 2 (giữ tối thiểu 12 từ) thay vì để clip cắt mất mục 3 và dòng ⏸
    if n() > limit:
        j = next((i for i in range(len(lines)) if _gach_cuoi_muc_vi_mo(lines, i)), None)
        if j is not None:
            w = lines[j].split()
            giu = max(12, len(w) - (n() - limit))
            if giu < len(w):
                lines[j] = " ".join(w[:giu]).rstrip(",;:") + "…"
    # 11/12 (kiểm trường hợp xấu nhất): vẫn quá dài thì rút ngắn dòng Vì sao (giữ tối thiểu 20 từ) thay vì để clip
    # cắt từ cuối làm mất dòng cờ đỏ, mục 2, mục 3
    if n() > limit:
        j = next((i for i, l in enumerate(lines) if "Vì sao" in l and l.lstrip().startswith("•")), None)
        if j is not None:
            w = lines[j].split()
            giu = max(20, len(w) - (n() - limit))
            if giu < len(w):
                lines[j] = " ".join(w[:giu]).rstrip(",;:") + "…"
    # gạch ━ thừa (hai gạch liền nhau hoặc gạch cuối) sau khi bỏ dòng
    lines = [l for i, l in enumerate(lines)
             if not (l.startswith("━") and (i + 1 == len(lines) or lines[i + 1].startswith("━")))]
    return clip("\n".join(lines), limit)


def _gach_cuoi_cua_muc(lines: list, i: int) -> bool:
    """Gạch đầu dòng i là gạch duy nhất còn lại của mục 1⃣ 2⃣ 3⃣ chứa nó."""
    if not lines[i].lstrip().startswith("•"):
        return False
    a = i
    while a > 0 and lines[a - 1].lstrip().startswith("•"):
        a -= 1
    if a == 0 or not any(k in lines[a - 1] for k in ("1⃣", "2⃣", "3⃣")):
        return False
    b = i
    while b + 1 < len(lines) and lines[b + 1].lstrip().startswith("•"):
        b += 1
    return a == b  # mục chỉ còn đúng gạch này (dòng Cờ đỏ, ⏸ cũng tính là nội dung của mục)


def _gach_cuoi_muc_vi_mo(lines: list, i: int) -> bool:
    """Gạch i là gạch duy nhất còn lại của mục 2⃣ (vĩ mô)."""
    if not _gach_cuoi_cua_muc(lines, i):
        return False
    a = i
    while lines[a - 1].lstrip().startswith("•"):
        a -= 1
    return "2⃣" in lines[a - 1]


def _uu_tien(l: str) -> int | None:
    """Thứ tự bỏ khi phải rút gọn sâu (số nhỏ bỏ trước). None = không bỏ."""
    t = l.lstrip()
    if "⏸" in t or "🟢" in t or "Vì sao" in t or t.startswith("━"):
        return None
    if "Cờ đỏ nặng:" in t and ("Cờ đỏ nặng:</i> Không có" not in t or "Nợ vay/vốn chủ:" in t):
        # Anh 11/12: đừng để điểm tổng che lấp rủi ro: dòng có cờ đỏ nặng thật, hoặc dòng mang nợ vay/vốn chủ
        # của công ty chứng khoán (ngưỡng 1,5 đang N/A), không bị bỏ
        return None
    # Anh 11/12: tiêu đề mục 2 (vĩ mô) không bao giờ bị bỏ; tiêu đề mục 3 cũng giữ để dòng ⏸ không bị treo
    # dưới mục 2. Vẫn quá dài thì clip cắt từ cuối.
    for k, v in (("Biến số ngành", 0), ("Mẫu VSA", 1), ("Cờ đỏ", 3), ("1⃣", 4)):
        if k in t:
            return v
    return None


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


def gemini(agent: str, payload: dict, *, search: bool | None = None, want_json: bool | None = None,
           timeout: float | None = None) -> dict:
    """Trả về {"ok", "text"/"json", "error", "ms", "quota"?}. Không bao giờ ném lỗi.
    Mặc định lấy search/want_json/timeout từ agents/<agent>/config.json."""
    t0 = time.time()
    cfg = AGENTS[agent]
    search = cfg["google_search"] if search is None else search
    want_json = cfg["json_output"] if want_json is None else want_json
    timeout = cfg["timeout_s"] if timeout is None else timeout
    model = MODEL[agent]
    thinking = cfg.get("thinking") or ""
    gen: dict = {"maxOutputTokens": int(cfg["max_output_tokens"])}
    if cfg.get("temperature") is not None:
        gen["temperature"] = cfg["temperature"]
    if thinking:
        gen["thinkingConfig"] = {"thinkingLevel": thinking}
    if want_json and not search:
        gen["responseMimeType"] = "application/json"
    body = {"systemInstruction": {"parts": [{"text": PROMPTS[agent]}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(payload, ensure_ascii=False, default=str)}]}],
            "generationConfig": gen}
    global _search_off_until
    if search and SEARCH and time.time() > _search_off_until:
        body["tools"] = [{"google_search": {}}]
    elif search:
        # Muốn tìm kiếm nhưng đang tắt (429 trước đó): báo agent không bịa tin
        body["contents"][0]["parts"][0]["text"] = json.dumps(
            {**payload, "ghi_chu": KHONG_TIM_KIEM}, ensure_ascii=False, default=str)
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
                {**payload, "ghi_chu": KHONG_TIM_KIEM}, ensure_ascii=False, default=str)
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
            if thinking:
                gen["thinkingConfig"] = {"thinkingLevel": thinking}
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
    cand = (res.get("candidates") or [{}])[0]
    parts = (cand.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    # Tìm kiếm thật sự đã chạy: có công cụ trong lượt gọi cuối VÀ Gemini trả groundingMetadata có truy vấn/nguồn
    gm = cand.get("groundingMetadata") or {}
    tim_kiem = bool("tools" in body and (gm.get("webSearchQueries") or gm.get("groundingChunks")))
    if not want_json:
        return {"ok": bool(text.strip()), "text": text, "error": "trả rỗng", "ms": ms, "tim_kiem": tim_kiem}
    j = parse_json(text)
    if not j:
        fin = cand.get("finishReason") or ""
        print(f"Bot: {agent} JSON lỗi (finish={fin}): {text[:300]!r}", flush=True)
        return {"ok": False, "error": f"JSON lỗi{' ' + fin if fin and fin != 'STOP' else ''}", "ms": ms}
    return {"ok": True, "json": j, "ms": ms, "tim_kiem": tim_kiem}


def use_claude() -> bool:
    return PROVIDER != "gemini" and llm_claude.enabled()


def run_agent(agent: str, payload: dict, *, timeout: float | None = None) -> dict:
    """Gọi 1 agent: Claude trước (nếu có khóa), lỗi thì lùi về Gemini. Không ném lỗi."""
    cfg = AGENTS[agent]
    if use_claude():
        t = float(os.getenv("CLAUDE_TIMEOUT_" + agent.upper(), "") or cfg.get("claude_timeout_s") or timeout
                  or cfg["timeout_s"])
        r = llm_claude.call(agent, cfg, PROMPTS[agent], payload, search=bool(cfg["google_search"]),
                            want_json=bool(cfg["json_output"]), timeout=t, parse_json=parse_json)
        if r["ok"] or PROVIDER == "claude" or not GEMINI_KEY:
            return r
        print(f"Bot: {agent} Claude lỗi ({r['error']}), chuyển sang Gemini", flush=True)
        # Claude lỗi nhanh thì Gemini được dùng phần thời gian còn lại (Vĩ mô có tìm kiếm cần lâu hơn)
        g = gemini(agent, payload, timeout=max(float(timeout or cfg["timeout_s"]), t - r["ms"] / 1000))
        g["ms"] = g.get("ms", 0) + r["ms"]
        g["usd"] = r.get("usd", 0.0)  # Gemini dự phòng tính 0 (gói miễn phí); giữ phần Claude đã tốn
        if not g["ok"]:
            g["error"] = f"Claude {r['error']}; Gemini {g['error']}"
            g["quota"] = bool(r.get("quota") or g.get("quota"))
        return g
    return gemini(agent, payload, timeout=timeout)


def diagnose() -> str:
    """Lệnh /kiemtra: gọi thử từng model với 1 câu ngắn, báo model nào dùng được."""
    lines = []
    if llm_claude.enabled():
        lines.append("🔧 Kiểm tra khóa Claude:")
        ct = [(llm_claude.model_for(k, AGENTS[k]), False) for k in AGENTS]
        ct = list(dict.fromkeys(ct)) + [(llm_claude.model_for("macro", AGENTS["macro"]), True)]
        lines += [html.escape(x, quote=False) for x in _pool.map(lambda t: llm_claude.ping(*t), ct)]
    elif llm_claude.API_KEY:
        lines.append("⚠️ Có ANTHROPIC_API_KEY nhưng chưa cài thư viện anthropic (requirements.txt).")
    if not GEMINI_KEY:
        lines.append("Gemini dự phòng: chưa đặt GEMINI_API_KEY.")
        return "\n".join(lines)
    lines.append("🔧 Kiểm tra khóa Gemini" + (" (dự phòng):" if llm_claude.enabled() else ":"))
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


def fallback_report(sym: str, fa: dict, mac: dict, ta: dict, chk: dict | None, reason: str,
                    qd: dict | None = None, limit: int = MAX_WORDS) -> str:
    e = lambda v: html.escape(str("?" if v is None else v), quote=False)  # noqa: E731
    def lst(v):
        def one(i):
            if isinstance(i, dict):
                return i.get("bien_so", "") + (": " + str(i["so_lieu"]) if i.get("so_lieu") else "") or str(i.get("tieu_de", ""))
            return str(i)
        return "; ".join(one(i) for i in (v or [])[:2])
    lines = [f"<b>📊 {sym}</b> – báo cáo nhanh (dự phòng: {e(reason)})"]
    if qd:
        lines += agents.rules.dong_ket_luan(qd)  # chỉ chứa chữ do code viết, không cần escape
    if fa.get("diem_bctc") is not None:
        cd = agents.rules.cac_co_do_nang(fa, qd)  # 11/12: đủ mọi cờ đỏ nặng, kể cả tin đã xác minh
        lines.append(f"🏢 FA: điểm {e(fa.get('diem_bctc'))}/10, định giá {e(fa.get('dinh_gia'))}."
                     + (f" Cờ đỏ nặng: {e('; '.join(cd))}." if cd else "")
                     + agents.rules.dong_no_ctck(fa))
    if "loi" in mac:
        # Anh 11/12: mục vĩ mô phải còn trong mọi trường hợp, kể cả bản dự phòng khi agent Vĩ mô lỗi
        lines.append("🌏 Vĩ mô: chưa đánh giá được lần này do lỗi phân tích vĩ mô.")
    else:
        tac = mac.get("tac_dong")
        if mac.get("do_tin_cay") == "Thấp" or tac not in ("Thuận lợi", "Trung tính", "Bất lợi"):
            tac = "Chưa đủ bằng chứng"
        lines.append(f"🌏 Vĩ mô: {e(tac)}. {e(lst(mac.get('yeu_to')))}")
    if ta.get("xu_huong"):
        if isinstance(ta.get("entry"), list):
            tp = "/".join(str(x) for x in ta.get("tp") or ["?"])
            extra = f" (SL -{chk['sl_pct']}%, R:R 1:{chk['rr']})" if chk else ""
            plan = f"Entry {e('–'.join(str(x) for x in ta['entry']))} | SL {e(ta.get('sl'))} | TP {e(tp)}{extra}"
        else:
            plan = f"Chưa có điểm mua. Vùng chờ {e(ta.get('vung_cho'))} | Mốc kỹ thuật {e(ta.get('moc_ky_thuat') or ta.get('sl'))}"
        lines.append(f"📈 TA: {e(ta.get('xu_huong'))}, dòng tiền {e(ta.get('dong_tien'))}. {plan}")
    if qd and qd.get("trung_dai_han"):
        dh = qd["trung_dai_han"]
        py = agents.rules.dong_ra_soat(qd)  # cùng câu chữ với báo cáo chính
        if py:
            lines.append(py)
    return clip("\n".join(lines), limit)


def bao_cao(sym: str, p: dict) -> str:
    """Văn bản HTML cuối: CIO (hoặc bản dự phòng) + các dòng cố định do code thêm, tổng tối đa MAX_WORDS."""
    qd, cio = p["qd"], p["cio"]
    cuoi = agents.rules.dong_cuoi(qd, p.get("kq"))
    dh = dau_hieu_hien_thi.dong_telegram(p.get("dh"))  # thử nghiệm, chỉ hiển thị; trước lời miễn trừ
    if dh:
        cuoi.insert(max(len(cuoi) - 1, 0), dh)
    vm = vi_mo.dong_telegram(p.get("vi_mo") or [])  # số vĩ mô chính thức do Python in, CIO không sửa
    if vm:
        cuoi.insert(max(len(cuoi) - 1, 0), vm)
    # Anh 09/12: Telegram ghi chữ đầy đủ kèm viết tắt ở lần đầu; dòng dài thêm thì phần CIO rút ngắn để giữ MAX_WORDS
    so_tu = lambda t: len(t.split())  # noqa: E731
    # 11/12 (kiểm trường hợp xấu nhất): thứ tự ưu tiên khi không đủ chỗ. Phần cốt lõi (kết luận, cờ đỏ nặng kèm
    # nợ vay/vốn chủ, mục 2 vĩ mô, mục 3 với dòng ⏸/Entry, dòng 🚪) giữ trước; dòng tham khảo ở cuối bỏ theo thứ tự
    # 🔎 dấu hiệu BCTC thử nghiệm (đã có trên webapp), rồi 🌐 số vĩ mô chính thức (mục 2 vẫn còn), cuối cùng 👤 lời
    # cho người đang nắm giữ (mốc kỹ thuật đã có ở dòng ⏸).
    bo_duoc = [k for k in ("🔎", "🌐", "👤") if any(x.startswith(k) for x in cuoi)]
    dau = None
    for m in range(len(bo_duoc) + 1):
        cu = [x for x in cuoi if not x.startswith(tuple(bo_duoc[:m]))] if m else cuoi
        text = _vua_gioi_han(sym, p, cu)
        if m == 0:
            dau = text
        if text is not None and _du_cot_loi(text, p):
            return text
    if dau is not None:
        return dau  # bỏ dòng cuối cũng không cứu được phần cốt lõi: giữ nguyên như trước
    return _bao_cao_tho(sym, p, cuoi, MAX_WORDS - sum(so_tu(x) for x in cuoi))  # giữ giới hạn từ là trên hết


def _vua_gioi_han(sym: str, p: dict, cuoi: list) -> str | None:
    """11/12 (SHS): giảm từng bước nhỏ, lấy bản đầu tiên vừa giới hạn (giữ được nhiều nội dung nhất)."""
    so_tu = lambda t: len(t.split())  # noqa: E731
    con = MAX_WORDS - sum(so_tu(x) for x in cuoi)
    du = 0
    while du <= 150:
        text = viet_tat.mo_rong(_bao_cao_tho(sym, p, cuoi, con - du))
        thua = so_tu(text) - MAX_WORDS
        if thua <= 0:
            return text
        du += max(1, min(thua, 3))
    return None


def _du_cot_loi(text: str, p: dict) -> bool:
    """Phần cốt lõi còn đủ, không bị cắt dở: dòng cờ đỏ (nếu báo cáo có), gạch mục 2, tiêu đề mục 3 và dòng ⏸/Entry."""
    L = text.splitlines()
    if not p["cio"]["ok"]:
        return any(l.startswith("🌏") for l in L) and not any(l.startswith("🏢") and l.endswith("…") for l in L)
    # chỉ đòi những phần bản gốc (trước khi rút gọn) có
    G = agents.rules.sua_cio(p["cio"]["text"], p["qd"], p.get("fa"), p.get("ta"), p.get("chk"), p.get("macro")).splitlines()
    co = lambda X, f: [l for l in X if f(l)]  # noqa: E731
    la_cd = lambda l: "Cờ đỏ nặng:" in l  # noqa: E731
    la_kh = lambda l: "⏸" in l or "🟢 Entry" in l  # noqa: E731
    if co(G, la_cd) and (agents.rules.cac_co_do_nang(p.get("fa"), p.get("qd")) or agents.rules.dong_no_ctck(p.get("fa"))):
        cd = co(L, la_cd)
        if not cd or cd[0].endswith("…"):
            return False
    g2 = next((i for i, l in enumerate(G) if "2⃣" in l), None)
    if g2 is not None and g2 + 1 < len(G) and G[g2 + 1].lstrip().startswith("•"):
        i2 = next((i for i, l in enumerate(L) if "2⃣" in l), None)
        if i2 is None or i2 + 1 >= len(L) or not L[i2 + 1].lstrip().startswith("•"):
            return False
    if co(G, lambda l: "3⃣" in l) and not co(L, lambda l: "3⃣" in l):
        return False
    if co(G, la_kh):
        kh = co(L, la_kh)
        if not kh or kh[0].endswith("…"):
            return False
    return True


def _bao_cao_tho(sym: str, p: dict, cuoi: list, con: int) -> str:
    qd, cio = p["qd"], p["cio"]
    if cio["ok"]:
        lines = [l for l in agents.rules.sua_cio(cio["text"], qd, p.get("fa"), p.get("ta"), p.get("chk"), p.get("macro")).splitlines()
                 if "khuyến nghị đầu tư" not in l.lower()]  # lời miễn trừ do code thêm
        # dòng 🚪 do Python in: giữ lại khi cắt chữ (cắt phần giữa, không cắt điều kiện rà soát)
        rs = [l for l in lines if l.lstrip().startswith("🚪")]
        lines = [l for l in lines if not l.lstrip().startswith("🚪")]
        body = rut_gon(safe_html("\n".join(lines)), con - sum(len(x.split()) for x in rs))
        if rs:
            body += "\n" + rs[0]
    else:
        body = fallback_report(sym, p["fa"], p["macro"], p["ta"], p["chk"], "CIO " + cio["error"], qd, con)
    return body + "\n" + "\n".join(cuoi)


# ---------------------------------------------------------------- phân tích
VI_MO_CHO = float(os.getenv("VI_MO_CHO", "4"))  # giây tối đa chờ tải số vĩ mô khi đệm trống


def vi_mo_bang(cho: float | None = None) -> list[dict]:
    """Bảng số vĩ mô hiện tại. Đệm còn thì trả ngay; đệm trống thì chờ tối đa VI_MO_CHO giây, quá thì dùng
    bản đã lưu (hoặc ghi "đang tải") và để luồng nền tải tiếp. Tắt bằng VI_MO=off (test offline)."""
    if os.getenv("VI_MO", "on").lower() == "off":
        return []
    try:
        f = _pool.submit(vi_mo.bang_hien_tai, store)
        try:
            return f.result(timeout=VI_MO_CHO if cho is None else cho)
        except FutTimeout:
            print("Vĩ mô: tải chậm, dùng bản trong đệm", flush=True)
            return vi_mo.bang_tu_dem(store)
    except Exception as e:  # noqa: BLE001
        print(f"Vĩ mô: lỗi {e}", flush=True)
        return []


def vi_mo_text() -> str:
    """Lệnh /vimo: toàn bộ số vĩ mô kèm kỳ, ngày, nguồn, trạng thái (để nghiệm thu)."""
    bang = vi_mo.bang_hien_thi(vi_mo_bang(cho=20))
    if not bang:
        return "Chưa lấy được số vĩ mô."
    e = lambda v: html.escape(str(v), quote=False)  # noqa: E731
    dong = ["<b>🌐 Số vĩ mô chính thức</b>"]
    for x in bang:
        if x["ma"].startswith("cpi_g") or x["ma"].endswith("_index"):
            continue  # 11 nhóm hàng và chỉ số gốc: xem trên web
        moc = []
        if x.get("ky"):
            moc.append("kỳ " + x["ky"])
        if x.get("ngay_ap_dung") and x.get("ngay_ap_dung") != x.get("ky"):
            moc.append("áp dụng " + x["ngay_ap_dung"])
        if x.get("ngay_cong_bo"):
            moc.append("công bố " + x["ngay_cong_bo"])
        if x.get("van_ban"):
            moc.append(x["van_ban"])
        if x.get("doanh_so"):
            moc.append("doanh số " + x["doanh_so"])
        if x.get("nguon"):
            moc.append(x["nguon"])
        if x.get("doi_chieu_nhnn"):
            moc.append(x["doi_chieu_nhnn"])
        tt = "" if x["trang_thai"] == "AVAILABLE" else f" [{x['trang_thai_chu']}]"
        dong.append(f"• {e(x['ten'])}: <b>{e(x['gia_tri'])}</b>{e(tt)}" + (f" ({e(', '.join(moc))})" if moc else "")
                    + (f"\n  <i>{e(x['ghi_chu'])}</i>" if x.get("ghi_chu") and x["trang_thai"] != "AVAILABLE" else ""))
    return "\n".join(dong)


def run_pipeline(sym: str, d: dict, kenh: str = "khac") -> dict:
    """3 agent song song -> luật code (rules.py) -> CIO. Dùng chung cho Telegram và webapp.
    Trả {res, fa, macro, ta, chk, qd, cio, usd} hoặc {"loi": thông báo HTML, "usd"} khi cả 3 agent lỗi.
    kenh: "telegram" | "web" | "khac", chỉ để ghi sổ khuyến nghị (so_khuyen_nghi.py, mặc định tắt)."""
    today = datetime.now(VN_TZ).strftime("%Y-%m-%d")
    kq = agents.kiem_soat.kiem_tra(d, today)  # Agent 0: Python, 0 token
    if kq["data_quality"] == "Không đạt":
        print(f"Bot {sym}: dữ liệu Không đạt {kq['loi_du_lieu']}", flush=True)
        return {"loi": agents.kiem_soat.thong_bao_dung(sym, kq), "usd": 0.0, "kq": kq}
    fa_code = agents.cham_fa.cham(d, kq)  # điểm FA, định giá, cờ đỏ nặng: Python chấm
    inputs = agents.build_inputs(sym, d, today, kq, fa_code)
    vm = vi_mo_bang()  # số vĩ mô chính thức (Python, có đệm); AI chỉ diễn giải
    if vm:
        inputs["macro"]["so_lieu_chinh_thuc"] = vi_mo.cho_agent(vm)
    futs = {k: _pool.submit(run_agent, k, inputs[k]) for k in ("fa", "macro", "ta")}
    res = {k: f.result() for k, f in futs.items()}
    usd = sum(r.get("usd", 0.0) for r in res.values())
    out = {k: (r["json"] if r["ok"] else {"loi": r["error"]}) for k, r in res.items()}
    fa, mac, ta = out["fa"], out["macro"], out["ta"]
    if res["macro"]["ok"] and AGENTS["macro"]["google_search"] and not res["macro"].get("tim_kiem"):
        mac = agents.rules.vi_mo_khong_tim_kiem(mac)  # không tìm kiếm thì không giữ tin, số liệu AI tự nêu
    print(f"Bot {sym}: agent ms " + ", ".join(f"{k}={r['ms']}{'' if r['ok'] else '!' + r['error']}"
                                              for k, r in res.items()), flush=True)

    if not any(r["ok"] for r in res.values()):
        if any(r.get("quota") for r in res.values()):
            why = "; ".join(dict.fromkeys(r["error"] for r in res.values()))
            loi = ("⚠️ AI báo vượt hạn mức hoặc hết credit: " + html.escape(why, quote=False) +
                   "\nGõ /kiemtra để xem model nào dùng được. Hạn mức ngày reset khoảng 15h giờ VN.")
        else:
            loi = f"⚠️ Cả 3 agent phân tích {sym} đều lỗi ({html.escape(res['fa']['error'])}). Thử lại sau ít phút."
        return {"loi": loi, "usd": usd, "res": res}

    fa = agents.gop_fa(fa, fa_code)
    ta = agents.gop_ta(ta, inputs["ta"].get("code"))  # mức giá do Python lập, AI chỉ chọn phương án
    ta, chk, qd = agents.tong_hop(d, fa, mac, ta, kq, fa_code, today)  # hai kết luận: tính bằng code
    mac = agents.them_bien_so_nganh(mac, d, qd)  # sau khi đã ra quyết định: không ảnh hưởng nhãn
    mac = agents.rules.danh_gia_vi_mo(mac, vm, qd.get("vi_mo_kiem_tra"))  # v4.2: sau quyết định, không vào nhãn
    payload = agents.cio_input(sym, d, fa, mac, ta, chk, qd, kq)
    cio = run_agent("cio", payload, timeout=max(5.0, AGENTS["cio"]["timeout_s"]))
    usd += cio.get("usd", 0.0)
    if vm and "loi" not in mac:
        mac = {**mac, "so_lieu_chinh_thuc": vi_mo.bang_hien_thi(vm)}  # cho webapp, sau CIO: không tốn token
    out = {"res": res, "fa": fa, "macro": mac, "ta": ta, "chk": chk, "qd": qd, "cio": cio,
           "usd": round(usd, 6), "inputs": inputs, "kq": kq, "dh": d.get("dau_hieu_bao_truoc"), "vi_mo": vm}
    try:  # sổ khuyến nghị bất biến (bước 2 v5.0.1): tắt mặc định, ghi ở luồng nền, lỗi không ảnh hưởng báo cáo
        so_khuyen_nghi.ghi(sym, d, out, fa_code=fa_code, kq=kq, kenh=kenh, today=today)
    except Exception as e:  # noqa: BLE001
        print(f"SO_KN_LOI {sym}: {str(e)[:200]}", flush=True)
    return out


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

    p = run_pipeline(sym, d, kenh="telegram")
    try:
        store.add_spend(p.get("usd", 0.0), "telegram")  # chỉ để theo dõi, không chặn bot của chủ
    except Exception as e:  # noqa: BLE001
        print(f"Bot: không ghi được chi tiêu ({e})", flush=True)
    if p.get("loi"):
        return p["loi"]
    res, fa, mac, ta, chk, qd, cio = (p[k] for k in ("res", "fa", "macro", "ta", "chk", "qd", "cio"))
    text = bao_cao(sym, p)
    names = {"fa": "FA", "macro": "Vĩ mô", "ta": "Kỹ thuật"}
    loi = [(names[k], r["error"]) for k, r in res.items() if not r["ok"]]
    return them_dong_phu(text, loi, f"{time.time() - t0:.1f}s" if SHOW_TIMING else None)


def them_dong_phu(text: str, loi: list, tg: str | None, limit: int = MAX_WORDS) -> str:
    """Anh 11/12: dòng ⚙️ agent lỗi và dòng ⏱ thời gian cũng là nội dung người dùng nhận, nên nằm TRONG giới hạn
    tổng. Hai dòng này ưu tiên thấp nhất: chỉ thêm khi còn chỗ, không bao giờ làm mất cờ đỏ, vĩ mô hay nợ vay/vốn
    chủ. ⚙️ thử bản đủ lý do, rồi bản chỉ tên agent; ⏱ thêm sau cùng."""
    con = limit - len(text.split())
    if loi:  # để biết vì sao thiếu phần nào mà không cần đọc log Render
        for d in ("⚙️ Thiếu " + html.escape("; ".join(f"{a}: {e}" for a, e in loi), quote=False)[:200],
                  "⚙️ Thiếu " + ", ".join(a for a, _ in loi)):
            if len(d.split()) <= con:
                text += "\n" + d
                con -= len(d.split())
                break
    if tg:
        d = f"⏱ {tg}"
        if len(d.split()) <= con:
            text += "\n" + d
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
                      "trên Render để bật bot (bot đang tắt với mọi người để giữ hạn mức AI).")
        return
    if str(chat_id) not in ALLOWED:
        return
    if re.match(r"^/\s*kiemtra\b", raw, re.I):
        send(chat_id, diagnose() if (GEMINI_KEY or llm_claude.API_KEY)
             else "⚠️ Chưa đặt ANTHROPIC_API_KEY hoặc GEMINI_API_KEY trên Render.")
        return
    if re.match(r"^/\s*vimo\b", raw, re.I):
        send(chat_id, vi_mo_text())
        return
    if not raw or re.match(r"^/(start|help)\b", raw, re.I):
        send(chat_id, HELP)
        return
    sym = parse_symbol(raw)
    if not sym:
        send(chat_id, f"❌ \"{html.escape(raw[:20], quote=False)}\" không phải mã cổ phiếu hợp lệ.\n{HELP}")
        return
    if not GEMINI_KEY and not use_claude():
        send(chat_id, "⚠️ Chưa đặt ANTHROPIC_API_KEY hoặc GEMINI_API_KEY trên Render.")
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
