"""
Chạy thử từng agent với dữ liệu thật để tinh chỉnh prompt/cấu hình.

  python -m agents.run_case fa FPT              # 1 agent, dữ liệu chụp sẵn trong agents/cases/
  python -m agents.run_case all FPT VCB HPG     # cả chuỗi FA + Vĩ mô + Kỹ thuật -> CIO
  python -m agents.run_case ta HPG --live       # lấy dữ liệu mới từ VCI thay cho bản chụp
  python -m agents.run_case all FPT --dry       # chỉ in đầu vào, không gọi Gemini (không cần khóa)

Cần ANTHROPIC_API_KEY hoặc GEMINI_API_KEY (trừ --dry). Mỗi lần in: đầu vào, đầu ra, thời gian, lỗi schema và độ lệch so với
agents/cases/expect.json. Trên GitHub Actions kết quả hiện ở trang Summary của lần chạy.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import agents  # noqa: E402
import vi_mo  # noqa: E402

CASES = agents.DIR / "cases"
out: list[str] = []


def say(s: str = "") -> None:
    print(s, flush=True)
    out.append(s)


def bang_vi_mo(live: bool) -> list[dict]:
    """Số vĩ mô chính thức cho Agent Vĩ mô: --live lấy thật từ NHNN, Cục Thống kê; không thì dùng mẫu thật trong vi_mo/mau."""
    if live:
        return vi_mo.thu_thap()
    mau = Path(vi_mo.__file__).parent / "mau"
    r = {"content-structures/3450260": "lnh.json", "content-structures/3450482": "ls_dieu_hanh_nhnn.json",
         "sbv.gov.vn": "ty_gia_doan.html", "wp-json": "wp_cpi.json", "tin-tuc-thong-ke": "bai_cpi_links.html",
         ".xlsx": "cpi_2026_11.xlsx"}

    def get(url, timeout=None):
        for k, f in r.items():
            if k in url:
                return (mau / f).read_bytes()
        raise OSError("không có mẫu cho " + url)
    import datetime as _dt
    return vi_mo.thu_thap(get, _dt.datetime(2026, 12, 9, 10, 0, tzinfo=vi_mo.M.VN))


def load_case(sym: str, live: bool) -> dict:
    if live:
        import fetch_data
        return fetch_data.get_snapshot(sym)
    p = CASES / f"{sym}.json"
    if not p.exists():
        sys.exit(f"Chưa có bản chụp {p.name}. Dùng --live hoặc chạy: python fetch_data.py {sym} > {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def expect_check(sym: str, agent: str, val) -> list[str]:
    exp = json.loads((CASES / "expect.json").read_text(encoding="utf-8")).get(sym, {}).get(agent, {})
    lech = []
    for k, rule in exp.items():
        if k == "nganh_chua":
            if rule.lower() not in str((val or {}).get("nganh", "")).lower():
                lech.append(f"nganh nên chứa '{rule}'")
        elif k == "co_do_chua_mot":
            txt = " ".join(map(str, (val or {}).get("co_do") or [])).lower()
            if not any(w.lower() in txt for w in rule):
                lech.append(f"co_do nên nhắc một trong {rule}")
        elif k == "khong_chua":
            lines = str(val or "").strip().splitlines()
            tag = "NGẮN HẠN:" if any("NGẮN HẠN:" in l.upper() for l in lines) else "KHUYẾN NGHỊ"
            line = next((l for l in lines if tag in l.upper()), lines[0] if lines else "")
            act = line.upper().split(tag, 1)[-1]
            if rule in act:
                lech.append(f"khuyến nghị không nên có '{rule}': {line[:70]}")
        elif isinstance(val, dict) and val.get(k) not in rule:
            lech.append(f"{k}={val.get(k)!r}, kỳ vọng {rule}")
    return lech


def report(sym: str, agent: str, payload: dict, res: dict | None, cfg: dict) -> None:
    say(f"### {sym} · {agent.upper()} ({cfg['model']}, thinking={cfg.get('thinking') or 'tắt'})")
    err_in = agents.validate(payload, cfg["input_schema"])
    say(f"Đầu vào: {len(json.dumps(payload, ensure_ascii=False))} ký tự"
        + (f" · lỗi schema vào: {'; '.join(err_in)}" if err_in else ""))
    if res is None:
        say("```json\n" + json.dumps(payload, ensure_ascii=False, indent=1)[:3000] + "\n```")
        return
    if not res["ok"]:
        say(f"❌ Lỗi sau {res['ms']} ms: {res['error']}")
        return
    val = res.get("json", res.get("text"))
    errs = agents.validate(val, cfg["output_schema"])
    lech = expect_check(sym, agent, val)
    say(f"⏱ {res['ms']} ms · {agents._words(val)} từ · "
        + ("✅ đúng schema" if not errs else "❌ " + "; ".join(errs))
        + ("" if not lech else " · ⚠️ lệch kỳ vọng: " + "; ".join(lech)))
    body = json.dumps(val, ensure_ascii=False, indent=1) if isinstance(val, dict) else val
    say(("```json\n" if isinstance(val, dict) else "```\n") + body + "\n```")


def main(argv: list[str]) -> int:
    flags = {a for a in argv if a.startswith("--")}
    args = [a for a in argv if not a.startswith("--")]
    if not args or args[0] not in (*agents.NAMES, "all"):
        print(__doc__)
        return 2
    which, syms = args[0], [s.upper() for s in args[1:]] or ["FPT", "VCB", "HPG"]
    dry, live = "--dry" in flags, "--live" in flags
    if which == "cio":
        which = "all"  # CIO cần đầu ra của 3 agent kia
    if not dry and not (os.getenv("GEMINI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")):
        print("Chưa có ANTHROPIC_API_KEY/GEMINI_API_KEY: chạy chế độ --dry (chỉ in đầu vào).")
        dry = True
    os.environ.setdefault("TELEGRAM_BOT_TOKEN", "")
    import api
    import bot
    from concurrent.futures import ThreadPoolExecutor

    for sym in syms:
        code, d = api.to_contract(load_case(sym, live))
        if code != 200:
            say(f"### {sym}: không có dữ liệu (HTTP {code} {d.get('error')})")
            continue
        today = (d.get("price") or {}).get("date") or bot.datetime.now(bot.VN_TZ).strftime("%Y-%m-%d")
        kq = agents.kiem_soat.kiem_tra(d, today)
        fa_code = agents.cham_fa.cham(d, kq)
        say(f"### {sym} · Python: Agent 0 {kq['data_quality']} {kq['canh_bao']} · FA {fa_code['diem_bctc']:g}/10, "
            f"{fa_code['dinh_gia']} ({fa_code.get('dinh_gia_so_lieu')}), lợi nhuận {fa_code['chat_luong_loi_nhuan']}, "
            f"cờ đỏ nặng {fa_code['co_do_nang_ly_do'] or 'không'}")
        inputs = agents.build_inputs(sym, d, today, kq, fa_code)
        vm = bang_vi_mo(live)
        inputs["macro"]["so_lieu_chinh_thuc"] = vi_mo.cho_agent(vm)
        names = ["fa", "macro", "ta"] if which == "all" else [which]
        if dry:
            for n in names:
                report(sym, n, inputs[n], None, bot.AGENTS[n])
            continue
        with ThreadPoolExecutor(3) as ex:
            res = dict(zip(names, ex.map(lambda n: bot.run_agent(n, inputs[n]), names)))
        for n in names:
            report(sym, n, inputs[n], res[n], bot.AGENTS[n])
        if which == "all":
            o = {k: (r["json"] if r["ok"] else {"loi": r["error"]}) for k, r in res.items()}
            if res["macro"]["ok"] and bot.AGENTS["macro"]["google_search"] and not res["macro"].get("tim_kiem"):
                o["macro"] = agents.rules.vi_mo_khong_tim_kiem(o["macro"])
                say("Vĩ mô: lượt gọi không có tìm kiếm thật, code bỏ tin và số liệu AI tự nêu")
            fa = agents.gop_fa(o["fa"], fa_code)
            o["ta"] = agents.gop_ta(o["ta"], inputs["ta"].get("code"))
            ta, chk, qd = agents.tong_hop(d, fa, o["macro"], o["ta"], kq, fa_code, today)
            o["macro"] = agents.them_bien_so_nganh(o["macro"], d, qd)
            o["macro"] = agents.rules.danh_gia_vi_mo(o["macro"], vm, qd.get("vi_mo_kiem_tra"))
            say("Đánh giá tác động vĩ mô (sau chuẩn hóa của Python):\n```json\n"
                + json.dumps(o["macro"].get("danh_gia_tac_dong"), ensure_ascii=False, indent=1) + "\n```")
            dh = qd.get("trung_dai_han") or {}
            say(f"Code: TP {ta.get('tp')} · kiểm tra {chk}\n\nNgắn hạn {qd['hanh_dong']} ({qd['ty_trong']}): "
                + "; ".join(qd["ly_do"]) + f"\n\nTrung-dài hạn {dh.get('hanh_dong')}: " + "; ".join(dh.get("ly_do", [])))
            payload = agents.cio_input(sym, d, fa, o["macro"], ta, chk, qd, kq)
            cio = bot.run_agent("cio", payload, timeout=max(5.0, bot.AGENTS["cio"]["timeout_s"]))
            report(sym, "cio", payload, cio, bot.AGENTS["cio"])
            if cio.get("ok"):
                sua = agents.rules.sua_cio(cio["text"], qd, fa, ta, chk, o["macro"])
                say("Bản gửi người dùng (sau lớp sửa của code)" + (" (không đổi)" if sua == cio["text"] else "")
                    + ":\n```\n" + sua + "\n```")
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
