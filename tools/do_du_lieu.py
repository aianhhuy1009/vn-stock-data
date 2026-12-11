"""Đo độ đầy đủ dữ liệu từng mã (bước 3 Multi v5.0.1). Chỉ ĐỌC: không gửi Telegram, không gọi AI,
không ghi sổ khuyến nghị, không đổi điểm hay nhãn.

Dùng: CACHE_OFF=1 DAU_HIEU_BAO_TRUOC=0 python tools/do_du_lieu.py tools/mau_do_du_lieu_11_12_2026.txt [--ngay YYYY-MM-DD]
In mỗi mã một dòng "DO|{json}" (để đọc lại từ log GitHub Actions), cuối cùng in bảng tổng hợp theo nhóm "TONG|...".
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import date

os.environ.setdefault("CACHE_OFF", "1")
os.environ.setdefault("DAU_HIEU_BAO_TRUOC", "0")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import api  # noqa: E402
import fetch_data  # noqa: E402
import tin_cay_du_lieu as tc  # noqa: E402
from agents import cham_fa, kiem_soat  # noqa: E402


def doc_mau(path: str) -> list[tuple[str, str]]:
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.split("#")[0].split()
        if len(line) >= 2:
            out += [(line[0], s.upper()) for s in line[1:]]
    return out


def do_mot_ma(sym: str, nhom_ky_vong: str, today: date) -> dict:
    t0 = time.time()
    rec = {"ma": sym, "nhom_ky_vong": nhom_ky_vong}
    try:
        s = fetch_data.get_snapshot(sym)
    except Exception as e:  # noqa: BLE001
        return {**rec, "loi": f"get_snapshot: {e}"[:200], "muc": "Không đủ"}
    rec["loi_nguon"] = (s.get("meta") or {}).get("errors") or {}
    code, d = api.to_contract(s)
    if code != 200:
        return {**rec, "loi": f"to_contract {code}: {d.get('error') if isinstance(d, dict) else d}"[:200],
                "muc": "Không đủ"}
    kq = kiem_soat.kiem_tra(d, today)
    fa = cham_fa.cham(d, kq)
    bs, loi_raw = None, None
    try:
        from dau_hieu import truc_tiep
        from dau_hieu.du_lieu import BoSo
        bs = BoSo(truc_tiep.dung_anh_chup(sym, truc_tiep.lay_raw(sym)))
    except Exception as e:  # noqa: BLE001
        loi_raw = str(e)[:160]
    dg = tc.danh_gia(d, kq, fa, bs, today)
    val = s.get("valuation") or {}
    rec.update({
        "nhom_pipeline": dg["nhom_do"], "nganh_fa": cham_fa.nhom_nganh(d),
        "lech_nhom": dg["nhom_do"] != nhom_ky_vong,
        "icb": [x for x in (d.get("icb") or {}).values() if x],
        "muc": dg["muc"], "thieu_a": dg["thieu_a"], "thieu_b": dg["thieu_b"],
        "day_du_a_pct": dg["day_du_a_pct"], "day_du_b_pct": dg["day_du_b_pct"],
        "data_quality": kq.get("data_quality"), "loi_du_lieu": kq.get("loi_du_lieu"),
        "canh_bao": kq.get("canh_bao"), "khong_cham_agent0": kq.get("khong_cham"),
        "fa_diem": fa.get("diem_bctc"), "fa_khong_cham": fa.get("khong_cham"), "fa_du_du_lieu": fa.get("du_du_lieu"),
        "bctc_ky": (d.get("fa") or {}).get("chi_so", {}).get("den_ky"), "ky_ky_vong": dg["ky_ky_vong"],
        "so_quy_hop_le": (d.get("fa") or {}).get("so_quy_hop_le"), "so_quy_nguon": (d.get("fa") or {}).get("so_quy_nguon"),
        "loai_so": (d.get("fa") or {}).get("loai_so"), "cong_bo": (d.get("fa") or {}).get("cong_bo"),
        "ngay_gia": (d.get("price") or {}).get("date"),
        "raw_ky_cuoi": bs.ky_list[-1] if bs else None, "raw_so_ky": len(bs.ky_list) if bs else 0,
        "raw_loai_so": bs.loai_so if bs else None, "loi_raw": loi_raw,
        # CIR có trong bảng chỉ số VCI (fetch_data) nhưng hợp đồng api.to_contract không đưa sang: đo riêng để chứng minh
        "cir_trong_snapshot": val.get("cir_pct"), "cir_trong_hop_dong": (d.get("fa") or {}).get("ratios", {}).get("cir_pct"),
        "truong": {k: {kk: vv for kk, vv in v.items() if kk in ("bac", "trang_thai", "co_8q", "co_20q", "ky", "tre_quy",
                                                                  "gia_tri", "so_quy_lich_su")}
                   for k, v in dg["truong"].items()},
        "giay": round(time.time() - t0, 1),
    })
    return rec


def tong_hop(recs: list[dict]) -> list[str]:
    out = []
    by = defaultdict(list)
    for r in recs:
        by[r.get("nhom_pipeline") or r["nhom_ky_vong"]].append(r)
    for nhom, rs in sorted(by.items()):
        muc = Counter(r.get("muc") for r in rs)
        out.append(f"TONG|{nhom}|{len(rs)} mã|" + ", ".join(f"{m}: {muc.get(m, 0)}" for m in tc.MUC))
        tt = defaultdict(Counter)
        for r in rs:
            for k, v in (r.get("truong") or {}).items():
                tt[(v["bac"], k)][v["trang_thai"]] += 1
        for (bac, k), c in sorted(tt.items()):
            n = sum(c.values())
            out.append(f"TONG|{nhom}|{bac}|{k}|VALID {c.get('VALID', 0)}/{n}|" +
                       " ".join(f"{t} {x}" for t, x in sorted(c.items()) if t != "VALID"))
    lech = [f"{r['ma']}({r['nhom_ky_vong']}->{r.get('nhom_pipeline')})" for r in recs if r.get("lech_nhom")]
    out.append("TONG|lech_nhom|" + (" ".join(lech) or "không có"))
    return out


def main(argv: list[str]) -> int:
    mau = doc_mau(argv[1] if len(argv) > 1 else os.path.join(os.path.dirname(__file__), "mau_do_du_lieu_11_12_2026.txt"))
    today = date.fromisoformat(argv[argv.index("--ngay") + 1]) if "--ngay" in argv else date.today()
    print(f"BAT_DAU|{tc.PHIEN_BAN}|ngay={today}|ky_ky_vong={tc.ky_ky_vong(today)}|{len(mau)} mã", flush=True)
    recs = []
    for nhom, sym in mau:
        r = do_mot_ma(sym, nhom, today)
        recs.append(r)
        print("DO|" + json.dumps(r, ensure_ascii=False, separators=(",", ":"), default=str), flush=True)
    for line in tong_hop(recs):
        print(line, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
