"""Kiểm tích hợp PR 32 (bản vá chuyển tiếp CTCK) trên CI: dữ liệu VCI thật, pipeline thật của bot (Agent 0, chấm FA,
3 agent AI, luật, CIO), rồi dựng ĐÚNG văn bản Telegram (bot.analyze_symbol) và JSON webapp (web.build_short + public)
như bot đang chạy. KHÔNG gửi Telegram (không gọi bot.send/tg, không có TELEGRAM_BOT_TOKEN), KHÔNG đụng Render.
Mỗi mã chạy pipeline một lần (đệm run_pipeline) để Telegram và webapp dùng cùng một kết quả.
Ra thư mục out_ctck/: <MA>.telegram.html, <MA>.web.json, bang_diem.md, bang_diem.json."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime

sys.path.insert(0, ".")
assert not os.getenv("TELEGRAM_BOT_TOKEN"), "không được có token Telegram khi kiểm"
import api  # noqa: E402
import bot  # noqa: E402
import store  # noqa: E402
import web  # noqa: E402
from agents import cham_fa, kiem_soat, rules  # noqa: E402

MA = sys.argv[1:] or ["SSI", "VND", "HCM", "VCI", "MBS", "SHS", "VIX", "FTS", "BSI", "ORS"]
OUT = "out_ctck"
os.makedirs(OUT, exist_ok=True)

_goc, _dem = bot.run_pipeline, {}


def _run_mot_lan(sym, d):
    if sym not in _dem:
        _dem[sym] = _goc(sym, d)
    return _dem[sym]


bot.run_pipeline = _run_mot_lan
bot.send = bot.tg = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("không gửi Telegram khi kiểm"))

bang = []
def _muc2(text: str) -> str:
    """Mục 2 (vĩ mô) có tiêu đề và ít nhất một gạch nội dung không."""
    ls = text.splitlines()
    i = next((k for k, l in enumerate(ls) if "2⃣" in l), None)
    if i is None:
        return "dự phòng, có dòng 🌏" if any(l.startswith("🌏") for l in ls) else "mất mục vĩ mô"
    return "có gạch" if i + 1 < len(ls) and ls[i + 1].lstrip().startswith("•") else "không có gạch"


for sym in MA:
    code, d = api.analyze(sym)
    dong = {"ma": sym, "http": code}
    if code != 200:
        bang.append(dong)
        continue
    today = datetime.now(bot.VN_TZ).strftime("%Y-%m-%d")
    kq = kiem_soat.kiem_tra(d, today)
    fc = cham_fa.cham(d, kq)
    os.environ["FA_CTCK_CHUYEN_TIEP"] = "0"
    fc_cu = cham_fa.cham(d, kq)
    os.environ.pop("FA_CTCK_CHUYEN_TIEP")
    text = bot.analyze_symbol(sym, lambda s: (code, d))
    open(f"{OUT}/{sym}.telegram.html", "w").write(text)
    p = _dem.get(sym) or {}
    rep = web.build_short(sym, d)
    if rep.get("ok"):
        rep["generated_at"] = datetime.now(store.VN_TZ).strftime("%H:%M %d/%m/%Y")
        rep["mode"] = "short"
        rep = {**web.public(rep), "cached": False}
    json.dump(rep, open(f"{OUT}/{sym}.web.json", "w"), ensure_ascii=False, indent=1, default=str)
    print("WEB " + json.dumps(rep, ensure_ascii=False, default=str), flush=True)  # artifact có thể không tải được
    qd = p.get("qd") or {}
    dh = qd.get("trung_dai_han") or {}
    # Nhãn dài hạn chỉ bằng code, vĩ mô trung tính, kỹ thuật thật: để tách phần AI khỏi phần luật
    qd0 = rules.quyet_dinh({}, {"tac_dong": "Trung tính"}, {"xu_huong": "Đi ngang", "dong_tien": "Trung tính"},
                           None, d.get("ta"), kq, fc, today)
    dong.update({
        "bctc_ky": (kq.get("moc_du_lieu") or {}).get("bctc_ky"), "data_quality": kq.get("data_quality"),
        "nhom": fc.get("nhom"), "phien_ban": fc.get("phien_ban_fa"), "diem": fc.get("diem_bctc"),
        "diem_cu_luu": fc.get("diem_bctc_cu"), "diem_tat_ban_va": fc_cu.get("diem_bctc"),
        "diem_nhom": fc.get("diem_nhom"), "diem_nhom_tat_ban_va": fc_cu.get("diem_nhom"),
        "na_nganh": {k: v.get("diem_neu_cham_cach_cu") for k, v in (fc.get("na_nganh") or {}).items()},
        "co_do_nang": fc.get("co_do_nang_ly_do"), "dinh_gia": fc.get("dinh_gia"),
        "chat_luong": fc.get("chat_luong_loi_nhuan"), "tham_khao": fc.get("tham_khao"),
        "nhan_dai_han_pipeline": dh.get("hanh_dong"), "ly_do_dai_han": dh.get("ly_do"), "bu_tru": dh.get("bu_tru"),
        "ngan_han_pipeline": (qd.get("ngan_han") or {}).get("hanh_dong"),
        "nhan_dai_han_chi_code": (qd0.get("trung_dai_han") or {}).get("hanh_dong"),
        "vi_mo_ai": (p.get("macro") or {}).get("tac_dong"), "cio_ok": (p.get("cio") or {}).get("ok"),
        "agent_loi": {k: r.get("error") for k, r in (p.get("res") or {}).items() if not r.get("ok")},
        "pipeline_loi": p.get("loi"), "web_ok": rep.get("ok"), "usd": p.get("usd"),
        "co_dong_xay_dung": "🏗" in text and "Công ty chứng khoán" in text, "co_dong_bu_tru": "⚖️" in text,
        "so_tu": len(text.split()), "muc2": _muc2(text), "co_dong_cfo": any(l.startswith("⚙️") and "dòng tiền" in l for l in text.splitlines()),
        "hien_no_vay": "Nợ vay/vốn chủ:" in text and "ngưỡng 1,5 đang N/A" in text,
        "co_dong_co_do": any("Cờ đỏ nặng:" in l for l in text.splitlines()) or "dự phòng" in text.splitlines()[0],
    })
    bang.append(dong)
    print(f"===== {sym} =====\n{text}\n", flush=True)
    print("BANG " + json.dumps(dong, ensure_ascii=False, default=str), flush=True)

ok = [x for x in bang if x.get("so_tu")]
if ok:
    dai = max(ok, key=lambda x: x["so_tu"])
    print(f"DAI_NHAT {dai['ma']} {dai['so_tu']} từ; mục 2: {dai['muc2']}", flush=True)
    print("KIEM_MUC2 " + json.dumps({x["ma"]: [x["so_tu"], x["muc2"], x["co_dong_co_do"], x["hien_no_vay"]] for x in ok},
                                ensure_ascii=False), flush=True)
json.dump(bang, open(f"{OUT}/bang_diem.json", "w"), ensure_ascii=False, indent=1, default=str)
md = ["| Mã | BCTC | Điểm | Tắt bản vá | Nhóm còn chấm | N/A (điểm cũ) | Nhãn dài hạn | Chỉ code | Ngắn hạn | Bù trừ |",
      "|---|---|---|---|---|---|---|---|---|---|"]
for x in bang:
    md.append("| {ma} | {bctc_ky} | {diem} | {diem_tat_ban_va} | {diem_nhom} | {na_nganh} | {nhan_dai_han_pipeline} | "
              "{nhan_dai_han_chi_code} | {ngan_han_pipeline} | {bt} |".format(**{**{k: x.get(k) for k in (
                  "ma", "bctc_ky", "diem", "diem_tat_ban_va", "diem_nhom", "na_nganh", "nhan_dai_han_pipeline",
                  "nhan_dai_han_chi_code", "ngan_han_pipeline")}, "bt": (x.get("bu_tru") or {}).get("thanh_phan") or ""}))
open(f"{OUT}/bang_diem.md", "w").write("\n".join(md) + "\n")
print("\n".join(md))
