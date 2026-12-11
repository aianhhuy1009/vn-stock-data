"""Test sổ khuyến nghị bất biến (so_khuyen_nghi.py), offline: giả lập AI và GitHub. python test_so_khuyen_nghi.py

Kiểm: mặc định tắt (không gọi mạng); bật thì mỗi khuyến nghị mới thành đúng 1 commit chỉ thêm 2 file mới;
không ghi đè file đã có; nhánh bị lệch thì làm lại, không force; GitHub lỗi/chậm không làm lỗi hay chậm báo cáo;
không lộ khóa bí mật; Telegram và webapp ghi đúng kênh; báo cáo giữ nguyên khi bật/tắt.
"""
import os as _os
_os.environ.setdefault("VI_MO", "off")
import base64, gzip, hashlib, json, os, sys, time
os.environ.update(TELEGRAM_BOT_TOKEN="123:abc", GEMINI_API_KEY="gemini-bi-mat-123", ALLOWED_CHAT_IDS="42",
                  SHOW_TIMING="false", RENDER_GIT_COMMIT="abcdef1234567890", FA_CTCK_CHUYEN_TIEP="1",
                  CLAUDE_MODEL_CIO="claude-sonnet-5-5", REDIS_URL="redis://:matkhau-bi-mat@host:6379")
for _k in ("ANTHROPIC_API_KEY", "CLAUDE_EFFORT", "LLM_PROVIDER", "SO_KHUYEN_NGHI", "SO_KN_GITHUB_TOKEN",
           "SO_KN_REPO", "SO_KN_NHANH"):
    os.environ.pop(_k, None)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bot  # noqa: E402
import so_khuyen_nghi as skn  # noqa: E402

fails = 0
def check(name, cond, info=""):
    global fails
    print(("OK  " if cond else "LỖI ") + name, info if not cond else "")
    fails += 0 if cond else 1

# ---------- giả lập AI (giống test_bot.py) ----------
sent = []
def fake_post(url, body, headers=None, timeout=10):
    if "api.telegram.org" in url:
        if url.endswith("/sendMessage"):
            sent.append(body["text"])
        return 200, {"ok": True}
    sys_prompt = body["systemInstruction"]["parts"][0]["text"]
    agent = next(k for k, v in bot.PROMPTS.items() if v == sys_prompt)
    if agent == "cio":
        txt = "<b>📊 FPT</b>\nBáo cáo thử."
    else:
        txt = {"fa": '{"diem_bctc":8,"dinh_gia":"Hợp lý","co_do":["nợ vay tăng"]}',
               "macro": '{"tac_dong":"Tích cực","yeu_to":["lãi suất thấp"]}',
               "ta": '{"phuong_an":"A2","vsa":"Chưa đủ dữ liệu","tin_hieu":"RSI 55"}'}[agent]
    return 200, {"candidates": [{"content": {"parts": [{"text": txt}]}}]}
bot._post_json = fake_post

DATA = {"ok": True, "symbol": "FPT", "exchange": "HOSE", "name": "FPT", "price": {"close": 101, "date": "2026-12-11"},
        "fa": {"quarters": [{"q": f"2026Q{i}", "revenue": 100, "net_profit": 20} for i in (3, 2, 1)]
               + [{"q": "2025Q4", "revenue": 100, "net_profit": 20}], "so_quy": 4, "ratios": {"roe": 25}},
        "valuation": {"pe_5y_avg": 18}, "icb": {"level1": "Công nghệ"},
        "ta": {"close": 101, "rsi14": 55, "ema9": 100, "wma45": 99, "support": [99.5], "low_20d": 98,
               "resistance": [110, 115], "high_20d": 108, "vol_ratio": 1.0, "chg_1d_pct": 0.5}}
def data_fn(sym):
    return 200, {**DATA, "symbol": sym}

# ---------- giả lập GitHub Git Data API ----------
class FakeGH:
    def __init__(self, files=None):
        self.blobs, self.trees, self.commits, self.calls = {}, {}, {}, []
        self.cham, self.loi_patch, self.patch_bodies, self.exc = 0.0, 0, [], None
        t = self._tree(dict(files or {"README.md": self._blob(b"so\n")}))
        self.head = self._commit(t, [])

    def _sha(self, b):
        return hashlib.sha1(b).hexdigest()

    def _blob(self, b):
        s = self._sha(b"blob" + b); self.blobs[s] = b; return s

    def _tree(self, files):
        s = self._sha(json.dumps(sorted(files.items())).encode()); self.trees[s] = files; return s

    def _commit(self, tree, parents):
        s = self._sha(json.dumps([tree, parents, len(self.commits)]).encode())
        self.commits[s] = {"tree": tree, "parents": parents}; return s

    def chen(self, path, b):  # commit khác chen vào nhánh
        files = dict(self.trees[self.commits[self.head]["tree"]]); files[path] = self._blob(b)
        self.head = self._commit(self._tree(files), [self.head])

    def files(self, sha=None):
        return {p: self.blobs[s] for p, s in self.trees[self.commits[sha or self.head]["tree"]].items()}

    def __call__(self, method, url, body=None):
        self.calls.append((method, url, json.dumps(body) if body else ""))
        if self.exc:
            raise self.exc
        if self.cham:
            time.sleep(self.cham)
        path = url.split("/repos/aianhhuy1009/vn-stock-snapshots", 1)[1]
        if method == "POST" and path == "/git/blobs":
            return 201, {"sha": self._blob(base64.b64decode(body["content"]))}
        if method == "GET" and path == "/git/ref/heads/so-khuyen-nghi":
            return 200, {"object": {"sha": self.head}}
        if method == "GET" and path.startswith("/git/ref/"):
            return 404, {"message": "Not Found"}
        if method == "GET" and path.startswith("/git/commits/"):
            return 200, {"tree": {"sha": self.commits[path.rsplit("/", 1)[1]]["tree"]}}
        if method == "GET" and path.startswith("/contents/"):
            p, ref = path[len("/contents/"):].split("?ref=")
            from urllib.parse import unquote
            return (200, {}) if unquote(p) in self.trees[self.commits[ref]["tree"]] else (404, {})
        if method == "POST" and path == "/git/trees":
            files = dict(self.trees[body["base_tree"]])
            for e in body["tree"]:
                files[e["path"]] = e["sha"]
            return 201, {"sha": self._tree(files)}
        if method == "POST" and path == "/git/commits":
            return 201, {"sha": self._commit(body["tree"], body["parents"])}
        if method == "PATCH" and path == "/git/refs/heads/so-khuyen-nghi":
            self.patch_bodies.append(body)
            if self.loi_patch:
                self.loi_patch -= 1
                self.chen(f"khac/{self.loi_patch}.txt", b"x")
                return 422, {"message": "Update is not a fast forward"}
            if body.get("force") or self.commits[body["sha"]]["parents"] != [self.head]:
                return 422, {"message": "Update is not a fast forward"}
            self.head = body["sha"]
            return 200, {"object": {"sha": self.head}}
        return 404, {"message": "Not Found " + path}

def bat(token="ghp_token_bi_mat_xyz"):
    os.environ["SO_KHUYEN_NGHI"] = "1"
    if token:
        os.environ["SO_KN_GITHUB_TOKEN"] = token
    else:
        os.environ.pop("SO_KN_GITHUB_TOKEN", None)

def tat():
    os.environ.pop("SO_KHUYEN_NGHI", None); os.environ.pop("SO_KN_GITHUB_TOKEN", None)

def chay_telegram():
    sent.clear()
    bot.handle_update({"update_id": time.time_ns(), "message": {"chat": {"id": 42}, "text": "FPT"}}, data_fn)
    return sent[-1] if sent else None

# 1. Mặc định tắt: không gọi GitHub, báo cáo như cũ
gh = FakeGH(); skn._http = gh
check("1. mặc định tắt", not skn.bat())
bao_cao_tat = chay_telegram()
skn.cho_xong(5)
check("1. tắt: không gọi GitHub", gh.calls == [], gh.calls[:2])
check("1. tắt: vẫn gửi báo cáo", bao_cao_tat and "FPT" in bao_cao_tat)
check("1. ghi() trả None khi tắt", skn.ghi("FPT", DATA, {}) is None)

# 2. Bật, ghi qua Telegram: 1 commit, đúng 2 file mới, không đổi file cũ
bat(); gh = FakeGH(); skn._http = gh
dau_cu, files_cu = gh.head, gh.files()
bao_cao_bat = chay_telegram()
check("2. báo cáo giống hệt khi tắt", bao_cao_bat == bao_cao_tat)
check("2. ghi xong trong thời gian chờ", skn.cho_xong(10))
moi = {p: b for p, b in gh.files().items() if p not in files_cu}
check("2. đúng 1 commit mới, cha là đầu nhánh cũ", gh.commits[gh.head]["parents"] == [dau_cu])
check("2. thêm đúng 2 file", len(moi) == 2, list(moi))
check("2. file cũ giữ nguyên", all(gh.files()[p] == b for p, b in files_cu.items()))
p_bg = next((p for p in moi if p.endswith(".json")), "")
p_hs = next((p for p in moi if p.endswith(".json.gz")), "")
check("2. đường dẫn bản ghi", p_bg.startswith("so_khuyen_nghi/ban_ghi/2026-") and "_FPT_" in p_bg, p_bg)
bg = json.loads(moi.get(p_bg, b"{}"))
hs_b = gzip.decompress(moi.get(p_hs, gzip.compress(b"{}")))
hs = json.loads(hs_b)
check("2. kênh telegram", bg.get("kenh") == "telegram", bg.get("kenh"))
check("2. có mã, thời điểm, giá tham chiếu", bg.get("ma") == "FPT" and bg.get("thoi_diem_utc")
      and bg.get("gia_tham_chieu", {}).get("gia") == 101 and bg["gia_tham_chieu"].get("ngay") == "2026-12-11", bg.get("gia_tham_chieu"))
check("2. có nhãn ngắn hạn và trung-dài hạn", bg.get("nhan", {}).get("ngan_han") and bg["nhan"].get("trung_dai_han"), bg.get("nhan"))
check("2. có điểm thành phần do Python chấm", bg.get("diem", {}).get("nguon") == "python"
      and "diem_bctc" in bg["diem"] and "tieu_chi" in bg["diem"], list(bg.get("diem", {})))
check("2. có cờ đỏ", "co_do_nang" in bg.get("co_do", {}))
check("2. phiên bản: commit, cờ bật/tắt", bg.get("phien_ban", {}).get("commit") == "abcdef1234567890"
      and bg["phien_ban"]["co_bat_tat"].get("FA_CTCK_CHUYEN_TIEP") == "1"
      and bg["phien_ban"]["co_bat_tat"].get("CLAUDE_MODEL_CIO") == "claude-sonnet-5-5"
      and bg["phien_ban"]["co_bat_tat"].get("MAX_WORDS", "x") is None, bg.get("phien_ban"))
check("2. có phiên bản dấu hiệu, vĩ mô", bg["phien_ban"].get("dau_hieu") and bg["phien_ban"].get("vi_mo"))
check("2. có mô hình AI từng agent", {"fa", "macro", "ta", "cio"} <= set(bg.get("ai", {})), bg.get("ai"))
check("2. có chất lượng dữ liệu", bg.get("chat_luong_du_lieu", {}).get("data_quality"))
check("2. mã băm hồ sơ khớp", bg.get("ho_so", {}).get("sha256") == hashlib.sha256(hs_b).hexdigest()
      and bg["ho_so"]["duong_dan"] == p_hs)
check("2. hồ sơ có dữ liệu vào nguyên vẹn", hs.get("du_lieu_vao", {}).get("price") == DATA["price"])
check("2. mã băm dữ liệu vào khớp", bg["du_lieu_vao"]["sha256"] == hashlib.sha256(skn._json(hs["du_lieu_vao"])).hexdigest())
check("2. hồ sơ có đầu vào/ra agent, quyết định, CIO", all(k in hs for k in ("dau_vao_agent", "ket_qua_agent",
      "fa_code", "kiem_soat", "quyet_dinh", "cio")) and hs["cio"].get("text"))
check("2. không force", all(b.get("force") is False for b in gh.patch_bodies), gh.patch_bodies)
tat_ca = json.dumps([c[2] for c in gh.calls]) + json.dumps(bg) + hs_b.decode()
check("2. không lộ khóa bí mật", not any(s in tat_ca for s in ("ghp_token_bi_mat_xyz", "gemini-bi-mat-123",
      "matkhau-bi-mat", "123:abc")))
check("2. không ghi giá trị biến bí mật", not any(k in bg["phien_ban"]["co_bat_tat"] for k in
      ("SO_KN_GITHUB_TOKEN", "GEMINI_API_KEY", "REDIS_URL", "TELEGRAM_BOT_TOKEN", "ALLOWED_CHAT_IDS")))

# 3. Webapp ghi kênh web
import web  # noqa: E402
gh = FakeGH(); skn._http = gh
rep = web.build_short("FPT", {**DATA})
skn.cho_xong(10)
bgw = [json.loads(b) for p, b in gh.files().items() if p.startswith("so_khuyen_nghi/ban_ghi/")]
check("3. web: báo cáo ok", rep.get("ok"))
check("3. web: 1 bản ghi kênh web", len(bgw) == 1 and bgw[0]["kenh"] == "web", [x.get("kenh") for x in bgw])
check("3. web: không lộ id sổ ra trang", "so_kn" not in json.dumps(web.public(rep)))

# 4. Nhánh bị commit khác chen vào: làm lại trên đầu mới, giữ commit kia, không force
gh = FakeGH(); gh.loi_patch = 2; skn._http = gh
r = skn.ghi("FPT", DATA, {"qd": {"hanh_dong": "QUAN SÁT"}}, kenh="khac", today="2026-12-11")
skn.cho_xong(10)
f = gh.files()
check("4. ghi được sau 2 lần lệch", any(p.startswith("so_khuyen_nghi/ban_ghi/") for p in f), list(f))
check("4. giữ commit chen vào", "khac/1.txt" in f and "khac/0.txt" in f)
check("4. không force", all(b.get("force") is False for b in gh.patch_bodies))

# 5. Không ghi đè file đã có
bg5, hs5 = skn.tao_ban_ghi("FPT", DATA, {"qd": {}}, fa_code=None, kq=None, kenh="khac", today="2026-12-11")
gh = FakeGH(); skn._http = gh
gh.chen(f"so_khuyen_nghi/ban_ghi/{bg5['thoi_diem_vn'][:7]}/{bg5['id']}.json", b"cu")
dau = gh.head
try:
    skn.day_len(bg5, hs5); loi5 = None
except skn.LoiGhi as e:
    loi5 = str(e)
check("5. từ chối ghi đè", loi5 and "không ghi đè" in loi5, loi5)
check("5. nhánh không đổi", gh.head == dau)

# 6. GitHub lỗi hoặc chậm: không ném lỗi, không làm chậm báo cáo, in bản ghi ra log để khôi phục
import io, contextlib  # noqa: E401,E402
gh = FakeGH(); gh.exc = OSError("mạng lỗi"); skn._http = gh
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    t0 = time.time(); bc6 = chay_telegram(); t6 = time.time() - t0
    skn.cho_xong(10)
check("6. GitHub lỗi: vẫn gửi báo cáo", bc6 == bao_cao_tat)
check("6. GitHub lỗi: in SO_KN_BAN_GHI để khôi phục", "SO_KN_LOI" in buf.getvalue() and "SO_KN_BAN_GHI {" in buf.getvalue())
gh = FakeGH(); gh.cham = 0.5; skn._http = gh
t0 = time.time(); r6 = skn.ghi("FPT", DATA, {"qd": {}}, kenh="khac"); t_ghi = time.time() - t0
check("6. GitHub chậm: ghi() trả ngay", t_ghi < 0.2, f"{t_ghi:.2f}s")
check("6. GitHub chậm: vẫn ghi xong ở nền", skn.cho_xong(20) and any(p.startswith("so_khuyen_nghi/ban_ghi/") for p in gh.files()))
def no(*a, **k):
    raise RuntimeError("hỏng")
goc = skn.tao_ban_ghi; skn.tao_ban_ghi = no
with contextlib.redirect_stdout(io.StringIO()):
    bc6b = chay_telegram()
skn.tao_ban_ghi = goc
check("6. lỗi khi tạo bản ghi: vẫn gửi báo cáo", bc6b == bao_cao_tat)

# 7. Bật mà thiếu token: không gọi mạng, chỉ in log
bat(token=None); gh = FakeGH(); skn._http = gh
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    bc7 = chay_telegram()
check("7. thiếu token: không gọi GitHub", gh.calls == [])
check("7. thiếu token: vẫn gửi báo cáo", bc7 == bao_cao_tat)
check("7. thiếu token: in bản ghi ra log", "SO_KN_BAN_GHI {" in buf.getvalue())

# 8. Nhánh chưa có: báo lỗi rõ, không tạo nhánh, không ghi vào main
bat(); os.environ["SO_KN_NHANH"] = "chua-co"; gh = FakeGH(); skn._http = gh
try:
    skn.day_len(bg5, hs5); loi8 = None
except skn.LoiGhi as e:
    loi8 = str(e)
os.environ.pop("SO_KN_NHANH")
check("8. nhánh chưa có: lỗi 404", loi8 and "404" in loi8, loi8)
check("8. không cập nhật nhánh nào", not any(c[0] == "PATCH" for c in gh.calls))

tat()
print("\nTất cả đạt" if not fails else f"\n{fails} mục LỖI")
sys.exit(1 if fails else 0)
