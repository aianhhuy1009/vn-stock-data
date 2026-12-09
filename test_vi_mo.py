"""Test số vĩ mô chính thức (offline, mẫu thật tải 09/12/2026 trong vi_mo/mau/).
8 bài kiểm bắt buộc Anh duyệt 09/12/2026 (đánh số B1-B8) + kiểm đọc đúng số công bố.
Chạy: python test_vi_mo.py"""
from __future__ import annotations

import copy
import datetime as dt
import io
import json
import os
import sys
import zipfile
from pathlib import Path

os.environ["VI_MO"] = "off"
ROOT = Path(__file__).resolve().parent
import vi_mo  # noqa: E402
from vi_mo import kho, kiem_cu, lai_suat, nguon_nhnn, nguon_nso  # noqa: E402
from vi_mo import mo_hinh as M  # noqa: E402

MAU = Path(__file__).resolve().parent / "vi_mo" / "mau"
VN = M.VN
fails = []


def check(name, ok, detail=""):
    print(("OK  " if ok else "FAIL") + " " + name + ("" if ok else f" -> {detail}"))
    if not ok:
        fails.append(name)


def t(s):  # giờ VN
    return dt.datetime.fromisoformat(s).replace(tzinfo=VN)


HTML_TG = (MAU / "ty_gia_doan.html").read_text(encoding="utf-8")
XLSX = (MAU / "cpi_2026_11.xlsx").read_bytes()
BAI = nguon_nso.tim_bai(json.loads((MAU / "wp_cpi.json").read_text(encoding="utf-8")))[0]
BAI["xlsx"] = nguon_nso.link_excel((MAU / "bai_cpi_links.html").read_text(encoding="utf-8"))
CPI = nguon_nso.doc_cpi(XLSX, BAI, t("2026-12-09T08:00"))
TG = nguon_nhnn.doc_ty_gia(HTML_TG, t("2026-12-09T08:00"))
_g = lambda ds, ma: next((o for o in ds if o["indicator"] == ma), None)  # noqa: E731


def fake_get(routes: dict):
    def get(url, timeout=None):
        for k, v in routes.items():
            if k in url:
                if isinstance(v, Exception):
                    raise v
                return v
        raise OSError("không có route " + url)
    return get


# ---------------------------------------------------------------- B1 tỷ giá tải thành công, lưu đúng ngày áp dụng
check("B1 tỷ giá trung tâm đọc đúng 25.694 đồng/USD", TG["value"] == 25694.0 and TG["status"] == M.AVAILABLE, TG)
check("B1 lưu riêng ngày áp dụng, ngày công bố, ngày tải, số văn bản",
      TG["effective_date"] == "2026-12-09" and TG["published_at"] == "2026-12-09"
      and TG["retrieved_at"].startswith("2026-12-09T08:00") and TG["document_number"] == "508/TB-NHNN", TG)
check("B1 đủ 10 trường cơ bản", all(k in TG for k in M.TRUONG), [k for k in M.TRUONG if k not in TG])
# ngày áp dụng khác ngày ban hành: phải giữ riêng
h2 = HTML_TG.replace("áp dụng cho ngày 09/12/2026", "áp dụng cho ngày 10/12/2026")
o2 = nguon_nhnn.doc_ty_gia(h2)
check("B1 ngày áp dụng khác ngày công bố được giữ riêng", o2["effective_date"] == "2026-12-10" and o2["published_at"] == "2026-12-09", o2)
bad = nguon_nhnn.doc_ty_gia("<html>trang bảo trì</html>")
check("B1 trang lạ -> INVALID, không có số", bad["status"] == M.INVALID and bad["value"] is None, bad)
down = nguon_nhnn.lay_ty_gia(fake_get({"sbv.gov.vn": OSError("timed out")}))
check("B1 không vào được NHNN -> SOURCE_UNAVAILABLE", down["status"] == M.SOURCE_UNAVAILABLE and down["value"] is None, down)

# ---------------------------------------------------------------- B2 cuối tuần, ngày nghỉ không báo lỗi
fri = {**TG, "effective_date": "2026-12-04", "reference_period": "2026-12-04", "published_at": "2026-12-04"}  # thứ Sáu
o = kiem_cu.danh_gia_ty_gia(fri, t("2026-12-07T07:30"), set())  # sáng thứ Hai, NHNN chưa công bố
check("B2 thứ Sáu -> sáng thứ Hai: không báo số cũ", o["status"] == M.AVAILABLE, o)
o = kiem_cu.danh_gia_ty_gia({**fri, "effective_date": "2026-04-29"}, t("2026-05-04T08:00"), kiem_cu.ngay_nghi())
check("B2 nghỉ 30/4, 1/5 và cuối tuần: 29/4 -> 04/5 vẫn còn mới", o["status"] == M.AVAILABLE, o)
o = kiem_cu.danh_gia_ty_gia({**fri, "effective_date": "2027-02-05"}, t("2027-02-15T08:00"),
                            {dt.date(2027, 2, d) for d in (8, 9, 10, 11, 12)})
check("B2 nghỉ Tết điền trong cấu hình: không báo số cũ", o["status"] == M.AVAILABLE, o)
NGHI_THAT = kiem_cu.ngay_nghi()
o = kiem_cu.danh_gia_ty_gia({**fri, "effective_date": "2027-02-03"}, t("2027-02-11T09:00"), NGHI_THAT)
check("B2 lịch Tết 2027 chính thức (11483/TB-BNV): 03/02 -> 11/02 không báo số cũ", o["status"] == M.AVAILABLE, o)
o = kiem_cu.danh_gia_ty_gia({**fri, "effective_date": "2027-02-03"}, t("2027-02-11T09:00"), set())
check("B2 đối chứng: thiếu lịch Tết thì cảnh báo bật (chứng minh lịch có tác dụng)", o["status"] == M.STALE, o)
check("B2 lịch nghỉ: ngày Văn hóa 24/11/2026 và Quốc khánh 03/09/2027 có trong lịch",
      dt.date(2026, 11, 24) in NGHI_THAT and dt.date(2027, 9, 3) in NGHI_THAT)
_cfg = json.loads((ROOT / "config" / "ngay_nghi_vn.json").read_text(encoding="utf-8"))["ngay_nghi"]
check("B2 lịch nghỉ: mỗi năm có số văn bản và đường dẫn nguồn",
      all(v.get("nguon") and all(n.get("van_ban") and n.get("url", "").startswith("https://") for n in v["nguon"])
          for v in _cfg.values()), _cfg.keys())
check("B2 nhắc cập nhật lịch: tháng 10/2027 chưa có 2028 -> nhắc", kiem_cu.nam_chua_co_lich(t("2027-10-05T09:00")) == 2028)
check("B2 nhắc cập nhật lịch: tháng 12/2026 đã có 2027 -> không nhắc", kiem_cu.nam_chua_co_lich(t("2026-12-09T09:00")) is None)

# ---------------------------------------------------------------- B3 quá 3 ngày làm việc -> cảnh báo
o = kiem_cu.danh_gia_ty_gia(fri, t("2026-12-10T09:00"), set())  # T2, T3, T4, T5 = 4 ngày làm việc
check("B3 quá 3 ngày làm việc -> STALE kèm lý do", o["status"] == M.STALE and "ngày làm việc" in o["ghi_chu"], o)
check("B3 số cũ vẫn giữ giá trị và ngày áp dụng", o["value"] == 25694.0 and o["effective_date"] == "2026-12-04", o)
o = kiem_cu.danh_gia_ty_gia(fri, t("2026-12-09T09:00"), set())
check("B3 đúng 3 ngày làm việc: chưa cảnh báo", o["status"] == M.AVAILABLE, o)
line = vi_mo.dong_telegram([kiem_cu.danh_gia_ty_gia(fri, t("2026-12-10T09:00"), set())])
check("B3 dòng Telegram ghi (số cũ)", "(số cũ)" in line, line)

# ---------------------------------------------------------------- B4 CPI đủ chỉ tiêu và 11 nhóm
cy = {o["indicator"]: o for o in CPI}
can = {"cpi_mom": -1.41, "cpi_yoy": 3.14, "cpi_vs_dec": 2.94, "cpi_ytd_avg": 4.44, "core_inflation_ytd_avg": 4.19}
check("B4 CPI 11/2026 khớp số Cục Thống kê công bố (-1,41; +3,14; +2,94; +4,44; lạm phát cơ bản +4,19)",
      all(cy.get(k, {}).get("value") == v for k, v in can.items()), {k: cy.get(k, {}).get("value") for k in can})
nhom = {o["indicator"][:7] for o in CPI if o["indicator"].startswith("cpi_g")}
check("B4 đủ 11 nhóm hàng", len(nhom) == 11, sorted(nhom))
check("B4 mỗi nhóm có so với tháng trước, cùng kỳ, tháng 12, bình quân",
      all(f"{g}_{k}" in cy for g in nhom for k in ("mom", "yoy", "vs_dec", "ytd_avg")))
check("B4 tách kỳ thống kê và ngày công bố; lưu năm gốc 2024",
      cy["cpi_yoy"]["reference_period"] == "2026-11" and cy["cpi_yoy"]["published_at"] == "2026-12-03T09:00:43"
      and cy["cpi_yoy"]["base_period"] == "2024", cy["cpi_yoy"])
check("B4 không có quan sát lỗi", not [o for o in CPI if o["status"] != M.AVAILABLE], [o for o in CPI if o["status"] != M.AVAILABLE])


def xlsx_sua(b: bytes, cu: str, moi: str) -> bytes:
    zi = zipfile.ZipFile(io.BytesIO(b))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
        for n in zi.namelist():
            d = zi.read(n)
            if n in ("xl/sharedStrings.xml", "xl/workbook.xml"):
                d = d.replace(cu.encode(), moi.encode())
            zo.writestr(n, d)
    return out.getvalue()


hong = nguon_nso.doc_cpi(xlsx_sua(XLSX, "Cả nước", "Sheet khác"), BAI)
check("B4 file đổi cấu trúc -> INVALID, không bịa số", hong and hong[0]["status"] == M.INVALID and hong[0]["value"] is None, hong[:1])

# ---------------------------------------------------------------- B5 CPI điều chỉnh: giữ cả bản cũ và mới
ls = kho.ghi_them([], CPI)
check("B5 lần đầu ghi đủ, phiên bản 1", len(ls) == len(CPI) and {o["revision_version"] for o in ls} == {1})
check("B5 chạy lại cùng số: không ghi thêm dòng", kho.ghi_them(ls, CPI) == [])
sua = copy.deepcopy(CPI)
for o in sua:
    if o["indicator"] == "cpi_yoy":
        o.update(value=3.21, published_at="2027-01-06T09:00:00", retrieved_at="2027-01-06T10:00:00+07:00")
moi = kho.ghi_them(ls, [o for o in sua if o["indicator"] == "cpi_yoy"])
ls2 = ls + moi
pb = kho.cac_phien_ban(ls2, "cpi_yoy", "2026-11")
check("B5 bản điều chỉnh thêm dòng mới, bản cũ giữ nguyên",
      len(moi) == 1 and [p["value"] for p in pb] == [3.14, 3.21] and [p["revision_version"] for p in pb] == [1, 2]
      and moi[0]["thay_the_gia_tri"] == 3.14, pb)
check("B5 tra tại 15/12/2026 ra bản cũ 3,14 (chưa có điều chỉnh)",
      kho.tai_thoi_diem(ls2, "cpi_yoy", "2026-12-15")["value"] == 3.14)
check("B5 tra tại 10/01/2027 ra bản điều chỉnh 3,21", kho.tai_thoi_diem(ls2, "cpi_yoy", "2027-01-10")["value"] == 3.21)
p = Path("/tmp/test_vi_mo_lich_su.jsonl")
p.unlink(missing_ok=True)
kho.noi_file(p, ls)
kho.noi_file(p, moi)
check("B5 file lịch sử chỉ nối thêm, đọc lại đủ dòng", len(kho.doc_file(p)) == len(ls) + 1)

# ---------------------------------------------------------------- B6 không dùng CPI chưa công bố
cpi10 = [{**o, "reference_period": "2026-10", "published_at": "2026-11-04T09:00:00",
          "value": {"cpi_yoy": 3.05}.get(o["indicator"], o["value"])} for o in CPI]
lich = kho.ghi_them([], cpi10 + CPI)
o30 = kho.tai_thoi_diem(lich, "cpi_yoy", "2026-11-30T15:00:00")
check("B6 báo cáo ngày 30/11 dùng CPI tháng 10, không dùng tháng 11 (công bố 03/12)",
      o30["reference_period"] == "2026-10" and o30["value"] == 3.05, o30)
o03 = kho.tai_thoi_diem(lich, "cpi_yoy", "2026-12-03T08:00:00")
check("B6 sáng 03/12 trước giờ đăng (9h) vẫn là tháng 10", o03["reference_period"] == "2026-10", o03)
check("B6 sau 9h ngày 03/12 là tháng 11", kho.tai_thoi_diem(lich, "cpi_yoy", "2026-12-03T10:00:00")["reference_period"] == "2026-11")
ds = vi_mo.danh_gia([TG], CPI, t("2026-11-30T15:00"))
check("B6 bảng hiện tại tại 30/11 bỏ số CPI công bố sau đó", not [o for o in ds if o["indicator"] == "cpi_yoy" and o.get("value") is not None])
# ngưỡng ngày 10
ds, chua = kiem_cu.danh_gia_cpi(cpi10, t("2026-12-02T08:00"))
check("B6 ngày 02/12 chưa có CPI tháng 11: số tháng 10 vẫn AVAILABLE, tháng 11 NOT_PUBLISHED",
      _g(ds, "cpi_yoy")["status"] == M.AVAILABLE and chua and chua["status"] == M.NOT_PUBLISHED and chua["reference_period"] == "2026-11", chua)
ds, chua = kiem_cu.danh_gia_cpi(cpi10, t("2026-12-11T08:00"))
check("B6 qua ngày 10 vẫn chưa có tháng 11 -> STALE", _g(ds, "cpi_yoy")["status"] == M.STALE and chua is None, _g(ds, "cpi_yoy"))

# ---------------------------------------------------------------- B7 lãi suất điều hành đổi: số cũ vẫn tra được
cfg = lai_suat.doc()
check("B7 file cấu hình hiện tại hợp lệ", lai_suat.kiem_cau_hinh(cfg) == [], lai_suat.kiem_cau_hinh(cfg))
now_ls = {o["indicator"]: o for o in lai_suat.tai_ngay("2026-12-09", cfg)}
check("B7 ba mã riêng: tái cấp vốn 4,5; tái chiết khấu 3,0; qua đêm 5,0 theo 1123/QĐ-NHNN từ 19/06/2023",
      (now_ls["refinancing_rate"]["value"], now_ls["rediscount_rate"]["value"], now_ls["overnight_lending_rate"]["value"]) == (4.5, 3.0, 5.0)
      and now_ls["refinancing_rate"]["document_number"] == "1123/QĐ-NHNN" and now_ls["refinancing_rate"]["effective_date"] == "2023-06-19",
      now_ls)
gia = copy.deepcopy(cfg)
gia["quyet_dinh"].append({"document_number": "9999/QĐ-NHNN (giả lập)", "ngay_ky": "2027-03-01", "effective_date": "2027-03-03",
                          "thay_the": "1123/QĐ-NHNN", "muc": {"refinancing_rate": 4.0},
                          "nguon": [{"loai": "OFFICIAL_GOVERNMENT_CONFIRMATION", "ten": "giả lập", "url": "https://vi-du.invalid/qd"}]})
gia["ra_soat"].append({"ngay": "2027-03-02", "ket_qua": "có quyết định mới (giả lập)"})
a = {o["indicator"]: o for o in lai_suat.tai_ngay("2027-03-02", gia)}
b = {o["indicator"]: o for o in lai_suat.tai_ngay("2027-03-03", gia)}
check("B7 trước ngày hiệu lực dùng mức cũ 4,5", a["refinancing_rate"]["value"] == 4.5 and a["refinancing_rate"]["document_number"] == "1123/QĐ-NHNN")
check("B7 từ ngày hiệu lực dùng mức mới 4,0; mã không đổi giữ mức cũ",
      b["refinancing_rate"]["value"] == 4.0 and b["rediscount_rate"]["value"] == 3.0, (b["refinancing_rate"], b["rediscount_rate"]))
check("B7 quyết định cũ vẫn còn nguyên trong cấu hình", gia["quyet_dinh"][0] == cfg["quyet_dinh"][0])
thieu = copy.deepcopy(gia)
thieu["quyet_dinh"][1]["nguon"] = [{"loai": "REFERENCE_TEXT", "ten": "trang luật", "url": "https://vi-du.invalid/ban-dang-lai"}]
check("B7 chỉ có bản đăng lại, không có nguồn chính thức -> INVALID, không dùng số", all(o["status"] == M.INVALID and o["value"] is None
                                                               for o in lai_suat.tai_ngay("2027-03-05", thieu)))
check("B7 trước quyết định đầu tiên -> NOT_AVAILABLE", lai_suat.tai_ngay("2023-01-01", cfg)[0]["status"] == M.NOT_AVAILABLE)
r = now_ls["refinancing_rate"]
check("B7 nguồn = Cổng Thông tin điện tử Chính phủ, trạng thái OFFICIAL_GOVERNMENT_CONFIRMATION (không ghi là văn bản gốc NHNN)",
      r["source_status"] == "OFFICIAL_GOVERNMENT_CONFIRMATION" and "chinhphu.vn" in r["source_url"]
      and "luatvietnam" not in r["source_url"], (r["source_status"], r["source_url"]))
check("B7 LuatVietnam vẫn giữ trong cấu hình làm tài liệu tham chiếu",
      any(n["loai"] == "REFERENCE_TEXT" and "luatvietnam" in n["url"] for n in cfg["quyet_dinh"][0]["nguon"]))
goc = copy.deepcopy(cfg)
goc["quyet_dinh"][0]["nguon"].append({"loai": "ORIGINAL_SBV_DOCUMENT", "ten": "NHNN (giả lập)", "url": "https://sbv.gov.vn/gia-lap.pdf"})
rg = lai_suat.tai_ngay("2026-12-09", goc)[0]
check("B7 tìm được văn bản gốc thì bổ sung nguồn: trạng thái ORIGINAL_SBV_DOCUMENT, số và lịch sử không đổi",
      rg["source_status"] == "ORIGINAL_SBV_DOCUMENT" and rg["value"] == 4.5
      and kho.ghi_them(kho.ghi_them([], [r]), [rg]) == [], rg["source_status"])
dut = copy.deepcopy(gia)
dut["quyet_dinh"][1]["thay_the"] = "quyết định khác"
check("B7 chuỗi quyết định đứt (thay_the không ghi quyết định trước) -> INVALID",
      lai_suat.tai_ngay("2027-03-05", dut)[0]["status"] == M.INVALID, lai_suat.kiem_cau_hinh(dut))
ng = copy.deepcopy(gia)
ng["quyet_dinh"][1]["effective_date"] = "2023-06-01"
check("B7 quyết định mới có ngày hiệu lực trước quyết định cũ -> INVALID", lai_suat.kiem_cau_hinh(ng) != [])
cu = lai_suat.tai_ngay("2027-02-10", cfg)[0]
check("B7 quá 60 ngày chưa rà soát quyết định mới -> STALE, ghi cần rà soát (vẫn giữ số)",
      cu["status"] == M.STALE and "rà soát" in cu["ghi_chu"] and cu["value"] == 4.5, cu)
check("B7 trong 60 ngày từ lần rà soát -> AVAILABLE", lai_suat.tai_ngay("2027-02-07", cfg)[0]["status"] == M.AVAILABLE)

# ---------------------------------------------------------------- B8 liên ngân hàng: NOT_AVAILABLE, không lấy số thay thế
bang = vi_mo.thu_thap(fake_get({"sbv.gov.vn": HTML_TG.encode(), "wp-json": (MAU / "wp_cpi.json").read_bytes(),
                                "tin-tuc-thong-ke": (MAU / "bai_cpi_links.html").read_bytes(), ".xlsx": XLSX}),
                      t("2026-12-09T10:00"))
lnh = [o for o in bang if o["indicator"].startswith("interbank") or o["indicator"] == "usd_vnd_interbank"]
check("B8 lãi suất liên ngân hàng O/N, 1 tuần, 2 tuần, 1 tháng và tỷ giá liên ngân hàng đều NOT_AVAILABLE, value None",
      len(lnh) == 5 and all(o["status"] == M.NOT_AVAILABLE and o["value"] is None for o in lnh), lnh)
try:
    M.quan_sat("interbank_on", 4.3, "%/năm", "2026-12-09", None, None, "báo chí", None, status=M.NOT_AVAILABLE)
    check("B8 không thể gắn số vào trạng thái thiếu", M.quan_sat("x", 1, "%", None, None, None, "", None, status=M.NOT_AVAILABLE)["value"] is None)
except AssertionError as e:
    check("B8 không thể gắn số vào trạng thái thiếu", False, e)
ag = vi_mo.cho_agent(bang)
on = next(x for x in ag if x["chi_tieu"].startswith("Lãi suất liên ngân hàng"))
check("B8 Agent Vĩ mô nhận trạng thái NOT_AVAILABLE, không có gia_tri", on["trang_thai"] == M.NOT_AVAILABLE and "gia_tri" not in on, on)
check("B8 lịch sử không ghi chỉ tiêu thiếu số", not [o for o in kho.ghi_them([], bang) if o["indicator"].startswith("interbank")])

# ---------------------------------------------------------------- tổng thể
vals = {o["indicator"]: o for o in bang}
check("thu_thap đủ: tỷ giá, CPI, 3 lãi suất điều hành",
      vals["usd_vnd_central"]["value"] == 25694 and vals["cpi_yoy"]["value"] == 3.14
      and vals["refinancing_rate"]["value"] == 4.5, {k: vals[k].get("value") for k in ("usd_vnd_central", "cpi_yoy", "refinancing_rate")})
line = vi_mo.dong_telegram(bang)
print("   " + line)
check("dòng Telegram có nguồn, ngày và ghi liên ngân hàng chưa có dữ liệu",
      "25.694" in line and "+3,14%" in line and "Cục Thống kê" in line and "chưa có dữ liệu" in line and "4,5%" in line, line)
check("dòng Telegram ngắn (tối đa 50 từ)", len(line.split()) <= 50, len(line.split()))
mat = vi_mo.thu_thap(fake_get({}), t("2026-12-09T10:00"))
vm = {o["indicator"]: o for o in mat}
check("mất mạng: tỷ giá và CPI SOURCE_UNAVAILABLE, lãi suất điều hành vẫn có (cấu hình)",
      vm["usd_vnd_central"]["status"] == M.SOURCE_UNAVAILABLE and vm["cpi_yoy"]["status"] == M.SOURCE_UNAVAILABLE
      and vm["refinancing_rate"]["value"] == 4.5)


class Kho:  # giả lập store.py
    def __init__(self):
        self.d = {}

    def get_json(self, k):
        return self.d.get(k)

    def set_json(self, k, v, ttl):
        self.d[k] = v


st = Kho()
ok_get = fake_get({"sbv.gov.vn": HTML_TG.encode(), "wp-json": (MAU / "wp_cpi.json").read_bytes(),
                   "tin-tuc-thong-ke": (MAU / "bai_cpi_links.html").read_bytes(), ".xlsx": XLSX})
b1 = vi_mo.bang_hien_tai(st, ok_get, t("2026-12-09T10:00"))
st.d = {k: v for k, v in st.d.items() if k.endswith(":cuoi")}  # hết hạn đệm, nguồn lỗi
b2 = {o["indicator"]: o for o in vi_mo.bang_hien_tai(st, fake_get({}), t("2026-12-15T10:00"))}
check("nguồn lỗi: dùng số đã lưu, ghi rõ lần lấy lỗi, tự đánh giá số cũ",
      b2["usd_vnd_central"]["value"] == 25694 and "lỗi" in b2["usd_vnd_central"]["ghi_chu"]
      and b2["usd_vnd_central"]["status"] == M.STALE, b2["usd_vnd_central"])

bd = {o["indicator"]: o for o in vi_mo.bang_tu_dem(st, t("2026-12-15T10:00"))}
check("đệm trống phần nào thì không gọi mạng: dùng bản đã lưu", bd["usd_vnd_central"]["value"] == 25694
      and bd["cpi_yoy"]["value"] == 3.14, bd["usd_vnd_central"])
bd = {o["indicator"]: o for o in vi_mo.bang_tu_dem(Kho(), t("2026-12-15T10:00"))}
check("đệm trống hoàn toàn: ghi 'đang tải', không có số", bd["usd_vnd_central"]["status"] == M.SOURCE_UNAVAILABLE
      and bd["usd_vnd_central"]["value"] is None and bd["refinancing_rate"]["value"] == 4.5, bd["usd_vnd_central"])

# bot: đệm trống và nguồn chậm thì chỉ chờ VI_MO_CHO giây
os.environ["VI_MO"] = "on"
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "")
import bot  # noqa: E402
import time as _time  # noqa: E402
_goc_bht = vi_mo.bang_hien_tai
vi_mo.bang_hien_tai = lambda *a, **k: (_time.sleep(3), [])[1]
_s = _time.time()
_r = bot.vi_mo_bang(cho=0.5)
vi_mo.bang_hien_tai = _goc_bht
os.environ["VI_MO"] = "off"
check("bot không chờ quá hạn khi nguồn chậm (0,5 giây), vẫn trả bảng từ đệm", _time.time() - _s < 1.5 and len(_r) > 0,
      (_time.time() - _s, len(_r)))

import viet_tat  # noqa: E402
txt = viet_tat.mo_rong("x\n" + line)
check("Telegram không lồng diễn giải vào thuật ngữ vĩ mô", "(tỷ giá trung tâm)" not in txt.lower() and "(tái cấp vốn)" not in txt, txt)
check("webapp kê được diễn giải thuật ngữ vĩ mô", {"tỷ giá trung tâm", "tái cấp vốn", "liên ngân hàng", "CPI"}
      <= {v["tu"] for v in viet_tat.tim(line)}, [v["tu"] for v in viet_tat.tim(line)])

import re  # noqa: E402
_vis = json.dumps([{k: x.get(k) for k in ("ten", "gia_tri", "trang_thai_chu", "ghi_chu", "nguon", "ky")}
                   for x in vi_mo.bang_hien_thi(bang)], ensure_ascii=False)  # phần chữ người dùng đọc
_vt = [x for x in set(re.findall(r"(?<![\w/-])[A-ZĐ][A-Z0-9Đ]+(?:[/:][A-Z][A-Z0-9]*)?(?![\w/])", _vis)) if not viet_tat.co(x)]
check("bảng vĩ mô trên web: mọi viết tắt đều có diễn giải", not _vt, sorted(_vt))

print(f"\n{'TẤT CẢ ĐẠT' if not fails else str(len(fails)) + ' LỖI'}")
sys.exit(1 if fails else 0)
