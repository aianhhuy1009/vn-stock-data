"""Kiểm tra offline thư mục agents/: cấu hình, schema, prompt khớp khóa, ca thử dữ liệu thật. python test_agents.py"""
import json, os, sys
os.environ.update(TELEGRAM_BOT_TOKEN="123:abc", GEMINI_API_KEY="k")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agents, api, bot  # noqa: E401,E402
from agents import run_case  # noqa: E402

fails = 0
def check(name, cond, info=""):
    global fails
    print(("OK  " if cond else "LỖI ") + name, "" if cond else info)
    fails += not cond

A = agents.load_all()
for n, a in A.items():
    miss = [k for k in ("model", "thinking", "max_output_tokens", "timeout_s", "google_search", "json_output", "gioi_han_tu")
            if k not in a]
    check(f"{n}: config đủ trường", not miss, miss)
    keys = a["output_schema"].get("required", [])
    check(f"{n}: prompt nhắc đủ khóa đầu ra", all(f'"{k}"' in a["prompt"] for k in keys),
          [k for k in keys if f'"{k}"' not in a["prompt"]])
check("chỉ Vĩ mô bật Google Search", [n for n, a in A.items() if a["google_search"]] == ["macro"])
check("bot dùng đúng prompt trong agents/", bot.PROMPTS == {n: a["prompt"] for n, a in A.items()})

os.environ["GEMINI_MODEL_TA"] = "gemini-thu"; os.environ["AGENT_TIMEOUT"] = "9"; os.environ["GEMINI_THINKING"] = ""
t = agents.load("ta")
check("biến môi trường ghi đè config.json", t["model"] == "gemini-thu" and t["timeout_s"] == 9.0 and t["thinking"] == "", t)
for k in ("GEMINI_MODEL_TA", "AGENT_TIMEOUT", "GEMINI_THINKING"):
    os.environ.pop(k)

for sym in ("FPT", "VCB", "HPG"):
    code, d = api.to_contract(run_case.load_case(sym, live=False))
    check(f"{sym}: ca thử có dữ liệu", code == 200 and d["fa"]["quarters"] and "close" in d["ta"], code)
    inp = agents.build_inputs(sym, d, "2026-12-07")
    for n in ("fa", "macro", "ta"):
        e = agents.validate(inp[n], A[n]["input_schema"])
        check(f"{sym}: đầu vào {n} đúng schema", not e, e)

good = {
    "fa": {"nganh": "Ngân hàng", "bat_thuong": [{"ky": "2026Q2", "ly_do": "giảm trích lập", "ket_luan": "Đáng lo"}],
           "diem_manh": ["NPL thấp"], "co_do": [], "tom_tat": "P/B 1.6"},
    "macro": {"tac_dong": "Trung tính", "do_tin_cay": "Thấp",
              "yeu_to": [{"bien_so": "Lãi suất huy động", "so_lieu": "ổn định", "huong": "Trung tính", "tac_dong_den": "NIM"}],
              "tin_chinh": [{"ngay": "2026-12-03", "nguon": "NHNN", "tieu_de": "NHNN giữ lãi suất", "url": "https://sbv.gov.vn/a"}],
              "tin_dn": [], "rui_ro": "Tỷ giá"},
    "ta": {"xu_huong": "Giảm", "dong_tien": "Ra", "rsi": 33.9, "entry": None, "sl": 48.5, "tp": [50.9, 53.1], "rr": "1:0", "tin_hieu": "Chờ"},
    "cio": "📊 <b>VCB</b> <i>(Ngân hàng)</i> · Giá 49.65\n⚡ <b>NGẮN HẠN: QUAN SÁT (0%)</b>\n🏛 <b>TRUNG-DÀI HẠN: THEO DÕI</b>\n1⃣ a\n2⃣ b\n3⃣ c\n🚪 <b>Rà soát luận điểm khi:</b> d",
}
for n, v in good.items():
    e = agents.validate(v, A[n]["output_schema"])
    check(f"{n}: mẫu đúng qua schema", not e, e)
bad = agents.validate({"xu_huong": "Tăng mạnh", "dong_tien": "Vào", "entry": [1, 2, 3], "sl": "x", "tp": [], "rr": 2, "tin_hieu": ""},
                      A["ta"]["output_schema"])
check("ta: mẫu sai bị bắt (enum, số mục, kiểu)", len(bad) == 3, bad)
check("cio: thiếu dòng bị bắt", agents.validate("📊 X\n🏢 a", A["cio"]["output_schema"]) != [])
check("macro: nhãn cũ Tích cực bị bắt", agents.validate({**good["macro"], "tac_dong": "Tích cực"}, A["macro"]["output_schema"]) != [])
check("macro: tin thiếu URL bị bắt", agents.validate({**good["macro"], "tin_chinh": [{"ngay": "2026-12-03", "nguon": "x", "tieu_de": "t", "url": "không"}]},
      A["macro"]["output_schema"]) != [])
check("ta: rr null hợp lệ", not agents.validate({**good["ta"], "rr": None}, A["ta"]["output_schema"]))
check("fa: thiếu khóa bị bắt", any("bat_thuong" in x for x in agents.validate({"nganh": "x"}, A["fa"]["output_schema"])))
check("kỳ vọng: VCB TA phải Giảm", run_case.expect_check("VCB", "ta", {"xu_huong": "Tăng", "entry": [1, 2]}) != []
      and run_case.expect_check("VCB", "ta", good["ta"]) == [])
check("kỳ vọng: CIO VCB không MUA", run_case.expect_check("VCB", "cio", "📊 X\n⚡ <b>NGẮN HẠN: MUA THĂM DÒ (10%)</b>") != []
      and run_case.expect_check("VCB", "cio", good["cio"]) == [])

# Luật bằng code: chọn TP và ma trận quyết định
from agents import rules  # noqa: E402
kt = {"resistance": [47.65, 48.44], "high_20d": 51.32, "high_60d": 66.47}
t2, c2 = rules.ke_hoach({"entry": [46.63, 47.0], "sl": 45.7, "tp": [55, 60]}, kt)
check("TP = kháng cự gần nhất, R:R do code tính (FPT 07/12)", t2["tp"] == [47.65, 48.44] and c2["rr"] == 0.75
      and c2["dat_rr"] is False and c2["dat_sl"] is True, (t2, c2))
check("entry null -> không có kế hoạch", rules.ke_hoach({"entry": None, "sl": 48, "tp": [50]}, kt)[1] is None)
OK = {"sl_pct": 3, "rr": 2.5, "dat_sl": True, "dat_rr": True}
BAD = {**OK, "rr": 1.2, "dat_rr": False}
import datetime as _dt  # noqa: E402
_HOM_NAY = _dt.date.today().isoformat()
TIN = [{"ngay": _HOM_NAY, "nguon": "CafeF", "tieu_de": "Lãi suất giảm", "url": "https://cafef.vn/a"},
       {"ngay": _HOM_NAY, "nguon": "VnExpress", "tieu_de": "Tín dụng tăng", "url": "https://vnexpress.net/b"}]  # 2 tin độc lập
def qd(diem, vm, xh, dt="Trung tính", chk=OK, dg="Hợp lý", rsi=55, tin=TIN):
    return rules.quyet_dinh({"diem_bctc": diem, "dinh_gia": dg}, {"tac_dong": vm, "tin_chinh": tin, "do_tin_cay": "Cao"},
                            {"xu_huong": xh, "dong_tien": dt, "rsi": rsi}, chk)["hanh_dong"]
cases = [
    ((8, "Trung tính", "Tăng"), "MUA CHUẨN VỊ THẾ"),
    ((8, "Bất lợi", "Tăng"), "MUA THĂM DÒ"),
    ((8, "Thuận lợi", "Đi ngang"), "MUA THĂM DÒ"),
    ((8, "Thuận lợi", "Đi ngang", "Ra"), "QUAN SÁT"),
    ((8, "Trung tính", "Đi ngang"), "QUAN SÁT"),
    ((8, "Thuận lợi", "Giảm"), "QUAN SÁT"),
    ((6.5, "Trung tính", "Tăng"), "MUA THĂM DÒ"),
    ((6.5, "Trung tính", "Đi ngang"), "QUAN SÁT"),
    ((6.5, "Trung tính", "Giảm"), "ĐỨNG NGOÀI"),
    ((5.5, "Trung tính", "Tăng", "Vào"), "LƯỚT SÓNG NGẮN"),
    ((5.5, "Bất lợi", "Tăng", "Vào"), "ĐỨNG NGOÀI"),
    ((5.5, "Trung tính", "Đi ngang"), "ĐỨNG NGOÀI"),
]
for args, want in cases:
    got = qd(*args)
    check(f"ma trận {args} -> {want}", got == want, got)
KT_GAN = {"close": 20.1, "support": [19.73], "low_20d": 19.6}
KT_XA = {"close": 20.1, "support": [18.5], "low_20d": 18.9}
def qd_kt(kt):
    return rules.quyet_dinh({"diem_bctc": 6.5}, {"tac_dong": "Trung tính"}, {"xu_huong": "Giảm"}, None, kt)["hanh_dong"]
check("FA 6.5 + Giảm + giá về vùng hỗ trợ -> QUAN SÁT", qd_kt(KT_GAN) == "QUAN SÁT", qd_kt(KT_GAN))
check("FA 6.5 + Giảm + giá xa hỗ trợ -> ĐỨNG NGOÀI", qd_kt(KT_XA) == "ĐỨNG NGOÀI", qd_kt(KT_XA))
check("giá thủng hỗ trợ -> không tính là về vùng", rules.ve_vung_mua({"close": 18, "support": [19.7], "low_20d": 19.6}) is None)
check("hạ bậc: R:R không đạt -> QUAN SÁT", qd(8, "Trung tính", "Tăng", chk=BAD) == "QUAN SÁT")
check("hạ bậc: chưa có kế hoạch -> QUAN SÁT", qd(8, "Trung tính", "Tăng", chk=None) == "QUAN SÁT")
check("hạ bậc: Đắt -> MUA THĂM DÒ", qd(8, "Trung tính", "Tăng", dg="Đắt") == "MUA THĂM DÒ")
check("hạ bậc: RSI 72 -> MUA THĂM DÒ", qd(8, "Trung tính", "Tăng", rsi=72) == "MUA THĂM DÒ")
check("hạ bậc: Đắt + RSI 72 (FA 8) -> QUAN SÁT, không xuống lướt sóng", qd(8, "Trung tính", "Tăng", dg="Đắt", rsi=72) == "QUAN SÁT")
check("v4.1: RSI 76 -> tối đa QUAN SÁT", qd(8, "Trung tính", "Tăng", rsi=76) == "QUAN SÁT")
check("v4.1: dòng tiền Ra -> QUAN SÁT", qd(8, "Trung tính", "Tăng", dt="Ra") == "QUAN SÁT")
check("v4.1: Thuận lợi thiếu bằng chứng tính như Trung tính", qd(8, "Thuận lợi", "Đi ngang", tin=[]) == "QUAN SÁT")
check("v4.1: entry rộng trên 2% -> QUAN SÁT",
      qd(8, "Trung tính", "Tăng", chk={**OK, "entry_rong_pct": 3.1, "dat_entry": False}) == "QUAN SÁT")
check("FA lỗi -> QUAN SÁT", rules.quyet_dinh({"loi": "timeout"}, {"tac_dong": "Thuận lợi"},
      {"xu_huong": "Tăng"}, OK)["hanh_dong"] == "QUAN SÁT")
fixed = rules.ep_khuyen_nghi("📊 X\n🎯 <b>KHUYẾN NGHỊ: MUA CHUẨN VỊ THẾ (30%)</b>\n1⃣ a",
                             {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"})
check("CIO viết sai khuyến nghị -> code sửa lại", "KHUYẾN NGHỊ: QUAN SÁT (0%)" in fixed and "MUA" not in fixed, fixed)
qd2 = {"ngan_han": {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, "trung_dai_han": {"hanh_dong": "TÍCH LŨY"},
       "hanh_dong": "QUAN SÁT", "ty_trong": "0%"}
f2 = rules.ep_khuyen_nghi("📊 X\n⚡ <b>NGẮN HẠN: MUA THĂM DÒ (10-20%)</b>\n1⃣ a", qd2)
check("v4.1: sửa dòng NGẮN HẠN, chèn dòng TRUNG-DÀI HẠN còn thiếu",
      "NGẮN HẠN: QUAN SÁT (0%)" in f2 and "TRUNG-DÀI HẠN: TÍCH LŨY" in f2 and "MUA" not in f2, f2)

# Chạy run_case end-to-end với Gemini giả
def fake(url, body, headers=None, timeout=10):
    a = next(k for k, v in bot.PROMPTS.items() if v == body["systemInstruction"]["parts"][0]["text"])
    txt = good[a] if a == "cio" else json.dumps(good[a], ensure_ascii=False)
    return 200, {"candidates": [{"content": {"parts": [{"text": txt}]}}]}
bot._post_json = fake
run_case.out.clear()
rc = run_case.main(["all", "VCB"])
log = "\n".join(run_case.out)
check("run_case all chạy đủ 4 agent", rc == 0 and log.count("✅ đúng schema") == 4 and "⚠️ lệch" not in log, log[-600:])

print("XONG," if not fails else f"{fails} LỖI,", "đã test", "agents/")
sys.exit(1 if fails else 0)
