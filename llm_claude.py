"""
Gọi Claude (Anthropic API) cho 4 agent. Trả về cùng dạng với bot.gemini():
  {"ok": bool, "json"|"text": ..., "error": str, "ms": int, "quota"?: bool, "provider": "claude", "model": str}
Không bao giờ ném lỗi, để bot.py tự lùi về Gemini khi Claude lỗi.

Cấu hình mỗi agent đọc từ agents/<ten>/config.json (khóa claude_*), biến môi trường ghi đè:
  ANTHROPIC_API_KEY                      khóa API (console: platform.claude.com)
  CLAUDE_MODEL_FA / _MACRO / _TA / _CIO  model (mặc định Haiku 5.5, CIO Sonnet 5.5)
  CLAUDE_EFFORT                          low | medium | high (mặc định low: nhanh, ít token)
  CLAUDE_SEARCH_MAX_USES                 số lượt web search tối đa của agent Vĩ mô (mặc định 2, $0.01/lượt)
  CLAUDE_SEARCH_TOOL                     loại công cụ tìm kiếm (mặc định web_search_20250305, bản cơ bản)
"""
from __future__ import annotations

import json
import os
import time

try:
    import anthropic
except ImportError:  # chưa cài: bot vẫn chạy bằng Gemini
    anthropic = None

API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
DEFAULT_MODEL = {"fa": "claude-haiku-5-5", "macro": "claude-haiku-5-5",
                 "ta": "claude-haiku-5-5", "cio": "claude-sonnet-5-5", "giai_thich": "claude-sonnet-5-5"}
EFFORT = os.getenv("CLAUDE_EFFORT", "").strip()
SEARCH_MAX_USES = int(os.getenv("CLAUDE_SEARCH_MAX_USES", "2"))
SEARCH_TOOL = "web_search_20250305"  # biến môi trường CLAUDE_SEARCH_TOOL (đọc lúc gọi) thắng config
# Sonnet 5.5 hỗ trợ fallback phía máy chủ khi bộ lọc an toàn từ chối (refusal)
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_MODELS = ("claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5-2")
# Giá USD / 1 triệu token (vào, ra) theo bảng giá Anthropic 11/2026; ghi đè bằng CLAUDE_PRICE_<MODEL>="vào,ra".
# Đọc cache = 10% giá vào, ghi cache = 125% giá vào. Web search: 0,01 USD/lượt.
PRICE = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.0, 10.0),
         "claude-opus-5-5": (4.0, 20.0), "claude-fable-5-2": (8.0, 40.0)}
SEARCH_USD = 0.01


def price(model: str) -> tuple[float, float]:
    env = os.getenv("CLAUDE_PRICE_" + model.upper().replace("-", "_"), "").strip()
    if env:
        a, b = (float(x) for x in env.split(","))
        return a, b
    return PRICE.get(model, PRICE["claude-sonnet-5-5"])  # model lạ: tính theo giá Sonnet cho an toàn


def cost_usd(model: str, u, searches: int = 0) -> float:
    """Chi phí thật của 1 lượt gọi, tính từ response.usage."""
    pin, pout = price(model)
    cr = getattr(u, "cache_read_input_tokens", 0) or 0
    cw = getattr(u, "cache_creation_input_tokens", 0) or 0
    usd = (u.input_tokens * pin + cr * pin * 0.1 + cw * pin * 1.25 + u.output_tokens * pout) / 1e6
    return round(usd + searches * SEARCH_USD, 6)

_client = None


def enabled() -> bool:
    return bool(API_KEY and anthropic)


def client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=API_KEY, max_retries=1)
    return _client


def model_for(agent: str, cfg: dict) -> str:
    return (os.getenv(f"CLAUDE_MODEL_{agent.upper()}", "").strip()
            or cfg.get("claude_model") or DEFAULT_MODEL.get(agent, "claude-haiku-5-5"))


def _err_text(e: Exception) -> tuple[str, bool]:
    """(thông báo ngắn tiếng Việt, có phải lỗi hạn mức/tiền không)."""
    body = getattr(e, "body", None)
    msg = ((body.get("error") or {}).get("message") if isinstance(body, dict) else None) \
        or str(getattr(e, "message", "") or e)
    status = getattr(e, "status_code", None)
    if "credit balance" in msg.lower():
        return "hết credit Claude (nạp thêm ở platform.claude.com)", True
    if status == 401:
        return "ANTHROPIC_API_KEY sai hoặc đã bị thu hồi", False
    if status == 429:
        return "Claude giới hạn tốc độ (429)", True
    if status in (500, 529) or "overloaded" in msg.lower():
        return "Claude quá tải", False
    if isinstance(e, anthropic.APITimeoutError) or "timed out" in msg.lower():
        return "timeout", False
    if isinstance(e, anthropic.APIConnectionError):
        return "mất kết nối tới Claude", False
    return (f"HTTP {status} " if status else "") + msg[:100], False


def _usd(model: str, r) -> float:
    searches = getattr(getattr(r.usage, "server_tool_use", None), "web_search_requests", 0) or 0
    return cost_usd(getattr(r, "model", None) or model, r.usage, searches)


def _chi_tiet(r) -> str:
    """Phần log thêm để biết token đi đâu: cache, công cụ máy chủ, các khối nội dung (09/12)."""
    u, out = r.usage, []
    for k in ("cache_read_input_tokens", "cache_creation_input_tokens"):
        v = getattr(u, k, None)
        if v:
            out.append(f"{k.split('_')[0]}_{k.split('_')[1]}={v}")
    st = getattr(u, "server_tool_use", None)
    if st is not None:
        d = st.model_dump(exclude_none=True) if hasattr(st, "model_dump") else dict(vars(st))
        d = {k: v for k, v in d.items() if v}
        if d:
            out.append("tool=" + ",".join(f"{k}:{v}" for k, v in d.items()))
    loai: dict = {}
    for b in getattr(r, "content", None) or []:
        t = getattr(b, "type", "?")
        loai[t] = loai.get(t, 0) + 1
    if set(loai) - {"text"}:
        out.append("blocks=" + ",".join(f"{k}:{v}" for k, v in loai.items()))
    # 09/12 (VCB): Vĩ mô chạy code (lọc kết quả) nhưng search=0, không có tin -> ghi lỗi/kết quả công cụ để biết vì sao
    for b in getattr(r, "content", None) or []:
        t = getattr(b, "type", "")
        if t.endswith("_tool_result"):
            c = getattr(b, "content", None)
            if isinstance(c, list):
                out.append(f"{t}=list:{len(c)}")
                continue
            d = c.model_dump(exclude_none=True) if hasattr(c, "model_dump") else (c if isinstance(c, dict) else {})
            ma = d.get("error_code") or d.get("type")
            rc = d.get("return_code")
            err = str(d.get("stderr") or "")[-160:].replace("\n", " | ")
            o = str(d.get("stdout") or "")[:120].replace("\n", " | ")
            out.append(f"{t}={ma}" + (f" rc={rc}" if rc is not None else "") + (f" err={err!r}" if err else "")
                       + (f" out={o!r}" if o else ""))
    return (" " + " ".join(out)) if out else ""


def call(agent: str, cfg: dict, prompt: str, payload: dict, *, search: bool, want_json: bool,
         timeout: float, parse_json) -> dict:
    t0 = time.time()
    model = model_for(agent, cfg)
    base = {"provider": "claude", "model": model}
    if not enabled():
        return {**base, "ok": False, "error": "chưa cài Claude", "ms": 0}
    effort = EFFORT or cfg.get("claude_effort") or "low"
    kw: dict = {
        "model": model,
        "max_tokens": int(cfg.get("claude_max_tokens") or 8000),
        "system": prompt,
        "messages": [{"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)}],
        "output_config": {"effort": effort},
    }
    if search:
        # 09/12 (Anh duyệt cắt đầu vào Vĩ mô): bản tìm kiếm cơ bản 20250305 không kèm lớp chạy code lọc kết quả
        # (bản 20260318 kéo đầu vào lên 26-62 nghìn token kể cả khi không tìm). Chỉ tìm ở trang tin tài chính VN
        # và trang chính thức, để kết quả gắn với mã đang phân tích.
        tool = {"type": os.getenv("CLAUDE_SEARCH_TOOL", "").strip() or cfg.get("claude_search_tool") or SEARCH_TOOL, "name": "web_search",
                "max_uses": int(cfg.get("claude_search_max_uses") or SEARCH_MAX_USES)}
        if cfg.get("claude_search_domains"):
            tool["allowed_domains"] = list(cfg["claude_search_domains"])
        kw["tools"] = [tool]
        # Không đặt user_location: web search của Claude không nhận country VN (HTTP 400).
        # Tin tiếng Việt vẫn tìm được nhờ prompt và tên mã trong câu truy vấn.
    use_fallbacks = model in FALLBACK_MODELS
    spent = [0.0]  # cộng dồn chi phí mọi lượt gọi thành công (kể cả lượt pause_turn)

    def create(c):
        if use_fallbacks:
            return c.beta.messages.create(**kw, betas=[FALLBACK_BETA], fallbacks="default")
        return c.messages.create(**kw)
    try:
        # 09/12 (ảnh VNM): SDK tự gọi lại 1 lần khi quá giờ nên Vĩ mô chờ 2 x 20 giây rồi mới lùi về Gemini.
        # Không gọi lại: lỗi thì bot đã có Gemini dự phòng.
        c = client().with_options(timeout=timeout, max_retries=0)
        try:
            r = create(c)
        except Exception as e:  # noqa: BLE001
            # Lỗi cấu hình công cụ tìm kiếm (400): chạy lại không tìm kiếm thay vì mất cả phần Vĩ mô
            if not (search and getattr(e, "status_code", None) == 400
                    and "web_search" in _err_text(e)[0]):
                raise
            print(f"Bot: claude {agent} web search lỗi ({_err_text(e)[0]}), chạy lại không tìm kiếm", flush=True)
            kw.pop("tools")
            kw["messages"] = [{"role": "user", "content": json.dumps(
                {**payload, "ghi_chu": "Không tìm kiếm được tin mới: chỉ đánh giá vĩ mô chung, "
                                       "để tin_chinh rỗng, không bịa tin."}, ensure_ascii=False, default=str)}]
            r = create(client().with_options(timeout=max(3.0, timeout - (time.time() - t0)), max_retries=0))
        spent[0] += _usd(model, r)
        # Web search chạy vòng lặp phía máy chủ; nếu chạm giới hạn vòng thì tiếp tục 1 lần
        if r.stop_reason == "pause_turn" and timeout - (time.time() - t0) > 4:
            kw["messages"] = kw["messages"] + [{"role": "assistant", "content": r.content}]
            c = client().with_options(timeout=max(3.0, timeout - (time.time() - t0)), max_retries=0)
            r = create(c)
            spent[0] += _usd(model, r)
    except Exception as e:  # noqa: BLE001
        msg, quota = _err_text(e)
        out = {**base, "ok": False, "error": msg, "ms": int((time.time() - t0) * 1000),
               "usd": round(spent[0], 6)}
        if quota:
            out["quota"] = True
        return out
    ms = int((time.time() - t0) * 1000)
    base["usd"] = round(spent[0], 6)
    if r.stop_reason == "refusal":
        return {**base, "ok": False, "error": "Claude từ chối trả lời", "ms": ms}
    text = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    searches = getattr(getattr(r.usage, "server_tool_use", None), "web_search_requests", 0) or 0
    u = r.usage
    print(f"Bot: claude {agent} {getattr(r, 'model', model)} in={u.input_tokens} out={u.output_tokens} "
          f"search={searches} stop={r.stop_reason} {ms}ms usd={base['usd']:.5f}{_chi_tiet(r)}", flush=True)
    if not want_json:
        return {**base, "ok": bool(text.strip()), "text": text, "error": "trả rỗng", "ms": ms,
                "tim_kiem": searches > 0}
    j = parse_json(text)
    if not j:
        print(f"Bot: claude {agent} JSON lỗi (stop={r.stop_reason}): {text[:300]!r}", flush=True)
        return {**base, "ok": False, "error": f"JSON lỗi ({r.stop_reason})", "ms": ms}
    return {**base, "ok": True, "json": j, "ms": ms, "tim_kiem": searches > 0}


def ping(model: str, search: bool = False) -> str:
    """Cho lệnh /kiemtra: 1 lượt gọi rất ngắn."""
    t0 = time.time()
    kw: dict = {"model": model, "max_tokens": 1024, "output_config": {"effort": "low"},
                "messages": [{"role": "user", "content": "Trả lời đúng 1 chữ: OK"}]}
    tag = model + (" + web search" if search else "")
    if search:
        kw["tools"] = [{"type": os.getenv("CLAUDE_SEARCH_TOOL", "").strip() or SEARCH_TOOL, "name": "web_search", "max_uses": 1}]
        kw["messages"] = [{"role": "user", "content": "Tìm 1 tin về chỉ số VN-Index hôm nay, trả lời 1 câu."}]
    try:
        r = client().with_options(timeout=25).messages.create(**kw)
    except Exception as e:  # noqa: BLE001
        return f"❌ {tag}: {_err_text(e)[0]}"
    return f"✅ {tag}: OK ({time.time() - t0:.1f}s)"
