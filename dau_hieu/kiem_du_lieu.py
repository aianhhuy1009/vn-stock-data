"""Kiểm dữ liệu tự động trước khi tin dấu hiệu (thiết kế v9 mục 6A, tiêu chuẩn nghiệm thu GĐ1 điều 3).

Mỗi phép kiểm trả {"ten", "ket_qua": "đạt" | "lệch" | "không áp dụng", "chi_tiet"}.
Không sửa số: chỉ báo lệch để người đọc biết dấu hiệu nào dựa trên số chưa chắc.
"""
from __future__ import annotations

from .chi_so import dang_thuc_no_vay, kiem_dinh_nghia_nguyen_gia, ky_thuyet_minh_no_vay_gan_nhat
from .du_lieu import BoSo, lui, tach_ky

TON_KHO_TM = [f"noc{i}" for i in range(16, 25)]  # hàng đi đường .. hàng hóa bất động sản


def _t(v):
    return "—" if v is None else f"{v / 1e9:,.0f}"


def _lech(a, b):
    return None if a is None or b is None or not b else abs(a - b) / abs(b) * 100


def kiem(bs: BoSo, p: str, nhom: str, cfg: dict, so_ky: int = 8) -> list[dict]:
    out = []
    ks = [lui(p, i) for i in range(so_ky - 1, -1, -1)]
    tol = cfg["B7"]["lech_dang_thuc_no_vay_toi_da_pct"]

    # 1. loại số: riêng quý hay lũy kế
    for sec in ("INCOME_STATEMENT", "CASH_FLOW"):
        v = bs.loai_so.get(sec)
        out.append({"ten": f"Loại số {'kết quả kinh doanh' if sec[0] == 'I' else 'lưu chuyển tiền'}",
                    "ket_qua": "đạt" if v == "rieng_quy" else "lệch",
                    "chi_tiet": {"rieng_quy": "số riêng từng quý (đã xác nhận bằng số cả năm)",
                                 "luy_ke": "VCI ghi lũy kế, Python đã trừ ra số riêng quý",
                                 "chua_xac_nhan": "chưa xác nhận được riêng quý hay lũy kế: dấu hiệu dùng bảng này chưa tin được"}
                    .get(v, str(v))})

    # 2. tổng tài sản = tổng nguồn vốn
    bad = [k for k in ks if _lech(bs.get("bsa53", k), bs.get("bsa96", k)) not in (None, 0.0)
           and _lech(bs.get("bsa53", k), bs.get("bsa96", k)) > 0.01]
    out.append({"ten": "Tổng tài sản = tổng nguồn vốn (8 quý)", "ket_qua": "lệch" if bad else "đạt",
                "chi_tiet": ("lệch ở " + ", ".join(bad)) if bad else "khớp mọi quý"})

    if nhom in ("san_xuat", "bat_dong_san", "dich_vu"):
        # 3. thuyết minh tồn kho cộng lại = tồn kho bảng cân đối (thuyết minh toàn 0 = kỳ không có thuyết minh)
        bad, thieu = [], []
        for k in ks:
            tk = bs.get("bsa16", k)
            vs = [bs.get(f, k) for f in TON_KHO_TM]
            if tk and any(v is not None for v in vs):
                sm = sum(v or 0 for v in vs)
                if sm == 0:
                    thieu.append(k)
                elif _lech(sm, tk) > 1.0:
                    bad.append(f"{k} (thuyết minh {_t(sm)} so bảng {_t(tk)} tỷ)")
        out.append({"ten": "Thuyết minh tồn kho (noc16..noc24) cộng lại = tồn kho bsa16 (8 quý, lệch tối đa 1%)",
                    "ket_qua": "lệch" if bad else "đạt",
                    "chi_tiet": ("; ".join(bad) if bad else "khớp mọi quý có thuyết minh") +
                    (f"; không có thuyết minh tồn kho ở {', '.join(thieu)}" if thieu else "")})
        if nhom == "bat_dong_san":
            # noc19 và noc24 là hai dòng riêng: nếu trùng số, tổng thuyết minh sẽ vượt tồn kho bảng cân đối
            out.append({"ten": "Dở dang (noc19) và hàng hóa BĐS (noc24) không trùng số (8 quý)",
                        "ket_qua": out[-1]["ket_qua"],
                        "chi_tiet": "suy từ phép kiểm tồn kho ở trên: tổng các dòng thuyết minh, gồm cả noc19 và noc24, "
                                    "bằng tồn kho bảng cân đối" if out[-1]["ket_qua"] == "đạt" else
                                    "tổng thuyết minh lệch tồn kho bảng cân đối: chưa loại trừ được trùng số"})
        # 4. đẳng thức nợ vay
        k_tm = ky_thuyet_minh_no_vay_gan_nhat(bs, p)
        if k_tm:
            d = dang_thuc_no_vay(bs, k_tm, tol)
            out.append({"ten": f"Đẳng thức nợ vay kỳ {k_tm} (bsa56 = noc66+noc67; bsa71 = noc94..noc98)",
                        "ket_qua": "đạt" if d["ket_qua"] == "khớp" else "lệch",
                        "chi_tiet": f"ngắn hạn lệch {d['lech_ngan_han_pct']:.2f}%, dài hạn lệch {d['lech_dai_han_pct']:.2f}%"
                        if d.get("lech_ngan_han_pct") is not None and d.get("lech_dai_han_pct") is not None else str(d["ket_qua"])})
        else:
            out.append({"ten": "Đẳng thức nợ vay", "ket_qua": "không áp dụng",
                        "chi_tiet": "không có thuyết minh nợ vay trong 4 quý gần nhất"})
        # 5. định nghĩa noc37 (tăng nguyên giá lũy kế)
        dn = [kiem_dinh_nghia_nguyen_gia(bs, k) for k in ks]
        dn = [(k, d) for k, d in zip(ks, dn) if "khop" in d]
        sai = [k for k, d in dn if not d["khop"]]
        out.append({"ten": "Nguyên giá TSCĐ: đầu năm + tăng lũy kế + giảm lũy kế = cuối kỳ (noc36..noc38 = noc35)",
                    "ket_qua": "không áp dụng" if not dn else ("lệch" if sai else "đạt"),
                    "chi_tiet": "không đủ số" if not dn else (("lệch ở " + ", ".join(sai)) if sai else f"khớp {len(dn)} kỳ")})
        # 6. số đầu năm có bị trình bày lại không
        y, _ = tach_ky(p)
        q4 = f"{y - 1}Q4"
        rows = []
        for k in [f"{y}Q{q}" for q in (1, 2, 3, 4)]:
            if k > p:
                break
            dn_, ck = bs.get("noc36", k), bs.get("noc35", q4)
            if dn_ is not None and ck:
                rows.append((k, dn_ - ck))
        lech = [(k, v) for k, v in rows if abs(v) >= 0.5e9]
        out.append({"ten": f"Nguyên giá TSCĐ đầu năm {y} (noc36) = cuối năm {y - 1} (noc35 {q4})",
                    "ket_qua": "không áp dụng" if not rows else ("lệch" if lech else "đạt"),
                    "chi_tiet": "không đủ số" if not rows else (
                        "; ".join(f"{k} lệch {v / 1e9:+,.1f} tỷ" for k, v in lech) +
                        ": số đầu năm có thể đã được trình bày lại, VCI giữ số cũ ở kỳ trước" if lech else "khớp")})

    if nhom == "ngan_hang":
        bad = []
        for k in ks:
            vs = [bs.get(f"nob{i}", k) for i in range(40, 45)]
            cv = bs.get("bsb104", k)
            if cv and all(v is not None for v in vs) and _lech(sum(vs), cv) > 1.0:
                bad.append(f"{k} (nhóm 1-5 {_t(sum(vs))} so cho vay {_t(cv)} tỷ)")
        out.append({"ten": "Nợ nhóm 1..5 (nob40..nob44) cộng lại = cho vay khách hàng bsb104 (8 quý)",
                    "ket_qua": "lệch" if bad else "đạt", "chi_tiet": "; ".join(bad) if bad else "khớp mọi quý"})
        bad = [k for k in ks if _lech(bs.get("nob65", k), bs.get("bsb113", k)) is not None
               and _lech(bs.get("nob65", k), bs.get("bsb113", k)) > 1.0]
        out.append({"ten": "Tiền gửi theo loại (nob65) = tiền gửi khách hàng bsb113 (8 quý)",
                    "ket_qua": "lệch" if bad else "đạt", "chi_tiet": ("lệch ở " + ", ".join(bad)) if bad else "khớp mọi quý"})
    return out
