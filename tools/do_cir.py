"""Đo tác động sửa CIR (PR riêng 12-12-2026) trên 143 mã. Chỉ ĐỌC: không gửi Telegram, không gọi AI,
không ghi sổ khuyến nghị.

Mỗi mã lấy dữ liệu VCI MỘT lần, rồi chạy hai hợp đồng trên cùng dữ liệu đó:
  truoc = api.to_contract(s, cir=False)  (đúng hợp đồng đang chạy: CIR bị bỏ)
  sau   = api.to_contract(s, cir=True)   (CIR 4 quý đưa vào fa.ratios)
  mot_quy = như sau nhưng chấm bằng CIR một quý của VCI (bản PR 35 lần 1), chỉ để so
và chấm Agent 0, FA, Data Confidence (module shadow PR 34), nhãn khuyến nghị bằng rules.quyet_dinh với vĩ mô
Trung tính và kỹ thuật Đi ngang giữ cố định (để mọi khác biệt nhãn chỉ đến từ FA). Vì cùng một lần lấy dữ liệu nên
lỗi nguồn chập chờn không tạo khác biệt giả giữa trước và sau.

Dùng: CACHE_OFF=1 DAU_HIEU_BAO_TRUOC=0 python tools/do_cir.py tools/mau_do_du_lieu_11_12_2026.txt --ngay 2026-12-11
In mỗi mã một dòng "CIR|{json}", cuối cùng các dòng "TONG|...".
"""
from __future__ import annotations

import copy
import json
import os
import sys
import time
from collections import Counter
from datetime import date

os.environ.setdefault("CACHE_OFF", "1")
os.environ.setdefault("DAU_HIEU_BAO_TRUOC", "0")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import api  # noqa: E402
import fetch_data  # noqa: E402
import tin_cay_du_lieu as tc  # noqa: E402
from agents import cham_fa, kiem_soat, rules  # noqa: E402

LAN_THU = 3
QUAN_TRONG = {"snapshot", "px", "inc", "bal", "cf", "rt", "pf", "lab"}
VM = {"tac_dong": "Trung tính"}
TA = {"xu_huong": "Đi ngang", "dong_tien": "Trung tính"}


def doc_mau(path: str) -> list[tuple[str, str]]:
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.split("#")[0].split()
        if len(line) >= 2:
            out += [(line[0], s.upper()) for s in line[1:]]
    return out


def lay(sym: str) -> tuple[dict, dict, int]:
    s, lan, loi1 = None, 0, {}
    for lan in range(1, LAN_THU + 1):
        try:
            s = fetch_data.get_snapshot(sym)
        except Exception as e:  # noqa: BLE001
            s = {"meta": {"errors": {"snapshot": str(e)[:120]}}}
        err = dict((s.get("meta") or {}).get("errors") or {})
        if lan == 1:
            loi1 = err
        if not (set(err) & QUAN_TRONG):
            break
        time.sleep(2 * lan)
    return s, loi1, lan


def lay_raw(sym: str):
    from dau_hieu import truc_tiep
    from dau_hieu.du_lieu import BoSo
    loi = None
    for i in range(LAN_THU):
        try:
            return BoSo(truc_tiep.dung_anh_chup(sym, truc_tiep.lay_raw(sym, timeout=15))), None
        except Exception as e:  # noqa: BLE001
            loi = str(e)[:160]
            time.sleep(2 * (i + 1))
    return None, loi


def mot_ban(d: dict, bs, today: date) -> dict:
    kq = kiem_soat.kiem_tra(d, today)
    fa = cham_fa.cham(d, kq)
    dg = tc.danh_gia(d, kq, fa, bs, today)
    qd = rules.quyet_dinh({}, VM, TA, None, d.get("ta"), kq, fa, today)
    out = {
        "muc": dg["muc"], "thieu_a": dg["thieu_a"], "thieu_b": dg["thieu_b"], "day_du_b_pct": dg["day_du_b_pct"],
        "tran_de_xuat": dg["tran_de_xuat"], "dc_cir": (dg["truong"].get("cir") or {}).get("trang_thai"),
        "dq": kq.get("data_quality"), "fa_diem": fa.get("diem_bctc"), "fa_du": fa.get("du_du_lieu"),
        "fa_nhom_thieu": fa.get("nhom_thieu"), "fa_khong_cham": fa.get("khong_cham"),
        "fa_hieu_qua": (fa.get("diem_nhom") or {}).get("hieu_qua"),
        "fa_tc_hieu_qua": [f"{t['ten']} {t['diem']:+d} ({t['so_lieu']})" for t in fa.get("tieu_chi") or []
                           if t["nhom"] == "hieu_qua"],
        "fa_dinh_gia": fa.get("dinh_gia"), "fa_chat_luong": fa.get("chat_luong_loi_nhuan"),
        "nhan_dai": (qd.get("trung_dai_han") or {}).get("hanh_dong"),
        "nhan_ngan": (qd.get("ngan_han") or {}).get("hanh_dong"),
    }
    if d.get("exchange") == "UPCOMINDEX":   # lỗi tên sàn đã biết (báo cáo bước 3): đo thêm nếu sửa tên sàn
        d2 = {**d, "exchange": "UPCOM"}
        kq2 = kiem_soat.kiem_tra(d2, today)
        fa2 = cham_fa.cham(d2, kq2)
        qd2 = rules.quyet_dinh({}, VM, TA, None, d2.get("ta"), kq2, fa2, today)
        out.update(muc_neu_sua_san=tc.danh_gia(d2, kq2, fa2, bs, today)["muc"], fa_diem_neu_sua_san=fa2.get("diem_bctc"),
                   nhan_dai_neu_sua_san=(qd2.get("trung_dai_han") or {}).get("hanh_dong"))
    return out


def do_mot_ma(sym: str, nhom: str, today: date) -> dict:
    t0 = time.time()
    rec = {"ma": sym, "nhom_ky_vong": nhom}
    s, loi1, lan = lay(sym)
    rec.update(loi_nguon_lan_1=loi1, so_lan_goi=lan, loi_nguon=(s.get("meta") or {}).get("errors") or {})
    if "symbol" not in s:
        return {**rec, "loi": "get_snapshot lỗi cả các lần gọi lại"}
    bs, loi_raw = lay_raw(sym)
    rec["loi_raw"] = loi_raw
    ban = {}
    # bản "mot_quy": như PR 35 lần 1 (chấm bằng CIR một quý của VCI), cùng snapshot, chỉ để so với bản 4 quý
    s1 = copy.deepcopy(s)
    if s1.get("sector_type") == "bank":
        q1 = api.cir_mot_quy((s1.get("valuation") or {}).get("cir_pct"))
        s1.setdefault("fin", {})["cir"] = {"trang_thai": q1["trang_thai"], "gia_tri": q1["gia_tri"]}
    for ten, co, snap in (("truoc", False, s), ("sau", True, s), ("mot_quy", True, s1)):
        code, d = api.to_contract(copy.deepcopy(snap), cir=co)
        if code != 200:
            return {**rec, "loi": f"to_contract {code}"}
        ban[ten] = mot_ban(d, bs, today)
        if ten == "mot_quy":
            rec["cir_mot_quy_hop_dong"] = (d.get("fa") or {}).get("ratios", {}).get("cir_pct")
        if ten == "sau":
            rec["cir_ttm"] = (s.get("fin") or {}).get("cir")
            rec["cir_chuyen_doi"] = (d.get("meta") or {}).get("cir_chuyen_doi")
            rec["cir_hop_dong"] = (d.get("fa") or {}).get("ratios", {}).get("cir_pct")
            rec["roe"] = (d.get("fa") or {}).get("ratios", {}).get("roe")
            rec["ky_chi_so"] = (d.get("fa") or {}).get("ratios", {}).get("period")
            rec["nhom_pipeline"] = tc.nhom_do(d)
            rec["san"] = d.get("exchange")
    rec.update(cir_nguon=(s.get("valuation") or {}).get("cir_pct"), truoc=ban["truoc"], sau=ban["sau"],
               mot_quy=ban["mot_quy"],
               doi={k: [ban["truoc"][k], ban["sau"][k]] for k in ban["sau"] if ban["truoc"].get(k) != ban["sau"].get(k)},
               doi_mot_quy={k: [ban["truoc"][k], ban["mot_quy"][k]] for k in ban["mot_quy"]
                            if ban["truoc"].get(k) != ban["mot_quy"].get(k)},
               giay=round(time.time() - t0, 1))
    return rec


def tong_hop(recs: list[dict]) -> list[str]:
    out = []
    nh = [r for r in recs if r.get("nhom_pipeline") == "ngan_hang"]
    out.append(f"TONG|ngan_hang_pipeline|{len(nh)}|cir_chuyen_doi|" +
               str(Counter((r.get("cir_chuyen_doi") or {}).get("trang_thai") for r in nh)))
    for k in ("muc", "fa_diem", "fa_du", "nhan_dai", "nhan_ngan", "dc_cir", "thieu_b", "fa_dinh_gia", "fa_chat_luong"):
        doi = [r["ma"] for r in recs if k in (r.get("doi") or {})]
        out.append(f"TONG|doi|{k}|{len(doi)} mã|{' '.join(doi)}")
    for k in ("fa_diem", "nhan_dai", "nhan_ngan"):
        doi = [r["ma"] for r in recs if k in (r.get("doi_mot_quy") or {})]
        out.append(f"TONG|doi_neu_mot_quy|{k}|{len(doi)} mã|{' '.join(doi)}")
    khac_nh = [r["ma"] for r in recs if r.get("doi") and r.get("nhom_pipeline") != "ngan_hang"]
    out.append("TONG|doi_ngoai_ngan_hang|" + (" ".join(khac_nh) or "không có"))
    return out


def main(argv: list[str]) -> int:
    mau = doc_mau(argv[1])
    today = date.fromisoformat(argv[argv.index("--ngay") + 1]) if "--ngay" in argv else date.today()
    print(f"BAT_DAU|do_cir|{tc.PHIEN_BAN}|ngay={today}|{len(mau)} mã", flush=True)
    recs = []
    for nhom, sym in mau:
        r = do_mot_ma(sym, nhom, today)
        recs.append(r)
        print("CIR|" + json.dumps(r, ensure_ascii=False, separators=(",", ":"), default=str), flush=True)
    for line in tong_hop(recs):
        print(line, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
