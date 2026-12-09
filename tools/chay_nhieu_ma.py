"""Chạy dấu hiệu báo trước (giai đoạn 1) cho nhiều mã trên ảnh chụp, xuất bảng tổng hợp Markdown + JSON.

    python3 tools/chay_nhieu_ma.py FPT VCB VHM --snap ../vn-stock-snapshots/data --out bao_cao.md [--json kq.json]

Không gửi Telegram, không đổi nhãn. Mỗi mã: kiểm dữ liệu tự động, rồi từng dấu hiệu với lý do bật / chưa bật.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dau_hieu import PHIEN_BAN_CONG_THUC  # noqa: E402
from dau_hieu.dau_hieu import chay, doc_cau_hinh, nhom_nganh  # noqa: E402
from dau_hieu.du_lieu import BoSo, chon_anh_chup  # noqa: E402
from dau_hieu.kiem_du_lieu import kiem  # noqa: E402

TEN_NHOM = {"san_xuat": "Sản xuất", "bat_dong_san": "Bất động sản", "dich_vu": "Dịch vụ, CNTT",
            "ngan_hang": "Ngân hàng", "chung_khoan": "Công ty chứng khoán", "bao_hiem": "Bảo hiểm"}


def vn(s: str) -> str:
    """Đổi cách viết số kiểu Anh (1,234.5) sang kiểu Việt (1.234,5) trong câu giải thích."""
    import re
    return re.sub(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+",
                  lambda m: m.group(0).replace(",", "X").replace(".", ",").replace("X", "."), s)


def mot_ma(root, sym, den_ngay, cfg):
    bs = BoSo(chon_anh_chup(root, sym, den_ngay))
    p = bs.ky_list[-1]
    nhom = nhom_nganh(bs)
    return bs, p, nhom, kiem(bs, p, nhom, cfg), chay(bs, p, cfg, nhom)


def doi_chieu_ssi(bs, p, d):
    """So số VCI kỳ p với số SSI chép trong file (tỷ đồng). Lệch quá max(0,5 tỷ; 0,1%) thì báo."""
    lech = []
    for f, v in d.items():
        x = bs.get(f, p)
        if x is None:
            lech.append(f"{f} VCI thiếu (SSI {v:,.1f})")
        elif abs(x / 1e9 - v) > max(0.5, 0.001 * abs(v)):
            lech.append(f"{f} VCI {x / 1e9:,.1f} so SSI {v:,.1f}")
    return {"ten": f"Đối chiếu nguồn thứ hai (SSI) kỳ {p}, {len(d)} dòng", "ket_qua": "lệch" if lech else "đạt",
            "chi_tiet": "; ".join(lech) if lech else f"khớp cả {len(d)} dòng (bảng cân đối, kết quả kinh doanh, dòng tiền chính)"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("ma", nargs="+")
    ap.add_argument("--snap", default=os.path.join(ROOT, "..", "vn-stock-snapshots", "data"))
    ap.add_argument("--den-ngay", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--ssi", default=None, help="JSON số SSI cùng kỳ (tools/doi_chieu_ssi/), thêm phép kiểm đối chiếu")
    a = ap.parse_args(argv)
    cfg = doc_cau_hinh()
    ssi = json.load(open(a.ssi, encoding="utf-8")) if a.ssi else {}
    L, J, tom = [], {}, []
    w = L.append
    for sym in a.ma:
        bs, p, nhom, kd, kq = mot_ma(a.snap, sym, a.den_ngay, cfg)
        if sym in ssi:
            kd.append(doi_chieu_ssi(bs, p, ssi[sym]))
        J[sym] = {"kiem_du_lieu": kd, **kq}
        lech = [k for k in kd if k["ket_qua"] == "lệch"]
        bat = [d for d in kq["dau_hieu"] if d.get("trang_thai") in ("Watch", "Signal")]
        ghi = [d for d in kq["dau_hieu"] if d.get("trang_thai") == "Chỉ ghi chú"]
        tom.append((sym, TEN_NHOM[nhom], p, len(kq["dau_hieu"]),
                    ", ".join(f"{d['ma']} {d['trang_thai']}" for d in bat) or "không",
                    ", ".join(d["ma"] for d in ghi) or "—", len(lech)))
        w(f"## {sym} ({TEN_NHOM[nhom]}), kỳ {p}\n")
        w(f"Ảnh chụp `{bs.data_version}` lấy lúc {bs.fetched_at}; VCI ghi ngày công bố {bs.cong_bo_vci(p)}; "
          "ngày công bố chính thức chưa xác minh.\n")
        if kq.get("ghi_chu_nhom"):
            w(f"> {kq['ghi_chu_nhom']}\n")
        w("**Kiểm dữ liệu**\n")
        for k in kd:
            dau = {"đạt": "✓", "lệch": "✗", "không áp dụng": "–"}[k["ket_qua"]]
            w(f"- {dau} {k['ten']}: {vn(k['chi_tiet'])}")
        w("")
        if kq["dau_hieu"]:
            w("**Dấu hiệu**\n")
            w("| Mã | Dấu hiệu | Trạng thái | Tin cậy | Vì sao |")
            w("| --- | --- | --- | --- | --- |")
            for d in kq["dau_hieu"]:
                vs = "; ".join(d["vi_sao"])
                l1 = d.get("lop1") or {}
                if l1.get("kich_hoat"):
                    vs += f". Lớp 1 ({l1.get('so_quan_sat')} quan sát): " + "; ".join(l1["kich_hoat"])
                if d.get("pham_vi"):
                    vs += ". Phạm vi: " + d["pham_vi"]
                if d.get("chua_kiem"):
                    vs += ". Chưa kiểm: " + "; ".join(d["chua_kiem"])
                w(f"| {d['ma']} | {d['ten']} | {d.get('trang_thai')} | {d.get('do_tin_cay') or '—'} | {vn(vs)} |")
            w("")
    head = ["# Dấu hiệu báo trước, giai đoạn 1: chạy trên ảnh chụp VCI\n",
            f"Phiên bản công thức `{PHIEN_BAN_CONG_THUC}`, cấu hình ngưỡng thử nghiệm `{cfg['phien_ban']}`. "
            "Chỉ kiểm thử và lưu, không gửi Telegram, không đổi nhãn.\n",
            "| Mã | Nhóm | Kỳ | Số dấu hiệu xét | Watch / Signal | Chỉ ghi chú | Phép kiểm dữ liệu lệch |",
            "| --- | --- | --- | ---: | --- | --- | ---: |"]
    head += [f"| {s} | {n} | {p} | {c} | {b} | {g} | {l} |" for s, n, p, c, b, g, l in tom]
    txt = "\n".join(head + [""] + L) + "\n"
    if a.out:
        open(a.out, "w", encoding="utf-8").write(txt)
    else:
        print(txt)
    if a.json:
        json.dump(J, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main()
