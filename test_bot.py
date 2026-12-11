"""Chạy thử bot.py offline: giả lập Telegram, Gemini và dữ liệu. python test_bot.py"""
import os as _os
_os.environ.setdefault("VI_MO", "off")  # số vĩ mô có test riêng (test_vi_mo.py), không gọi mạng ở đây
import json, os, sys, threading, time, urllib.request
os.environ.update(TELEGRAM_BOT_TOKEN="123:abc", GEMINI_API_KEY="k", ALLOWED_CHAT_IDS="42", SHOW_TIMING="true")
for _k in ("ANTHROPIC_API_KEY", "CLAUDE_EFFORT", "LLM_PROVIDER", "CLAUDE_SEARCH_MAX_USES"):
    os.environ.pop(_k, None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bot  # noqa: E402

sent, calls = [], []
MODE = {"cio": "ok", "macro": "ok"}

def fake_post(url, body, headers=None, timeout=10):
    calls.append(url)
    if "api.telegram.org" in url:
        if url.endswith("/sendMessage"):
            sent.append(body["text"])
        return 200, {"ok": True}
    if "systemInstruction" not in body:  # /kiemtra
        return (429, {"error": {"message": "limit: 0, model: m"}}) if body.get("tools") else (200, {})
    sys_prompt = body["systemInstruction"]["parts"][0]["text"]
    agent = next(k for k, v in bot.PROMPTS.items() if v == sys_prompt)
    time.sleep(0.3)
    if agent == "macro" and MODE["macro"] == "timeout":
        raise TimeoutError("The read operation timed out")
    if MODE.get("busy") and any(m in url for m in MODE.get("busy_models", ["gemini-3.8-flash"])):
        return 503, {"error": {"message": "This model is currently experiencing high demand."}}
    if MODE.get("quota"):
        return 429, {"error": {"message": "Quota exceeded for metric: generate_content_free_tier_requests, limit: 0, model: gemini-x"}}
    if MODE.get("search429") and body.get("tools"):
        return 429, {"error": {"message": "Quota exceeded for metric: search_grounding_free_tier, limit: 0, model: gemini-3.8-flash"}}
    if agent == "cio":
        if MODE["cio"] == "fail":
            return 500, {"error": {"message": "boom"}}
        txt = "<b>📊 FPT – MUA</b>\nRSI < 30 & giá > EMA9\n" + "từ " * 300
    else:
        txt = {"fa": '{"diem_bctc":8,"dinh_gia":"Hợp lý","co_do":["nợ vay tăng"]}',
               "macro": '```json\n{"tac_dong":"Tích cực","yeu_to":["lãi suất thấp"]}\n```',
               "ta": '{"phuong_an":"A2","vsa":"Chưa đủ dữ liệu","tin_hieu":"RSI < 30 & giá > EMA9"}'}[agent]
    return 200, {"candidates": [{"content": {"parts": [{"text": "nghĩ", "thought": True}, {"text": txt}]}}]}

bot._post_json = fake_post
DATA = {"ok": True, "symbol": "FPT", "exchange": "HOSE", "name": "FPT", "price": {"close": 101},
        "fa": {"quarters": [{"q": f"2026Q{i}", "revenue": 100, "net_profit": 20} for i in (3, 2, 1)]
               + [{"q": "2025Q4", "revenue": 100, "net_profit": 20}], "so_quy": 4,
               "ratios": {"roe": 25}}, "valuation": {"pe_5y_avg": 18},
        "icb": {"level1": "Công nghệ"}, "ta": {"close": 101, "rsi14": 55, "ema9": 100, "wma45": 99, "support": [99.5], "low_20d": 98,
               "resistance": [110, 115], "high_20d": 108, "vol_ratio": 1.0, "chg_1d_pct": 0.5}}
def data_fn(sym):
    return (200, {**DATA, "symbol": sym}) if sym == "FPT" else (404, {"ok": False})

def upd(text, chat=42, uid=[0]):
    uid[0] += 1
    return {"update_id": uid[0], "message": {"chat": {"id": chat}, "text": text}}

fails = 0
def check(name, cond, info=""):
    global fails
    print(("OK  " if cond else "LỖI ") + name, info if not cond else "")
    fails += not cond

def run(text, chat=42):
    sent.clear(); bot.handle_update(upd(text, chat), data_fn); return sent[-1] if sent else None

check("mã sai", "không phải mã" in run("xin chao"))
check("/start", run("/start") == bot.HELP)
check("chat lạ bị bỏ qua", run("FPT", chat=7) is None)
check("mã không tồn tại", "Không tìm thấy" in run("ZZZ"))
t0 = time.time(); r = run("fpt"); dt = time.time() - t0
check("báo cáo đủ", r and r.startswith("<b>📊 FPT"), r)
check("3 agent chạy song song", dt < 1.0, f"{dt:.2f}s")
check("escape HTML", "(RSI) &lt; 30 &amp; giá &gt; " in r, r)  # RSI ghi kèm chữ đầy đủ lần đầu (Anh 09/12)
check("cắt theo MAX_WORDS", len(r.split()) <= bot.MAX_WORDS + 5, len(r.split()))
MODE["macro"] = "timeout"; MODE["cio"] = "fail"
r = run("FPT")
check("ghi lý do thiếu agent", "⚙️ Thiếu Vĩ mô: timeout" in r, r)
# Anh 11/12: agent Vĩ mô lỗi thì dòng 🌏 nói rõ chưa đánh giá được (trước đây bỏ hẳn mục vĩ mô)
check("báo cáo dự phòng khi CIO lỗi", "dự phòng" in r and "(R:R) 1:2.5" in r
      and "🌏 Vĩ mô: chưa đánh giá được lần này do lỗi phân tích vĩ mô." in r, r)
MODE.update(macro="ok", cio="ok", quota=True)
r = run("FPT")
check("hết hạn mức có lý do", "không có hạn mức miễn phí" in r and "/kiemtra" in r, r)
MODE["quota"] = False
MODE["search429"] = True; bot._search_off_until = 0; bot.MODEL["macro"] = "gemini-3.8-flash"; calls.clear()
r = run("FPT")
check("Search 429 -> chạy lại không tìm kiếm", r.startswith("<b>📊 FPT") and "Thiếu" not in r, r[:80])
n_macro = sum("gemini-3.8-flash" in c for c in calls); calls.clear(); run("FPT")
check("tạm tắt Search sau 429", n_macro == 2 and sum("gemini-3.8-flash" in c for c in calls) == 1, n_macro)
MODE["search429"] = False; bot._search_off_until = 0
bot.MODEL["macro"] = "gemini-3.8-flash"; MODE["busy"] = True; calls.clear()
r = run("FPT")
check("503 -> lùi về flash-lite", r.startswith("<b>📊 FPT") and any("3.5-flash-lite" in c for c in calls), r[:60])
MODE["busy"] = False; bot.MODEL["macro"] = "gemini-3.5-flash-lite"; bot._search_off_until = 0
MODE.update(busy=True, busy_models=["gemini-3.5-flash-lite"]); calls.clear()
r = run("FPT")
check("flash-lite 503 -> thử lại rồi sang 3.1-flash-lite", r.startswith("<b>📊 FPT") and "Thiếu" not in r and any("3.1-flash-lite" in c for c in calls), r[:200])
MODE.update(busy=True, busy_models=["flash"]); r = run("FPT")
check("mọi model 503 -> nêu lý do quá tải", "quá tải (503)" in r, r[-200:])
MODE.update(busy=False)
check("/ kiemtra có dấu cách", "Kiểm tra khóa" in run("/ kiemtra"))
r = run("/kiemtra")
check("/kiemtra", "✅" in r and "Google Search: model không có hạn mức" in r, r)
bot.ALLOWED.clear()
check("chưa đặt ALLOWED_CHAT_IDS -> báo chat id", "<code>99</code>" in run("FPT", chat=99))
bot.ALLOWED.add("42")
check("ta_check SL quá 7%", bot.ta_check({"entry": [100, 102], "sl": 90, "tp": [110]})["dat_sl"] is False)
check("ta_check entry null", bot.ta_check({"entry": None, "sl": 90, "tp": 110}) is None)

# ---- Claude: có ANTHROPIC_API_KEY thì dùng Claude trước, lỗi thì lùi về Gemini
import types  # noqa: E402
import llm_claude  # noqa: E402
CL = {"mode": "ok", "kw": []}
class _Blk:
    def __init__(self, t): self.type, self.text = "text", t
class _Resp:
    def __init__(self, t, stop="end_turn"):
        self.content, self.stop_reason, self.model = [_Blk(t)], stop, "m"
        self.usage = types.SimpleNamespace(input_tokens=10, output_tokens=5, server_tool_use=None)
class _Err(Exception):
    def __init__(self, m, code): super().__init__(m); self.message, self.status_code = m, code
class _Msgs:
    def create(self, **kw):
        CL["kw"].append(kw)
        agent = next((k for k, v in bot.PROMPTS.items() if v == kw.get("system")), "ping")
        if CL["mode"] == "credit":
            raise _Err("Your credit balance is too low to access the Anthropic API.", 400)
        if CL["mode"] == "search400" and kw.get("tools"):
            raise _Err("tools.0.web_search_20260318: Country code VN is not supported", 400)
        if CL["mode"] == "refuse" and agent == "cio":
            return _Resp("", "refusal")
        txt = {"fa": '{"diem_bctc":7,"dinh_gia":"Rẻ","co_do":["x"]}',
               "macro": 'Tôi đã tìm tin.\n{"tac_dong":"Trung tính","yeu_to":["tỷ giá"]}',
               "ta": '{"phuong_an":"A2","vsa":"Chưa đủ dữ liệu","tin_hieu":"RSI < 30 & giá > EMA9"}',
               "cio": "<b>📊 FPT – CLAUDE</b>\nok", "ping": "OK"}[agent]
        return _Resp(txt)
class _Client:
    def __init__(self, **kw): self.messages = _Msgs(); self.beta = types.SimpleNamespace(messages=_Msgs())
    def with_options(self, **kw): return self
llm_claude.anthropic = types.SimpleNamespace(Anthropic=_Client, APITimeoutError=TimeoutError,
                                             APIConnectionError=ConnectionError)
llm_claude.API_KEY, llm_claude._client = "sk-test", None
calls.clear()
r = run("FPT")
check("Claude: báo cáo do Claude viết", r and r.startswith("<b>📊 FPT – CLAUDE"), r)
check("Claude: không gọi Gemini", not any("generativelanguage" in c for c in calls), calls)
kw = {next((k for k, v in bot.PROMPTS.items() if v == x.get("system")), "?"): x for x in CL["kw"]}
check("Claude: Haiku cho 3 agent, Sonnet cho CIO",
      [kw[k]["model"] for k in ("fa", "macro", "ta", "cio")] == ["claude-haiku-5-5"] * 3 + ["claude-sonnet-5-5"])
check("Claude: chỉ Vĩ mô có web search", [k for k in kw if kw[k].get("tools")] == ["macro"]
      and kw["macro"]["tools"][0]["type"] == "web_search_20260318"
      and "user_location" not in kw["macro"]["tools"][0])
check("Claude: Vĩ mô tìm tối đa 2 lượt, không giới hạn trang (09/12: giới hạn trang + bản lọc bằng code ra 0 lượt tìm)",
      "allowed_domains" not in kw["macro"]["tools"][0] and kw["macro"]["tools"][0]["max_uses"] == 2, kw["macro"]["tools"][0])
check("Claude: effort low, không gửi temperature", all(x["output_config"] == {"effort": "low"} and "temperature" not in x
                                                       for x in kw.values()), {k: x.get("output_config") for k, x in kw.items()})
CL["kw"] = []; os.environ["CLAUDE_SEARCH_TOOL"] = "web_search_20260318"; run("FPT"); os.environ.pop("CLAUDE_SEARCH_TOOL")
_m = [x for x in CL["kw"] if x.get("tools")]
check("Claude: biến CLAUDE_SEARCH_TOOL trên Render thắng config (đổi lại nhanh không cần sửa code)",
      _m and _m[0]["tools"][0]["type"] == "web_search_20260318", [x.get("tools") for x in CL["kw"]])
CL["mode"], CL["kw"] = "search400", []; calls.clear()
r = run("FPT")
check("Claude web search 400 -> Vĩ mô chạy lại không tìm kiếm", r and "Thiếu" not in r
      and not any("generativelanguage" in c for c in calls), r)
CL["mode"], CL["kw"] = "credit", []; calls.clear()
r = run("FPT")
check("Claude hết credit -> lùi về Gemini", r and r.startswith("<b>📊 FPT – MUA") and any("generativelanguage" in c for c in calls), r)
CL["mode"] = "refuse"
r = run("FPT")
check("Claude từ chối CIO -> Gemini viết", r and r.startswith("<b>📊 FPT – MUA"), r)
CL["mode"] = "credit"; bot.PROVIDER = "claude"
r = run("FPT")
check("LLM_PROVIDER=claude: báo hết credit", r and "hết credit Claude" in r, r)
bot.PROVIDER = "auto"; CL["mode"] = "ok"
r = run("/kiemtra")
check("/kiemtra có phần Claude", r and "Kiểm tra khóa Claude" in r and "✅ claude-haiku-5-5" in r, r)
llm_claude.API_KEY, llm_claude._client = "", None

# Webhook qua HTTP thật của api.py
import api  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402
srv = ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
api.analyze = data_fn
port = srv.server_address[1]
def post(path, body, secret):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(),
                                 method="POST", headers={"X-Telegram-Bot-Api-Secret-Token": secret})
    try:
        return urllib.request.urlopen(req, timeout=5).status
    except urllib.error.HTTPError as e:
        return e.code
check("webhook sai secret -> 401", post(bot.WEBHOOK_PATH, upd("FPT"), "x") == 401)
check("webhook sai đường dẫn -> 404", post("/telegram/abc", upd("FPT"), bot.WEBHOOK_SECRET) == 404)
sent.clear(); t0 = time.time()
code = post(bot.WEBHOOK_PATH, upd("FPT"), bot.WEBHOOK_SECRET)
check("webhook trả 200 ngay", code == 200 and time.time() - t0 < 0.3, f"{code} {time.time()-t0:.2f}")
time.sleep(1.5)
check("webhook xử lý nền và gửi báo cáo", sent and sent[-1].startswith("<b>📊 FPT"))
u = upd("FPT"); sent.clear()
bot.handle_update(u, data_fn); bot.handle_update(u, data_fn)
check("không xử lý trùng update", len(sent) == 1)
srv.shutdown()
# sau triển khai 08/12: Vĩ mô Gemini chỉ coi là đã tìm kiếm khi có groundingMetadata
_orig_call, _orig_off, _orig_search = bot._gemini_call, bot._search_off_until, bot.SEARCH
bodies = []
def _fake(model, body, timeout, gm=None):
    bodies.append(json.loads(json.dumps(body)))
    c = {"content": {"parts": [{"text": json.dumps({"tac_dong": "Thuận lợi", "tin_chinh": []})}]}}
    if gm:
        c["groundingMetadata"] = gm
    return 200, {"candidates": [c]}
bot.SEARCH = True
bot._search_off_until = 0.0
bot._gemini_call = lambda m, b, t: _fake(m, b, t, {"webSearchQueries": ["tín dụng"]})
r1 = bot.gemini("macro", {"ma": "BID"})
bot._gemini_call = lambda m, b, t: _fake(m, b, t)
r2 = bot.gemini("macro", {"ma": "BID"})
bot._search_off_until = time.time() + 3600
r3 = bot.gemini("macro", {"ma": "BID"})
check("Gemini có groundingMetadata -> tim_kiem True; có công cụ nhưng không grounding -> False",
      r1.get("tim_kiem") is True and r2.get("tim_kiem") is False, (r1, r2))
check("tìm kiếm đang tắt sau 429 -> không gắn công cụ, có ghi_chu không bịa tin, tim_kiem False",
      r3.get("tim_kiem") is False and "tools" not in bodies[-1] and "không bịa tin" in bodies[-1]["contents"][0]["parts"][0]["text"])
bot._gemini_call, bot._search_off_until, bot.SEARCH = _orig_call, _orig_off, _orig_search

# 08/12 (ảnh HAH): rút gọn theo dòng, không cắt giữa câu, giữ dòng ⏸ do Python in
txt = "\n".join(["📊 HAH", "⚡ <b>NGẮN HẠN: QUAN SÁT (0%)</b>", "• Vì sao: " + "a " * 30,
                 "1⃣ <b>CƠ BẢN</b>", "• " + "b " * 60, "• <i>Cờ đỏ nặng:</i> Không có", "3⃣ <b>KỸ THUẬT</b>",
                 "• Dòng tiền vào, " + "c " * 40, "• ⏸ Chưa có điểm mua ngắn hạn. Vùng chờ: 46.85 | Mốc kỹ thuật: 45.2"])
rg = bot.rut_gon(txt, 120)
check("rút gọn bỏ nguyên dòng dài, không có '…', giữ ⏸, Vì sao, Cờ đỏ",
      "…" not in rg and "⏸" in rg and "Vì sao" in rg and "Cờ đỏ" in rg and len(rg.split()) <= 120, rg)

# 09/12 (ảnh GMD): dòng cuối dài (vĩ mô chính thức, dấu hiệu BCTC) -> phần CIO còn ít chỗ. Rút gọn sâu bỏ mục theo
# ưu tiên, giữ Vì sao và dòng ⏸ thay vì cắt theo thứ tự dòng (trước đây mất cả mục 1-3 lẫn dòng ⏸)
txt2 = "\n".join(["📊 GMD", "⚡ <b>NGẮN HẠN: ĐỨNG NGOÀI (0%)</b>", "• <b>Vì sao:</b> " + "a " * 20, "━━━━",
                  "1⃣ <b>CƠ BẢN (6/10 · Hợp lý)</b>", "• <i>Cờ đỏ nặng:</i> Không có · <i>Điểm trừ chính:</i> biên gộp",
                  "2⃣ <b>VĨ MÔ & NGÀNH (ngắn hạn Trung tính)</b>", "3⃣ <b>KỸ THUẬT (Giảm, dòng tiền Ra)</b>",
                  "• ⏸ Chưa có điểm mua ngắn hạn. Vùng chờ: 47.12 | Mốc kỹ thuật: 46.41", "━━━━"])
rg2 = bot.rut_gon(txt2, 50)
# Anh 11/12: mục 2 (vĩ mô) phải còn trong mọi trường hợp -> rút gọn sâu không bỏ tiêu đề mục 2 nữa
check("rút gọn sâu: giữ Vì sao và tiêu đề mục 2, không gạch thừa, trong giới hạn",
      "Vì sao" in rg2 and "2⃣" in rg2 and not rg2.endswith("━━━━") and len(rg2.split()) <= 50, rg2)
rg3 = bot.rut_gon(txt2, 70)
check("rút gọn vừa: còn chỗ thì giữ mục 2, tiêu đề mục KỸ THUẬT cùng ⏸ đủ câu",
      "2⃣" in rg3 and "3⃣" in rg3 and "46.41" in rg3 and "…" not in rg3 and len(rg3.split()) <= 70, rg3)

# 09/12 (ảnh ORS): rút gọn bỏ gạch dài nhất nhưng giữ ít nhất một gạch nội dung mỗi mục
txt4 = "\n".join(["📊 ORS", "⚡ <b>NGẮN HẠN: ĐỨNG NGOÀI (0%)</b>", "• <b>Vì sao:</b> " + "a " * 20,
                  "1⃣ <b>CƠ BẢN</b>", "• " + "b " * 25, "• <i>Cờ đỏ nặng:</i> Không có",
                  "2⃣ <b>VĨ MÔ & NGÀNH (ngắn hạn bất lợi)</b>", "• Lãi suất liên ngân hàng qua đêm " + "c " * 30,
                  "3⃣ <b>KỸ THUẬT</b>", "• " + "d " * 12, "• ⏸ Chưa có điểm mua ngắn hạn. Vùng chờ: 13.92 | Mốc kỹ thuật: 13.71"])
rg4 = bot.rut_gon(txt4, 120)
check("rút gọn: mục 2 vẫn còn gạch nội dung, bỏ gạch dài ở mục 1 trước", "Lãi suất liên ngân hàng" in rg4 and "b b b" not in rg4
      and "⏸" in rg4 and len(rg4.split()) <= 120, rg4)
rg5 = bot.rut_gon(txt4, 75)
check("rút gọn sâu hơn: mới bỏ cả gạch cuối của một mục, vẫn giữ ⏸ và trong giới hạn", "⏸" in rg5 and len(rg5.split()) <= 75, rg5)
check("Anh 11/12: rút gọn sâu vẫn giữ gạch duy nhất của mục 2 (vĩ mô)", "Lãi suất liên ngân hàng" in rg5, rg5)

# 09/12 (ảnh GMD): báo cáo đầy đủ không được nhắc tới ký hiệu của một dòng không có trong báo cáo
import agents.rules as _R
_ta = {"vung_cho": 47.12, "moc_ky_thuat": 46.41, "xu_huong": "Giảm"}
_qd = {"ngan_han": {"hanh_dong": "ĐỨNG NGOÀI", "ty_trong": "0%"}, "trung_dai_han": {"hanh_dong": "THEO DÕI"},
       "nguoi_dang_giu": _R.nguoi_dang_giu("ĐỨNG NGOÀI", _ta)}
_cio = "\n".join(["📊 <b>GMD</b> · Giá 49,0", "⚡ <b>NGẮN HẠN: ĐỨNG NGOÀI (0%)</b>", "🏛 <b>TRUNG-DÀI HẠN: THEO DÕI</b>",
                   "• <b>Vì sao:</b> " + "lý do " * 15, "━━━━", "1⃣ <b>CƠ BẢN (6/10)</b>", "• " + "b " * 14,
                   "3⃣ <b>KỸ THUẬT (Giảm)</b>", "• ⏸ Chưa có điểm mua ngắn hạn. Vùng chờ: 47.12 | Mốc kỹ thuật: 46.41"])
for _du in (0, 125, 260):  # dòng cuối càng dài, phần CIO càng ít chỗ
    _p = {"qd": _qd, "cio": {"ok": True, "text": _cio}, "ta": _ta, "fa": None, "macro": {}, "chk": None,
          "kq": {"moc_du_lieu": {"phien_gia": "2026-12-09"}}}
    _orig_dc = _R.dong_cuoi
    _R.dong_cuoi = lambda qd, kq=None, _d=_du: _orig_dc(qd, kq)[:-1] + (["🌐 <i>" + "v " * _d + "</i>"] if _d else []) + [_R.MIEN_TRU]
    try:
        _bc = bot.bao_cao("GMD", _p)
    finally:
        _R.dong_cuoi = _orig_dc
    _co = {k for k in ("⏸", "🟢", "🚪") if any(l.lstrip("• ").startswith(k) for l in _bc.splitlines())}
    _nhac = {k for k in ("⏸", "🟢", "🚪") if f"dòng {k}" in _bc}
    check(f"báo cáo (dòng cuối thêm {_du} từ): không nhắc 'dòng X' khi X không có, ≤ MAX_WORDS từ, 👤 nêu 46.41 dưới hỗ trợ 47.12",
          not (_nhac - _co) and len(_bc.split()) <= bot.MAX_WORDS and "46.41 (dưới hỗ trợ gần nhất 47.12)" in _bc, _bc)

# Anh 11/12: bản dự phòng (CIO lỗi) vẫn có mục vĩ mô, kể cả khi agent Vĩ mô lỗi; CTCK hiện nợ vay/vốn chủ
_fb = bot.fallback_report("HCM", {"diem_bctc": 5, "dinh_gia": "Hợp lý", "diem_tam": True, "no_vay_vcsh": 1.55},
                          {"loi": "timeout"}, {}, None, "CIO timeout")
check("dự phòng: agent Vĩ mô lỗi vẫn có dòng 🌏 Vĩ mô", "🌏 Vĩ mô: chưa đánh giá được" in _fb, _fb)
check("dự phòng: công ty chứng khoán hiện nợ vay/vốn chủ kèm ngưỡng 1,5 N/A", "1,55 lần (ngưỡng 1,5 đang N/A)" in _fb, _fb)
_fb2 = bot.fallback_report("FPT", {"diem_bctc": 7, "dinh_gia": "Hợp lý"}, {"tac_dong": "Thuận lợi", "do_tin_cay": "Cao"}, {}, None, "x")
check("dự phòng: doanh nghiệp thường không có dòng nợ vay/vốn chủ, vĩ mô như cũ",
      "Nợ vay/vốn chủ" not in _fb2 and "🌏 Vĩ mô: Thuận lợi" in _fb2, _fb2)
# 11/12 (SHS): rút gọn sâu không bỏ dòng có cờ đỏ nặng thật, vẫn giữ gạch mục 2
txt6 = "\n".join(["📊 SHS", "⚡ <b>NGẮN HẠN: ĐỨNG NGOÀI (0%)</b>", "• <b>Vì sao:</b> " + "a " * 20, "━━━━",
                  "1⃣ <b>CƠ BẢN (4/10)</b>", "• <i>Cờ đỏ nặng:</i> LNST giảm trên 30% YoY 2 quý liền · <i>Điểm trừ chính:</i> x",
                  "2⃣ <b>VĨ MÔ & NGÀNH</b>", "• Biến số ngành cần theo dõi " + "c " * 20,
                  "3⃣ <b>KỸ THUẬT</b>", "• Mẫu VSA " + "d " * 15, "• ⏸ Chưa có điểm mua ngắn hạn. Vùng chờ: 11.65 | Mốc kỹ thuật: 11.48"])
rg6 = bot.rut_gon(txt6, 85)
check("rút gọn sâu: giữ dòng cờ đỏ nặng thật và gạch mục 2, trong giới hạn",
      "LNST giảm trên 30%" in rg6 and "Biến số ngành" in rg6 and len(rg6.split()) <= 85, rg6)

# 11/12 (kiểm trường hợp xấu nhất): nhiều cờ đỏ cùng lúc, dòng cuối dài (⚙️ dữ liệu, 🔎, 🌐). Bản cũ cắt mất dòng cờ đỏ,
# mục 2, mục 3. Nay phần cốt lõi giữ trước; dòng tham khảo ở cuối bỏ theo thứ tự 🔎, 🌐, 👤.
import importlib.util as _iu, pathlib as _pl
_xn = _pl.Path(__file__).with_name("tools") / "kiem_do_dai_xau_nhat.py"
_spec = _iu.spec_from_file_location("kiem_do_dai_xau_nhat", _xn)
_X = _iu.module_from_spec(_spec); _spec.loader.exec_module(_X)
for _ten, _kw in (("3 cờ đỏ", dict(so_co=3)), ("8 cờ đỏ gồm 3 tin đã xác minh", dict(so_co=5, tin=True))):
    _n, _c, _k = _X.chay(**_kw)
    check(f"xấu nhất ({_ten}): ≤ {bot.MAX_WORDS} từ, đủ cờ đỏ, nợ vay/vốn chủ, gạch mục 2, mục 3, ⏸, dòng cuối bắt buộc",
          _n <= bot.MAX_WORDS and all(v for a, v in _k.items() if "còn" not in a), (_n, _k))
    _n2, _c2, _k2 = _X.chay(them_cuoi=30, **_kw)
    check(f"xấu nhất ({_ten}) dòng cuối dài thêm 30 từ: vẫn đủ phần cốt lõi",
          all(v for a, v in _k2.items() if "còn" not in a), _k2)
import agents.rules as _R2
_dcd = _R2.dong_co_do({"co_do": ["quý gần nhất lỗ", "a", "b", "vốn chủ sở hữu âm"]},
                      {"vi_mo_kiem_tra": {"rui_ro_dn_nang": ["Vi phạm pháp lý"]}})
check("dòng cờ đỏ in đủ mọi cờ (trước đây 2 cờ đầu) và tin đã xác minh",
      "vốn chủ sở hữu âm" in _dcd and "tin Vi phạm pháp lý đã xác minh văn bản gốc" in _dcd, _dcd)
# Anh 11/12: dòng ⚙️ agent lỗi và ⏱ thời gian tính trong giới hạn tổng, ưu tiên thấp nhất (không đẩy phần khác ra)
_loi2 = [("Vĩ mô", "timeout"), ("Kỹ thuật", "timeout")]
_t = bot.them_dong_phu("a " * 100, _loi2, "20.7s")
check("còn chỗ: thêm ⚙️ đủ lý do và ⏱", "⚙️ Thiếu Vĩ mô: timeout; Kỹ thuật: timeout" in _t and "⏱ 20.7s" in _t, _t)
_t = bot.them_dong_phu("a " * 353, _loi2, "20.7s")
check("thiếu chỗ: ⚙️ rút còn tên agent, vẫn ≤ giới hạn",
      "⚙️ Thiếu Vĩ mô, Kỹ thuật" in _t and len(_t.split()) <= bot.MAX_WORDS, (_t[-80:], len(_t.split())))
_t = bot.them_dong_phu("a " * 360, _loi2, "20.7s")
check("đã đủ giới hạn: không thêm ⚙️ hay ⏱, thân báo cáo giữ nguyên",
      _t == "a " * 360, _t[-60:])
for _ten, _kw in (("3 cờ đỏ", dict(so_co=3)), ("8 cờ đỏ gồm 3 tin đã xác minh", dict(so_co=5, tin=True))):
    _n, _c, _k = _X.chay(**_kw)
    check(f"xấu nhất ({_ten}) có ⚙️ agent lỗi và ⏱: CẢ TIN ≤ {bot.MAX_WORDS} từ, vẫn đủ cờ đỏ, vĩ mô, nợ vay/vốn chủ",
          _n <= bot.MAX_WORDS and _k["cả tin ≤ giới hạn"] and _k["Cờ đỏ đủ mọi cờ"] and _k["mục 2 có gạch"]
          and _k["nợ vay/vốn chủ"], (_n, _k))
print("XONG," if not fails else f"{fails} LỖI,", "đã test", "bot.py")
sys.exit(1 if fails else 0)
