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
TIN = [{"ngay": "2026-12-05", "nguon": "CafeF", "tieu_de": "t", "url": "https://cafef.vn/a"}] * 2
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
            "tin_dn": [{"ngay": "2026-12-01", "loai": "Kiểm toán ngoại trừ", "tieu_de": "x"}]})
check("tin kiểm toán ngoại trừ: ngắn hạn tối đa QUAN SÁT, dài hạn THEO DÕI",
      q["ngan_han"]["hanh_dong"] == "QUAN SÁT" and q["trung_dai_han"]["hanh_dong"] == "THEO DÕI", q)
q = qd(mac={"tac_dong": "Thuận lợi", "tin_chinh": []})
check("thiếu tin: độ tin cậy Thấp", q["vi_mo_kiem_tra"]["do_tin_cay"] == "Thấp", q["vi_mo_kiem_tra"])
Hdown = hist(g=0.95)  # LNST giảm đều
q = qd(H=Hdown)
dk = [x for x in q["trung_dai_han"]["dieu_kien_thoat"] if x["dieu_kien"].startswith("LNST 4 quý giảm")]
check("LNST TTM giảm 2 kỳ liền -> điều kiện thoát đã xảy ra, dài hạn không TÍCH LŨY",
      dk and dk[0]["da_xay_ra"] and q["trung_dai_han"]["hanh_dong"] != "TÍCH LŨY", q["trung_dai_han"])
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
check("AI chọn phương án bị loại -> không có entry (không để AI tự tạo giá)", t["entry"] is None and t["vung_cho"] == 99.5, t)
t = agents.gop_ta({"phuong_an": "A2", "vsa": "Tích lũy", "tin_hieu": "x", "entry": [1, 2]}, code)
check("AI chọn A2 -> giá lấy từ Python, bỏ giá AI tự viết", t["entry"] == [99.0, 100.48] and t["xu_huong"] == "Tăng", t)
t = agents.gop_ta({"loi": "timeout"}, code)
check("AI lỗi -> Python dùng phương án R:R cao nhất", t["phuong_an"] == "A2" and "tin_hieu" in t, t)
check("xu hướng Giảm -> không lập phương án", ta_engine.phuong_an({**KT, "close": 95, "ema9": 96}) == [])

print("XONG," if not fails else f"{fails} LỖI,", "đã test v4.1")
sys.exit(1 if fails else 0)
