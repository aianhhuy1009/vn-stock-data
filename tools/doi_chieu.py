"""Lập bảng đối chiếu tay một mã, một kỳ: số VCI gốc, kết quả Python, quan sát lớp 1.
Dùng: python3 tools/doi_chieu.py HPG 2026Q3 --snap ../vn-stock-snapshots/data --out doi_chieu_HPG_2026Q3.md"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dau_hieu import PHIEN_BAN_CONG_THUC  # noqa: E402
from dau_hieu.bang_chi_bao import bang  # noqa: E402
from dau_hieu.chi_so import (cfo_ttm, dang_thuc_no_vay, ebitda_ttm, ebit_loi_quy, kiem_dinh_nghia_nguyen_gia,  # noqa: E402
                             lai_vay_ttm, no_rong, so_ngay)
from dau_hieu.dau_hieu import A3, chay, doc_cau_hinh  # noqa: E402
from dau_hieu.du_lieu import BoSo, chon_anh_chup, lui  # noqa: E402


def f(v, nd=0):
    if v is None:
        return "—"
    if isinstance(v, str):
        return v
    s = f"{v:,.{nd}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def vn(s: str) -> str:
    """Đổi số kiểu 1,737.5 trong câu giải thích sang kiểu Việt 1.737,5."""
    import re
    return re.sub(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+", lambda m: m.group(0).replace(",", "X").replace(".", ",").replace("X", "."), s)


def t(v, nd=0):
    return f(None if v is None else v / 1e9, nd)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("ma"); ap.add_argument("ky")
    ap.add_argument("--snap", default="../vn-stock-snapshots/data")
    ap.add_argument("--den-ngay", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--bctc", default=None, help="file JSON số chép tay từ BCTC gốc (tools/bctc_tay/)")
    a = ap.parse_args(argv)
    cfg = doc_cau_hinh()
    doc = chon_anh_chup(a.snap, a.ma, a.den_ngay)
    bs = BoSo(doc)
    p = a.ky
    bctc = json.load(open(a.bctc, encoding="utf-8")) if a.bctc else {"so_du": {}, "ghi_chu": {}}
    nguong_lech = 0.5  # tỷ đồng: sai lệch do làm tròn khi chép tay
    p1, p2, p4 = lui(p, 1), lui(p, 2), lui(p, 4)
    L = []
    w = L.append
    w(f"# Đối chiếu {a.ma} {p}: số VCI và kết quả Python\n")
    w(f"Ảnh chụp: phiên bản dữ liệu `{bs.data_version}`, lấy lúc {bs.fetched_at}; VCI ghi ngày công bố {p}: "
      f"{bs.cong_bo_vci(p)}. Ngày công bố chính thức: chưa xác minh (để trống). Phiên bản công thức `{PHIEN_BAN_CONG_THUC}`, "
      f"cấu hình ngưỡng `{cfg['phien_ban']}`.\n")
    w(f"Loại số VCI sau bộ kiểm lũy kế: kết quả kinh doanh `{bs.loai_so['INCOME_STATEMENT']}`, lưu chuyển tiền "
      f"`{bs.loai_so['CASH_FLOW']}` (rieng_quy = số riêng từng quý; BCTC gốc ghi lưu chuyển tiền lũy kế từ đầu năm, "
      "nên số quý 3 trên BCTC = 9 tháng trừ 6 tháng). Đơn vị: tỷ đồng.\n")

    # 1. bảng cân đối
    w("## 1. Số dư cuối kỳ (bảng cân đối, thuyết minh)\n")
    w(f"| Khoản mục | Mã VCI | {p4} | {p2} | {p1} | {p} | Số BCTC gốc {p} | Khớp? |")
    w("| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |")
    rows = [("Hàng tồn kho (gộp)", "bsa16"), ("Dự phòng giảm giá tồn kho", "bsa17"), ("  Hàng đi đường", "noc16"),
            ("  Nguyên liệu, vật liệu", "noc17"), ("  Chi phí SXKD dở dang", "noc19"), ("  Thành phẩm", "noc20"),
            ("  Hàng hóa", "noc21"), ("  Hàng gửi đi bán", "noc22"),
            ("Xây dựng cơ bản dở dang", "bsa188"), ("Nguyên giá TSCĐ hữu hình", "noc35"),
            ("Hao mòn lũy kế TSCĐ hữu hình", "noc39"), ("Giá trị còn lại TSCĐ hữu hình", "bsa30"),
            ("Nguyên giá TSCĐ vô hình", "noc51"),
            ("Vay ngắn hạn (gồm dài hạn đến hạn)", "bsa56"), ("  Vay ngắn hạn thuần (thuyết minh)", "noc66"),
            ("  Vay dài hạn đến hạn trả (thuyết minh)", "noc67"), ("Vay dài hạn", "bsa71"),
            ("  Vay ngân hàng dài hạn", "noc94"), ("  Trái phiếu dài hạn", "noc96"), ("  Thuê tài chính", "noc97"),
            ("Tiền và tương đương tiền", "bsa2"), ("  Tiền", "bsa3"), ("  Tương đương tiền", "bsa4"),
            ("Đầu tư tài chính ngắn hạn", "bsa5"), ("  Chứng khoán kinh doanh", "bsa6"),
            ("Phải thu khách hàng", "bsa9"), ("Phải trả người bán", "bsa57"), ("Người mua trả trước ngắn hạn", "bsa58"),
            ("Vốn chủ sở hữu", "bsa78"), ("Tổng tài sản", "bsa53")]
    for ten, fld in rows:
        vals = [bs.get(fld, k) for k in (p4, p2, p1, p)]
        g = bctc["so_du"].get(fld)
        if g is None:
            kh = bctc["ghi_chu"].get(fld, "")
            if kh and vals[-1] is None:
                kh = "Cả hai không có. " + kh
        else:
            kh = "khớp" if vals[-1] is not None and abs(vals[-1] / 1e9 - g) <= nguong_lech else \
                ("**LỆCH " + f(vals[-1] / 1e9 - g, 1) + "**" if vals[-1] is not None else "**VCI thiếu**")
        w(f"| {ten} | {fld} | " + " | ".join(t(v) for v in vals) + f" | {f(g, 1) if g is not None else ''} | {kh} |")
    w("\nThuyết minh nợ vay (noc65 đến noc98) trên VCI chỉ có ở quý 2 và quý 4 với mã này nếu ô quý 1, quý 3 ghi —: "
      "Python coi là thiếu số, không phải bằng 0.\n")

    # 1b. số đầu năm và số lũy kế trên BCTC gốc (khi có file --bctc)
    if bctc.get("so_dau_nam"):
        y = int(p[:4])
        q4 = f"{y - 1}Q4"
        w(f"## 1b. Số đầu năm {y} trên BCTC gốc so VCI {q4}\n")
        w("BCTC ghi cột đầu năm là \"số điều chỉnh lại\". VCI giữ số đã công bố ở BCTC quý 4 năm trước. Lệch ở đây là "
          "do trình bày lại, không phải lỗi chép số; Python so cùng kỳ qua ranh giới năm vẫn dùng số VCI cũ.\n")
        w(f"| Khoản mục | Mã VCI | VCI {q4} | BCTC đầu năm (điều chỉnh lại) | Chênh |")
        w("| --- | --- | ---: | ---: | --- |")
        for fld, g in bctc["so_dau_nam"].items():
            if fld.startswith("_"):
                continue
            v = bs.get(fld, q4)
            ch = "—" if v is None else ("khớp" if abs(v / 1e9 - g) <= nguong_lech else "**trình bày lại " + f(v / 1e9 - g, 1) + "**")
            w(f"| {bs.nhan(fld)} | {fld} | {t(v)} | {f(g, 1)} | {ch} |")
        w("")
    if bctc.get("luy_ke_9_thang"):
        y = int(p[:4])
        ks9 = [f"{y}Q1", f"{y}Q2", f"{y}Q3"]
        w(f"## 1c. Lũy kế 9 tháng trên BCTC gốc so tổng 3 quý riêng của VCI\n")
        w("| Khoản mục | Mã VCI | " + " | ".join(ks9) + " | Tổng VCI | BCTC 9 tháng | Khớp? |")
        w("| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |")
        for fld, g in bctc["luy_ke_9_thang"].items():
            if fld.startswith("_"):
                continue
            vs = [bs.get(fld, k) for k in ks9]
            tong = None if any(v is None for v in vs) else sum(vs)
            ok = tong is not None and abs(tong / 1e9 - g) <= nguong_lech
            w(f"| {bs.nhan(fld)} | {fld} | " + " | ".join(t(v) for v in vs) + f" | {t(tong)} | {f(g, 1)} | "
              f"{'khớp' if ok else '**lệch**'} |")
        w("")

    # 2. dòng chảy theo quý
    ks = [lui(p, i) for i in range(7, -1, -1)]
    w("## 2. Dòng chảy từng quý (số riêng quý)\n")
    w("| Khoản mục | Mã VCI | " + " | ".join(ks) + " |")
    w("| --- | --- | " + " | ".join("---:" for _ in ks) + " |")
    for ten, fld in [("Doanh thu thuần", "isa3"), ("Giá vốn", "isa4"), ("Lợi nhuận gộp", "isa5"),
                     ("Chi phí bán hàng", "isa9"), ("Chi phí quản lý", "isa10"), ("Chi phí lãi vay", "isa8"),
                     ("LN trước thuế", "isa16"), ("LN sau thuế", "isa20"), ("Khấu hao", "cfa2"),
                     ("CFO (lưu chuyển tiền thuần từ HĐKD)", "cfa18"), ("Tiền chi mua sắm TSCĐ", "cfa19")]:
        w(f"| {ten} | {fld} | " + " | ".join(t(bs.get(fld, k)) for k in ks) + " |")
    w("| **EBIT lõi = isa5 + isa9 + isa10** | tính | " + " | ".join(t(ebit_loi_quy(bs, k)) for k in ks) + " |")
    w("")

    # 3. kết quả Python
    eb, lv, cf, nr = ebitda_ttm(bs, p), lai_vay_ttm(bs, p), cfo_ttm(bs, p), no_rong(bs, p)
    sn, sn0 = so_ngay(bs, p), so_ngay(bs, p4)
    w("## 3. Kết quả Python (4 quý đến " + p + ")\n")
    w("| Chỉ tiêu | Công thức | Python | Anh tính tay |")
    w("| --- | --- | ---: | --- |")
    w(f"| EBIT lõi 4 quý | Σ(isa5 + isa9 + isa10) | {t(eb['ebit_loi'])} |  |")
    w(f"| Khấu hao 4 quý | Σ cfa2 | {t(eb['khau_hao'])} |  |")
    w(f"| EBITDA 4 quý | EBIT lõi + khấu hao | {t(eb['gia_tri'])} |  |")
    w(f"| Chi phí lãi vay 4 quý | −Σ isa8 (chưa gồm lãi vay vốn hóa) | {t(lv['gia_tri'])} |  |")
    w(f"| CFO 4 quý | Σ cfa18 | {t(cf['gia_tri'])} |  |")
    w(f"| Nợ vay | bsa56 + bsa71 | {t(nr['no_vay'])} |  |")
    w(f"| Nợ vay ròng theo bảng cân đối | nợ vay − bsa2 − bsa5 | {t(nr['gia_tri'])} |  |")
    w(f"| EBITDA / lãi vay | chỉ khi lãi vay > 0 | {f(eb['gia_tri'] / lv['gia_tri'], 2) if lv['gia_tri'] and eb['gia_tri'] is not None else '—'} |  |")
    nre = nr['gia_tri'] / eb['gia_tri'] if eb['gia_tri'] and eb['gia_tri'] > 0 and nr['gia_tri'] and nr['gia_tri'] > 0 else None
    w(f"| Nợ ròng / EBITDA | chỉ khi EBITDA > 0 và nợ ròng > 0 | {f(nre, 2)} |  |")
    w(f"| CFO 4 quý / nợ vay | chỉ khi nợ vay > 0 | {f(cf['gia_tri'] / nr['no_vay'] * 100, 1) + '%' if nr['no_vay'] else '—'} |  |")
    w(f"| DIO (ngày) | tồn kho bình quân ({p4}, {p}) / giá vốn 4 quý × 365 | {f(sn['dio'], 1)} (cùng kỳ {f(sn0['dio'], 1)}) |  |")
    w(f"| DSO (ngày) | phải thu KH bình quân / doanh thu 4 quý × 365 | {f(sn['dso'], 1)} (cùng kỳ {f(sn0['dso'], 1)}) |  |")
    w(f"| DPO (ngày) | phải trả NB bình quân / giá vốn 4 quý × 365 | {f(sn['dpo'], 1)} (cùng kỳ {f(sn0['dpo'], 1)}) |  |")
    w("")
    w("Thành phần nợ ròng: tiền " + t(nr['thanh_phan_tien']['tien_bsa3']) + ", tương đương tiền " +
      t(nr['thanh_phan_tien']['tuong_duong_tien_bsa4']) + ", đầu tư tài chính ngắn hạn " + t(nr['dau_tu_ngan_han_bsa5']) +
      " (trong đó: " + ", ".join(f"{k} {t(v)}" for k, v in nr['thanh_phan_dau_tu_ngan_han'].items()) +
      "). VCI không tách phần còn lại của đầu tư ngắn hạn; nhiều khả năng là tiền gửi có kỳ hạn (nắm giữ đến ngày đáo hạn), "
      "Anh kiểm trên BCTC. Tiền bị hạn chế, ký quỹ: VCI không có, chưa trừ.\n")

    # 4. kiểm dữ liệu
    k_tm = p if bs.co_thuyet_minh_no_vay(p) else (p1 if bs.co_thuyet_minh_no_vay(p1) else None)
    w("## 4. Kiểm dữ liệu tự động\n")
    if k_tm:
        d = dang_thuc_no_vay(bs, k_tm, cfg["B7"]["lech_dang_thuc_no_vay_toi_da_pct"])
        w(f"- Đẳng thức nợ vay kỳ {k_tm}: bsa56 {t(d['bsa56'])} = noc66 + noc67 {t(d['noc66+noc67'])} "
          f"(lệch {f(d['lech_ngan_han_pct'], 2)}%); bsa71 {t(d['bsa71'])} = noc94..noc98 {t(d['noc94..noc98'])} "
          f"(lệch {f(d['lech_dai_han_pct'], 2)}%): **{d['ket_qua']}**.")
    for k in (p2, p1, p):
        d = kiem_dinh_nghia_nguyen_gia(bs, k)
        if "khop" in d:
            w(f"- Nguyên giá TSCĐ hữu hình {k}: đầu năm noc36 {t(d['dau_nam'])} + tăng lũy kế noc37 {t(d['tang_luy_ke'])} "
              f"+ giảm lũy kế noc38 {t(d['giam_luy_ke'])} = {t(d['dau_nam'] + d['tang_luy_ke'] + d['giam_luy_ke'])} so cuối kỳ "
              f"noc35 {t(d['cuoi_ky'])}: **{'khớp' if d['khop'] else 'lệch ' + t(d['lech'])}**. Vậy noc37 là tăng LŨY KẾ từ đầu năm.")
    nam = int(p[:4])
    q4 = f"{nam - 1}Q4"
    for k in (f"{nam}Q1", f"{nam}Q2", f"{nam}Q3", f"{nam}Q4"):
        if k > p:
            break
        dn, ck = bs.get("noc36", k), bs.get("noc35", q4)
        if dn is not None and ck is not None:
            lech = dn - ck
            w(f"- Số đầu năm {k} (noc36 {t(dn)}) so cuối năm trước {q4} (noc35 {t(ck)}): "
              + ("**khớp**." if abs(lech) < 0.5e9 else f"**lệch {t(lech, 1)}**: có thể BCTC đã trình bày lại số đầu năm; "
                 "VCI vẫn giữ số cũ của kỳ trước, so sánh tồn kho, TSCĐ qua ranh giới năm cần thận trọng."))
    w("")

    # 5. dấu hiệu
    kq = chay(bs, p, cfg)
    w("## 5. Dấu hiệu: vì sao bật, vì sao chưa bật\n")
    w("| Mã | Trạng thái | Vì sao |")
    w("| --- | --- | --- |")
    for d in kq["dau_hieu"]:
        tt = d["trang_thai"] + (f", tin cậy {d['do_tin_cay']}, tác động {d['muc_tac_dong']}" if d.get("do_tin_cay") else "")
        w(f"| {d['ma']} | {tt} | " + vn("<br>".join(d["vi_sao"])).replace("|", "/") + " |")
    w("")
    b7 = next(d for d in kq["dau_hieu"] if d["ma"] == "B7")
    w(f"B7 phạm vi: {b7['pham_vi']}. Chưa kiểm: {', '.join(b7['chua_kiem'])}.\n")
    # A3 thêm: cửa sổ có biến động XDCB lớn nhất trong 8 quý
    best = max((lui(p, i) for i in range(8)), key=lambda k: ((bs.get('bsa188', lui(k, 2)) or 0) - (bs.get('bsa188', k) or 0)))
    if best != p:
        a3 = A3(bs, best, cfg)
        w(f"A3 chạy thêm ở kỳ {best} (cửa sổ XDCB giảm nhiều nhất trong 8 quý), để Anh kiểm cách tính trên một lần chuyển "
          f"tài sản thật: **{a3['trang_thai']}**" + (f", tin cậy {a3['do_tin_cay']}" if a3.get('do_tin_cay') else "") + ".")
        for v in a3["vi_sao"]:
            w(f"- {vn(v)}")
        for c in a3["so_lieu"].get("chi_tiet_nguyen_gia", []):
            w(f"- {c['loai']}: tăng gộp {t(c['tang_trong_cua_so'])} ({c['cach_tinh']}), giảm {t(c['giam_trong_cua_so'])}, "
              f"nguyên giá {t(c['nguyen_gia_dau'])} → {t(c['nguyen_gia_cuoi'])} (thay đổi ròng {t(c['thay_doi_rong'])})")
        w("")

    # 6. lớp 1
    w("## 6. Lớp 1: quan sát lịch sử đã dùng\n")
    w("Mỗi chỉ báo một loại quan sát (không trộn quý với TTM). Lịch sử không gồm kỳ đang xét. MAD = trung vị |x − trung vị|. "
      "Phân vị nội suy tuyến tính.\n")
    w("| Chỉ báo | Loại quan sát | Hiện tại | Cùng kỳ | Thay đổi | Số QS | Trung vị | MAD | P90 | P10 | Phía kiểm | Kích hoạt | Kết luận |")
    w("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |")
    bg = bang(bs, p, cfg)
    for r in bg:
        l = r["lop1"]
        dv = r["don_vi"]
        cv = (lambda v: t(v)) if dv == "tỷ" else (lambda v: f(v, 2))
        w(f"| {r['chi_bao']} | {l['loai_quan_sat']} | {cv(r['hien_tai'])} | {cv(r['cung_ky'])} | "
          f"{f(r['thay_doi'], 2)} ({r['kieu_so']}) | {l['so_quan_sat']} | {f(l.get('trung_vi'), 2)} | {f(l.get('mad'), 2)} | "
          f"{f(l.get('p_tren'), 2)} | {f(l.get('p_duoi'), 2)} | {l['phia_kiem']} | {vn(', '.join(l['kich_hoat'])) or 'không'} | "
          f"{l['ket_luan']} |")
    w("\nDanh sách từng quan sát (kỳ: giá trị):\n")
    for r in bg:
        qs = "; ".join(f"{k} {f(v, 1)}" for k, v in r["lop1"]["quan_sat"])
        w(f"- **{r['chi_bao']}** ({r['kieu_so']}): {qs}")
    out = "\n".join(L) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(out)
    else:
        print(out)


if __name__ == "__main__":
    main()
