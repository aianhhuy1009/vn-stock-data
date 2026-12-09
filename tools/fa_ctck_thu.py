"""Chấm thử bộ FA công ty chứng khoán bản v2 và v2.2 trên dữ liệu VCI đã dò (tools/doi_chung_ctck_ci.py).
Chỉ để đối chứng, KHÔNG dùng trong bot. Ngưỡng là thử nghiệm (để trong NGUONG).
Cách chạy: python tools/fa_ctck_thu.py <file.jsonl>"""
import json, statistics as S, sys

NGUONG = {
    "tang_truong": 15.0, "nen_thap_pct_von": 1.0,
    "roe_cong": 15.0, "roe_tru": 8.0, "roe_tang_dpct": 3.0,
    "td_ty_trong": 60.0, "td_lo_quy": 2, "td_quy_mo_lo": 10.0, "td_lo_rong": 25.0,
    "td_dgl_lai": 30.0, "td_dgl_lo": 10.0,
    "no_cong": 1.0, "no_canh_bao": 2.0, "no_tru": 2.5, "von_chu_toi_thieu_pct_ts": 10.0,
    "m_thap": 0.5, "m_cong": 1.5, "m_tru": 1.8, "m_kiem_soat": 30.0, "m_nong": 50.0,
    "lntt8_toi_thieu_pct_von": 2.0, "td_vung_duoi": 55.0, "td_vung_tren": 65.0,
    "pb_re": -15.0, "pb_dat": 20.0, "roe_re_ty_le": 0.8,
}
N = NGUONG
r2 = lambda x: None if x is None else round(x, 2)   # so ngưỡng trên số đã làm tròn 2 chữ số lẻ (luật sát ngưỡng)


def z(x):
    return float(x) if x is not None else 0.0


def nap(d):
    q = {}
    for sec in ("INCOME_STATEMENT", "BALANCE_SHEET", "NOTE"):
        for row in d[f"{sec}_quarters"]:
            q.setdefault(row["ky"], {}).update({k: v for k, v in row.items() if k != "ky"})
    ky = sorted(q, key=lambda k: (int(k[:4]), int(k[5:])))
    return ky, q


def ttm(q, ky, i, f):
    return sum(z(q[ky[j]].get(f)) for j in range(i - 3, i + 1)) if i >= 3 else None


def lnst(row):
    return z(row.get("isa22")) if row.get("isa22") not in (None, 0) else z(row.get("isa20"))


def roe_chuoi(ky, q):
    """ROE tự tính cho mọi quý tính được: LNST cổ đông mẹ 4 quý / TB(vốn chủ cùng kỳ năm trước, cuối kỳ)."""
    out = {}
    for i in range(4, len(ky)):
        n4 = sum(lnst(q[ky[j]]) for j in range(i - 3, i + 1))
        e = (z(q[ky[i - 4]].get("bsa78")) + z(q[ky[i]].get("bsa78"))) / 2
        a = (z(q[ky[i - 4]].get("bsa53")) + z(q[ky[i]].get("bsa53"))) / 2
        out[ky[i]] = (n4 / e * 100 if e > 0 else None, n4 / a * 100 if a > 0 else None)
    return out


def no_co_lai(row):
    return sum(z(row.get(f)) for f in ("bss238", "bss239", "bss240", "bss241", "bss242", "bss243", "bss247", "bss248",
                                       "bss249", "bss250"))


def pb_tu_tinh(d, q):
    out = {}
    for r in d["stat"]:
        if r.get("ratioType") != "RATIO_TTM" or not r.get("marketCap"):
            continue
        k = f"{r['yearReport']}Q{r['quarter']}"
        if k in q and r.get("numberOfSharesMktCap"):
            # Giá tại thời điểm (vốn hóa VCI / số CP VCI dùng để tính vốn hóa) chia BVPS tại CÙNG thời điểm
            # (vốn chủ cổ đông mẹ / số CP theo vốn góp cuối quý, mệnh giá 10.000). Không dùng số CP của VCI
            # cho BVPS: HCM Q3/2026 VCI đã dùng 1.372 triệu CP trong khi vốn góp cuối quý chỉ 1.081 triệu CP.
            gia = r["marketCap"] / r["numberOfSharesMktCap"]
            cp = z(q[k].get("bsa80")) / 10000
            e = z(q[k].get("bsa78")) - z(q[k].get("bsa210"))
            if e > 0 and cp > 0:
                out[k] = gia / (e / cp)
    return out


def nhom1(ky, q, i):
    t, t0 = ttm(q, ky, i, "isa22"), ttm(q, ky, i - 4, "isa22")
    e = z(q[ky[i]].get("bsa78"))
    if t0 is None:
        return None, "N/A: thiếu 8 quý"
    if t0 <= 0:
        return (0, "Chuyển lỗ thành lãi") if t > 0 else (-1, "Tiếp tục lỗ")
    if t0 < N["nen_thap_pct_von"] / 100 * e:
        return 0, "nền thấp"
    g = (t / t0 - 1) * 100
    if r2(g) < -N["tang_truong"]:
        return -1, f"LNST 4 quý {g:+.1f}%"
    if r2(g) > N["tang_truong"]:
        th, th0 = ttm(q, ky, i, "iss153"), ttm(q, ky, i - 4, "iss153")
        u, u0 = ttm(q, ky, i, "iss154"), ttm(q, ky, i - 4, "iss154")
        lt, lt0 = ttm(q, ky, i, "isa16"), ttm(q, ky, i - 4, "isa16")
        if not (th > th0):
            return 0, f"LNST 4 quý {g:+.1f}% nhưng lợi nhuận đã thực hiện không tăng"
        if lt - lt0 > 0 and (u - u0) > 0.5 * (lt - lt0):
            return 0, f"LNST 4 quý {g:+.1f}% chủ yếu nhờ lãi chưa thực hiện"
        return 1, f"LNST 4 quý {g:+.1f}%, lợi nhuận đã thực hiện cũng tăng"
    return 0, f"LNST 4 quý {g:+.1f}%"


def tu_doanh(ky, q, i):
    rng = range(i - 7, i + 1)
    net = [z(q[ky[j]].get("iss115")) + z(q[ky[j]].get("iss124")) for j in rng]
    real = sum(z(q[ky[j]].get(f)) for j in rng for f in ("iss116", "iss118", "iss125", "iss127"))
    dgl = sum(z(q[ky[j]].get(f)) for j in rng for f in ("iss117", "iss126"))
    lntt8 = sum(z(q[ky[j]].get("isa16")) for j in rng)
    dt4 = sum(z(q[ky[j]].get("isa1")) for j in range(i - 3, i + 1))
    share = sum(net[-4:]) / dt4 * 100 if dt4 > 0 else None
    loq = sum(1 for x in net if x < 0)
    lo_cac_quy = -sum(x for x in net if x < 0)
    return dict(net8=sum(net), real8=real, dgl8=dgl, lntt8=lntt8, share=share, loq=loq,
                quy_mo_lo=lo_cac_quy / lntt8 * 100 if lntt8 > 0 else None,
                lo_rong=max(0.0, -sum(net)) / lntt8 * 100 if lntt8 > 0 else None,
                dgl_lai=max(0.0, dgl) / lntt8 * 100 if lntt8 > 0 else None,
                dgl_lo=max(0.0, -dgl) / lntt8 * 100 if lntt8 > 0 else None,
                lnst_duong8=all(lnst(q[ky[j]]) > 0 for j in rng))


def nhom3_v24(t, e_tb):
    """Nhóm 3 bản 2.4: luật chấm giữ nguyên 2.3; thêm vùng nhạy 55-65% (chỉ cảnh báo), ba con số, tên chỉ tiêu mới."""
    khac = t["lntt8"] - t["net8"]
    so = (f"tự doanh đã thực hiện {t['real8'] / 1e9:,.0f} tỷ, đánh giá lại {t['dgl8'] / 1e9:+,.0f} tỷ, "
          f"LNTT từ hoạt động còn lại {khac / 1e9:+,.0f} tỷ (LNTT 8 quý {t['lntt8'] / 1e9:,.0f} tỷ); {t['loq']}/8 quý tự doanh lỗ")
    if t["lntt8"] <= 0 or t["lntt8"] < N["lntt8_toi_thieu_pct_von"] / 100 * e_tb:
        them = "; tự doanh ròng lỗ, xem cùng nhóm 1-2" if t["net8"] < 0 else ""
        return (0, "Lợi nhuận nền thấp, tỷ lệ đóng góp tự doanh không ổn định: không cộng, không trừ theo tỷ lệ; " + so + them)
    dg = t["net8"] / t["lntt8"] * 100
    ten = f"tỷ trọng đóng góp kế toán của tự doanh vào LNTT 8 quý {dg:.1f}%"
    if N["td_vung_duoi"] <= r2(dg) <= N["td_vung_tren"]:
        ten += f" (vùng nhạy {N['td_vung_duoi']:.0f}-{N['td_vung_tren']:.0f}%, ngưỡng chấm vẫn {N['td_ty_trong']:.0f}%)"
    elif r2(dg) > N["td_vung_tren"]:
        ten += " (vượt ngưỡng rõ)"
    if dg > N["td_ty_trong"] and t["loq"] >= N["td_lo_quy"] and r2(t["quy_mo_lo"]) >= N["td_quy_mo_lo"]:
        return (-1, "đóng góp tự doanh cao và lỗ lặp lại; " + ten + "; " + so)
    if r2(t["lo_rong"]) >= N["td_lo_rong"] and t["loq"] >= N["td_lo_quy"]:
        return (-1, f"lỗ tự doanh ròng 8 quý bằng {t['lo_rong']:.0f}% LNTT; " + ten + "; " + so)
    ly = []
    if r2(dg) > N["td_ty_trong"]: ly.append("tỷ trọng trên ngưỡng")
    if r2(t["quy_mo_lo"]) >= N["td_quy_mo_lo"]: ly.append(f"lỗ các quý lỗ {t['quy_mo_lo']:.0f}% LNTT")
    if r2(t["dgl_lai"]) > N["td_dgl_lai"]: ly.append(f"lãi đánh giá lại {t['dgl_lai']:.0f}% LNTT")
    if r2(t["dgl_lo"]) > N["td_dgl_lo"]: ly.append(f"lỗ đánh giá lại {t['dgl_lo']:.0f}% LNTT")
    if t["real8"] <= 0: ly.append("phần đã thực hiện không dương")
    if not ly:
        return (1, "đạt đủ điều kiện cộng; " + ten + "; " + so)
    return (0, "chưa đủ điều kiện cộng (" + ", ".join(ly) + "); " + ten + "; " + so)


def nhom5_v24(row, row4, e, gop):
    """Nhóm 5 bản 2.4. Trừ chỉ khi TÁCH được margin và margin/vốn chủ > 1,8. Không tách được: 0 + cảnh báo.
    Thiếu dư nợ: N/A. Tổng dư nợ thuyết minh (nos445) lệch bảng CĐKT (bss215) quá 5%: lỗi dữ liệu."""
    m, m4, tong, bs = z(row.get("nos446")), z(row4.get("nos446")), z(row.get("nos445")), z(row.get("bss215"))
    if not m and not tong:
        return (None, "N/A: không có số dư nợ cho vay")
    if tong and bs and abs(tong / bs - 1) > 0.05:
        return (None, f"Lỗi dữ liệu: tổng dư nợ thuyết minh {tong / 1e9:,.0f} tỷ lệch CĐKT {bs / 1e9:,.0f} tỷ")
    if e <= 0:
        return (None, "vốn chủ ≤ 0: xem nhóm 4")
    ten = "Tổng dư nợ cho vay (gồm margin và ứng trước)/vốn chủ" if gop else "Margin/vốn chủ"
    x = r2(m / e)
    e4 = z(row4.get("bsa78"))
    mg = (m / m4 - 1) * 100 if m4 > 0 else None
    eg = (e / e4 - 1) * 100 if e4 > 0 else None
    gap = mg - eg if mg is not None and eg is not None else None
    txt = f"{ten} {m / e:.2f}" + (f", dư nợ {mg:+.0f}% so với vốn chủ {eg:+.0f}%" if gap is not None else "")
    if x > N["m_tru"]:
        if gop:
            return (0, txt + "; trên 1,8 nhưng không tách được margin và ứng trước nên không trừ: cảnh báo, chưa xác minh dự phòng")
        return (-1, txt + "; ngưỡng nội bộ, không phải kết luận về hạn mức pháp lý; chưa xác minh dự phòng cho vay")
    if x > N["m_cong"]:
        return (0, txt + ", theo dõi")
    if x < N["m_thap"]:
        return (0, txt)
    if gap is not None and r2(gap) > N["m_nong"]:
        return (0, txt + ", tăng nóng: cảnh báo, chưa trừ vì chưa có bằng chứng chất lượng dư nợ suy giảm")
    if gap is not None and r2(gap) > N["m_kiem_soat"]:
        return (0, txt + ", tăng nhanh, theo dõi")
    return (0, txt + ", chưa xác minh dự phòng nên chưa cộng")


def cham(d, ban, den_ky=None):
    """den_ky: chấm tại quý này (kiểm ngoài mẫu), chỉ dùng số đến quý đó."""
    ky, q = nap(d)
    i = len(ky) - 1 if den_ky is None else ky.index(den_ky)
    k, k4 = ky[i], ky[i - 4]
    row, row4 = q[k], q[k4]
    e, ts = z(row.get("bsa78")), z(row.get("bsa53"))
    roes = roe_chuoi(ky, q)
    roe, roa = roes[k]
    roe4, roa4 = roes.get(k4, (None, None))
    no = no_co_lai(row)
    no_ty = no / e if e > 0 else None
    g = {}
    co_do = []
    # nhóm 4 trước (nhóm 2 cần)
    if e < 0:
        g[4] = (-1, "Vốn chủ âm: rủi ro tài chính nghiêm trọng"); co_do.append("vốn chủ âm")
    elif e == 0:
        g[4] = (None, "Vốn chủ bằng 0: không tính được, cảnh báo đặc biệt")
    elif e / ts * 100 < N["von_chu_toi_thieu_pct_ts"]:
        g[4] = (-1, f"Vốn chủ chỉ {e / ts * 100:.0f}% tổng tài sản")
    else:
        x = r2(no_ty)
        g[4] = ((1 if x < N["no_cong"] else -1 if x > N["no_tru"] else 0),
                f"Nợ có lãi/vốn chủ {no_ty:.2f}" + (" (vùng cảnh báo 2,0-2,5)" if ban in ("v22", "v23", "v24") and N["no_canh_bao"] <= x <= N["no_tru"] else ""))
    g[1] = nhom1(ky, q, i)
    # nhóm 2
    if roe is None:
        g[2] = (None, "ROE không có ý nghĩa (vốn chủ bình quân ≤ 0)")
    else:
        x = r2(roe)
        if x < N["roe_tru"]:
            g[2] = (-1, f"ROE {roe:.1f}%")
        elif x > N["roe_cong"]:
            ok = g[4][0] != -1
            ly = ""
            if ban in ("v22", "v23", "v24"):
                if no_ty is not None and r2(no_ty) >= N["no_canh_bao"]:
                    ok, ly = False, "nợ ở vùng cảnh báo"
                elif roe4 is not None and roe - roe4 >= N["roe_tang_dpct"] and not (roa > roa4):
                    ok, ly = False, "ROE tăng mà ROA không tăng"
            g[2] = (1, f"ROE {roe:.1f}%") if ok else (0, f"ROE {roe:.1f}% nhưng {ly or 'nhóm 4 bị trừ'}, theo dõi")
        else:
            g[2] = (0, f"ROE {roe:.1f}%")
    # nhóm 3
    t = tu_doanh(ky, q, i)
    if ban == "v2":
        if t["share"] is not None and t["share"] > N["td_ty_trong"] and t["loq"] >= 2:
            g[3] = (-1, "tự doanh >60% và lỗ ≥2 quý")
        elif t["lnst_duong8"] and t["loq"] == 0:
            g[3] = (1, "LNST dương 8 quý, tự doanh không quý nào lỗ")
        else:
            g[3] = (0, f"tỷ trọng {t['share']:.0f}%, {t['loq']}/8 quý lỗ")
    elif ban == "v24":
        g[3] = nhom3_v24(t, (z(row.get("bsa78")) + z(row4.get("bsa78"))) / 2)
    elif ban == "v23":
        e_tb = (z(row.get("bsa78")) + z(row4.get("bsa78"))) / 2
        khac = t["lntt8"] - t["net8"]
        mo_ta = (f"tự doanh ròng 8 quý {t['net8'] / 1e9:,.0f} tỷ / LNTT 8 quý {t['lntt8'] / 1e9:,.0f} tỷ"
                 + (f" ({t['net8'] / t['lntt8'] * 100:.0f}%)" if t["lntt8"] > 0 else "")
                 + f", hoạt động khác {khac / 1e9:+,.0f} tỷ; {t['loq']}/8 quý lỗ; đã thực hiện {t['real8'] / 1e9:,.0f} tỷ, "
                 f"đánh giá lại {t['dgl8'] / 1e9:+,.0f} tỷ")
        if t["lntt8"] <= 0 or t["lntt8"] < N["lntt8_toi_thieu_pct_von"] / 100 * e_tb:
            g[3] = (0, "LNTT 8 quý âm hoặc quá thấp: không chấm theo tỷ lệ, cần xem riêng; " + mo_ta)
        else:
            dong_gop = t["net8"] / t["lntt8"] * 100   # không chặn ở 100%, có thể âm
            if dong_gop > N["td_ty_trong"] and t["loq"] >= N["td_lo_quy"] and r2(t["quy_mo_lo"]) >= N["td_quy_mo_lo"]:
                g[3] = (-1, "đóng góp tự doanh >60% LNTT và lỗ lặp lại; " + mo_ta)
            elif r2(t["lo_rong"]) >= N["td_lo_rong"] and t["loq"] >= N["td_lo_quy"]:
                g[3] = (-1, f"lỗ tự doanh ròng 8 quý bằng {t['lo_rong']:.0f}% LNTT; " + mo_ta)
            elif (t["real8"] > 0 and r2(t["quy_mo_lo"]) < N["td_quy_mo_lo"] and r2(t["dgl_lai"]) <= N["td_dgl_lai"]
                  and r2(t["dgl_lo"]) <= N["td_dgl_lo"] and r2(dong_gop) <= N["td_ty_trong"]):
                g[3] = (1, "đạt đủ các điều kiện cộng; " + mo_ta)
            else:
                ly = []
                if r2(dong_gop) > N["td_ty_trong"]: ly.append(f"đóng góp tự doanh {dong_gop:.0f}% LNTT")
                if r2(t["quy_mo_lo"]) >= N["td_quy_mo_lo"]: ly.append(f"lỗ các quý lỗ {t['quy_mo_lo']:.0f}% LNTT")
                if r2(t["dgl_lai"]) > N["td_dgl_lai"]: ly.append(f"lãi đánh giá lại {t['dgl_lai']:.0f}% LNTT")
                if r2(t["dgl_lo"]) > N["td_dgl_lo"]: ly.append(f"lỗ đánh giá lại {t['dgl_lo']:.0f}% LNTT")
                if t["real8"] <= 0: ly.append("phần đã thực hiện không dương")
                g[3] = (0, "chưa đủ điều kiện cộng (" + ", ".join(ly) + "), theo dõi; " + mo_ta)
    else:
        mo_ta = (f"tỷ trọng {t['share']:.0f}%, {t['loq']}/8 quý lỗ, tự doanh ròng 8 quý {t['net8'] / 1e9:,.0f} tỷ, "
                 f"đã thực hiện {t['real8'] / 1e9:,.0f} tỷ, đánh giá lại {t['dgl8'] / 1e9:+,.0f} tỷ")
        if t["lntt8"] <= 0:
            g[3] = (0, "LNTT 8 quý ≤ 0: tỷ lệ không có ý nghĩa, cần xem riêng; " + mo_ta)
        elif t["share"] > N["td_ty_trong"] and t["loq"] >= N["td_lo_quy"] and r2(t["quy_mo_lo"]) >= N["td_quy_mo_lo"]:
            g[3] = (-1, "phụ thuộc tự doanh và lỗ lặp lại; " + mo_ta)
        elif r2(t["lo_rong"]) >= N["td_lo_rong"] and t["loq"] >= N["td_lo_quy"]:
            g[3] = (-1, f"lỗ tự doanh ròng 8 quý bằng {t['lo_rong']:.0f}% LNTT; " + mo_ta)
        elif (t["real8"] > 0 and r2(t["quy_mo_lo"]) < N["td_quy_mo_lo"] and r2(t["dgl_lai"]) <= N["td_dgl_lai"]
              and r2(t["dgl_lo"]) <= N["td_dgl_lo"] and t["share"] <= N["td_ty_trong"]):
            g[3] = (1, "lãi tự doanh đến từ phần đã thực hiện, lỗ nhỏ; " + mo_ta)
        else:
            g[3] = (0, mo_ta)
    # nhóm 5
    m, m4 = z(row.get("nos446")), z(row4.get("nos446"))
    gop = ban in ("v22", "v23", "v24") and z(row.get("nos447")) == 0 and abs(m - z(row.get("nos445"))) < 1e6
    ten5 = "Tổng dư nợ cho vay (gồm margin và ứng trước)/vốn chủ" if gop else "Margin/vốn chủ"
    mty = m / e if e > 0 else None
    mg = (m / m4 - 1) * 100 if m4 > 0 else None
    eg = (e / z(row4.get("bsa78")) - 1) * 100 if z(row4.get("bsa78")) > 0 else None
    gap = mg - eg if mg is not None and eg is not None else None
    dp, dp4 = abs(z(row.get("bsa7"))), abs(z(row4.get("bsa7")))
    if ban == "v24":
        g[5] = nhom5_v24(row, row4, e, gop)
    elif mty is None:
        g[5] = (None, "N/A")
    else:
        x = r2(mty)
        txt = f"{ten5} {mty:.2f}, dư nợ {mg:+.0f}% so với vốn chủ {eg:+.0f}%"
        if ban == "v2":
            dp_tang = dp > dp4 or abs(z(row.get("bss226"))) > abs(z(row4.get("bss226")))
            if x > N["m_tru"] or (gap is not None and gap >= N["m_nong"] and dp_tang):
                g[5] = (-1, txt)
            elif N["m_thap"] <= x <= N["m_cong"] and gap is not None and gap <= N["m_kiem_soat"] and not (dp > dp4):
                g[5] = (1, txt)
            else:
                g[5] = (0, txt)
        elif ban == "v23":
            pv = []
            if gop:
                pv.append("không tách được margin và ứng trước")
            if x > N["m_tru"]:
                g[5] = (-1, txt + "; ngưỡng nội bộ, không phải kết luận về hạn mức pháp lý; chưa xác minh dự phòng cho vay"
                        + ("; " + "; ".join(pv) if pv else ""))
            elif x > N["m_cong"]:
                g[5] = (0, txt + ", theo dõi")
            elif x < N["m_thap"]:
                g[5] = (0, txt)
            elif gap is not None and r2(gap) > N["m_nong"]:
                g[5] = (0, txt + ", tăng nóng: cảnh báo, chưa trừ vì chưa có bằng chứng chất lượng dư nợ suy giảm")
            elif gap is not None and r2(gap) > N["m_kiem_soat"]:
                g[5] = (0, txt + ", tăng nhanh, theo dõi")
            else:
                g[5] = (0, txt + ", tăng có kiểm soát nhưng chưa xác minh dự phòng nên chưa cộng (phương án B)")
        else:
            if x > N["m_tru"]:
                g[5] = (-1, txt + " (ngưỡng nội bộ, chưa phải kết luận pháp lý)")
            elif x > N["m_cong"]:
                g[5] = (0, txt + ", theo dõi")
            elif x < N["m_thap"]:
                g[5] = (0, txt)
            elif gap is not None and r2(gap) <= N["m_kiem_soat"]:
                g[5] = (1, txt + ", tăng có kiểm soát (chưa xét dự phòng: phạm vi chưa xác minh)")
            elif gap is not None and r2(gap) <= N["m_nong"]:
                g[5] = (0, txt + ", tăng nhanh, theo dõi")
            else:
                g[5] = (0, txt + ", tăng nóng (cảnh báo; chưa trừ vì dự phòng chưa xác minh)")
    co = [v for v in g.values() if v[0] is not None]
    diem = 5 + sum(v[0] for v in co)
    if co_do:
        diem = min(diem, 6)
    # giải thích nhóm 4-5
    no4 = no_co_lai(row4)
    dno, dm = no - no4, m - m4
    if dno > 0 and dm > 0:
        gt = f"Nợ có lãi +{dno / 1e9:,.0f} tỷ, dư nợ +{dm / 1e9:,.0f} tỷ: " + (
            "nợ vay tăng chủ yếu để cho vay" if dm >= 0.5 * dno else "nợ vay tăng nhiều hơn dư nợ, phần còn lại dùng vào việc khác")
    elif dno <= 0 < dm:
        gt = f"Nợ có lãi {dno / 1e9:+,.0f} tỷ, dư nợ +{dm / 1e9:,.0f} tỷ: dư nợ tăng trong khi nợ vay giảm, chưa thể quy cho vốn vay"
    elif dno > 0 >= dm:
        gt = f"Nợ có lãi +{dno / 1e9:,.0f} tỷ, dư nợ {dm / 1e9:+,.0f} tỷ: nợ vay tăng không để cho vay, cần xem dùng vào đâu"
    else:
        gt = f"Nợ có lãi {dno / 1e9:+,.0f} tỷ, dư nợ {dm / 1e9:+,.0f} tỷ: cùng giảm"
    # định giá
    pbs = {k_: v_ for k_, v_ in pb_tu_tinh(d, q).items() if ky.index(k_) <= i}
    kys = sorted(pbs, key=lambda k_: (int(k_[:4]), int(k_[5:])))
    def nhan(cua_so):
        ks = kys[-cua_so:] if cua_so else kys
        if not ks:
            return None
        med = S.median(pbs[x_] for x_ in ks)
        rs = [roes[x_][0] for x_ in ks if x_ in roes and roes[x_][0] is not None]
        rmed = S.median(rs) if rs else None
        lech = (pbs[kys[-1]] / med - 1) * 100
        if lech <= N["pb_re"] and rmed is not None and roe >= N["roe_re_ty_le"] * rmed:
            lb = "Rẻ tương đối"
        elif lech > N["pb_dat"] and rmed is not None and roe <= rmed:
            lb = "Đắt tương đối"
        else:
            lb = "Hợp lý"
        return dict(nhan=lb, pb=pbs[kys[-1]], med=med, lech=lech, n=len(ks), tu=ks[0], roe_med=rmed, n_roe=len(rs))
    vg = z(row.get("bsa80")) / z(row4.get("bsa80")) - 1 if z(row4.get("bsa80")) else 0
    return dict(ky=k, g=g, diem=diem, co_do=co_do, giai_thich_45=gt, dg_tat_ca=nhan(0), dg_20=nhan(20),
                tang_von=vg * 100, roe=roe, td=t, dp=(dp4, dp), gop=gop)


if __name__ == "__main__":
    for line in open(sys.argv[1]):
        d = json.loads(line)
        print(d["sym"], json.dumps({b: cham(d, b) for b in ("v2", "v22")}, ensure_ascii=False, default=str)[:300])


def dinh_gia_v23(d, cp, roe_now):
    """Bản 2.3. P/B hiện tại tự tính = giá đóng cửa mới nhất x CP đang lưu hành cuối quý gần nhất (nos360)
    / vốn chủ cổ đông mẹ cùng quý; lưu số CP, giá, ngày và nguồn. Mốc lịch sử = chuỗi P/B quý của VCI
    (không dựng lại được P/B cuối quý từ giá đã điều chỉnh khi có phát hành quyền mua). cp = dòng JSON của
    tools/probe_ctck_cophieu.py."""
    ky, q = nap(d)
    k = ky[-1]
    roes = roe_chuoi(ky, q)
    no = {r["ky"]: r for r in cp["note"]}
    n = z(no.get(k, {}).get("nos360"))
    vg = z(q[k].get("bsa80")) / 10000
    canh_bao = []
    if not n or n > 5 * vg:   # HCM 2025Q4: VCI ghi nos360 sai đơn vị (10,8 nghìn tỷ CP)
        canh_bao.append(f"nos360 {k} bất thường, dùng vốn góp/10.000")
        n = vg
    e = z(q[k].get("bsa78")) - z(q[k].get("bsa210"))
    ngay, gia = cp["gia_moi_nhat"][0], cp["gia_moi_nhat"][1] * 1000
    st = [r for r in d["stat"] if r.get("ratioType") == "RATIO_TTM" and r.get("pb")]
    st.sort(key=lambda r: (r["yearReport"], r["quarter"]))
    cp_vci = st[-1].get("numberOfSharesMktCap")
    if cp_vci and abs(cp_vci / n - 1) > 0.01:
        canh_bao.append(f"số CP đã đổi sau kỳ báo cáo: {n / 1e6:,.1f} triệu CP cuối {k}, VCI hiện dùng {cp_vci / 1e6:,.1f} triệu "
                        f"(P/B theo số CP mới {gia * cp_vci / e:.2f}); vốn chủ {k} chưa gồm phần vốn tăng sau đó")
    pb = gia * n / e
    def khung(ks):
        med = S.median(r["pb"] for r in ks)
        rs = [roes[f"{r['yearReport']}Q{r['quarter']}"][0] for r in ks
              if f"{r['yearReport']}Q{r['quarter']}" in roes and roes[f"{r['yearReport']}Q{r['quarter']}"][0] is not None]
        rmed = S.median(rs) if rs else None
        lech = (pb / med - 1) * 100
        re = lech <= N["pb_re"] and rmed is not None and roe_now >= N["roe_re_ty_le"] * rmed
        dat = lech > N["pb_dat"] and rmed is not None and roe_now <= rmed
        return dict(med=med, lech=lech, n=len(ks), tu=f"{ks[0]['yearReport']}Q{ks[0]['quarter']}", roe_med=rmed, re=re, dat=dat)
    A, B = khung(st), khung(st[-20:])
    nhan = "Rẻ tương đối" if A["re"] else "Đắt tương đối" if A["dat"] else "Hợp lý"
    dg = ("Rẻ tương đối nhất quán" if A["re"] and B["re"] else "Hấp dẫn ngắn hạn" if B["re"] else
          "Định giá đã hồi phục" if A["re"] else "Chưa có lợi thế định giá")
    return dict(pb=pb, gia=gia, ngay=ngay, cp=n, von_chu_me=e, ky=k, nguon="giá: VCI gap-chart; CP: VCI NOTE nos360; vốn chủ: bsa78-bsa210",
                A=A, B=B, nhan=nhan, dien_giai=dg, canh_bao=canh_bao)


TRUNG_TINH_VON = ("Cổ phiếu thưởng", "Trả Cổ tức bằng Cổ phiếu")   # không làm đổi vốn chủ


def dinh_gia_v24(d, cp, roe_now):
    """Bản 2.4. Cấp 1: P/B hiện tại có trạng thái Xác định được / Tạm tính / Chưa xác định do biến động vốn.
    Cấp 2: mốc lịch sử là chuỗi P/B quý của VCI, ghi số quý, quy ước, số đợt quyền mua trong cửa sổ, mức so sánh được."""
    ky, q = nap(d)
    k = ky[-1]
    no = {r["ky"]: r for r in cp["note"]}
    vg = z(q[k].get("bsa80")) / 10000
    n = z(no.get(k, {}).get("nos360"))
    ghi = []
    if not n or n > 5 * vg:
        ghi.append(f"nos360 {k} bất thường, dùng vốn góp/10.000"); n = vg
    e = z(q[k].get("bsa78")) - z(q[k].get("bsa210"))
    ngay, gia = cp["gia_moi_nhat"][0], cp["gia_moi_nhat"][1] * 1000
    st = sorted([r for r in d["stat"] if r.get("ratioType") == "RATIO_TTM" and r.get("pb")], key=lambda r: (r["yearReport"], r["quarter"]))
    n_moi = st[-1].get("numberOfSharesMktCap") or n
    lech = n_moi / n - 1
    nam, quy = int(k[:4]), int(k[5:])
    moc = f"{nam}-{quy * 3:02d}-{[31, 30, 30, 31][quy - 1]}"
    gan = [x for x in cp["su_kien"] if x["ngay"] > f"{nam - (1 if quy == 1 else 0)}-{(quy * 3 - 3) % 12 + 1:02d}-01"]
    if abs(lech) <= 0.01:
        tt, pbs = "Xác định được", (gia * n / e,)
    elif all(any(t in x["tieu_de"] for t in TRUNG_TINH_VON) for x in gan) and gan:
        tt, pbs = "Xác định được", (gia * n_moi / e,)
        ghi.append(f"số CP tăng {lech * 100:.1f}% do cổ phiếu thưởng/cổ tức CP, không đổi vốn chủ: dùng số CP mới")
    elif abs(lech) <= 0.03:
        tt, pbs = "Tạm tính", (gia * n_moi / e,)
        ghi.append(f"số CP đổi {lech * 100:+.1f}% sau kỳ báo cáo, vốn chủ chưa cập nhật (mức nhỏ)")
    else:
        moi = n_moi - n
        lo, hi = gia * n_moi / (e + moi * gia), gia * n_moi / (e + moi * 10000)
        tt, pbs = "Chưa xác định do biến động vốn", (lo, hi)
        ghi.append(f"số CP {n / 1e6:,.0f} triệu cuối {k} -> {n_moi / 1e6:,.0f} triệu ({lech * 100:+.1f}%); vốn chủ {k} chưa gồm tiền "
                   f"phát hành; P/B nằm trong khoảng {lo:.2f}-{hi:.2f} nếu giá phát hành từ giá thị trường đến mệnh giá "
                   f"(chỉ để tham khảo; không chọn 1 số; P/B cũ {gia * n / e:.2f}, P/B số CP mới chia vốn chủ cũ {gia * n_moi / e:.2f} đều sai cơ sở)")
    roes = roe_chuoi(ky, q)
    quyen_mua = lambda tu: sum(1 for x in cp["su_kien"] if x["ngay"] >= tu and ("Quyền mua" in x["tieu_de"] or "riêng lẻ" in x["tieu_de"]))
    def khung(ks):
        med = S.median(r["pb"] for r in ks)
        rs = [roes[f"{r['yearReport']}Q{r['quarter']}"][0] for r in ks if f"{r['yearReport']}Q{r['quarter']}" in roes
              and roes[f"{r['yearReport']}Q{r['quarter']}"][0] is not None]
        rmed = S.median(rs) if rs else None
        tu = f"{ks[0]['yearReport']}-{ks[0]['quarter'] * 3 - 2:02d}-01"
        def nh(pb):
            l_ = (pb / med - 1) * 100
            if l_ <= N["pb_re"] and rmed is not None and roe_now >= N["roe_re_ty_le"] * rmed: return "Rẻ tương đối"
            if l_ > N["pb_dat"] and rmed is not None and roe_now <= rmed: return "Đắt tương đối"
            return "Hợp lý"
        nhs = {nh(p) for p in pbs}
        return dict(med=med, lech=[(p / med - 1) * 100 for p in pbs], n=len(ks), tu=f"{ks[0]['yearReport']}Q{ks[0]['quarter']}",
                    roe_med=rmed, quyen_mua=quyen_mua(tu), nhan=nhs.pop() if len(nhs) == 1 else "Chưa kết luận")
    A, B = khung(st), khung(st[-20:])
    tin_cay = "Trung bình" if tt == "Xác định được" else "Thấp"
    so_sanh = ("hạn chế: giá VCI không phải giá cuối quý" + (f", {A['quyen_mua']} đợt quyền mua/riêng lẻ trong cửa sổ" if A["quyen_mua"] else ""))
    return dict(trang_thai=tt, pb=pbs, gia=gia, ngay=ngay, cp=n, cp_moi=n_moi, von_chu_me=e, ky=k, A=A, B=B, nhan=A["nhan"],
                tin_cay=tin_cay, so_sanh=so_sanh, ghi=ghi,
                quy_uoc="Cấp 1 tự tính: giá đóng cửa VCI x CP lưu hành / vốn chủ cổ đông mẹ. Cấp 2: chuỗi P/B quý VCI (giá theo ngày VCI cập nhật, chưa xác minh ngày)")
