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


LAN_THU = 3
QUAN_TRONG = {"snapshot", "px", "inc", "bal", "cf", "rt", "pf", "lab"}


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
    # Lần 1 giống bot đang chạy (mỗi lời gọi tối đa CALL_TIMEOUT giây). Nếu lời gọi quan trọng lỗi, gọi lại
    # tối đa LAN_THU lần để tách "nguồn chập chờn" khỏi "dữ liệu thật sự không có". Ghi lỗi lần 1 riêng.
    s, lan = None, 0
    for lan in range(1, LAN_THU + 1):
        try:
            s = fetch_data.get_snapshot(sym)
        except Exception as e:  # noqa: BLE001
            s = {"meta": {"errors": {"snapshot": str(e)[:120]}}}
        err = {k: v for k, v in ((s.get("meta") or {}).get("errors") or {}).items()}
        if lan == 1:
            rec["loi_nguon_lan_1"] = err
        if not (set(err) & QUAN_TRONG):
            break
        time.sleep(2 * lan)
    rec["so_lan_goi"] = lan
    rec["loi_nguon"] = (s.get("meta") or {}).get("errors") or {}
    if "symbol" not in s:
        return {**rec, "loi": "get_snapshot lỗi cả các lần gọi lại", "muc": "Không đủ"}
    code, d = api.to_contract(s)
    if code != 200:
        return {**rec, "loi": f"to_contract {code}: {d.get('error') if isinstance(d, dict) else d}"[:200],
                "muc": "Không đủ"}
    kq = kiem_soat.kiem_tra(d, today)
    fa = cham_fa.cham(d, kq)
    bs, loi_raw = None, None
    from dau_hieu import truc_tiep
    from dau_hieu.du_lieu import BoSo
    for i in range(LAN_THU):
        try:
            bs = BoSo(truc_tiep.dung_anh_chup(sym, truc_tiep.lay_raw(sym, timeout=15)))
            loi_raw = None
            break
        except Exception as e:  # noqa: BLE001
            loi_raw = str(e)[:160]
            time.sleep(2 * (i + 1))
    dg = tc.danh_gia(d, kq, fa, bs, today)
    # Agent 0 chỉ nhận HOSE/HNX/UPCOM; VCI trả 'UPCOMINDEX' cho mã UPCOM. Đo thêm mức nếu sửa tên sàn,
    # để tách lỗi mã nguồn này khỏi độ đầy đủ dữ liệu. KHÔNG sửa pipeline ở đây.
    if d.get("exchange") == "UPCOMINDEX":
        d2 = {**d, "exchange": "UPCOM"}
        kq2 = kiem_soat.kiem_tra(d2, today)
        dg2 = tc.danh_gia(d2, kq2, cham_fa.cham(d2, kq2), bs, today)
        rec.update(muc_neu_sua_ten_san=dg2["muc"], thieu_a_neu_sua_ten_san=dg2["thieu_a"],
                   thieu_b_neu_sua_ten_san=dg2["thieu_b"], dq_neu_sua_ten_san=kq2.get("data_quality"),
                   loi_neu_sua_ten_san=kq2.get("loi_du_lieu"))
    val = s.get("valuation") or {}
    rec.update({
        "nhom_pipeline": dg["nhom_do"], "nganh_fa": cham_fa.nhom_nganh(d),
        "lech_nhom": dg["nhom_do"] != nhom_ky_vong,
        "icb": [x for x in (d.get("icb") or {}).values() if x],
        "muc": dg["muc"], "thieu_a": dg["thieu_a"], "thieu_b": dg["thieu_b"],
        "tran_de_xuat": dg["tran_de_xuat"], "canh_bao_tin_cay": dg["canh_bao"], "an_toan_von": dg["an_toan_von"],
        "day_du_a_pct": dg["day_du_a_pct"], "day_du_b_pct": dg["day_du_b_pct"],
        "data_quality": kq.get("data_quality"), "loi_du_lieu": kq.get("loi_du_lieu"),
        "canh_bao": kq.get("canh_bao"), "khong_cham_agent0": kq.get("khong_cham"),
        "fa_diem": fa.get("diem_bctc"), "fa_khong_cham": fa.get("khong_cham"), "fa_du_du_lieu": fa.get("du_du_lieu"),
        "bctc_ky": (d.get("fa") or {}).get("chi_so", {}).get("den_ky"), "ky_ky_vong": dg["ky_ky_vong"],
        "so_quy_hop_le": (d.get("fa") or {}).get("so_quy_hop_le"), "so_quy_nguon": (d.get("fa") or {}).get("so_quy_nguon"),
        "loai_so": (d.get("fa") or {}).get("loai_so"), "cong_bo": (d.get("fa") or {}).get("cong_bo"),
        "ngay_gia": (d.get("price") or {}).get("date"),
        # nợ vay trên bảng cân đối số thô (bsa56 vay ngắn hạn, bsa71 vay dài hạn): đối chiếu khi no_vay_vcsh thiếu
        "vay_tho": [bs.get(f, bs.ky_list[-1]) for f in ("bsa56", "bsa71")] if bs else None,
        "raw_ky_cuoi": bs.ky_list[-1] if bs else None, "raw_so_ky": len(bs.ky_list) if bs else 0,
        "raw_loai_so": bs.loai_so if bs else None, "loi_raw": loi_raw,
        # CIR có trong bảng chỉ số VCI (fetch_data) nhưng hợp đồng api.to_contract không đưa sang: đo riêng để chứng minh
        "san": d.get("exchange"), "car_trong_snapshot": val.get("car_pct"),
        "cir_trong_snapshot": val.get("cir_pct"), "cir_trong_hop_dong": (d.get("fa") or {}).get("ratios", {}).get("cir_pct"),
        "truong": {k: {kk: vv for kk, vv in v.items() if kk in ("bac", "trang_thai", "co_8q", "co_20q", "ky", "tre_quy",
                                                                  "gia_tri", "so_quy_lich_su", "ly_do", "chi_so",
                                                                  "nguon_hop_le", "trang_thai_nguon", "gia_tri_nguon")}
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
        m2 = Counter(r.get("muc_neu_sua_ten_san") or r.get("muc") for r in rs)
        out.append(f"TONG|{nhom}|neu_sua_ten_san|" + ", ".join(f"{m}: {m2.get(m, 0)}" for m in tc.MUC))
        out.append(f"TONG|{nhom}|loi_lan_1|{sum(1 for r in rs if set(r.get('loi_nguon_lan_1') or {}) & QUAN_TRONG)} mã"
                   f"|con_loi_sau_goi_lai|{sum(1 for r in rs if set(r.get('loi_nguon') or {}) & QUAN_TRONG)} mã")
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
