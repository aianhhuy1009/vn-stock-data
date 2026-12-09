"""Chạy thử webapp offline (giả lập AI và dữ liệu, không tốn tiền). python test_web.py"""
import os as _os
_os.environ.setdefault("VI_MO", "off")  # số vĩ mô có test riêng (test_vi_mo.py), không gọi mạng ở đây
import json
import re, os, sys, threading, time, urllib.error, urllib.request
os.environ.update(GEMINI_API_KEY="k", WEB_ACCESS_CODES="An:ma-an-123,Binh:ma-binh-456", WEB_USER_PER_DAY="3",
                  WEB_DEEP_PER_DAY="1", WEB_IP_PER_DAY="50", WEB_BUDGET_DAY_USD="0.5", WEB_BUDGET_MONTH_USD="10",
                  DATA_API_KEY="khoa-chu", TELEGRAM_BOT_TOKEN="")
for _k in ("ANTHROPIC_API_KEY", "REDIS_URL", "LLM_PROVIDER"):
    os.environ.pop(_k, None)
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import agents, api, bot, store, web  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

calls = []
COST = {"usd": 0.0}


def fake_post(url, body, headers=None, timeout=10):
    sys_prompt = body["systemInstruction"]["parts"][0]["text"]
    agent = next(k for k, v in bot.PROMPTS.items() if v == sys_prompt)
    calls.append(agent)
    bodies.append(json.dumps(body, ensure_ascii=False))
    txt = {"fa": '{"nganh":"Công nghệ","diem_bctc":7.5,"dinh_gia":"Rẻ","diem_manh":["LNST tăng 12%"],"co_do":[],"tom_tat":"P/E 8,5 so với TB 19"}',
           "macro": '{"tac_dong":"Trung tính","yeu_to":["Lãi suất ổn định"],"tin_chinh":["05/12: tin A"],"rui_ro":"Tỷ giá"}',
           "ta": '{"xu_huong":"Tăng","dong_tien":"Vào","rsi":55,"entry":[50,51],"sl":48,"tp":[56,58],"tin_hieu":"Giá trên WMA45 <script>"}',
           "cio": "📊 <b>BÁO CÁO: X</b>\nGiá < 60 <img src=x onerror=alert(1)>\n🎯 <b>KHUYẾN NGHỊ: MUA CHUẨN VỊ THẾ (20-30%)</b>",
           "giai_thich": '{"tong_quan":"A","co_ban":"B","vi_mo":"C","ky_thuat":"D","ke_hoach":"E","rui_ro":"F","thuat_ngu":[{"tu":"ROE","nghia":"lãi trên vốn"}]}'}[agent]
    return 200, {"candidates": [{"content": {"parts": [{"text": txt}]}}]}


bot._post_json = fake_post
_orig_run_agent = bot.run_agent


def run_agent(agent, payload, **kw):  # gán chi phí giả để kiểm tra trần ngân sách
    r = _orig_run_agent(agent, payload, **kw)
    r["usd"] = COST["usd"]
    return r


bot.run_agent = run_agent


bodies = []
# dấu hiệu báo trước giống NLG Q3/2026 (bản gọn dau_hieu.hien_thi.tom_tat)
DH_MAU = {"nhan": "thử nghiệm, chưa kiểm chứng", "ky": "2026Q3", "nhom_nganh": "bat_dong_san", "ten_nhom": "Bất động sản",
          "so_dau_hieu_da_xet": 11, "da_xet": ["B7"],
          "bat": [{"ma": "B7(a)", "ten": "Khả năng trả lãi", "trang_thai": "Signal", "muc": "Vừa",
                   "vi_sao": ["EBITDA chỉ gấp 2,94 lần lãi vay (dưới 3)"], "pham_vi": "EBITDA từ EBIT lõi"},
                  {"ma": "A4", "ten": "Đang đầu tư mở rộng", "trang_thai": "Watch", "muc": "Nhỏ", "vi_sao": ["x"], "pham_vi": None}],
          "ghi_chu": [], "theo_doi_rieng": ["Dòng tiền kinh doanh 4 quý bằng -21,4% nợ vay (dưới mốc tham khảo 10%)"],
          "du_lieu_lech": [], "thuat_ngu": [{"ma": "B7(a)", "la_gi": "Khả năng trả lãi", "cach_tinh": "EBITDA / lãi vay"}],
          "khong_anh_huong": "Chỉ để theo dõi: không tính vào điểm FA, không đổi khuyến nghị."}


def fake_analyze(sym):
    p = os.path.join(ROOT, "agents", "cases", f"{sym}.json")
    if not os.path.exists(p):
        return 404, {"ok": False}
    snap = json.load(open(p, encoding="utf-8"))
    if sym == "FPT":
        snap["dau_hieu"] = DH_MAU
    snap["ta"]["chart"] = [["2026-11-%02d" % (i + 1), 50 + i * 0.1, 50, 49, 1000] for i in range(20)]
    return api.to_contract(snap)


api.analyze = fake_analyze

srv = ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"
fails = 0


def check(name, cond, info=""):
    global fails
    print(("OK  " if cond else "LỖI ") + name, "" if cond else info)
    fails += not cond


def req(path, body=None, code="ma-an-123", headers=None, method=None):
    h = {"Content-Type": "application/json", "X-Access-Code": code, **(headers or {})}
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                               headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=20) as x:
            raw = x.read()
            return x.status, (json.loads(raw) if x.headers.get_content_type() == "application/json" else raw.decode()), x.headers
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw), e.headers
        except ValueError:
            return e.code, raw.decode(), e.headers


st, page, hd = req("/", code="")
check("trang chủ là webapp", st == 200 and "Phân tích cổ phiếu VN" in page, st)
check("trang có CSP chặn script lạ", "script-src" not in hd.get("Content-Security-Policy", "x") and
      "default-src 'self'" in hd.get("Content-Security-Policy", ""), hd.get("Content-Security-Policy"))
check("app.js, style.css phục vụ được", req("/web/app.js")[0] == 200 and req("/web/style.css")[0] == 200)
check("không đọc được tệp ngoài thư mục web", req("/web/..%2fapi.py")[0] == 404 and req("/web/../api.py")[0] == 404)
check("/health vẫn JSON", req("/health")[1] == {"ok": True})
check("HEAD /health trả 200", req("/health", method="HEAD")[0] == 200)
st, cfg, _ = req("/web/api/config")
check("config công khai có miễn trừ", cfg["enabled"] and "KHÔNG phải khuyến nghị" in cfg["disclaimer"], cfg)
check("config không lộ mã truy cập", "ma-an" not in json.dumps(cfg))
check("me: mã sai bị 401", req("/web/api/me", code="sai")[0] == 401)
st, me, _ = req("/web/api/me")
check("me: mã đúng ra tên và lượt", st == 200 and me["user"] == "An" and me["new_left"] == 3, me)

# báo cáo nhanh
COST["usd"] = 0.01
calls.clear()
st, r, _ = req("/web/api/report", {"symbol": "fpt", "mode": "short"})
check("báo cáo nhanh 200", st == 200 and r["ok"], r)
check("4 lượt AI cho bản nhanh", sorted(calls) == ["cio", "fa", "macro", "ta"], calls)
check("khuyến nghị lấy từ rules.py", r["recommendation"]["hanh_dong"] in agents.rules.LADDER, r.get("recommendation"))
check("có đèn chỉ số xanh/vàng/đỏ", {l["muc"] for l in r["lights"]} <= {"xanh", "vang", "do", "xam"} and len(r["lights"]) >= 8,
      r.get("lights"))
check("có chuỗi biểu đồ", len(r["chart"]["series"]) == 20)
check("có miễn trừ trách nhiệm", "KHÔNG phải khuyến nghị" in r["disclaimer"])
check("ghi nguồn VCI không chính thức", "không chính thức" in r["data_note"])
check("chi phí = tổng 4 lượt", abs(r["cost_usd"] - 0.04) < 1e-9, r["cost_usd"])
check("HTML của CIO đã được làm sạch", "<img" not in r["summary_html"] and "&lt;img" in r["summary_html"], r["summary_html"])
check("không lộ dữ liệu nội bộ", "_explain_in" not in r)
check("webapp có dấu hiệu báo trước kèm mã và thuật ngữ",
      (r.get("dau_hieu") or {}).get("bat", [{}])[0].get("ma") == "B7(a)" and r["dau_hieu"]["thuat_ngu"], r.get("dau_hieu"))
_txt = re.sub(r"<[^>]+>", "", r["summary_html"])
check("báo cáo có dòng 🔎 lời thường, không mã B7, có nhãn thử nghiệm",
      "🔎" in _txt and "2,94 lần lãi vay" in _txt and "B7" not in _txt and "chưa kiểm chứng" in _txt, _txt)
check("dòng 🔎 bỏ dấu hiệu trọng yếu Nhỏ", "đầu tư mở rộng" not in _txt, _txt)
check("dòng 🔎 nằm trước lời miễn trừ", _txt.index("🔎") < _txt.lower().index("khuyến nghị đầu tư"), _txt)
check("báo cáo vẫn trong giới hạn từ", len(_txt.split()) <= bot.MAX_WORDS, len(_txt.split()))
# Anh 09/12: không để mã cột VCI trần; mọi từ viết tắt trên giao diện phải có diễn giải
import viet_tat  # noqa: E402
_vis = re.sub(r"<[^>]+>", " ", json.dumps({k: v for k, v in r.items() if k not in ("chart", "quota", "viet_tat")},
                                          ensure_ascii=False))
check("không còn mã cột VCI trần (bsa, noc, isa, cfa...) trên giao diện",
      not re.findall(r"\b(?:(?:bs|is|cf|no)[abs]|noc)\d+\b", _vis), re.findall(r"\b(?:(?:bs|is|cf|no)[abs]|noc)\d+\b", _vis))
_chu_hoa_viet = {"QUAN", "TRUNG", "MUA", "THEO", "CHO", "GIAO"}  # chữ thường viết hoa để nhấn, không phải viết tắt
_vt = [t for t in set(re.findall(r"(?<![\w/-])[A-ZĐ][A-Z0-9Đ\u00C0-\u1EF9]+(?:-(?:SX|BĐS))?(?:[/:][A-Z][A-Z0-9]*)?(?![\w/])", _vis))
       if not viet_tat.co(t) and t != r["symbol"] and not re.fullmatch(r"[A-D]\d+[a-d]?(?:-(?:SX|BĐS))?(?:\([ab]\))?", t)
       and t not in _chu_hoa_viet and not re.search(r"[\u00C0-\u1EF9]", t.replace("Đ", ""))]
check("mọi từ viết tắt trên giao diện đều có trong từ điển diễn giải", not _vt, sorted(_vt))
check("báo cáo kèm diễn giải từ viết tắt có mặt", {"LNST", "EBITDA", "P/E", "Signal"} <= {v["tu"] for v in r["viet_tat"]},
      [v["tu"] for v in r["viet_tat"]])
# Telegram (Anh 09/12): chữ đầy đủ kèm viết tắt ở lần đầu, báo cáo dài nhiều viết tắt vẫn trong giới hạn từ
_dai = "📊 <b>FPT</b>\n" + "\n".join(f"• LNST tăng YoY, P/E thấp, ROE cao, RSI 55, EBITDA tốt, CFO/LNST 1,1, TTM tăng, "
                                     f"CAGR 3 năm 12%, dòng {i} " + "chữ " * 12 for i in range(14))
_goc = agents.rules.sua_cio
agents.rules.sua_cio = lambda t, *a, **k: t
try:
    _tg = bot.bao_cao("FPT", {"qd": {}, "cio": {"ok": True, "text": _dai}, "dh": DH_MAU})
finally:
    agents.rules.sua_cio = _goc
_tg_txt = re.sub(r"<[^>]+>", "", _tg)
check("Telegram ghi chữ đầy đủ kèm viết tắt lần đầu",
      "Lợi nhuận sau thuế (LNST)" in _tg_txt and "(EBITDA)" in _tg_txt and _tg_txt.count("(LNST)") == 1, _tg_txt[:400])
check("Telegram nhiều viết tắt vẫn trong giới hạn từ", len(_tg.split()) <= bot.MAX_WORDS, len(_tg.split()))
check("dấu hiệu báo trước không gửi cho agent AI", not any("B7(a)" in b or "dau_hieu" in b or "2,94" in b for b in bodies))
check("trừ 1 lượt", r["quota"]["new_left"] == 2, r["quota"])

# đệm trong ngày
calls.clear()
st, r2, _ = req("/web/api/report", {"symbol": "FPT", "mode": "short"}, code="ma-binh-456")
check("người khác xem cùng mã: dùng đệm, 0 lượt AI", r2["cached"] and calls == [], calls)
check("xem đệm không trừ lượt", r2["quota"]["new_left"] == 3, r2["quota"])

# chuyên sâu dùng lại bản nhanh
calls.clear()
st, r3, _ = req("/web/api/report", {"symbol": "FPT", "mode": "deep"})
check("chuyên sâu chỉ thêm 1 lượt diễn giải", st == 200 and calls == ["giai_thich"], (st, calls, r3))
check("chuyên sâu có tab diễn giải", r3.get("explain", {}).get("ke_hoach") == "E", r3.get("explain"))
check("chi phí chuyên sâu cộng dồn", abs(r3["cost_usd"] - 0.05) < 1e-9, r3.get("cost_usd"))
st, r4, _ = req("/web/api/report", {"symbol": "VCB", "mode": "deep"})
check("hết lượt chuyên sâu trong ngày bị chặn", st == 429 and r4["error"] == "DEEP_LIMIT", r4)
calls.clear()
st, r5, _ = req("/web/api/report", {"symbol": "FPT", "mode": "short"})
check("hỏi bản nhanh khi đã có bản sâu: trả bản sâu từ đệm", r5["cached"] and r5.get("explain") and calls == [])

# giới hạn lượt người dùng
st, r6, _ = req("/web/api/report", {"symbol": "VCB", "mode": "short"})
check("ngân hàng: đèn NPL", st == 200 and any("NPL" in l["ten"] for l in r6["lights"]), r6.get("lights"))
st, r7, _ = req("/web/api/report", {"symbol": "HPG", "mode": "short"})
check("hết lượt người dùng bị chặn", st == 429 and r7["error"] == "USER_LIMIT", r7)
check("mã không tồn tại báo 404, không trừ lượt",
      req("/web/api/report", {"symbol": "ZZZ"}, code="ma-binh-456")[0] == 404 and
      req("/web/api/me", code="ma-binh-456")[1]["new_left"] == 3)
check("mã sai định dạng 400", req("/web/api/report", {"symbol": "FP"})[0] == 400)

# trần ngân sách
COST["usd"] = 0.2  # 4 lượt x 0,2 = 0,8 USD > trần ngày 0,5
store._mem.d.clear()
st, r8, _ = req("/web/api/report", {"symbol": "HPG", "mode": "short"}, code="ma-binh-456")
check("báo cáo vượt trần vẫn trả kết quả đã chạy", st == 200)
st, r9, _ = req("/web/api/report", {"symbol": "VCB", "mode": "short"}, code="ma-binh-456")
check("hết ngân sách ngày: báo mai quay lại", st == 429 and r9["error"] == "BUDGET_DAY" and "Mai quay lại" in r9["message"], r9)
check("đã có trong đệm thì vẫn xem được khi hết ngân sách",
      req("/web/api/report", {"symbol": "HPG", "mode": "short"})[0] == 200)
store._mem.d.clear()
store.add_spend(9.99, "web")
COST["usd"] = 0.0
st, r10, _ = req("/web/api/report", {"symbol": "VCB", "mode": "short"}, code="ma-binh-456")
check("hết ngân sách tháng", st == 429 and r10["error"] == "BUDGET_MONTH", r10)

# thống kê cho chủ
check("stats cần DATA_API_KEY", req("/web/api/stats")[0] == 401)
st, s, _ = req("/web/api/stats", headers={"X-API-Key": "khoa-chu"})
check("stats trả chi tiêu", st == 200 and s["web_usd"]["month"] >= 9.99, s)

# 08/12 (Anh mở HAH trên web thấy bản 05:42 giá 07/12 sau khi triển khai bản mới)
store._mem.d.clear()
COST["usd"] = 0.0
st, a1, _ = req("/web/api/report", {"symbol": "HPG", "mode": "short"}, code="ma-binh-456")
st, a2, _ = req("/web/api/report", {"symbol": "HPG", "mode": "short"}, code="ma-binh-456")
check("cùng phiên giá, cùng phiên bản: dùng đệm", a2.get("cached") is True, a2)
_v = web.VER
web.VER = "khac123"
st, a3, _ = req("/web/api/report", {"symbol": "HPG", "mode": "short"}, code="ma-binh-456")
check("triển khai phiên bản mới: không dùng báo cáo cũ trong ngày", st == 200 and a3.get("cached") is False, a3)
_fa = api.analyze
def _ngay_moi(sym):
    code, d = _fa(sym)
    d = json.loads(json.dumps(d)); d["price"]["date"] = "2099-01-02"
    return code, d
api.analyze = _ngay_moi
st, a4, _ = req("/web/api/report", {"symbol": "HPG", "mode": "short"}, code="ma-binh-456")
check("có phiên giá mới hơn bản trong đệm: làm báo cáo mới", st == 200 and a4.get("cached") is False, a4)
api.analyze = _fa
check("con_moi: bản làm trong phiên đang giao dịch, nay phiên đã đóng -> làm mới",
      not web.con_moi({"_phien": {"date": "2026-12-08", "dang_gd": True}},
                      {"price": {"date": "2026-12-08"}, "ta": {"phien_dang_giao_dich": False}}))
check("con_moi: không lấy được dữ liệu -> vẫn dùng đệm", web.con_moi({"_phien": {"date": "2026-12-07"}}, None))
web.VER = _v

# khóa IP nhập sai mã
store._mem.d.clear()
for _ in range(10):
    req("/web/api/report", {"symbol": "FPT"}, code="doan-mo")
st, r11, _ = req("/web/api/report", {"symbol": "FPT"})
check("IP nhập sai 10 lần bị khóa trong ngày", st == 429 and r11["error"] == "LOCKED", r11)

# CORS
store._mem.d.clear()
web.ORIGINS.add("https://vi-du.pages.dev")
st, _, hd = req("/web/api/config", headers={"Origin": "https://vi-du.pages.dev"})
check("CORS cho tên miền được phép", hd.get("Access-Control-Allow-Origin") == "https://vi-du.pages.dev")
st, _, hd = req("/web/api/config", headers={"Origin": "https://la.example"})
check("CORS chặn tên miền lạ", hd.get("Access-Control-Allow-Origin") is None)

srv.shutdown()
print("XONG, đã test webapp" if not fails else f"{fails} LỖI")
sys.exit(1 if fails else 0)
