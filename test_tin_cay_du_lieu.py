"""Kiểm tra offline module đo độ đầy đủ dữ liệu, Data Confidence ĐỀ XUẤT (shadow, chưa nối vào bot).
python test_tin_cay_du_lieu.py"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fin_metrics as fm  # noqa: E402
import tin_cay_du_lieu as tc  # noqa: E402
from agents import cham_fa, kiem_soat  # noqa: E402
from dau_hieu.du_lieu import BoSo, lui  # noqa: E402

fails = 0


def check(name, cond, info=""):
    global fails
    print(("OK  " if cond else "LỖI ") + name, "" if cond else info)
    fails += not cond


# ---- kỳ kỳ vọng: quý gần nhất đã qua cuối quý + 45 ngày
check("11/12/2026 -> kỳ kỳ vọng 2026Q3", tc.ky_ky_vong(date(2026, 12, 11)) == "2026Q3")
check("10/11/2026 -> vẫn 2026Q2 (Q3 chưa qua 45 ngày)", tc.ky_ky_vong(date(2026, 11, 10)) == "2026Q2")
check("15/11/2026 -> 2026Q3", tc.ky_ky_vong(date(2026, 11, 15)) == "2026Q3")
check("20/2/2027 -> 2026Q4", tc.ky_ky_vong(date(2027, 2, 20)) == "2026Q4")
check("trễ quý", tc.tre_quy("2026Q1", "2026Q3") == 2 and tc.tre_quy("2026Q3", "2026Q3") == 0
      and tc.tre_quy(None, "2026Q3") is None)


def hist(n=24):
    out, y, q = [], 2026, 3
    for i in range(n):
        f = 1.04 ** -i
        out.append({"p": f"{y}Q{q}", "k": y * 10 + q, "rev": 1000 * f, "npat": 100 * f, "gp": 300 * f,
                    "cfo": 110 * f, "debt": 300.0, "equity": 1000.0})
        q -= 1
        if q == 0:
            y, q = y - 1, 4
    return out


def contract(H, icb="Công nghệ Thông tin", sector="non_bank", ratios=None, so_quy_hop_le=None):
    cs = fm.tong_hop(H, sector == "bank")
    return {"exchange": "HOSE", "name": "ABC", "sector_type": sector, "icb": {"level1": icb},
            "price": {"date": "2026-12-10"},
            "fa": {"quarters": [{"q": h["p"], "revenue": h["rev"], "net_profit": h["npat"], "equity": 1000}
                                for h in H[:8]], "so_quy": min(len(H), 20), "lien_tiep": fm.lien_tiep(H),
                   "so_quy_hop_le": so_quy_hop_le if so_quy_hop_le is not None else min(len(H), 20),
                   "loai_so": "rieng_quy", "chi_so": cs, "ratios": ratios or {"roe": 18, "pe": 10, "pb": 1.5}},
            "valuation": {"pe_5y_avg": 14, "pe_5y_n": 20, "pb_5y_avg": 2.0, "pb_5y_n": 20},
            "ta": {"date": "2026-12-10", "close": 50, "ema9": 49, "wma45": 47, "rsi14": 60, "support": [48],
                   "low_60d": 45, "khoi_luong_dieu_chinh": "chua_dieu_chinh", "vsa_volume_unreliable": False}}


KY = [lui("2026Q3", i) for i in range(19, -1, -1)]


def bo_so(fields_fn):
    """BoSo giả 20 quý; fields_fn(ky) -> {section: {trường: số}}."""
    raw = {s: {"quarters": [], "years": []} for s in ("BALANCE_SHEET", "INCOME_STATEMENT", "CASH_FLOW", "NOTE")}
    for k in KY:
        vals = fields_fn(k)
        for s in raw:
            raw[s]["quarters"].append({"yearReport": int(k[:4]), "lengthReport": int(k[-1]), **vals.get(s, {})})
    raw["METRICS"] = {}
    return BoSo({"symbol": "GIA", "data_version": "t", "fetched_at": "2026-12-11", "periods": [], "raw": raw})


HOM_NAY = "2026-12-11"
H = hist()

# ---- doanh nghiệp thường đủ dữ liệu -> Cao
D = contract(H)
kq = kiem_soat.kiem_tra(D, HOM_NAY)
bs = bo_so(lambda k: {"BALANCE_SHEET": {"bsa16": 5, "bsa9": 3}, "CASH_FLOW": {"cfa18": 2},
                      "NOTE": {"noc65": 1, "noc93": 1}})
dg = tc.danh_gia(D, kq, cham_fa.cham(D, kq), bs, HOM_NAY)
check("thường đủ dữ liệu -> nhóm thuong, mức Cao", dg["nhom_do"] == "thuong" and dg["muc"] == "Cao", dg["ly_do"])
check("số thô: đếm đủ 8/20 quý", dg["truong"]["ton_kho"]["co_8q"] == 8 and dg["truong"]["ton_kho"]["co_20q"] == 20,
      dg["truong"]["ton_kho"])

# ---- thiếu thuyết minh nợ quý gần nhất -> chỉ thiếu bậc B -> Trung bình
bs2 = bo_so(lambda k: {"BALANCE_SHEET": {"bsa16": 5, "bsa9": 3}, "CASH_FLOW": {"cfa18": 2},
                       "NOTE": {} if k == "2026Q3" else {"noc65": 1}})
dg2 = tc.danh_gia(D, kq, None, bs2, HOM_NAY)
check("thiếu thuyết minh quý gần nhất -> MISSING, mức Trung bình",
      dg2["truong"]["thuyet_minh_no_vay"]["trang_thai"] == "MISSING" and dg2["muc"] == "Trung bình", dg2["ly_do"])
check("thiếu không phải số 0: trường có giá trị 0 -> ZERO",
      tc.danh_gia(D, kq, None, bo_so(lambda k: {"BALANCE_SHEET": {"bsa16": 0, "bsa9": 3}, "CASH_FLOW": {"cfa18": 2},
                                                "NOTE": {"noc65": 1}}), HOM_NAY)["truong"]["ton_kho"]["trang_thai"]
      == "ZERO")

# ---- không lấy được số thô -> trường bậc B thiếu, không bịa
dg3 = tc.danh_gia(D, kq, None, None, HOM_NAY)
check("không có số thô -> các trường thô MISSING, mức Trung bình",
      dg3["truong"]["ton_kho"]["trang_thai"] == "MISSING" and dg3["muc"] == "Trung bình", dg3["ly_do"])

# ---- BCTC trễ 2 quý -> STALE, mức Thấp
H_cu = hist()[2:]
Dc = contract(H_cu)
dgc = tc.danh_gia(Dc, kiem_soat.kiem_tra(Dc, HOM_NAY), None, bs, HOM_NAY)
check("BCTC 2026Q1 khi kỳ vọng 2026Q3 -> bctc_ky STALE, mức Thấp",
      dgc["truong"]["bctc_ky"]["trang_thai"] == "STALE" and dgc["truong"]["bctc_ky"]["tre_quy"] == 2
      and dgc["muc"] == "Thấp", dgc["truong"]["bctc_ky"])

# ---- 6 quý -> thiếu TTM -> Thấp
D6 = contract(H[:6])
dg6 = tc.danh_gia(D6, kiem_soat.kiem_tra(D6, HOM_NAY), None, bs, HOM_NAY)
check("6 quý -> so_quy_ttm MISSING, mức Thấp", "so_quy_ttm" in dg6["thieu_a"] and dg6["muc"] == "Thấp", dg6["ly_do"])

# ---- 3 quý -> Agent 0 Không đạt -> Không đủ
D3 = contract(H[:3])
dg3q = tc.danh_gia(D3, kiem_soat.kiem_tra(D3, HOM_NAY), None, None, HOM_NAY)
check("3 quý -> Agent 0 Không đạt -> mức Không đủ", dg3q["muc"] == "Không đủ", dg3q["ly_do"])

# ---- ngân hàng: CAR là MỘT chỉ tiêu bậc B gộp hai nguồn (Anh chốt 12-12)
Hb = hist()
for i, h in enumerate(Hb):
    h["provision"] = -50.0
RB = {"roe": 18, "pb": 1.5, "npl_pct": 1.2, "llr_pct": 150, "nim_pct": 3.5, "casa_pct": 30}


def bs_nh(car_tm):
    note = {"nob40": 1, "nob41": 1, "nob42": 1, "nob43": 1, "nob44": 1, "nob66": 3}
    if car_tm is not None:
        note["nob151"] = car_tm
    return bo_so(lambda k: {"NOTE": note, "BALANCE_SHEET": {"bsb104": 10, "bsb113": 12},
                            "INCOME_STATEMENT": {"isb25": 2, "isb26": -1}})


def dg_nh(car_cs, car_tm, cir=None):
    r = dict(RB, **({"car_pct": car_cs} if car_cs is not None else {}), **({"cir_pct": cir} if cir is not None else {}))
    Db_ = contract(Hb, icb="Ngân hàng", sector="bank", ratios=r)
    return tc.danh_gia(Db_, kiem_soat.kiem_tra(Db_, HOM_NAY), None, bs_nh(car_tm), HOM_NAY)


dgb = dg_nh(None, 12)
car = dgb["truong"]["car"]
check("ngân hàng: chỉ thuyết minh có CAR -> car VALID, nguồn thuyết minh, không cảnh báo",
      dgb["nhom_do"] == "ngan_hang" and car["trang_thai"] == "VALID" and car["nguon_hop_le"] == ["thuyet_minh"]
      and car["gia_tri"] == 12 and not dgb["canh_bao"] and dgb["an_toan_von"]["trang_thai"] == "co_so_lieu", car)
check("ngân hàng: CAR là một trường duy nhất, bậc B (không còn car_thuyet_minh)",
      car["bac"] == "B" and "car_thuyet_minh" not in dgb["truong"]
      and sum(1 for k in dgb["truong"] if "car" in k) == 1, sorted(dgb["truong"]))
check("ngân hàng: thiếu cir_pct -> ghi thiếu bậc B", "cir" in dgb["thieu_b"], dgb["thieu_b"])

dgm = dg_nh(None, None)
check("ngân hàng: cả hai nguồn không có CAR -> car MISSING, ghi một lần, mức Trung bình (không xuống Thấp)",
      dgm["truong"]["car"]["trang_thai"] == "MISSING" and dgm["thieu_b"].count("car") == 1
      and "car" not in dgm["thieu_a"] and dgm["muc"] == "Trung bình", (dgm["muc"], dgm["thieu_a"], dgm["thieu_b"]))
check("ngân hàng: thiếu CAR không tự hạ trần xuống THEO DÕI", dgm["tran_de_xuat"] is None, dgm["tran_de_xuat"])
check("ngân hàng: thiếu CAR -> cảnh báo an toàn vốn đúng câu chữ, cấm suy diễn tốt",
      dgm["canh_bao"] == [tc.CANH_BAO_THIEU_CAR] and dgm["an_toan_von"]["trang_thai"] == "chua_xac_minh"
      and dgm["an_toan_von"]["duoc_suy_dien_tot"] is False
      and tc.CANH_BAO_THIEU_CAR.startswith("Chưa xác minh được hệ số an toàn vốn CAR"), dgm["an_toan_von"])

dgb0 = dg_nh(None, 0)
check("ngân hàng: thuyết minh CAR = 0, chỉ số không có -> INVALID, vẫn cảnh báo, không tính là có dữ liệu",
      dgb0["truong"]["car"]["trang_thai"] == "INVALID" and "car" in dgb0["thieu_b"]
      and dgb0["canh_bao"] == [tc.CANH_BAO_THIEU_CAR] and dgb0["muc"] == "Trung bình", dgb0["truong"]["car"])
dgz = dg_nh(0, None)
check("ngân hàng: chỉ số CAR = 0 -> INVALID", dgz["truong"]["car"]["trang_thai"] == "INVALID", dgz["truong"]["car"])
dgh = dg_nh(11.5, 0)
check("ngân hàng: chỉ số có CAR 11,5, thuyết minh 0 -> VALID từ chỉ số VCI, ghi rõ nguồn",
      dgh["truong"]["car"]["trang_thai"] == "VALID" and dgh["truong"]["car"]["nguon_hop_le"] == ["chi_so_vci"]
      and dgh["truong"]["car"]["trang_thai_nguon"] == {"chi_so_vci": "VALID", "thuyet_minh": "INVALID"},
      dgh["truong"]["car"])
dgf = dg_nh(11.5, 12, cir=31.5)
check("ngân hàng: đủ CAR và CIR -> Cao, không cảnh báo", dgf["muc"] == "Cao" and not dgf["canh_bao"],
      (dgf["muc"], dgf["thieu_a"], dgf["thieu_b"]))
dgc2 = dg_nh(None, None, cir=31.5)
check("ngân hàng: chỉ thiếu CAR -> Trung bình, lý do chỉ có car",
      dgc2["muc"] == "Trung bình" and dgc2["thieu_b"] == ["car"], dgc2["ly_do"])
check("ngoài ngân hàng: không có trường CAR, không có cảnh báo an toàn vốn",
      "car" not in dg["truong"] and dg["canh_bao"] == [] and dg["an_toan_von"] is None)

# ---- CTCK, BĐS: nhóm theo đúng cách pipeline xếp
Ds = contract(H, icb="Tài chính", ratios={"roe": 12, "pb": 1.4})
Ds["icb"] = {"level1": "Tài chính", "level2": "Dịch vụ tài chính"}
check("CTCK nhận theo ICB 'Dịch vụ tài chính'", tc.nhom_do(Ds) == "ctck")
Dbds = contract(H, icb="Bất động sản")
check("BĐS nhận theo ICB", tc.nhom_do(Dbds) == "bds")
bsd = bo_so(lambda k: {"NOTE": {"noc65": 2, "noc19": 5, "noc24": 1, "noc66": 1, "noc67": 1, "noc96": 0},
                       "BALANCE_SHEET": {"bsa58": 2, "bsa170": 1, "bsa167": 1}, "CASH_FLOW": {"cfa18": 1}})
dgd = tc.danh_gia(Dbds, kiem_soat.kiem_tra(Dbds, HOM_NAY), None, bsd, HOM_NAY)
check("BĐS: trái phiếu bằng 0 -> ZERO (số thật, không hạ mức), các trường trọng yếu VALID",
      dgd["truong"]["trai_phieu"]["trang_thai"] == "ZERO"
      and all(dgd["truong"][k]["trang_thai"] == "VALID" for k in ("ton_kho_bds", "nguoi_mua_tra_truoc", "no_den_han")),
      dgd["truong"])

check("BĐS: số 0 thật không hạ mức", dgd["muc"] == "Cao", dgd["ly_do"])
bsk = bo_so(lambda k: {"BALANCE_SHEET": {"bsa16": 5, "bsa9": 3, "bsa56": 0, "bsa71": 0}, "CASH_FLOW": {"cfa18": 2},
                       "NOTE": {}})
dgk = tc.danh_gia(D, kq, None, bsk, HOM_NAY)
check("không có nợ vay trên bảng cân đối -> thuyết minh nợ ZERO, không phải thiếu",
      dgk["truong"]["thuyet_minh_no_vay"]["trang_thai"] == "ZERO" and dgk["muc"] == "Cao", dgk["truong"]["thuyet_minh_no_vay"])

Dl = contract(H, ratios={"roe": -5, "pe": -8, "pb": 1.0})
dgl = tc.danh_gia(Dl, kiem_soat.kiem_tra(Dl, HOM_NAY), None, bs, HOM_NAY)
check("P/E âm, đủ 20 quý lịch sử -> định giá KHONG_AP_DUNG, không hạ mức",
      dgl["truong"]["dinh_gia"]["trang_thai"] == "KHONG_AP_DUNG" and "dinh_gia" not in dgl["thieu_a"], dgl["truong"]["dinh_gia"])
Dv = contract(H); Dv["valuation"]["pe_5y_n"] = 4
dgv = tc.danh_gia(Dv, kiem_soat.kiem_tra(Dv, HOM_NAY), None, bs, HOM_NAY)
check("chỉ 4 quý P/E lịch sử -> định giá MISSING", dgv["truong"]["dinh_gia"]["trang_thai"] == "MISSING")

Hn = hist()
for h in Hn[4:8]:
    h["npat"] = -50.0
Dn = contract(Hn)
dgn = tc.danh_gia(Dn, kiem_soat.kiem_tra(Dn, HOM_NAY), None, bs, HOM_NAY)
check("LNST 4 quý trước âm -> tăng trưởng TTM KHONG_AP_DUNG, không tính là thiếu",
      dgn["truong"]["tang_truong_ttm"]["trang_thai"] == "KHONG_AP_DUNG", dgn["truong"]["tang_truong_ttm"])

# ---- module không được nối vào bot, webapp, sổ khuyến nghị
here = os.path.dirname(os.path.abspath(__file__))
dung = [f for f in ("bot.py", "web.py", "api.py", "so_khuyen_nghi.py", "agents/rules.py", "agents/cham_fa.py",
                    "agents/kiem_soat.py") if "tin_cay_du_lieu" in open(os.path.join(here, f), encoding="utf-8").read()]
check("shadow: chưa nối vào bot/webapp/sổ khuyến nghị", not dung, dung)

print(f"\n{'TẤT CẢ ĐẠT' if not fails else f'{fails} LỖI'}")
sys.exit(1 if fails else 0)
