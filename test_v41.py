"""Kiểm tra offline phần v4.1: chỉ số nhiều quý, số lũy kế, Agent 0, chấm FA bằng code, hai kết luận.
python test_v41.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd  # noqa: E402
import fin_metrics as fm  # noqa: E402
from vci_client import loai_so_lieu  # noqa: E402
from agents import cham_fa, kiem_soat, rules  # noqa: E402

fails = 0
def check(name, cond, info=""):
    global fails
    print(("OK  " if cond else "LỖI ") + name, "" if cond else info)
    fails += not cond

# ---- chuỗi 24 quý tăng đều 4%/quý, CFO = 1,1 LNST
def hist(n=24, g=1.04, cfo=1.1, gm=30.0):
    out, y, q = [], 2026, 3
    for i in range(n):
        f = g ** -i
        out.append({"p": f"{y}Q{q}", "k": y * 10 + q, "rev": 1000 * f, "npat": 100 * f, "gp": 1000 * f * gm / 100,
                    "cfo": 100 * f * cfo, "debt": 300.0, "equity": 1000.0})
        q -= 1
        if q == 0:
            y, q = y - 1, 4
    return out
H = hist()
cs = fm.tong_hop(H)
check("đủ 8 quý: có TTM và TTM trước", cs["npat_ttm_prev"] and abs(cs["npat_ttm_yoy_pct"] - 17.0) < 0.2, cs)
check("CAGR 3 và 5 năm tách khỏi tăng trưởng TTM", "npat_cagr_3y_pct" in cs and "npat_cagr_5y_pct" in cs
      and abs(cs["npat_cagr_3y_pct"] - cs["npat_ttm_yoy_pct"]) < 0.5, cs)
check("CFO/LNST tính trên 4 quý và 8 quý", cs["cfo_to_npat"] == 1.1 and cs["cfo_to_npat_8q"] == 1.1, cs)
cs6 = fm.tong_hop(H[:6])
check("6 quý: không bịa TTM trước, không có CAGR", "npat_ttm_prev" not in cs6 and "npat_cagr_3y_pct" not in cs6, cs6)
check("quý liên tiếp", fm.lien_tiep(H) and not fm.lien_tiep([H[0], H[2]]))
H2 = [dict(h) for h in H]
H2[0]["npat"] = -5
H2[0]["cfo"], H2[1]["cfo"] = -50, -40
bt = fm.bat_thuong(H2)
check("bất thường: quý lỗ và CFO âm 2 quý", {"Quý lỗ", "CFO âm 2 quý liền"} <= {b["loai"] for b in bt}, bt)

# ---- số lũy kế: tính lại số riêng quý bằng phép trừ
rows, years = [], []
for y in (2024, 2025):
    rieng = [100, 120, 130, 150]
    luy = [sum(rieng[:i + 1]) for i in range(4)]
    for qn in range(4):
        rows.append({"yearReport": y, "lengthReport": qn + 1, **{f"isa{j}": luy[qn] * j for j in range(1, 4)}})
    years.append({"yearReport": y, "lengthReport": 5, **{f"isa{j}": 500 * j for j in range(1, 4)}})
loai, df = loai_so_lieu(pd.DataFrame(rows), pd.DataFrame(years))
v = df[df.yearReport == 2025].sort_values("lengthReport")["isa1"].tolist()
check("phát hiện lũy kế và trừ ra số riêng quý", loai == "luy_ke" and v == [100, 120, 130, 150], (loai, v))
rows2 = [{**r, **{f"isa{j}": [100, 120, 130, 150][r["lengthReport"] - 1] * j for j in range(1, 4)}} for r in rows]
check("số riêng quý được xác nhận", loai_so_lieu(pd.DataFrame(rows2), pd.DataFrame(years))[0] == "rieng_quy")
# vòng 3: số năm cũ bị trình bày lại (VHM, VIC 2023 lệch nhiều dòng) không làm hỏng kết luận khi 2 năm gần nhất khớp
rows_c = [{**r, "yearReport": 2023} for r in rows2 if r["yearReport"] == 2024]
rows_c = [{**r, **{k: v * (1.2 if r["lengthReport"] == 2 else 1) for k, v in r.items() if k.startswith("isa")}} for r in rows_c]
check("vòng 3: năm cũ lệch, 2 năm gần nhất khớp tổng 4 quý -> số riêng quý",
      loai_so_lieu(pd.DataFrame(rows_c + rows2), pd.DataFrame(years + [{**years[0], "yearReport": 2023}]))[0] == "rieng_quy")
check("vòng 3: năm gần nhất không khớp -> chưa xác nhận",
      loai_so_lieu(pd.DataFrame([{**r, "isa1": r["isa1"] * (1.3 if r["yearReport"] == 2025 and r["lengthReport"] == 1 else 1),
                                   "isa2": r["isa2"] * (1.3 if r["yearReport"] == 2025 and r["lengthReport"] == 1 else 1)} for r in rows2]),
                    pd.DataFrame(years))[0] == "chua_xac_nhan")
check("không có số cả năm -> chưa xác nhận, không đoán theo quý 4",
      loai_so_lieu(pd.DataFrame(rows2), pd.DataFrame())[0] == "chua_xac_nhan")

# ---- Agent 0
def contract(H, **kw):
    cs = fm.tong_hop(H)
    d = {"exchange": "HOSE", "name": "ABC", "sector_type": "non_bank", "icb": {"level1": "Công nghệ Thông tin"},
         "fa": {"quarters": [{"q": h["p"], "revenue": h["rev"], "net_profit": h["npat"], "equity": 1000}
                              for h in H[:8]], "so_quy": min(len(H), 20), "lien_tiep": fm.lien_tiep(H),
                "loai_so": "rieng_quy", "chi_so": cs, "bat_thuong": fm.bat_thuong(H),
                "ratios": {"roe": 18, "pe": 10}},
         "valuation": {"pe_5y_avg": 14, "pe_5y_n": 20},
         "ta": {"date": "2026-12-07", "close": 50, "ema9": 49, "wma45": 47, "rsi14": 60, "support": [48], "low_60d": 45}}
    for k, v in kw.items():
        d[k] = v
    return d
D = contract(H)
kq = kiem_soat.kiem_tra(D, "2026-12-08")
check("Agent 0: đủ dữ liệu -> Đạt", kq["data_quality"] == "Đạt" and kq["khong_cham"] == [], kq)
kq3 = kiem_soat.kiem_tra(contract(H[:3]), "2026-12-08")
check("Agent 0: 3 quý -> Không đạt", kq3["data_quality"] == "Không đạt", kq3)
kq6 = kiem_soat.kiem_tra(contract(H[:6]), "2026-12-08")
check("Agent 0: 6 quý -> Cảnh báo, không chấm tăng trưởng TTM",
      kq6["data_quality"] == "Cảnh báo" and "tang_truong_ttm" in kq6["khong_cham"], kq6)
Dnocfo = contract([{k: v for k, v in h.items() if k != "cfo"} for h in H])
kqc = kiem_soat.kiem_tra(Dnocfo, "2026-12-08")
fc = cham_fa.cham(Dnocfo, kqc)
check("thiếu CFO: Cảnh báo, FA vẫn chấm nhưng bỏ dòng tiền",
      kqc["data_quality"] == "Cảnh báo" and "dòng tiền" in fc["khong_cham"] and fc["chat_luong_loi_nhuan"] == "Chưa đủ dữ liệu", fc)
kqo = kiem_soat.kiem_tra(D, "2026-12-30")
check("giá cũ quá 5 ngày làm việc -> Cảnh báo", any("cũ" in x for x in kqo["canh_bao"]), kqo)

# ---- Chấm FA
fc = cham_fa.cham(D, kq)
check("FA: tăng 17% TTM, ROE 18, CFO tốt -> 8 điểm, chất lượng Tốt",
      fc["diem_bctc"] == 8 and fc["chat_luong_loi_nhuan"] == "Tốt", fc)
check("định giá: P/E 10 so với 14 (-29%) và LNST tăng -> Rẻ", fc["dinh_gia"] == "Rẻ", fc)
Dk = contract(H); Dk["valuation"] = {}
check("thiếu P/E 5 năm -> Chưa đủ dữ liệu, không mặc định Hợp lý",
      cham_fa.cham(Dk, kiem_soat.kiem_tra(Dk, "2026-12-08"))["dinh_gia"] == "Chưa đủ dữ liệu")
fl = cham_fa.cham(contract(H2), kiem_soat.kiem_tra(contract(H2), "2026-12-08"))
check("quý lỗ -> cờ đỏ nặng, điểm tối đa 6", fl["co_do_nang"] and fl["diem_bctc"] <= 6, fl)

# ---- Ngân hàng: một quý giảm trích lập không đủ kết luận lãi kém chất lượng
B = hist()
for i, h in enumerate(B):
    h["provision"] = -200.0 * (1.04 ** -i)
B[1]["provision"] = -50.0  # quý trước giảm mạnh, quý này bình thường
Db = contract(B); Db["sector_type"] = "bank"; Db["fa"]["ratios"].update(npl_pct=1.0, llr_pct=150, pb=1.5)
Db["fa"]["chi_so"] = fm.tong_hop(B, True); Db["valuation"] = {"pb_5y_avg": 2.0, "pb_5y_n": 20}
fb = cham_fa.cham(Db, kiem_soat.kiem_tra(Db, "2026-12-08"))
check("ngân hàng: một quý giảm trích lập -> không trừ điểm, chất lượng không Yếu",
      fb["chat_luong_loi_nhuan"] == "Tốt" and not any("trích lập" in t["ten"] for t in fb["tieu_chi"]), fb)
for h in B:
    h["provision"] = -50.0
for h in B[4:8]:
    h["provision"] = -200.0
Db["fa"]["chi_so"] = fm.tong_hop(B, True)
fb = cham_fa.cham(Db, kiem_soat.kiem_tra(Db, "2026-12-08"))
check("ngân hàng: trích lập 4 quý giảm 75% khi lãi tăng -> trừ điểm, Yếu",
      fb["chat_luong_loi_nhuan"] == "Yếu" and any("trích lập" in t["ten"] for t in fb["tieu_chi"]), fb)

# ---- Hai kết luận
TIN = [{"ngay": "2026-12-05", "nguon": "CafeF", "tieu_de": "Lãi suất huy động giảm", "url": "https://cafef.vn/a"},
       {"ngay": "2026-12-04", "nguon": "VnExpress", "tieu_de": "Tín dụng tăng 12%", "url": "https://vnexpress.net/b"}]
OK = {"sl_pct": 5.0, "rr": 2.5, "dat_sl": True, "dat_rr": True, "dat_entry": True, "entry_rong_pct": 1}
def qd(H=H, xh="Tăng", dt="Trung tính", vm="Trung tính", rsi=55, chk=OK, mac=None):
    D = contract(H); kq = kiem_soat.kiem_tra(D, "2026-12-08"); fc = cham_fa.cham(D, kq)
    mac = mac or {"tac_dong": vm, "tin_chinh": TIN, "do_tin_cay": "Cao"}
    return rules.quyet_dinh({}, mac, {"xu_huong": xh, "dong_tien": dt, "rsi": rsi}, chk, D["ta"], kq, fc, "2026-12-08")
q = qd()
check("cùng dữ liệu trả hai kết luận", q["ngan_han"]["hanh_dong"] == "MUA CHUẨN VỊ THẾ"
      and q["trung_dai_han"]["hanh_dong"] == "TÍCH LŨY", q)
check("mức lỗ tài khoản dự kiến 30% x 5% = 1,5% và nhắc gap",
      q["ngan_han"]["lo_du_kien_pct"] == 1.5 and "gap" in q["ngan_han"]["lo_ghi_chu"], q["ngan_han"])
q = qd(xh="Giảm")
check("FA tốt + giá giảm: ngắn hạn QUAN SÁT, dài hạn vẫn TÍCH LŨY (không bán vì giá chỉnh)",
      q["ngan_han"]["hanh_dong"] == "QUAN SÁT" and q["trung_dai_han"]["hanh_dong"] == "TÍCH LŨY", q)
q = qd(vm="Bất lợi")
check("vĩ mô Bất lợi: dài hạn THEO DÕI", q["trung_dai_han"]["hanh_dong"] == "THEO DÕI", q["trung_dai_han"])
q = qd(mac={"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao",
            "tin_dn": [{"ngay": "2026-12-01", "loai": "Kiểm toán ngoại trừ", "tieu_de": "x",
                        "muc_do": "Nghiêm trọng", "co_so": "BCTC kiểm toán", "nguon_xac_nhan": "https://hsx.vn/x",
                        "xac_minh": True, "cap": "nặng"}]})
check("tin kiểm toán cấp nặng đã xác nhận (Anh 11/12, phương án a): ngắn hạn tối đa QUAN SÁT, dài hạn CHƯA PHÙ HỢP dù FA 8",
      q["ngan_han"]["hanh_dong"] == "QUAN SÁT" and q["trung_dai_han"]["hanh_dong"] == "CHƯA PHÙ HỢP", q)
for _cap, _mo in ((None, "AI ghi Nghiêm trọng nhưng Python chưa xếp cấp"), ("cảnh báo", "Python xếp cấp cảnh báo")):
    _x = {"ngay": "2026-12-01", "loai": "Kiểm toán ngoại trừ", "tieu_de": "x", "muc_do": "Nghiêm trọng",
          "nguon_xac_nhan": "https://hsx.vn/x", "xac_minh": True, **({"cap": _cap} if _cap else {})}
    q = qd(mac={"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao", "tin_dn": [_x]})
    check(f"tin {_mo} -> chỉ là tín hiệu cần kiểm tra, không ép nhãn (dài hạn vẫn TÍCH LŨY)",
          q["trung_dai_han"]["hanh_dong"] == "TÍCH LŨY" and not q["vi_mo_kiem_tra"]["rui_ro_dn_nang"]
          and q["vi_mo_kiem_tra"]["rui_ro_dn_chua_xac_nhan"][0].startswith("Tín hiệu cần kiểm tra"), q)
q = qd(mac={"tac_dong": "Thuận lợi", "tin_chinh": []})
check("thiếu tin: độ tin cậy Thấp", q["vi_mo_kiem_tra"]["do_tin_cay"] == "Thấp", q["vi_mo_kiem_tra"])
Hdown = hist(g=0.95)  # LNST giảm đều
q = qd(H=Hdown)
dk = [x for x in q["trung_dai_han"]["dieu_kien_thoat"] if x["dieu_kien"].startswith("LNST quý")]
check("LNST quý giảm so với cùng quý 2 quý liền -> điều kiện thoát đã xảy ra, ghi rõ kỳ và số",
      dk and dk[0]["da_xay_ra"] and "2026Q3" in dk[0]["so_lieu"] and "2026Q2" in dk[0]["so_lieu"]
      and q["trung_dai_han"]["hanh_dong"] != "TÍCH LŨY", q["trung_dai_han"])
check("có dòng cố định cho người đang nắm giữ", "giá vốn" in q["nguoi_dang_giu"])

# ---- Engine kỹ thuật (giai đoạn 3)
import ta_engine  # noqa: E402
import agents  # noqa: E402
n = 60
base = [100.0] * n
px = pd.DataFrame({"time": pd.bdate_range(end="2026-12-05", periods=n), "open": base, "high": [101.0] * n,
                   "low": [99.0] * n, "close": [100.0 + (i % 2) * 0.2 for i in range(n)], "volume": [1000.0] * n})
for i in (n - 3, n - 1):  # 2 phiên giảm, biên hẹp, khối lượng cạn: No Supply
    px.loc[i, ["high", "low", "close", "volume"]] = [100.3, 99.8, 99.9 - (i == n - 1) * 0.1, 400.0 - (i == n - 1) * 50]
    px.loc[i - 1, "volume"] = 1000.0
v = ta_engine.vsa_ung_vien(px)
check("VSA: Python phát hiện No Supply 2 phiên -> gợi ý cung cạn",
      sum(x["mau"] == "No Supply" for x in v["ung_vien"]) >= 2 and v["goi_y"] == "Cung cạn, cầu hấp thụ", v)
check("VSA: thiếu nến -> Chưa đủ dữ liệu", ta_engine.vsa_ung_vien(px.head(30))["goi_y"] == "Chưa đủ dữ liệu")
KT = {"close": 101, "ema9": 100, "wma45": 99, "support": [99.5], "low_20d": 98, "resistance": [110, 115],
      "high_20d": 108, "vol_ratio": 1.0, "chg_1d_pct": 0.5, "rsi14": 55}
code = agents.ky_thuat_code({"ta": KT})
ids = [p["id"] for p in code["phuong_an"]]
check("phương án: chỉ đưa phương án đạt luật, phương án R:R dưới 2 bị loại",
      ids == ["A2"] and code["phuong_an_bi_loai"][0]["id"] == "A1", code)
check("phương án: vùng entry tối đa 2%, SL tối đa 7%",
      all((p["entry"][1] - p["entry"][0]) / p["entry"][0] * 100 <= 2 and p["sl_pct"] <= 7 for p in code["phuong_an"]))
t = agents.gop_ta({"phuong_an": "A1", "vsa": "Tích lũy", "tin_hieu": "x"}, code)
check("vòng 3: AI ghi phương án bị loại -> bỏ qua, vẫn dùng phương án Python chọn", t["phuong_an"] == "A2" and t["ai_de_xuat_khac"] == "A1", t)
t = agents.gop_ta({"phuong_an": "A2", "vsa": "Tích lũy", "tin_hieu": "x", "entry": [1, 2]}, code)
check("AI chọn A2 -> giá lấy từ Python, bỏ giá AI tự viết", t["entry"] == [99.0, 100.48] and t["xu_huong"] == "Tăng", t)
t = agents.gop_ta({"loi": "timeout"}, code)
check("AI lỗi -> Python dùng phương án R:R cao nhất", t["phuong_an"] == "A2" and "tin_hieu" in t, t)
check("xu hướng Giảm -> không lập phương án", ta_engine.phuong_an({**KT, "close": 95, "ema9": 96}) == [])


# ================================================================ bộ test biên của anh (08/12)
print("--- test biên")
# 1. Quý thiếu ở giữa: không ra TTM sai
Hgap = [h for h in H if h["p"] != "2026Q1"]
cg = fm.tong_hop(Hgap)
check("biên: thiếu quý giữa -> không TTM, không CAGR, liệt kê quý thiếu",
      "npat_ttm" not in cg and "npat_cagr_3y_pct" not in cg and cg.get("quy_thieu") == ["2026Q1"]
      and "npat_ttm" in cg.get("khong_tinh", []), cg)
check("biên: YoY quý tra theo mã kỳ, không theo vị trí",
      cg["npat_yoy_q"][0] is not None and abs(cg["npat_yoy_q"][0] - (1.04 ** 4 - 1) * 100) < 0.1, cg["npat_yoy_q"])
kqg = kiem_soat.kiem_tra(contract(Hgap), "2026-12-08")
check("biên: Agent 0 nêu quý hở và không chấm tăng trưởng TTM",
      "tang_truong_ttm" in kqg["khong_cham"] and any("2026Q1" in x for x in kqg["canh_bao"]), kqg)
Hdup = [H[0], dict(H[0])] + H[1:]
check("biên: quý trùng -> không cộng hai lần", abs(fm.tong_hop(Hdup)["npat_ttm"] - cs["npat_ttm"]) < 1)
# 2. Thiếu CFO 8 quý: không tự trừ điểm
H8 = hist(n=6, cfo=0.4)
c8 = fm.tong_hop(H8)
D8 = contract(H8); D8["fa"]["chi_so"] = c8
f8 = cham_fa.cham(D8, kiem_soat.kiem_tra(D8, "2026-12-08"))
check("biên: CFO/LNST 4 quý 0,4 nhưng thiếu 8 quý -> không trừ dòng tiền, không Yếu",
      "cfo_to_npat_8q" not in c8 and not any(t["nhom"] == "dong_tien" for t in f8["tieu_chi"])
      and f8["chat_luong_loi_nhuan"] != "Yếu", f8)
# 3. Thiếu nhiều tiêu chí: không kết luận từ điểm gốc 5
Dm = contract([{k: v for k, v in h.items() if k not in ("cfo", "debt")} for h in H[:6]])
Dm["fa"]["ratios"] = {"pe": 10}
kqm = kiem_soat.kiem_tra(Dm, "2026-12-08"); fm_ = cham_fa.cham(Dm, kqm)
qm = rules.quyet_dinh({}, {"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao"},
                      {"xu_huong": "Tăng", "dong_tien": "Vào", "rsi": 55}, OK, Dm["ta"], kqm, fm_, "2026-12-08")
check("biên: thiếu nhiều nhóm FA -> dài hạn CHƯA ĐỦ DỮ LIỆU, ngắn hạn tối đa QUAN SÁT",
      not fm_["du_du_lieu"] and qm["trung_dai_han"]["hanh_dong"] == "CHƯA ĐỦ DỮ LIỆU"
      and qm["ngan_han"]["hanh_dong"] == "QUAN SÁT", (fm_, qm))
# 4. Ngân hàng lãi tăng nhờ giảm trích lập: không cộng rồi trừ cùng một việc; NPL và LLR một nhóm
Db2 = contract(B); Db2["sector_type"] = "bank"
Db2["fa"]["ratios"].update(npl_pct=1.0, llr_pct=150, pb=1.5, roe=18); Db2["fa"]["chi_so"] = fm.tong_hop(B, True)
Db2["valuation"] = {"pb_5y_avg": 2.0, "pb_5y_n": 20}
f2 = cham_fa.cham(Db2, kiem_soat.kiem_tra(Db2, "2026-12-08"))
tt = [t for t in f2["tieu_chi"] if t["nhom"] == "tang_truong"]
check("biên: giảm trích lập -> nhóm tăng trưởng chỉ -1, không có +1 tăng LNST",
      [t["diem"] for t in tt] == [-1], tt)
check("biên: NPL thấp + LLR cao chỉ cộng ròng 1 điểm", f2["diem_nhom"]["chat_luong_tai_san"] == 1, f2["diem_nhom"])
# 5. Tin DN chưa xác nhận: không phủ quyết cứng
q = qd(mac={"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao",
            "tin_dn": [{"ngay": "2026-12-01", "loai": "Vi phạm pháp lý", "tieu_de": "tin đồn", "muc_do": "Đáng chú ý"}]})
check("biên: tin DN chưa xác nhận -> chỉ cảnh báo, vẫn MUA, dài hạn TÍCH LŨY",
      q["ngan_han"]["hanh_dong"] == "MUA CHUẨN VỊ THẾ" and q["trung_dai_han"]["hanh_dong"] == "TÍCH LŨY"
      and q["vi_mo_kiem_tra"]["rui_ro_dn_chua_xac_nhan"], q)
q = qd(mac={"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao",
            "tin_dn": [{"ngay": "2026-12-01", "loai": "Vi phạm pháp lý", "tieu_de": "x", "muc_do": "Nghiêm trọng"}]})
check("biên: tin nghiêm trọng nhưng không có URL xác nhận -> không phủ quyết",
      q["ngan_han"]["hanh_dong"] == "MUA CHUẨN VỊ THẾ", q["ngan_han"])
# 6. RSI trên 75: chỉ QUAN SÁT, không hạ nhiều lần
q = qd(rsi=80)
check("biên: RSI 80 -> QUAN SÁT đúng một lần", q["ngan_han"]["hanh_dong"] == "QUAN SÁT"
      and sum("RSI" in x for x in q["ngan_han"]["ly_do"]) == 1, q["ngan_han"])
# 7. Vĩ mô không có bằng chứng
q = qd(mac={"tac_dong": "Trung tính", "tin_chinh": []})
check("biên: vĩ mô không bằng chứng -> hiển thị 'Chưa đủ bằng chứng'",
      q["vi_mo_kiem_tra"]["hien_thi"] == "Chưa đủ bằng chứng", q["vi_mo_kiem_tra"])
# 8. Giá cũ hơn 5 phiên: Cảnh báo, không có tín hiệu mua
Dold = contract(H); kqo = kiem_soat.kiem_tra(Dold, "2026-12-30")
qo = rules.quyet_dinh({}, {"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao"},
                      {"xu_huong": "Tăng", "dong_tien": "Vào", "rsi": 55}, OK, Dold["ta"], kqo,
                      cham_fa.cham(Dold, kqo), "2026-12-30")
check("biên: giá cũ hơn 5 phiên -> Cảnh báo, ngắn hạn QUAN SÁT",
      kqo["data_quality"] == "Cảnh báo" and kqo["gia_cu"] and qo["ngan_han"]["hanh_dong"] == "QUAN SÁT", qo["ngan_han"])
# 9. Độ nhạy ngưỡng: 14,8% không cộng điểm nhưng được ghi sát ngưỡng; giữ số chưa làm tròn
Ds = contract(H); Ds["fa"]["chi_so"] = dict(cs, npat_ttm_yoy_pct=14.8)
fs = cham_fa.cham(Ds, kiem_soat.kiem_tra(Ds, "2026-12-08"))
check("biên: LNST TTM 14,8% (ngưỡng 15%) -> không +1, ghi sát ngưỡng kèm số thật",
      not any(t["nhom"] == "tang_truong" for t in fs["tieu_chi"])
      and {"chi_tieu": "LNST TTM", "gia_tri": 14.8, "nguong": 15} in fs["sat_nguong"], fs)
Ds["fa"]["chi_so"] = dict(cs, npat_ttm_yoy_pct=15.2)
fs2 = cham_fa.cham(Ds, kiem_soat.kiem_tra(Ds, "2026-12-08"))
check("biên: 15,2% -> +1 và vẫn ghi sát ngưỡng", any(t["nhom"] == "tang_truong" for t in fs2["tieu_chi"])
      and fs2["sat_nguong"], fs2)
check("biên: tỷ lệ giữ 2 chữ số thập phân", fm._r(14.849) == 14.85)
# 10. Lũy kế hở quý: không trừ bừa
rows3 = [r for r in rows if not (r["yearReport"] == 2025 and r["lengthReport"] == 2)]
rows3 += [{**r, "yearReport": 2023} for r in rows if r["yearReport"] == 2024]
years3 = years + [{**years[0], "yearReport": 2023}]
l3, d3 = loai_so_lieu(pd.DataFrame(rows3), pd.DataFrame(years3))
v3 = d3[d3.yearReport == 2025].sort_values("lengthReport")["isa1"].tolist()
check("biên: số lũy kế thiếu Q2 -> Q3 để trống, không lấy Q3 trừ Q1", l3 == "luy_ke" and pd.isna(v3[1]), (l3, v3))
src = pd.DataFrame(rows); before = src.copy(); loai_so_lieu(src, pd.DataFrame(years))
check("biên: không ghi đè số gốc", src.equals(before))

# ---- giai đoạn 2: mốc dữ liệu cuối báo cáo, vĩ mô thiếu bằng chứng tới CIO
import agents as _ag
kqm2 = dict(kq, moc_du_lieu={"bctc_ky": "2026Q3", "bctc_cong_bo": "2026-10-28", "phien_gia": "2026-12-07"})
dc = rules.dong_cuoi(qd(), kqm2)
check("gđ2: cuối báo cáo có mốc BCTC và phiên giá", any("2026Q3" in x and "2026-12-07" in x for x in dc), dc)
q = qd(mac={"tac_dong": "Trung tính", "tin_chinh": []})
ci = _ag.cio_input("ABC", D, {}, {"tac_dong": "Trung tính", "tin_chinh": []}, {}, None, q, kq)
check("gđ2: CIO nhận 'Chưa đủ bằng chứng' thay vì Trung tính", ci["vi_mo"]["tac_dong"] == "Chưa đủ bằng chứng", ci["vi_mo"])
# 11. Biên gộp (vòng 3): TB 2 quý gần nhất so với TB 2 quý liền trước, theo lịch, số chưa làm tròn
def _hgm(gms):
    h = hist(n=8)
    for x, g in zip(h, gms):
        x["gp"] = x["rev"] * g / 100
    return h
def _gm(gms):
    h = _hgm(gms)
    d = contract(h)
    return [t["ten"] for t in cham_fa.cham(d, kiem_soat.kiem_tra(d, "2026-12-08"))["tieu_chi"] if t["nhom"] == "bien_gop"]
check("vòng 3: biên gộp TB(31,00; 31,04) so với TB(34,01; 33,5) giảm hơn 1 điểm -> trừ", _gm([31.0, 31.04, 34.01, 33.5, 30, 30, 30, 30]) == ["Biên gộp co lại"])
check("vòng 3: chỉ một quý giảm mạnh, quý kia cao (mùa vụ) -> TB giảm dưới 1 điểm, không trừ",
      _gm([33.0, 33.6, 34.0, 33.4, 30, 30, 30, 30]) == [])
check("vòng 3: lệch 0,2 điểm -> coi như không đổi", _gm([31.2, 31.2, 31.0, 31.0, 30, 30, 30, 30]) == [])
hg = [x for x in _hgm([31, 31, 34, 34, 30, 30, 30, 30]) if x["p"] != "2026Q1"]
check("vòng 3: thiếu một quý trong 4 quý -> không chấm biên gộp", "bien_gop_2q" not in fm.tong_hop(hg))
check("vòng 3: số chưa làm tròn: 0,9999 điểm không bị làm tròn thành 1",
      _gm([33.0001, 33.0001, 34.0, 34.0, 30, 30, 30, 30]) == [])

# ---- giai đoạn 3: dòng tiền trước 15h, VSA do Python, AI chọn id
print("--- test biên gđ3")
check("biên: phiên chưa đóng cửa -> dòng tiền 'Chưa xác nhận', không lập phương án bứt phá",
      ta_engine.dong_tien({**KT, "vol_ratio": 2, "chg_1d_pct": 3, "phien_dang_giao_dich": True}) == "Chưa xác nhận"
      and not any(p["id"].startswith("B") for p in ta_engine.phuong_an(
          {**KT, "vol_ratio": 2, "chg_1d_pct": 3, "high_20d": 101, "phien_dang_giao_dich": True})))
# vòng 3: Python chọn phương án; AI ghi null / id lạ / id khác / lỗi -> cùng một kết quả
kqc = set()
for ai in ({"phuong_an": "A7", "vsa": "Tích lũy", "tin_hieu": "x"}, {"phuong_an": None, "vsa": "Phân phối", "tin_hieu": "x"},
           {"phuong_an": "A2", "vsa": "Tích lũy", "tin_hieu": "x"}, {"vsa": "Tích lũy", "tin_hieu": "x"}, {"loi": "timeout"}):
    t = agents.gop_ta(ai, code)
    t, chk_ = rules.ke_hoach(t, KT)
    q_ = rules.quyet_dinh({}, {"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao"}, t, chk_,
                          KT, kq, cham_fa.cham(D, kq), "2026-12-08")
    kqc.add(str((t["phuong_an"], t["entry"], t["sl"], t["rr"], q_["ngan_han"]["hanh_dong"])))
check("vòng 3: AI null, id lạ, id đúng, không ghi, AI lỗi -> cùng phương án, cùng quyết định", len(kqc) == 1, kqc)
P = [{"id": "A1", "loai": "Mua chỉnh về EMA9", "entry": [100, 101], "rr": "1:3.0"},
     {"id": "A2", "loai": "Mua chỉnh về hỗ trợ", "entry": [97, 98], "rr": "1:2.2"},
     {"id": "A3", "loai": "Mua chỉnh về WMA45", "entry": [95, 96], "rr": "1:4.0"},
     {"id": "B1", "loai": "Mua bứt phá đỉnh 20 phiên", "entry": [101, 102], "rr": "1:5.0"}]
ord_ = [p["id"] for p in sorted(P, key=lambda p: agents.thu_tu_phuong_an(p, 102))]
check("vòng 3: thứ tự ưu tiên: hỗ trợ > WMA45 > EMA9 > bứt phá, dù R:R thấp hơn", ord_ == ["A2", "A3", "A1", "B1"], ord_)
P2 = [{"id": "A2", "loai": "Mua chỉnh về hỗ trợ", "entry": [95, 96], "rr": "1:3.0"},
      {"id": "A1", "loai": "Mua chỉnh về hỗ trợ", "entry": [99, 100], "rr": "1:3.0"},
      {"id": "A3", "loai": "Mua chỉnh về hỗ trợ", "entry": [90, 91], "rr": "1:3.5"}]
ord2 = [p["id"] for p in sorted(P2, key=lambda p: agents.thu_tu_phuong_an(p, 101))]
check("vòng 3: cùng loại -> R:R cao trước, rồi gần giá hơn", ord2 == ["A3", "A1", "A2"], ord2)
P3 = [{"id": "A2", "loai": "Mua chỉnh về hỗ trợ", "entry": [99, 100], "rr": "1:3.0"},
      {"id": "A1", "loai": "Mua chỉnh về hỗ trợ", "entry": [99, 100], "rr": "1:3.0"}]
check("vòng 3: hòa hoàn toàn -> phá hòa theo id", sorted(P3, key=lambda p: agents.thu_tu_phuong_an(p, 101))[0]["id"] == "A1")
check("vòng 3: ky_thuat_code trả phuong_an_chon", code["phuong_an_chon"] == "A2", code.get("phuong_an_chon"))
kq_ = []
for vsa_ai in ("Tích lũy", "Phân phối", "Giảm giá", "Chưa đủ dữ liệu"):
    t = agents.gop_ta({"phuong_an": "A2", "vsa": vsa_ai, "tin_hieu": "x"}, code)
    t, chk_ = rules.ke_hoach(t, KT)
    kq_.append((t["entry"], t["vsa"], rules.quyet_dinh({}, {"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao"},
                                                        t, chk_, KT, kq, cham_fa.cham(D, kq), "2026-12-08")["ngan_han"]["hanh_dong"]))
check("biên: AI đọc VSA khác nhau giữa các lần chạy -> cùng entry, cùng nhãn VSA Python, cùng quyết định",
      len(set(map(str, kq_))) == 1, kq_)
KTd = {**KT, "vsa": {"ung_vien": [], "goi_y": ta_engine.VSA_GIAM, "xac_nhan": True}}
cd = agents.ky_thuat_code({"ta": KTd})
check("biên: VSA phân phối đã xác nhận -> Python loại mọi phương án mua",
      cd["phuong_an"] == [] and all("VSA" in x["ly_do"] for x in cd["phuong_an_bi_loai"]), cd)
KTu = {**KT, "vsa": {"ung_vien": [], "goi_y": ta_engine.VSA_GIAM, "xac_nhan": False}}
check("biên: phân phối chưa xác nhận -> không loại", [p["id"] for p in agents.ky_thuat_code({"ta": KTu})["phuong_an"]] == ["A2"])
# ================================================================ test vòng duyệt 2 (08/12 chiều)
print("--- test vòng 2")
import agents as _agv2  # noqa: E402
from agents import xac_minh  # noqa: E402
def _fc(diem, dg="Rẻ", cl="Tốt", nang=False, q2=None):
    return {"diem_bctc": diem, "dinh_gia": dg, "chat_luong_loi_nhuan": cl, "co_do_nang": nang, "co_do_nang_ly_do": [],
            "du_du_lieu": True, "npat_yoy_q_chi_tiet": q2 or []}
KTd = {"close": 50, "support": [48], "low_60d": 45}
t7 = rules.trung_dai_han(_fc(7), "Trung tính", "Cao", KTd, {}, {}, [])
t5 = rules.trung_dai_han(_fc(5), "Trung tính", "Cao", KTd, {}, {}, [])
check("vòng 2: FA 7 -> TÍCH LŨY; FA xuống 5 -> CHƯA PHÙ HỢP (không bị ép về THEO DÕI)",
      t7["hanh_dong"] == "TÍCH LŨY" and t5["hanh_dong"] == "CHƯA PHÙ HỢP"
      and t5["dieu_kien_thoat"][0]["da_xay_ra"], (t7, t5))
qg = [{"ky": "2026Q3", "lnst": 90, "lnst_cung_ky": 100, "pct": -10.0}, {"ky": "2026Q2", "lnst": 95, "lnst_cung_ky": 100, "pct": -5.0}]
tg = rules.trung_dai_han(_fc(8, q2=qg), "Trung tính", "Cao", KTd, {}, {}, [])
check("vòng 2: FA 8 nhưng LNST quý giảm 2 quý liền -> THEO DÕI vì luận điểm bị phá vỡ",
      tg["hanh_dong"] == "THEO DÕI" and "luận điểm" in tg["ly_do"][0], tg)
t8 = rules.trung_dai_han(_fc(8, dg="Đắt"), "Trung tính", "Cao", KTd, {}, {}, [])
check("vòng 2: FA 8 Đắt -> CHỜ GIÁ HẤP DẪN", t8["hanh_dong"] == "CHỜ GIÁ HẤP DẪN", t8)
q = qd(mac={"tac_dong": "Trung tính", "tin_chinh": []})
check("vòng 2: FA 8 Rẻ, vĩ mô chưa đủ bằng chứng -> vẫn TÍCH LŨY, lý do không nhắc vĩ mô",
      q["trung_dai_han"]["hanh_dong"] == "TÍCH LŨY" and not any("vĩ mô" in x for x in q["trung_dai_han"]["ly_do"])
      and q["trung_dai_han"]["ghi_chu"], q["trung_dai_han"])
q = qd(mac={"tac_dong": "Bất lợi", "tin_chinh": []})
check("vòng 2: Bất lợi nhưng chưa đủ bằng chứng -> không loại khỏi TÍCH LŨY",
      q["trung_dai_han"]["hanh_dong"] == "TÍCH LŨY" and q["vi_mo_kiem_tra"]["hien_thi"] == "Chưa đủ bằng chứng", q)
q = qd(vm="Bất lợi")
check("vòng 2: Bất lợi có bằng chứng -> THEO DÕI", q["trung_dai_han"]["hanh_dong"] == "THEO DÕI", q["trung_dai_han"])
t5b = rules.trung_dai_han(_fc(5), "Trung tính", "Thấp", KTd, {}, {}, [])
check("vòng 2: FA dưới 6 thì lý do chỉ nêu FA, vĩ mô để ở ghi chú",
      len(t5b["ly_do"]) == 1 and "FA 5" in t5b["ly_do"][0] and t5b["ghi_chu"], t5b)

# Tin DN: tải và đối chiếu văn bản gốc
TIN_PL = {"ngay": "2026-12-01", "loai": "Vi phạm pháp lý", "tieu_de": "x", "muc_do": "Nghiêm trọng",
          "nguon_xac_nhan": "https://www.hsx.vn/tin/1"}
def fake(text):
    return lambda url: (text, "" if text else "không tải được trang (URLError)")
OKTXT = "Quyết định xử phạt vi phạm hành chính đối với Công ty ABC (mã ABC)"
check("vòng 2: URL HOSE, văn bản đúng mã và sự kiện -> đã xác minh", xac_minh.kiem_tin(TIN_PL, "ABC", fetch=fake(OKTXT))[0])
check("vòng 2: URL tên miền lạ -> chưa xác minh",
      not xac_minh.kiem_tin({**TIN_PL, "nguon_xac_nhan": "https://hsx.vn.lua-dao.com/x"}, "ABC", fetch=fake(OKTXT))[0])
check("vòng 2: văn bản không nhắc mã -> chưa xác minh",
      not xac_minh.kiem_tin(TIN_PL, "ABC", fetch=fake("Quyết định xử phạt công ty XYZ"))[0])
check("vòng 2: văn bản không có sự kiện -> chưa xác minh",
      not xac_minh.kiem_tin(TIN_PL, "ABC", fetch=fake("ABC công bố cổ tức"))[0])
check("vòng 2: sự kiện đã chấm dứt -> chưa xác minh",
      not xac_minh.kiem_tin({**TIN_PL, "loai": "Cảnh báo/kiểm soát"}, "ABC",
                            fetch=fake("ABC được đưa ra khỏi diện cảnh báo"))[0])
check("vòng 2: không tải được trang -> chưa xác minh", not xac_minh.kiem_tin(TIN_PL, "ABC", fetch=fake(None))[0])
check("vòng 2: website doanh nghiệp được chấp nhận",
      xac_minh.mien_hop_le("https://ir.abc.com.vn/a", "www.abc.com.vn") and not xac_minh.mien_hop_le("https://abc.com.vn.x.io/a", "abc.com.vn"))
Dx = contract(H); Dx["symbol"] = "ABC"; kqx = kiem_soat.kiem_tra(Dx, "2026-12-08"); fcx = cham_fa.cham(Dx, kqx)
MAC = {"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao", "tin_dn": [TIN_PL]}
TA_OK = {"xu_huong": "Tăng", "dong_tien": "Vào", "rsi": 55, "entry": [49, 50], "sl": 47}
_agv2.FETCH = fake("Công ty ABC công bố")  # URL thật nhưng nội dung không khớp sự kiện
_, _, qx = _agv2.tong_hop(Dx, {}, MAC, TA_OK, kqx, fcx, "2026-12-08")
check("vòng 2: URL đúng tên miền nhưng nội dung không khớp -> không phủ quyết, chỉ cảnh báo",
      not qx["vi_mo_kiem_tra"]["rui_ro_dn_nang"] and qx["vi_mo_kiem_tra"]["rui_ro_dn_chua_xac_nhan"], qx["vi_mo_kiem_tra"])
_agv2.FETCH = fake(OKTXT)
_, _, qx = _agv2.tong_hop(Dx, {}, MAC, TA_OK, kqx, fcx, "2026-12-08")
check("11/12: văn bản gốc chỉ có xử phạt hành chính (cấp cảnh báo) -> không bật cờ, chỉ tín hiệu cần kiểm tra",
      not qx["vi_mo_kiem_tra"]["rui_ro_dn_nang"] and qx["vi_mo_kiem_tra"]["rui_ro_dn_chua_xac_nhan"]
      and qx["trung_dai_han"]["hanh_dong"] == "TÍCH LŨY", qx)
NANGTXT = "Cơ quan cảnh sát điều tra ra quyết định khởi tố vụ án liên quan Công ty ABC (mã ABC)"
_agv2.FETCH = fake(NANGTXT)
_, _, qx = _agv2.tong_hop(Dx, {}, MAC, TA_OK, kqx, fcx, "2026-12-08")
check("11/12: văn bản gốc có khởi tố (cấp nặng do Python xếp) -> cờ đỏ: ngắn hạn tối đa QUAN SÁT, dài hạn CHƯA PHÙ HỢP",
      qx["vi_mo_kiem_tra"]["rui_ro_dn_nang"] and qx["ngan_han"]["hanh_dong"] not in rules.MUA
      and qx["trung_dai_han"]["hanh_dong"] == "CHƯA PHÙ HỢP", qx)
_, _, qx = _agv2.tong_hop(Dx, {}, {**MAC, "tin_dn": [{**TIN_PL, "muc_do": "Thông tin thường"}]}, TA_OK, kqx, fcx, "2026-12-08")
check("11/12: AI ghi nhẹ (Thông tin thường) nhưng văn bản gốc có khởi tố -> code vẫn bật cờ, CHƯA PHÙ HỢP",
      qx["vi_mo_kiem_tra"]["rui_ro_dn_nang"] and qx["trung_dai_han"]["hanh_dong"] == "CHƯA PHÙ HỢP", qx)
check("11/12: xếp cấp theo từ khóa: 'vi phạm' đứng riêng không còn là từ khóa sự kiện",
      not xac_minh.kiem_tin(TIN_PL, "ABC", fetch=fake("ABC có vi phạm công bố thông tin"))[0]
      and xac_minh.xep_cap({"loai": "Cảnh báo/kiểm soát"}, "ABC bị đưa vào diện kiểm soát") == "nặng"
      and xac_minh.xep_cap({"loai": "Cảnh báo/kiểm soát"}, "ABC bị đưa vào diện cảnh báo") == "cảnh báo"
      and xac_minh.xep_cap({"loai": "Kiểm toán ngoại trừ"}, "ý kiến kiểm toán ngoại trừ") == "cảnh báo"
      and xac_minh.xep_cap({"loai": "Kiểm toán ngoại trừ"}, "kiểm toán viên từ chối đưa ra ý kiến") == "nặng")
_agv2.FETCH = xac_minh.tai

# Ngân hàng không dùng CFO; BĐS nhóm cốt lõi riêng
Bn = [{k: v for k, v in h.items() if k != "cfo"} for h in hist()]
for i, h in enumerate(Bn):
    h["provision"] = -200.0 * (1.04 ** -i)
Dbn = contract(Bn); Dbn["sector_type"] = "bank"; Dbn["fa"]["chi_so"] = fm.tong_hop(Bn, True)
Dbn["fa"]["ratios"].update(npl_pct=1.0, llr_pct=150, pb=1.5, nim_pct=3.1); Dbn["valuation"] = {"pb_hist_med": 2.0, "pb_5y_n": 20}
kqb = kiem_soat.kiem_tra(Dbn, "2026-12-08"); fbn = cham_fa.cham(Dbn, kqb)
check("vòng 2: ngân hàng thiếu CFO -> không cảnh báo dòng tiền, không trừ, chất lượng không phụ thuộc CFO",
      "dong_tien" not in kqb["khong_cham"] and fbn["du_du_lieu"] and fbn["chat_luong_loi_nhuan"] == "Tốt"
      and "NIM 3.1%" in fbn["tham_khao"], (kqb, fbn))
Re = [{k: v for k, v in h.items() if k != "cfo"} for h in H]
Dre = contract(Re); Dre["icb"] = {"level1": "Bất động sản"}
fre = cham_fa.cham(Dre, kiem_soat.kiem_tra(Dre, "2026-12-08"))
check("vòng 2: BĐS thiếu dòng tiền -> vẫn đủ dữ liệu (dòng tiền không là nhóm cốt lõi của BĐS)",
      fre["du_du_lieu"] and "dong_tien" not in fre["nhom_thieu"], fre)
Re2 = [{k: v for k, v in h.items() if k != "debt"} for h in H]
Dre2 = contract(Re2); Dre2["icb"] = {"level1": "Bất động sản"}
fre2 = cham_fa.cham(Dre2, kiem_soat.kiem_tra(Dre2, "2026-12-08"))
check("vòng 2: BĐS thiếu đòn bẩy (1 trong 2 nhóm cốt lõi) -> chưa đủ dữ liệu", not fre2["du_du_lieu"], fre2)
Dk1 = contract([{k: v for k, v in h.items() if k != "cfo"} for h in H])
check("vòng 2: ngành khác thiếu 1 trong 5 nhóm -> vẫn đủ", cham_fa.cham(Dk1, kiem_soat.kiem_tra(Dk1, "2026-12-08"))["du_du_lieu"])

# P/B, P/E lịch sử
Dp = contract(Bn); Dp["sector_type"] = "bank"; Dp["fa"]["chi_so"] = fm.tong_hop(Bn, True)
Dp["fa"]["ratios"].update(npl_pct=1.0, llr_pct=150, pb=1.5); Dp["valuation"] = {"pe_hist_med": 14, "pe_5y_avg": 14, "pe_5y_n": 20}
fp = cham_fa.cham(Dp, kiem_soat.kiem_tra(Dp, "2026-12-08"))
check("vòng 2: ngân hàng thiếu P/B lịch sử (chỉ có P/E) -> Chưa đủ dữ liệu, không suy P/B từ P/E",
      fp["dinh_gia"] == "Chưa đủ dữ liệu", fp)
Dq = contract(H); Dq["valuation"] = {"pe_hist_med": 14, "pe_5y_avg": 30, "pe_5y_n": 12, "pe_hist_tong": 14}
fq = cham_fa.cham(Dq, kiem_soat.kiem_tra(Dq, "2026-12-08"))
check("vòng 2: so với trung vị, ghi số năm thực tế và số quan sát hợp lệ",
      "trung vị 3 năm 14" in fq["dinh_gia_so_lieu"] and "12/14 quý hợp lệ" in fq["dinh_gia_so_lieu"], fq["dinh_gia_so_lieu"])
import fetch_data as _fd  # noqa: E402
rt = pd.DataFrame({"yearReport": [2026 - i // 4 for i in range(20)], "lengthReport": [4 - i % 4 for i in range(20)],
                   "P/E": [10, 11, -5, 12, 0, 900, 13, 11, 10, 12, 11, 10, 9, 14, 12, 11, 10, 13, 12, 11]})
vh = _fd.valuation_hist(rt)
check("vòng 2: P/E âm, bằng 0, ngoại lai bị loại; có trung vị và số quan sát", vh.get("pe_5y_n") == 17
      and vh.get("pe_hist_tong") == 20 and vh.get("pe_hist_med") == 11, vh)

# Giá có bước nhảy (chia tách chưa điều chỉnh)
Ds = contract(H); Ds["ta"]["gia_nhay_bat_thuong"] = [{"ngay": "2026-11-20", "pct": -48.0}]
kqs = kiem_soat.kiem_tra(Ds, "2026-12-08")
check("vòng 2: giá nhảy -48% một phiên -> Cảnh báo, không phân tích kỹ thuật",
      not kqs["technical_valid"] and any("chia tách" in x for x in kqs["canh_bao"]), kqs)
n_ = 80
pxs = pd.DataFrame({"time": pd.bdate_range(end="2026-12-05", periods=n_), "open": [100.0] * n_, "high": [101.0] * n_,
                    "low": [99.0] * n_, "close": [100.0] * 50 + [50.0] * 30, "volume": [1000.0] * n_})
check("vòng 2: fetch_data dò được bước nhảy giá", _fd.technicals(pxs)["gia_nhay_bat_thuong"][0]["pct"] == -50.0)

# Đổi cách diễn đạt của AI: kết quả Python, quyết định, mức giá không đổi
outs = []
for fa_ai in ({"tom_tat": "Lãi tăng đều", "diem_manh": ["ROE cao"], "diem_bctc": 3, "dinh_gia": "Đắt"},
              {"tom_tat": "Doanh nghiệp tốt", "diem_manh": [], "diem_bctc": 10, "dinh_gia": "Rẻ", "co_do": ["x"]}):
    f2 = _agv2.gop_fa(fa_ai, fcx)
    _, chk2, q2_ = _agv2.tong_hop(Dx, f2, {"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao"},
                                  dict(TA_OK), kqx, fcx, "2026-12-08")
    outs.append((f2["diem_bctc"], f2["dinh_gia"], q2_["ngan_han"]["hanh_dong"], q2_["trung_dai_han"]["hanh_dong"], chk2))
check("vòng 2: AI FA viết khác, tự chấm khác -> điểm, định giá, hai kết luận, mức giá không đổi",
      outs[0] == outs[1], outs)

# ---- vòng 2, giai đoạn 3: Selling Climax cần phiên xác nhận; đổi cách diễn đạt AI không đổi mức giá
def _sc(after):
    m = 60
    cl = [100.0 - i * 0.3 for i in range(m)]
    p = pd.DataFrame({"time": pd.bdate_range(end="2026-12-05", periods=m + len(after)),
                      "open": cl + [a[0] for a in after], "high": [c + 1 for c in cl] + [a[1] for a in after],
                      "low": [c - 1 for c in cl] + [a[2] for a in after], "close": cl + [a[3] for a in after],
                      "volume": [1000.0] * m + [a[4] for a in after]})
    return p
sc_bar = (82.0, 82.5, 76.0, 79.0, 5000.0)          # biên độ lớn, KL lớn, đóng giữa nến, đáy mới
v1 = ta_engine.vsa_ung_vien(_sc([sc_bar]))
check("vòng 2: Selling Climax không có phiên sau -> chưa xác nhận, không tính là tín hiệu tăng",
      v1["ung_vien"] and v1["ung_vien"][0]["huong"] == "Chưa xác nhận", v1)
v2 = ta_engine.vsa_ung_vien(_sc([sc_bar, (79, 79.5, 75.0, 75.5, 1500.0)]))
check("vòng 2: Selling Climax rồi giá tiếp tục giảm -> chưa xác nhận đảo chiều",
      any("tiếp tục giảm" in x["mau"] for x in v2["ung_vien"]), v2)
v3 = ta_engine.vsa_ung_vien(_sc([sc_bar, (79, 81.0, 78.0, 80.5, 1200.0)]))
check("vòng 2: Selling Climax có phiên xác nhận -> tín hiệu tăng",
      any(x["mau"] == "Selling Climax" and x["huong"] == "Tăng" for x in v3["ung_vien"]), v3)
res = set()
for ai in ({"phuong_an": "A2", "vsa": "Tích lũy", "vsa_mau": "No Supply", "tin_hieu": "Đẹp, nên mua"},
           {"phuong_an": "A2", "vsa": "Giảm giá", "vsa_mau": "", "tin_hieu": "Rủi ro cao", "entry": [80, 90], "sl": 10}):
    t = agents.gop_ta(ai, code)
    t, chk_ = rules.ke_hoach(t, KT)
    q_ = rules.quyet_dinh({}, {"tac_dong": "Trung tính", "tin_chinh": TIN, "do_tin_cay": "Cao"}, t, chk_, KT, kq,
                          cham_fa.cham(D, kq), "2026-12-08")
    res.add(str((t["entry"], t["sl"], t["tp"], t["rr"], t["vsa"], q_["ngan_han"]["hanh_dong"], q_["trung_dai_han"]["hanh_dong"])))
check("vòng 2: AI TA diễn đạt khác, tự ghi giá khác -> mức giá, VSA Python, hai kết luận không đổi", len(res) == 1, res)
# ================================================================ test vòng 3 (08/12 tối)
print("--- test vòng 3")
KTr = {"close": 44, "support": [48], "low_60d": 45, "chart": [["2026-12-04", 47.0], ["2026-12-05", 44.0]]}
r1 = rules.trung_dai_han(_fc(8), "Trung tính", "Cao", KTr, {"dong_tien": "Ra"}, {}, [])
x1 = [x for x in r1["dieu_kien_thoat"] if x.get("loai") == "ra_soat"][0]
check("vòng 3: 1 phiên đóng dưới hỗ trợ kèm dòng tiền Ra -> chỉ cảnh báo, dài hạn vẫn TÍCH LŨY",
      x1["muc"] == "Cảnh báo, cần đánh giá lại" and r1["hanh_dong"] == "TÍCH LŨY" and r1["ghi_chu"], r1)
KTr2 = {**KTr, "chart": [["2026-12-04", 44.5], ["2026-12-05", 44.0]]}
r2 = rules.trung_dai_han(_fc(8), "Trung tính", "Cao", KTr2, {"dong_tien": "Trung tính"}, {}, [])
x2 = [x for x in r2["dieu_kien_thoat"] if x.get("loai") == "ra_soat"][0]
check("vòng 3: 2 phiên đóng dưới hỗ trợ -> rủi ro kỹ thuật tăng, nhưng không có suy yếu cơ bản thì vẫn TÍCH LŨY",
      x2["muc"] == "Rủi ro kỹ thuật tăng" and r2["hanh_dong"] == "TÍCH LŨY", r2)
r3 = rules.trung_dai_han(_fc(8, q2=qg), "Trung tính", "Cao", KTr2, {"dong_tien": "Trung tính"}, {}, [])
check("vòng 3: thủng hỗ trợ + LNST quý giảm 2 quý -> THEO DÕI (có bằng chứng cơ bản)",
      r3["hanh_dong"] == "THEO DÕI" and "LNST" in r3["ly_do"][0], r3)
check("vòng 3: tên mới 'điều kiện rà soát luận điểm' có trong kết quả", "dieu_kien_ra_soat" in r3)
Dpe = contract(Bn); Dpe["sector_type"] = "bank"; Dpe["fa"]["chi_so"] = fm.tong_hop(Bn, True)
Dpe["fa"]["ratios"].update(npl_pct=1.0, llr_pct=150, pb=1.5, pe=-3); Dpe["valuation"] = {"pb_hist_med": 2.0, "pb_5y_avg": 2.0, "pb_5y_n": 20}
kpe = kiem_soat.kiem_tra(Dpe, "2026-12-08")
check("vòng 3: ngân hàng P/E âm nhưng dùng P/B -> không cảnh báo định giá",
      kpe["valuation_valid"] and not any(x.startswith("pe") for x in kpe["canh_bao"]), kpe)
Hl = hist()
for h in Hl[:4]:
    h["npat"] = -10.0
cl_ = fm.tong_hop(Hl)
Dl = contract(Hl); fl_ = cham_fa.cham(Dl, kiem_soat.kiem_tra(Dl, "2026-12-08"))
check("vòng 3: LNST 4 quý âm -> không tính CFO/LNST, chất lượng lợi nhuận Chưa đủ dữ liệu (không xếp sai)",
      "cfo_to_npat" not in cl_ and fl_["chat_luong_loi_nhuan"] == "Chưa đủ dữ liệu", (cl_.get("cfo_to_npat"), fl_["chat_luong_loi_nhuan"]))
T1 = {"ngay": "2026-12-05", "nguon": "CafeF", "tieu_de": "NHNN giữ lãi suất điều hành", "url": "https://cafef.vn/a"}
def _tc(tin):
    return rules.kiem_vi_mo({"tac_dong": "Thuận lợi", "do_tin_cay": "Cao", "tin_chinh": tin}, "2026-12-08")
check("vòng 3: hai tin cùng URL chỉ tính 1 -> độ tin cậy Thấp", _tc([T1, dict(T1)])["so_tin_hop_le"] == 1)
check("vòng 3: hai báo đăng lại cùng tiêu đề chỉ tính 1",
      _tc([T1, {**T1, "nguon": "Vietstock", "url": "https://vietstock.vn/b"}])["so_tin_hop_le"] == 1)
check("vòng 3: tin liên quan Thấp không tính",
      _tc([T1, {"ngay": "2026-12-05", "nguon": "VnE", "tieu_de": "Giá vàng tăng", "url": "https://vne.vn/c", "lien_quan": "Thấp"}])["so_tin_hop_le"] == 1)
check("vòng 3: hai tin độc lập -> tính 2", _tc(TIN)["so_tin_hop_le"] == 2)
check("vòng 3: BĐS ghi rõ phạm vi chưa gồm tồn kho, người mua trả trước", "tồn kho" in (fre["pham_vi_chua_gom"] or ""))
check("vòng 3 gđ2: dòng cuối báo cáo BĐS có ghi chú phạm vi",
      any(x.startswith("🏗") for x in rules.dong_cuoi({"trung_dai_han": {"ghi_chu": [fre["pham_vi_chua_gom"]]}})))

# ================================================================ test vòng 4 (08/12)
print("--- test vòng 4")
def _clnh(g=20.0, pv=0.0, npl=1.0, llr=243.0):
    cs = {"npat_ttm_yoy_pct": g, "provision_ttm_yoy_pct": pv}
    return cham_fa.chat_luong(cs, [], True, set(), {"npl_pct": npl, "llr_pct": llr})
check("vòng 4: NH lãi tăng nhờ giảm trích lập 40%, LLR 243% -> Yếu (Yếu xét trước Tốt)", _clnh(pv=-40) == "Yếu")
check("vòng 4: NH NPL 2,8%, LLR 243% -> Yếu", _clnh(npl=2.8) == "Yếu")
check("vòng 4: NH lãi tăng, không do trích lập, NPL 1%, LLR 243% -> Tốt", _clnh() == "Tốt")
check("vòng 4: NH lãi tăng, LLR 70% -> Trung bình", _clnh(llr=70) == "Trung bình")
check("vòng 4: NH thiếu LLR -> Chưa đủ dữ liệu", _clnh(llr=None) == "Chưa đủ dữ liệu")
check("vòng 4: NH thiếu LLR nhưng NPL 3% -> vẫn Yếu", _clnh(npl=3.0, llr=None) == "Yếu")
check("vòng 4: NH thiếu tăng trưởng LNST -> Chưa đủ dữ liệu", _clnh(g=None) == "Chưa đủ dữ liệu")

import agents
fa_g = agents.gop_fa({"co_do": ["CFO/LNST 0,49, dưới ngưỡng 0,5"], "diem_manh": []},
                     {"diem_bctc": 5, "dinh_gia": "Rẻ", "chat_luong_loi_nhuan": "Trung bình", "co_do_nang": False, "nhom": "x",
                      "co_do_nang_ly_do": [], "tieu_chi": [{"nhom": "bien_gop", "ten": "Biên gộp co lại", "diem": -1, "so_lieu": "31,02% so với 34,43%"},
                                                           {"nhom": "hieu_qua", "ten": "ROE cao", "diem": 1, "so_lieu": "ROE 26%"}]})
check("vòng 5: FPT: cờ đỏ nặng rỗng, biên gộp là tiêu chí bị trừ, ý AI chuyển sang lưu ý",
      fa_g["co_do"] == [] and fa_g["tieu_chi_bi_tru"] == ["Biên gộp co lại: 31,02% so với 34,43%"]
      and fa_g["luu_y"] == ["CFO/LNST 0,49, dưới ngưỡng 0,5"], fa_g)

# vòng 4: khối lượng chưa điều chỉnh sau sự kiện cổ phiếu
pxv = pd.DataFrame({"time": pd.bdate_range(end="2026-12-05", periods=80), "close": 10.0, "volume": 1000.0})
evv = pd.DataFrame([{"ngay": str(pxv["time"].iloc[-10])[:10], "loai": "ISS", "ti_le": 0.2, "tieu_de": "Cổ phiếu thưởng tỉ lệ 20.0%"}])
kv = _fd.khoi_luong_su_kien(pxv, evv, False)
check("vòng 4: thưởng cổ phiếu 10 phiên trước -> vsa_volume_unreliable, có ghi chú", kv["vsa_volume_unreliable"] is True
      and "không dùng cho VSA" in kv["khoi_luong_ghi_chu"] and kv["su_kien_co_phieu"][0]["phien_thu"] == 10, kv)
ev_cu = evv.assign(ngay=str(pxv["time"].iloc[-30])[:10])
check("vòng 4: sự kiện 30 phiên trước -> khối lượng dùng lại được", _fd.khoi_luong_su_kien(pxv, ev_cu, False)["vsa_volume_unreliable"] is False)
check("vòng 4: không có sự kiện -> False",
      _fd.khoi_luong_su_kien(pxv, pd.DataFrame(columns=["ngay", "loai", "ti_le", "tieu_de"]), False)["vsa_volume_unreliable"] is False)
kx = _fd.khoi_luong_su_kien(pxv, None, True)
check("vòng 4: không lấy được lịch sự kiện -> 'chua_xac_nhan', không mặc định là ổn",
      kx["vsa_volume_unreliable"] is None and kx["khoi_luong_dieu_chinh"] == "chua_xac_nhan", kx)
Dv = contract(hist()); Dv["ta"].update(kv)
kqv = kiem_soat.kiem_tra(Dv, "2026-12-08")
check("vòng 4: Agent 0 ghi cảnh báo khối lượng nhưng vẫn phân tích giá kỹ thuật",
      any(x.startswith("ta.khoi_luong") for x in kqv["canh_bao"]) and kqv["technical_valid"], kqv)

# vòng 4 gđ2: lớp sửa CIO của code
txt = ("📊 <b>FPT</b>\n⚡ <b>NGẮN HẠN: ĐỨNG NGOÀI (0%)</b>\n🏛 <b>TRUNG-DÀI HẠN: CHƯA PHÙ HỢP</b>\n"
       "• <i>Cờ đỏ:</i> CFO/LNST ở mức 0.49, dưới ngưỡng 0.5.\n🚪 <b>Thoát dài hạn khi:</b> đóng cửa dưới hỗ trợ thì thoát.")
qd4 = {"ngan_han": {"hanh_dong": "ĐỨNG NGOÀI", "ty_trong": "0%"}, "trung_dai_han": {"hanh_dong": "CHƯA PHÙ HỢP"},
       "hanh_dong": "ĐỨNG NGOÀI", "ty_trong": "0%"}
s4 = rules.sua_cio(txt, qd4, {"co_do": ["Biên gộp co lại: 31,02% so với 34,43%"]})
check("vòng 4: code đổi 'Thoát dài hạn khi' -> 'Rà soát luận điểm khi', bỏ chữ thoát",
      "Rà soát luận điểm khi" in s4 and "hoát" not in s4, s4)
check("vòng 4: dòng Cờ đỏ chỉ in cờ đỏ Python, bỏ câu CFO/LNST sát ngưỡng của AI",
      "Biên gộp co lại" in s4 and "0.49" not in s4, s4)
s5 = rules.sua_cio(txt + "\n• ⏸ Chưa có điểm mua ngắn hạn. Vùng chờ: 99 | Mốc kỹ thuật: 1", qd4,
                   {"co_do": [], "tieu_chi_bi_tru": ["Biên gộp co lại: 31,02% so với 34,43%"]},
                   {"vung_cho": 48.44, "moc_ky_thuat": 47.71})
check("vòng 5: FPT in 'Cờ đỏ nặng: Không có' và 'Điểm trừ chính: Biên gộp co lại'",
      "Cờ đỏ nặng:</i> Không có" in s5 and "Điểm trừ chính:</i> Biên gộp co lại" in s5, s5)
check("vòng 5: vùng chờ, mốc kỹ thuật do Python in, AI ghi sai bị thay", "Vùng chờ: 48.44 | Mốc kỹ thuật: 47.71" in s5
      and "Vùng chờ: 99" not in s5, s5)
qm = {"ngan_han": {"hanh_dong": "MUA THĂM DÒ", "ty_trong": "10-20%"}, "trung_dai_han": {"hanh_dong": "TÍCH LŨY"},
      "hanh_dong": "MUA THĂM DÒ", "ty_trong": "10-20%"}
s6 = rules.sua_cio("📊 X\n• 🟢 Entry: 1–2 | 🔴 SL: 0 | 🟡 TP: 9 (R:R 1:9)", qm, None,
                   {"entry": [99.0, 100.48], "sl": 97.5, "tp": [105.0, 110.0], "rr": "1:3.1"}, {"sl_pct": 2.2})
check("vòng 5: dòng Entry do Python in đúng số", "Entry: 99–100.48 | 🔴 SL: 97.5 (-2.2%) | 🟡 TP: 105/110 (R:R 1:3.1)" in s6, s6)
check("vòng 4: Python không có cờ đỏ -> 'Không có'", "Cờ đỏ nặng:</i> Không có" in rules.sua_cio(txt, qd4, {"co_do": []}))

# vòng 4 gđ3: khối lượng chưa điều chỉnh -> không kết luận dòng tiền, không lập phương án bứt phá
KTv = {**KT, "vol_ratio": 2, "chg_1d_pct": 3, "high_20d": 101, "vsa_volume_unreliable": True}
check("vòng 4: 20 phiên sau sự kiện cổ phiếu -> dòng tiền Chưa xác nhận, không lập bứt phá, vẫn có xu hướng",
      ta_engine.dong_tien(KTv) == "Chưa xác nhận" and not any(p["id"].startswith("B") for p in ta_engine.phuong_an(KTv))
      and ta_engine.xu_huong(KTv) == ta_engine.xu_huong(KT))
check("vòng 4: bỏ dòng người nắm giữ, miễn trừ do AI tự viết (code tự thêm ở cuối)",
      "Miễn trừ" not in rules.sua_cio(txt + "\n<i>Người đang nắm giữ: ... Miễn trừ trách nhiệm: ...</i>", qd4, {"co_do": []}))
# ================================================================ test vòng 5 (08/12)
print("--- test vòng 5")
pxw = pd.DataFrame({"time": pd.bdate_range(end="2026-12-04", periods=80), "close": 10.0, "volume": 1000.0})  # 04/12 là thứ Sáu
NG = [str(t)[:10] for t in pxw["time"]]
def _ev(*ds, nguon=None):
    return pd.DataFrame([{"ngay": d, "loai": "ISS", "ti_le": 0.2, "tieu_de": "Cổ phiếu thưởng", "nguon_ngay": nguon} for d in ds])
k20 = _fd.khoi_luong_su_kien(pxw, _ev(NG[-20]), False)
k21 = _fd.khoi_luong_su_kien(pxw, _ev(NG[-21]), False)
check("vòng 5: phiên hiện tại là phiên thứ 20 -> vẫn chặn; phiên thứ 21 -> dùng lại",
      k20["vsa_volume_unreliable"] is True and k20["su_kien_co_phieu"][0]["phien_thu"] == 20
      and k21["vsa_volume_unreliable"] is False, (k20, k21))
we = [str(d.date()) for d in pd.date_range(end=NG[-15], periods=4) if d.weekday() >= 5][-1]
kwe = _fd.khoi_luong_su_kien(pxw, _ev(we), False)
check("vòng 5: ngày không hưởng quyền rơi vào ngày nghỉ -> phiên 1 là phiên giao dịch kế tiếp",
      kwe["su_kien_co_phieu"][0]["phien_1"] > we and kwe["su_kien_co_phieu"][0]["phien_1"] in NG, kwe)
k2 = _fd.khoi_luong_su_kien(pxw, _ev(NG[-30], NG[-12]), False)
check("vòng 5: hai sự kiện liên tiếp (30 và 12 phiên trước) -> tính từ sự kiện gần nhất, đang ở phiên 12, vẫn chặn",
      k2["vsa_volume_unreliable"] is True and "phiên thứ 12/20" in k2["khoi_luong_ghi_chu"], k2)
k2b = _fd.khoi_luong_su_kien(pxw, _ev(NG[-45], NG[-25]), False)
check("vòng 5: hai sự kiện đều đã quá 20 phiên -> dùng lại khối lượng", k2b["vsa_volume_unreliable"] is False, k2b)
kng = _fd.khoi_luong_su_kien(pxw, _ev(NG[-5], nguon="ngày niêm yết bổ sung (thay thế)"), False)
check("vòng 5: dùng ngày niêm yết bổ sung thì ghi rõ nguồn ngày", "ngày niêm yết bổ sung" in kng["khoi_luong_ghi_chu"], kng)
check("vòng 5: sự kiện trong tương lai không chặn", _fd.khoi_luong_su_kien(pxw, _ev("2026-12-20"), False)["vsa_volume_unreliable"] is False)
# định giá: vùng Hợp lý
def _dg(lech, g):
    dd = {"sector_type": "x", "icb": {"level1": "Công nghệ"}, "fa": {"ratios": {"pe": 10 * (1 + lech / 100)}},
          "valuation": {"pe_hist_med": 10.0, "pe_5y_n": 20, "pe_hist_tong": 20}}
    return cham_fa.dinh_gia(dd, {}, g)
check("vòng 5: P/E thấp hơn trung vị 20%, LNST TTM tăng -> Rẻ", _dg(-20, 5)["dinh_gia"] == "Rẻ")
check("vòng 5: P/E thấp hơn trung vị 20% nhưng LNST TTM giảm -> Hợp lý, ghi lý do", _dg(-20, -10)["dinh_gia"] == "Hợp lý"
      and "chưa đủ để gọi Rẻ" in _dg(-20, -10)["dinh_gia_quy_tac"])
check("vòng 5: P/E thấp hơn trung vị nhưng chưa tính được LNST TTM -> Hợp lý", _dg(-20, None)["dinh_gia"] == "Hợp lý")
check("vòng 5: P/E cao hơn 25%, LNST TTM tăng 10% -> Đắt", _dg(25, 10)["dinh_gia"] == "Đắt")
check("vòng 5: P/E cao hơn 25% nhưng LNST TTM tăng 40% -> Hợp lý", _dg(25, 40)["dinh_gia"] == "Hợp lý"
      and "bù được" in _dg(25, 40)["dinh_gia_quy_tac"])
check("vòng 5: chênh trong -15% đến +20% -> Hợp lý", _dg(10, -5)["dinh_gia"] == "Hợp lý")

# vòng 5 gđ3: cửa sổ VSA
pxs = pd.DataFrame({"time": pd.bdate_range(end="2026-12-04", periods=60), "open": 10.0, "high": 10.5, "low": 9.5,
                    "close": [10.0 + (0.01 if i % 2 else -0.01) for i in range(60)], "volume": 1000.0})
check("vòng 5: VSA cần đủ 40 phiên đã đóng cửa (20 phiên mẫu + 20 phiên trước)",
      ta_engine.vsa_ung_vien(pxs.tail(39))["goi_y"] == "Chưa đủ dữ liệu" and ta_engine.vsa_ung_vien(pxs.tail(40))["goi_y"] != "Chưa đủ dữ liệu")
pxs2 = pxs.copy()
pxs2.loc[55, ["volume", "high", "low", "close"]] = [5000.0, 11.5, 9.9, 11.4]   # SOS giả do khối lượng sau sự kiện
ok_ = any(x["mau"] == "SOS" for x in ta_engine.vsa_ung_vien(pxs2)["ung_vien"])
bo_ = any(x["mau"] == "SOS" for x in ta_engine.vsa_ung_vien(pxs2, su_kien=[str(pxs2["time"].iloc[45])[:10]])["ung_vien"])
check("vòng 5: phiên mẫu có TB20 vắt qua ngày sự kiện bị bỏ, không thành SOS giả", ok_ and not bo_, (ok_, bo_))
# vòng 5 gđ2: dòng 🚪 do Python in
qd5 = {"ngan_han": {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, "hanh_dong": "QUAN SÁT", "ty_trong": "0%",
       "trung_dai_han": {"hanh_dong": "TÍCH LŨY", "dieu_kien_ra_soat": [
           {"dieu_kien": "Điểm FA dưới 6", "da_xay_ra": False, "so_lieu": "FA 9/10"},
           {"dieu_kien": "LNST quý thấp hơn cùng quý năm trước 2 quý báo cáo liên tiếp", "da_xay_ra": False,
            "so_lieu": "2026Q3: 8,217 so với 3,988 tỷ (+106.0%)"},
           {"dieu_kien": "Rà soát luận điểm: đóng cửa dưới hỗ trợ lớn 19.6 (2 phiên)", "da_xay_ra": True,
            "muc": "Cảnh báo, cần đánh giá lại", "loai": "ra_soat", "so_lieu": "đóng cửa 19.5 so với hỗ trợ 19.6"}]}}
d5 = rules.sua_cio("📊 HPG\n🚪 <b>Thoát dài hạn khi:</b> LNST quý thấp hơn (2026Q3 8,217 so với 3,988 tỷ)", qd5)
check("vòng 5: dòng 🚪 do Python in: điều kiện đã xảy ra đứng trước, ghi mức cảnh báo, không chữ thoát, không dẫn số sai",
      "Cần rà soát luận điểm:</b> đóng cửa dưới hỗ trợ lớn 19.6 (Cảnh báo, cần đánh giá lại" in d5
      and "hoát" not in d5 and "8,217" not in d5, d5)

check("vòng 5: chữ 'thoát' ở dòng khác cũng bị thay ('dòng tiền thoát' -> 'dòng tiền ra')",
      "hoát" not in rules.sua_cio("📊 X\n• Đóng cửa dưới hỗ trợ 19.6 (kèm dòng tiền thoát/phân phối).", qd5) )

# sau triển khai 08/12: Vĩ mô không tìm kiếm thật thì không giữ tin, số liệu AI tự nêu (BID ra tin bịa, URL trang chủ)
mac_bia = {"tac_dong": "Thuận lợi", "do_tin_cay": "Trung bình",
           "yeu_to": [{"bien_so": "Tăng trưởng tín dụng", "so_lieu": "13,5%", "huong": "Hỗ trợ", "tac_dong_den": "NII"}],
           "tin_chinh": [{"ngay": "2026-11-25", "nguon": "NHNN", "tieu_de": "Tín dụng đạt 13,5%", "url": "https://www.sbv.gov.vn", "lien_quan": "Cao"},
                         {"ngay": "2026-11-15", "nguon": "CafeF", "tieu_de": "Lãi suất ổn định", "url": "https://cafef.vn/", "lien_quan": "Cao"}],
           "tin_dn": [], "rui_ro": "Nợ xấu có thể tăng."}
kv = rules.kiem_vi_mo(mac_bia, "2026-12-08")
check("sau triển khai: URL trang chủ không tính là tin hợp lệ", kv["so_tin_hop_le"] == 0 and kv["hien_thi"] == "Chưa đủ bằng chứng", kv)
mac_that = dict(mac_bia, tin_chinh=[dict(x, url=x["url"].rstrip("/") + "/tin-" + str(i) + ".htm") for i, x in enumerate(mac_bia["tin_chinh"])])
check("sau triển khai: URL bài viết cụ thể vẫn hợp lệ", rules.kiem_vi_mo(mac_that, "2026-12-08")["so_tin_hop_le"] == 2)
vk = rules.vi_mo_khong_tim_kiem(mac_bia)
check("sau triển khai: không tìm kiếm thật -> bỏ tin và số liệu, Chưa đủ bằng chứng",
      vk["tin_chinh"] == [] and vk["yeu_to"] == [] and vk["tac_dong"] == "Chưa đủ bằng chứng"
      and rules.kiem_vi_mo(vk, "2026-12-08")["hien_thi"] == "Chưa đủ bằng chứng", vk)

# 08/12 (ảnh Telegram HPG): chưa xảy ra thì ghi "nếu sau này", không lẫn với "Cờ đỏ nặng: Không có"
qd6 = {"trung_dai_han": {"dieu_kien_ra_soat": [
    {"dieu_kien": "Điểm FA dưới 6", "da_xay_ra": False, "so_lieu": "FA 9/10"},
    {"dieu_kien": "Xuất hiện cờ đỏ nặng (lỗ, LNST giảm trên 30% 2 quý)", "da_xay_ra": False}]}}
check("08/12: không điều kiện nào xảy ra -> 'Rà soát luận điểm nếu sau này: FA xuống dưới 6, hoặc phát sinh cờ đỏ nặng'",
      rules.dong_ra_soat(qd6) == "🚪 <b>Rà soát luận điểm nếu sau này:</b> FA xuống dưới 6, hoặc phát sinh cờ đỏ nặng",
      rules.dong_ra_soat(qd6))
qd7 = {"trung_dai_han": {"dieu_kien_ra_soat": [
    {"dieu_kien": "Điểm FA dưới 6", "da_xay_ra": False, "so_lieu": "FA 6/10"},
    {"dieu_kien": "Xuất hiện cờ đỏ nặng (lỗ)", "da_xay_ra": True, "so_lieu": "nợ vay tăng trên 50% trong 4 quý"}]}}
r7 = rules.dong_ra_soat(qd7)
check("08/12: có điều kiện đã xảy ra -> 'Cần rà soát luận điểm' trước, phần chưa xảy ra ghi 'nếu sau này'",
      r7 == "🚪 <b>Cần rà soát luận điểm:</b> Xuất hiện cờ đỏ nặng (đã xảy ra: nợ vay tăng trên 50% trong 4 quý)."
            " Theo dõi thêm nếu sau này: FA xuống dưới 6", r7)

# 08/12 (ảnh HAH): dòng 👤 chỉ nhắc mốc SL khi báo cáo có; VSA viết tên kèm nghĩa, phiên, giá
# 09/12 (ảnh GMD): dòng 👤 tự giải thích, không trỏ tới dòng khác ("dòng ⏸", "trong báo cáo") vì dòng đó có thể bị rút gọn mất
_ng = rules.nguoi_dang_giu("ĐỨNG NGOÀI", {"vung_cho": 47.12, "moc_ky_thuat": 46.41})
check("09/12: ĐỨNG NGOÀI -> 👤 nói rõ mốc 46.41 nằm dưới hỗ trợ gần nhất 47.12, không nhắc 'dòng ⏸'",
      "Mốc kỹ thuật 46.41 (dưới hỗ trợ gần nhất 47.12) chỉ để tham khảo, không phải lệnh cắt lỗ." in _ng
      and "dòng" not in _ng and "⏸" not in _ng, _ng)
check("09/12: có mốc nhưng thiếu vùng chờ -> vẫn nói mốc là gì",
      "Mốc kỹ thuật 45.2 (dưới hỗ trợ gần nhất)" in rules.nguoi_dang_giu("QUAN SÁT", {"moc_ky_thuat": 45.2}))
check("08/12: không có mốc nào -> 'Báo cáo này chưa có mốc cắt lỗ kỹ thuật'",
      rules.nguoi_dang_giu("ĐỨNG NGOÀI", {}).endswith("Báo cáo này chưa có mốc cắt lỗ kỹ thuật."))
_nm = rules.nguoi_dang_giu("MUA THĂM DÒ", {"entry": [44, 45], "sl": 42})
check("09/12: có Entry -> 👤 nêu SL kèm vùng mua, không 'trong báo cáo'",
      "Mốc cắt lỗ kỹ thuật (SL) 42 (dưới vùng mua 44–45) chỉ để tham khảo." in _nm and "trong báo cáo" not in _nm, _nm)
# mọi nhánh của 👤: không câu nào trỏ tới ký hiệu của dòng khác
_ky_hieu = ("⏸", "🟢", "🔴", "🟡", "🚪", "dòng ", "trong báo cáo", "ở trên", "bên dưới")
for _act, _ta in (("MUA CHUẨN VỊ THẾ", {"entry": [10, 11], "sl": 9.5}), ("LƯỚT SÓNG NGẮN", {"entry": None, "sl": 9}),
                  ("QUAN SÁT", {"vung_cho": 12, "moc_ky_thuat": 11.8}), ("ĐỨNG NGOÀI", {"moc_ky_thuat": "x"}), ("ĐỨNG NGOÀI", None)):
    _t = rules.nguoi_dang_giu(_act, _ta)
    check(f"09/12: 👤 tự giải thích ({_act}, {_ta})", not any(k in _t for k in _ky_hieu), _t)
ta_v = {"vsa": "Cung cạn, cầu hấp thụ", "vsa_gan_nhat": {"ngay": "2026-12-05", "mau": "SOS", "huong": "Tăng", "gia": 46.9,
        "so_lieu": "KL 2.1 lần TB20, biên độ 1.6 lần TB, đóng cửa 90% thân nến"}}
cio_v = "📊 HAH\n3⃣ <b>KỸ THUẬT (Giảm, dòng tiền Vào)</b>\n• Dòng tiền vào, SOS gần hỗ trợ."
sv = rules.sua_cio(cio_v, {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, None, ta_v)
check("08/12: VSA: AI viết tắt SOS -> 'SOS (lực cầu mạnh)'; Python thêm dòng có phiên, giá, KL",
      "SOS (lực cầu mạnh) gần hỗ trợ" in sv and "Mẫu VSA gần nhất: SOS (lực cầu mạnh), phiên 2026-12-05, đóng cửa 46.9, KL 2.1 lần TB20" in sv, sv)

sv2 = rules.sua_cio(cio_v, {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, None, dict(ta_v, vung_cho=46.85, moc_ky_thuat=45.2))
check("08/12: AI bỏ sót dòng ⏸ -> Python chèn dưới mục KỸ THUẬT", "⏸ Chưa có điểm mua ngắn hạn. Vùng chờ: 46.85 | Mốc kỹ thuật: 45.2" in sv2, sv2)

# 08/12 Anh chọn: biến số ngành do Python giữ khi Vĩ mô chưa có tin kiểm chứng (không số, không đổi nhãn)
import agents as _ag
check("biến số ngành: HAH (tên có 'Vận tải và Xếp dỡ') -> cước container, cung tàu",
      "giá cước vận tải container" in _ag.bien_so_nganh.tra({"level1": "Hàng & Dịch vụ Công nghiệp"}, "Công ty Cổ phần Vận tải và Xếp dỡ Hải An"))
check("biến số ngành: không nhận ra ngành -> [] (không đoán)", _ag.bien_so_nganh.tra({"level1": "Khác"}, "ABC") == [])
_qd_t = {"vi_mo_kiem_tra": {"hien_thi": "Chưa đủ bằng chứng"}}
_m = _ag.them_bien_so_nganh({"tac_dong": "Chưa đủ bằng chứng"}, {"icb": {"level1": "Ngân hàng"}, "name": "VCB"}, _qd_t)
check("biến số ngành chỉ gắn khi Vĩ mô chưa đủ bằng chứng", _m.get("bien_so_nganh")
      and not _ag.them_bien_so_nganh({}, {"icb": {"level1": "Ngân hàng"}}, {"vi_mo_kiem_tra": {"hien_thi": "Trung tính"}}).get("bien_so_nganh"))
_s = rules.sua_cio("📊 VCB\n2⃣ <b>VĨ MÔ & NGÀNH (Chưa đủ bằng chứng)</b>\n• x", {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, None, None, None, _m)
check("Telegram: dòng 'Biến số ngành cần theo dõi (chưa có tin kiểm chứng...)' ngay dưới mục Vĩ mô",
      (lambda L: L[next(i for i, l in enumerate(L) if "VĨ MÔ" in l) + 1].startswith("• Biến số ngành cần theo dõi (chưa có tin kiểm chứng"))(_s.splitlines()), _s)

# 09/12 (ảnh VNM): AI không viết gạch nào dưới mục 2 -> Python in gạch từ bảng; SOW không bị giải nghĩa lặp
_dg = {"ngan_han": "Trung tính", "trung_dai_han": "Tích cực", "muc_do": "Trung bình", "do_tin_cay": "Thấp",
       "kenh": [{"chi_tieu": "Lãi suất liên ngân hàng qua đêm", "so_lieu": "4,05%", "ky": "2026-12-07",
                 "nguon": "Ngân hàng Nhà nước", "dien_giai": "chi phí vốn ổn định.", "so_cu": False}], "ket_luan": "kl"}
_c = "📊 VNM\n2⃣ <b>VĨ MÔ</b>\n3⃣ <b>KỸ THUẬT (Tăng)</b>\n• x"
_s = rules.sua_cio(_c, {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, None, {}, None, {"danh_gia_tac_dong": _dg})
_l = _s.splitlines()
check("09/12: mục 2 trống -> Python in gạch kênh có số, ngày, nguồn",
      _l[_l.index(next(x for x in _l if x.startswith("2⃣"))) + 1] == "• Lãi suất liên ngân hàng qua đêm 4,05% (2026-12-07, Ngân hàng Nhà nước): chi phí vốn ổn định", _s)
_s2 = rules.sua_cio(_c, {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, None, {}, None, {"danh_gia_tac_dong": dict(_dg, kenh=[])})
check("09/12: mục 2 trống, không có kênh -> in kết luận", "VĨ MÔ & NGÀNH (ngắn hạn trung tính · trung-dài hạn tích cực · ảnh hưởng trung bình · tin cậy thấp)</b>\n• kl" in _s2, _s2)
_s3 = rules.sua_cio(_c.replace("2⃣ <b>VĨ MÔ</b>", "2⃣ <b>VĨ MÔ</b>\n• AI viết"), {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"},
                    None, {}, None, {"danh_gia_tac_dong": _dg})
check("09/12: AI đã viết gạch mục 2 -> không chèn thêm", _s3.count("Lãi suất liên ngân hàng qua đêm") == 0 and "• AI viết" in _s3, _s3)
import viet_tat as _vt
_v = _vt.mo_rong("• Mẫu VSA gần nhất: SOW (lực cung mạnh), phiên 2026-11-11")
check("09/12: SOW đã kèm nghĩa -> không thêm 'Lực cung mạnh (VSA) (SOW)'", "SOW (lực cung mạnh)" in _v and "(VSA) (SOW)" not in _v, _v)

_v2 = _vt.mo_rong("• Biến số ngành: chênh lệch lãi suất cho vay và huy động (NIM); nợ xấu")
check("09/12 (VCB): '(NIM)' đứng sau phần diễn giải -> không lồng ngoặc", "huy động (NIM)" in _v2 and "((" not in _v2
      and "(ngân hàng) (NIM)" not in _v2, _v2)
_v3 = _vt.mo_rong("NIM 3,1%")
check("09/12: NIM đứng một mình vẫn được ghi chữ đầy đủ", "(NIM)" in _v3, _v3)
# ================================================================ bản vá chuyển tiếp công ty chứng khoán (09/12)
print("--- test bản vá chuyển tiếp CTCK")
Dck = contract(H); Dck["symbol"] = "CKX"; Dck["icb"] = {"level1": "Tài chính", "level2": "Dịch vụ tài chính"}
kqck = kiem_soat.kiem_tra(Dck, "2026-12-08")
os.environ["FA_CTCK_CHUYEN_TIEP"] = "0"
fck_cu = cham_fa.cham(Dck, kqck)
os.environ.pop("FA_CTCK_CHUYEN_TIEP")
fck = cham_fa.cham(Dck, kqck)
check("CTCK: tắt bản vá -> chấm như cũ (đường cũ giữ nguyên để đối chiếu)",
      "phien_ban_fa" not in fck_cu and any(t["nhom"] in ("bien_gop", "dong_tien") for t in fck_cu["tieu_chi"])
      or ("bien_gop" in fck_cu["diem_nhom"] or "dong_tien" in fck_cu["diem_nhom"]), fck_cu)
check("CTCK: biên gộp và CFO không cộng trừ, không nằm trong điểm",
      not any(t["nhom"] in ("bien_gop", "dong_tien") for t in fck["tieu_chi"])
      and "bien_gop" not in fck["diem_nhom"] and "dong_tien" not in fck["diem_nhom"], fck)
check("CTCK: điểm = 5 + các nhóm còn lại, không phân bổ lại trọng số",
      fck["diem_bctc"] == max(1, 5 + sum(fck["diem_nhom"].values())) or fck["co_do_nang"], fck)
check("CTCK: điểm cũ lưu lại để đối chiếu và bằng điểm khi tắt bản vá",
      fck["diem_bctc_cu"] == fck_cu["diem_bctc"], (fck["diem_bctc_cu"], fck_cu["diem_bctc"]))
check("CTCK: N/A theo ngành không bị coi là thiếu dữ liệu",
      fck["du_du_lieu"] and not ({"bien_gop", "dong_tien"} & set(fck["nhom_thieu"])), fck)
check("CTCK: ghi N/A rõ lý do và phiên bản",
      fck["phien_ban_fa"].startswith("ctck-chuyen-tiep") and fck["diem_tam"]
      and all(v["trang_thai"].startswith("N/A") for v in fck["na_nganh"].values())
      and any("không phù hợp đặc thù ngành" in k for k in fck["khong_cham"]), fck)
check("CTCK: CFO vẫn hiển thị để phân tích, không chấm",
      any(x.startswith("CFO 4 quý") and "không chấm" in x for x in fck["tham_khao"]),
      fck["tham_khao"])
check("CTCK: ghi chú bộ chấm riêng đang kiểm định, báo cáo có dòng 🏗",
      "đang kiểm định" in fck["pham_vi_chua_gom"]
      and any(x.startswith("🏗") and "chứng khoán" in x for x in rules.dong_cuoi({"trung_dai_han": {"ghi_chu": [fck["pham_vi_chua_gom"]]}})))
_dck = rules.dong_cuoi({"trung_dai_han": {"ghi_chu": [fck["pham_vi_chua_gom"]]}},
                       {"data_quality": "Cảnh báo", "canh_bao": ["bctc.cfo: thiếu dòng tiền kinh doanh 4 quý, không chấm dòng tiền"]})
check("Anh 11/12: dòng 🏗 đúng câu đã duyệt, bỏ dòng ⚙️ thiếu dòng tiền cho công ty chứng khoán",
      "🏗 <i>Công ty chứng khoán: điểm FA tạm (2/5 nhóm); bộ chấm riêng đang kiểm định, chưa phát tín hiệu TÍCH LŨY.</i>" in _dck
      and not any(x.startswith("⚙️") for x in _dck), _dck)
_dck2 = rules.dong_cuoi({"trung_dai_han": {"ghi_chu": [fck["pham_vi_chua_gom"]]}},
                        {"data_quality": "Cảnh báo", "canh_bao": ["bctc.cfo: thiếu dòng tiền kinh doanh 4 quý",
                                                                  "gia: giá cũ 3 phiên"]})
check("CTCK: cảnh báo dữ liệu khác vẫn hiện", any(x.startswith("⚙️") and "giá cũ" in x for x in _dck2), _dck2)
check("Doanh nghiệp thường: vẫn hiện ⚙️ thiếu dòng tiền",
      any(x.startswith("⚙️") and "dòng tiền" in x for x in rules.dong_cuoi({"trung_dai_han": {"ghi_chu": []}},
          {"data_quality": "Cảnh báo", "canh_bao": ["bctc.cfo: thiếu dòng tiền kinh doanh 4 quý, không chấm dòng tiền"]})))
check("CTCK: ngưỡng nợ vay/vốn chủ 1,5 thành N/A, không trừ, vẫn hiện tỷ lệ",
      "don_bay" not in fck["diem_nhom"] and "don_bay" in fck["na_nganh"]
      and "chưa được chuẩn hóa" in fck["na_nganh"]["don_bay"]["trang_thai"]
      and any(x.startswith("Nợ vay/vốn chủ") and "không chấm" in x for x in fck["tham_khao"]), fck)
check("CTCK: nhóm cốt lõi còn tăng trưởng và hiệu quả", cham_fa.NHOM_COT_LOI["ctck"] == ("tang_truong", "hieu_qua"))
_tl = rules.trung_dai_han({**_fc(7), "diem_tam": True}, "Trung tính", "Cao", KTd, {}, {}, [])
check("CTCK: FA 7 nhưng bộ chấm đang kiểm định -> THEO DÕI, ghi rõ là chính sách tạm",
      _tl["hanh_dong"] == "THEO DÕI" and any("chưa dùng để phát tín hiệu TÍCH LŨY" in x for x in _tl["ly_do"]), _tl)
check("Không phải CTCK: FA 7 vẫn TÍCH LŨY như cũ",
      rules.trung_dai_han(_fc(7), "Trung tính", "Cao", KTd, {}, {}, [])["hanh_dong"] == "TÍCH LŨY")
check("Doanh nghiệp thường không bị ảnh hưởng", "phien_ban_fa" not in fcx and "bien_gop" in cham_fa.NHOM_COT_LOI["khac"], fcx)
# ================================================================ luật nhãn điểm 5 CTCK (Anh chốt 11/12)
print("--- test điểm 5 do bù trừ (công ty chứng khoán)")
def _fck5(nhom, nang=False, tam=True, diem=5):
    return {**_fc(diem, nang=nang), **({"diem_tam": True} if tam else {}), "diem_nhom": nhom}
_b1 = rules.trung_dai_han(_fck5({"tang_truong": 1, "hieu_qua": -1}), "Trung tính", "Cao", KTd, {}, {}, [])
check("CTCK điểm 5 do bù trừ +1/−1 -> THEO DÕI, lý do ghi điểm từng nhóm",
      _b1["hanh_dong"] == "THEO DÕI" and "bù trừ" in _b1["ly_do"][0]
      and "tăng trưởng +1" in _b1["ly_do"][0] and "hiệu quả −1" in _b1["ly_do"][0]
      and _b1["bu_tru"]["diem_nhom"] == {"tang_truong": 1, "hieu_qua": -1}, _b1)
_dc = rules.dong_cuoi({"trung_dai_han": _b1})
check("CTCK điểm 5 do bù trừ: Telegram có dòng ⚖️ cảnh báo kèm điểm thành phần",
      any(x.startswith("⚖️") and "tăng trưởng +1, hiệu quả −1" in x for x in _dc), _dc)
check("CTCK điểm 5 do bù trừ: rà soát vẫn ghi điểm dưới 6 là đang có (không giấu)",
      _b1["dieu_kien_ra_soat"][0]["da_xay_ra"], _b1["dieu_kien_ra_soat"])
# Anh chốt 11/12: điểm 5 trung tính (HCM: N/A đã loại, tăng trưởng 0, hiệu quả 0) -> THEO DÕI
_b0 = rules.trung_dai_han(_fck5({"tang_truong": 0, "hieu_qua": 0}), "Trung tính", "Cao", KTd, {}, {}, [])
check("CTCK điểm 5 trung tính (các nhóm đang chấm đều 0) -> THEO DÕI, lý do ghi điểm từng nhóm và không xác nhận nợ an toàn",
      _b0["hanh_dong"] == "THEO DÕI" and "trung tính" in _b0["ly_do"][0] and "tăng trưởng 0, hiệu quả 0" in _b0["ly_do"][0]
      and "không có nghĩa nợ vay đã được xác nhận an toàn" in _b0["ly_do"][0] and _b0["bu_tru"]["loai"] == "trung_tinh", _b0)
_b0e = rules.trung_dai_han(_fck5({}), "Trung tính", "Cao", KTd, {}, {}, [])
check("CTCK điểm 5, diem_nhom rỗng sau khi loại N/A (như HCM, VND) -> THEO DÕI",
      _b0e["hanh_dong"] == "THEO DÕI" and "trung tính" in _b0e["ly_do"][0], _b0e)
check("CTCK điểm 5 trung tính: không in dòng ⚖️ bù trừ, rà soát vẫn ghi điểm dưới 6",
      not any(x.startswith("⚖️") for x in rules.dong_cuoi({"trung_dai_han": _b0})) and _b0["dieu_kien_ra_soat"][0]["da_xay_ra"])
check("CTCK điểm 5 trung tính nhưng có cờ đỏ nặng -> CHƯA PHÙ HỢP (cờ đỏ xét trước)",
      rules.trung_dai_han(_fck5({}, nang=True), "Trung tính", "Cao", KTd, {}, {}, [])["hanh_dong"] == "CHƯA PHÙ HỢP")
check("CTCK điểm 5 trung tính nhưng có tin rủi ro nặng đã xác minh -> CHƯA PHÙ HỢP",
      rules.trung_dai_han(_fck5({}), "Trung tính", "Cao", KTd, {}, {}, ["Vi phạm pháp lý"])["hanh_dong"] == "CHƯA PHÙ HỢP")
check("Doanh nghiệp thường điểm 5 trung tính -> vẫn CHƯA PHÙ HỢP (luật chỉ cho công ty chứng khoán)",
      rules.trung_dai_han(_fck5({}, tam=False), "Trung tính", "Cao", KTd, {}, {}, [])["hanh_dong"] == "CHƯA PHÙ HỢP")
_hcm = {"diem_tam": True, "na_nganh": {"don_bay": {"so_lieu": ["nợ vay/VCSH 1.55"]}}, "co_do": [], "tieu_chi_bi_tru": []}
_shcm = rules.sua_cio("📊 HCM\n1⃣ <b>CƠ BẢN</b>\n• Cờ đỏ: x", {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, _hcm)
check("CTCK: Telegram vẫn hiện nợ vay/vốn chủ 1,55 lần kèm ngưỡng 1,5 đang N/A",
      "Nợ vay/vốn chủ:</i> 1,55 lần (ngưỡng 1,5 đang N/A)" in _shcm, _shcm)
_s_nocd = rules.sua_cio("📊 FTS\n1⃣ <b>CƠ BẢN (4/10)</b>\n2⃣ <b>VĨ MÔ</b>\n• y", {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"},
                        {"diem_tam": True, "no_vay_vcsh": 2.01, "co_do": [], "tieu_chi_bi_tru": []})
check("CTCK: AI không viết dòng Cờ đỏ -> Python chèn dưới mục 1 kèm nợ vay/vốn chủ",
      "1⃣ <b>CƠ BẢN (4/10)</b>\n• <i>Cờ đỏ nặng:</i> Không có · <i>Điểm trừ chính:</i> Không có · <i>Nợ vay/vốn chủ:</i> 2,01 lần" in _s_nocd, _s_nocd)
check("Doanh nghiệp thường: không chèn dòng Cờ đỏ khi AI không viết",
      "Cờ đỏ" not in rules.sua_cio("📊 FPT\n1⃣ <b>CƠ BẢN</b>\n• x", {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, {"co_do": []}))
check("CTCK: nợ vay/vốn chủ lấy từ số bộ chấm, cả khi dưới ngưỡng (không có tiêu chí nhóm đòn bẩy)",
      rules.dong_no_ctck({"diem_tam": True, "no_vay_vcsh": 0.82, "na_nganh": {"don_bay": {"so_lieu": []}}})
      == " · <i>Nợ vay/vốn chủ:</i> 0,82 lần (ngưỡng 1,5 đang N/A)")
check("CTCK: bộ chấm trả no_vay_vcsh", "no_vay_vcsh" in fck, fck)
check("Doanh nghiệp thường: dòng Cờ đỏ không thêm nợ vay/vốn chủ",
      "Nợ vay/vốn chủ" not in rules.sua_cio("📊 FPT\n• Cờ đỏ: x", {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, {"co_do": []}))
check("CTCK điểm 5 do bù trừ nhưng có cờ đỏ nặng -> CHƯA PHÙ HỢP (không nới)",
      rules.trung_dai_han(_fck5({"tang_truong": 1, "hieu_qua": -1}, nang=True), "Trung tính", "Cao", KTd, {}, {}, [])["hanh_dong"] == "CHƯA PHÙ HỢP")
check("CTCK điểm 5 do bù trừ nhưng có rủi ro doanh nghiệp nặng (tin) -> CHƯA PHÙ HỢP",
      rules.trung_dai_han(_fck5({"tang_truong": 1, "hieu_qua": -1}), "Trung tính", "Cao", KTd, {}, {}, ["Kiểm toán ngoại trừ"])["hanh_dong"] == "CHƯA PHÙ HỢP")
check("Doanh nghiệp thường điểm 5 do bù trừ -> vẫn CHƯA PHÙ HỢP (luật chỉ cho công ty chứng khoán)",
      rules.trung_dai_han(_fck5({"tang_truong": 1, "hieu_qua": -1}, tam=False), "Trung tính", "Cao", KTd, {}, {}, [])["hanh_dong"] == "CHƯA PHÙ HỢP")
check("CTCK điểm 4 (một nhóm −1) -> CHƯA PHÙ HỢP như cũ",
      rules.trung_dai_han(_fck5({"tang_truong": 0, "hieu_qua": -1}, diem=4), "Trung tính", "Cao", KTd, {}, {}, [])["hanh_dong"] == "CHƯA PHÙ HỢP")
os.environ["FA_CTCK_CHUYEN_TIEP"] = "0"
_fcu = cham_fa.cham(Dck, kqck)
os.environ.pop("FA_CTCK_CHUYEN_TIEP")
check("Tắt bản vá: không có diem_tam nên luật bù trừ không áp", rules.bu_tru_ctck({**_fcu, "diem_bctc": 5}) is None, _fcu)
# ---- Anh 11/12, phương án (a): cờ đỏ nặng đã xác nhận ưu tiên toàn hệ thống, bất kể điểm, mọi ngành
for _d in (4, 5, 6, 7, 8, 9):
    for _tam in (False, True):
        _fx = {**_fc(_d, nang=True), **({"diem_tam": True, "diem_nhom": {}} if _tam else {})}
        _fx["co_do_nang_ly_do"] = ["Quý gần nhất lỗ"]
        _t = rules.trung_dai_han(_fx, "Thuận lợi", "Cao", KTd, {}, {}, [])
        check(f"(a) {'CTCK' if _tam else 'DN thường'} điểm {_d} có cờ đỏ BCTC -> CHƯA PHÙ HỢP, lý do nêu cờ",
              _t["hanh_dong"] == "CHƯA PHÙ HỢP" and "Quý gần nhất lỗ" in _t["ly_do"][0], _t)
        _t = rules.trung_dai_han({**_fx, "co_do_nang": False, "co_do_nang_ly_do": []}, "Thuận lợi", "Cao", KTd, {}, {},
                                 ["Vi phạm pháp lý"])
        check(f"(a) {'CTCK' if _tam else 'DN thường'} điểm {_d} có tin cấp nặng đã xác minh -> CHƯA PHÙ HỢP",
              _t["hanh_dong"] == "CHƯA PHÙ HỢP" and "Vi phạm pháp lý" in _t["ly_do"][0], _t)
for _d, _k in ((4, "CHƯA PHÙ HỢP"), (5, "CHƯA PHÙ HỢP"), (6, "THEO DÕI"), (7, "TÍCH LŨY")):
    _t = rules.trung_dai_han(_fc(_d), "Trung tính", "Cao", KTd, {}, {}, [])
    check(f"(a) DN thường điểm {_d} không cờ -> {_k} như cũ", _t["hanh_dong"] == _k, _t)
_t = rules.trung_dai_han({**_fc(5, nang=True), "co_do_nang_ly_do": ["Vốn chủ âm"], "du_du_lieu": False,
                          "nhom_thieu": ["dòng tiền"]}, "Trung tính", "Cao", KTd, {}, {}, [])
check("(a) thiếu nhóm cốt lõi nhưng có cờ đỏ nặng đã xác nhận -> CHƯA PHÙ HỢP (không phải CHƯA ĐỦ DỮ LIỆU)",
      _t["hanh_dong"] == "CHƯA PHÙ HỢP", _t)
_t = rules.trung_dai_han({**_fc(6, nang=True), "co_do_nang_ly_do": ["Vốn chủ âm"]}, "Trung tính", "Cao", KTd, {},
                         {"bctc_valid": False}, [])
check("(a) BCTC không hợp lệ -> CHƯA ĐỦ DỮ LIỆU (cờ tính từ BCTC lỗi chưa được coi là đã xác nhận)",
      _t["hanh_dong"] == "CHƯA ĐỦ DỮ LIỆU", _t)
# AI bỏ sót cờ nhưng code xác định có cờ: Python chèn dòng cờ đỏ, mọi ngành
_fa_cd = {"co_do": ["Quý gần nhất lỗ"], "tieu_chi_bi_tru": []}
for _txt, _mo in (("📊 FPT\n1⃣ <b>CƠ BẢN (6/10)</b>\n• x\n2⃣ <b>VĨ MÔ</b>\n• y", "có mục 1"),
                  ("📊 FPT\n🏛 <b>TRUNG-DÀI HẠN</b>\n━━━\n2⃣ <b>VĨ MÔ</b>\n• y", "AI bỏ cả mục 1")):
    _s = rules.sua_cio(_txt, {"hanh_dong": "QUAN SÁT", "ty_trong": "0%"}, _fa_cd)
    check(f"AI không viết cờ đỏ ({_mo}), code có cờ -> Python chèn dòng cờ đỏ trước mục 2",
          "Cờ đỏ nặng:</i> Quý gần nhất lỗ" in _s and _s.index("Cờ đỏ nặng") < _s.index("2⃣"), _s)
_s = rules.sua_cio("📊 FPT\n1⃣ <b>CƠ BẢN</b>\n• x", {"hanh_dong": "QUAN SÁT", "ty_trong": "0%",
                   "vi_mo_kiem_tra": {"rui_ro_dn_nang": ["Vi phạm pháp lý"]}}, {"co_do": []})
check("AI không viết cờ đỏ, tin cấp nặng đã xác minh -> Python chèn dòng cờ đỏ có tin",
      "tin Vi phạm pháp lý đã xác minh văn bản gốc" in _s, _s)
print("XONG," if not fails else f"{fails} LỖI,", "đã test v4.1")
sys.exit(1 if fails else 0)
