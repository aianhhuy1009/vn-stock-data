"""Kiểm ngoài mẫu bộ FA công ty chứng khoán bản 2.4 (chỉ đối chứng, không dùng trong bot).
Chấm tại ngày 31/12 năm Y bằng BCTC quý 3/Y (quý gần nhất đã công bố trước ngày đó; hạn công bố BCTC quý
tối đa 30 ngày sau quý). Số sau ngày chấm chỉ dùng để ĐỐI CHIẾU kết quả, không dùng để chấm.
Cách chạy: python tools/kiem_ngoai_mau_ctck.py <vci_10ma_2026Q3.jsonl> <vci_10ma_cophieu_gia.jsonl>"""
import json, sys, statistics as S, copy
sys.path.insert(0, __import__("os").path.dirname(__file__))
import fa_ctck_thu as F

DS = [json.loads(l) for l in open(sys.argv[1])]
CP = {json.loads(l)["sym"]: json.loads(l) for l in open(sys.argv[2])}
MOC = {"2021Q3": "31/12/2021 (thị trường tăng mạnh)", "2022Q3": "31/12/2022 (suy giảm)", "2023Q3": "31/12/2023 (phục hồi)",
       "2024Q3": "31/12/2024 (bình thường hóa)", "2026Q3": "09/12/2026 (hiện tại)"}


def sau(ky, k, n):
    i = ky.index(k) + n
    return ky[i] if i < len(ky) else None


def ket_qua_sau(d, k):
    """Số thực tế 4 quý sau kỳ chấm: chỉ để đối chiếu."""
    ky, q = F.nap(d)
    k4 = sau(ky, k, 4)
    if not k4:
        return None
    roes = F.roe_chuoi(ky, q)
    i = ky.index(k)
    l0 = sum(F.lnst(q[ky[j]]) for j in range(i - 3, i + 1))
    l1 = sum(F.lnst(q[ky[j]]) for j in range(i + 1, i + 5))
    td = [F.z(q[ky[j]].get("iss115")) + F.z(q[ky[j]].get("iss124")) for j in range(i + 1, i + 5)]
    y = int(k[:4]); g = CP[d["sym"]]["gia_cuoi_quy_dieu_chinh"]
    p0, p1 = g.get(f"{y}-12-31"), g.get(f"{y + 1}-12-31")
    return dict(roe_sau=roes[k4][0], lnst_tang=(l1 / l0 - 1) * 100 if l0 > 0 else None, td_lo_quy_sau=sum(1 for x in td if x < 0),
                gia_12t=(p1[1] / p0[1] - 1) * 100 if p0 and p1 else None)


def chay_tat_ca(ban="v24"):
    out = {}
    for d in DS:
        ky, _ = F.nap(d)
        for k in ky[8:]:
            out[(d["sym"], k)] = F.cham(d, ban, k)
    return out


if __name__ == "__main__":
    goc = chay_tat_ca()
    # 1. bảng 5 mốc
    bang = []
    for d in DS:
        for k in MOC:
            r = goc[(d["sym"], k)]
            bang.append(dict(ma=d["sym"], ky=k, diem=r["diem"], nhom={n: r["g"][n][0] for n in range(1, 6)},
                             ly={n: r["g"][n][1] for n in range(1, 6)}, roe=r["roe"], sau=ket_qua_sau(d, k)))
    # 2. biến động quý liền quý (chấm mọi quý)
    bd = []
    for d in DS:
        ky, _ = F.nap(d)
        ks = ky[8:]
        for a, b in zip(ks, ks[1:]):
            bd.append((d["sym"], b, goc[(d["sym"], b)]["diem"] - goc[(d["sym"], a)]["diem"]))
    # 3. độ nhạy
    nhay = {}
    for ten, vals in (("lntt8_toi_thieu_pct_von", (2.0, 3.0, 5.0)), ("td_ty_trong", (55.0, 60.0, 65.0)), ("m_tru", (1.6, 1.8, 2.0))):
        base = F.N[ten]
        for v in vals:
            F.N[ten] = v
            kq = chay_tat_ca()
            doi = [(s, k, goc[(s, k)]["diem"], kq[(s, k)]["diem"]) for (s, k) in goc if kq[(s, k)]["diem"] != goc[(s, k)]["diem"]]
            nhay[f"{ten}={v}"] = dict(so_diem_doi=len(doi), tong=len(goc), vd=[x for x in doi if x[1] in MOC][:12],
                                      doi_moc=sum(1 for x in doi if x[1] in MOC))
        F.N[ten] = base
    tat_ca = [dict(ma=s, ky=k, diem=r["diem"], nhom={n: r["g"][n][0] for n in range(1, 6)}, roe=r["roe"],
                   no=r["g"][4][1], td=r["td"], sau=ket_qua_sau(next(x for x in DS if x["sym"] == s), k)) for (s, k), r in goc.items()]
    json.dump(dict(bang=bang, bien_dong=bd, nhay=nhay, tat_ca=tat_ca), sys.stdout, ensure_ascii=False, default=str)
