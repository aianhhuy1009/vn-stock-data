"""Kiểm bản v4.2 (Anh duyệt 09/12/2026): Agent Vĩ mô đánh giá tác động lên từng cổ phiếu, ngắn hạn và trung-dài hạn.
Bảng đánh giá CHỈ hỗ trợ: không đổi điểm FA, nhãn ngắn hạn, nhãn dài hạn, luật khuyến nghị.
Chạy offline: python test_vi_mo_tac_dong.py
"""
from __future__ import annotations

import copy
import json
import os
import sys

os.environ.setdefault("VI_MO", "off")
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agents  # noqa: E402
import api  # noqa: E402
from agents import rules  # noqa: E402
from agents.run_case import bang_vi_mo, load_case  # noqa: E402

LOI = []


def check(ten, ok, chi_tiet=""):
    print(("OK   " if ok else "LỖI ") + ten)
    if not ok:
        LOI.append(ten)
        print("     ", str(chi_tiet)[:700])


VM = bang_vi_mo(False)  # mẫu thật 09/12: tỷ giá 25.694, CPI +3,14%, liên ngân hàng qua đêm 4,05% ngày 07/12
TIN = [{"ngay": "2026-12-05", "nguon": "VnExpress", "tieu_de": "NHNN bơm ròng qua thị trường mở", "url": "https://vnexpress.net/a-1"},
       {"ngay": "2026-12-03", "nguon": "CafeF", "tieu_de": "Lãi suất huy động giữ ổn định", "url": "https://cafef.vn/b-2"}]
DG = {"ngan_han": "Trung tính", "trung_dai_han": "Tích cực", "muc_do": "Trung bình", "do_tin_cay": "Cao",
      "kenh": [{"ma": "interbank_on", "kenh": "Chi phí vốn", "dien_giai": "ngân hàng vay qua đêm rẻ hơn tuần trước",
                "ngan_han": "Trung tính", "trung_dai_han": "Tích cực", "so_lieu": "9,9%"},
               {"ma": "usd_vnd_interbank", "kenh": "Tỷ giá", "dien_giai": "AI tự nêu"}],
      "tich_cuc": ["Lãi suất ổn định"], "bat_loi": ["Áp lực tỷ giá"], "theo_doi": ["Chi phí vốn, biên lãi"],
      "ket_luan": "Hỗ trợ trung-dài hạn, chưa đủ cơ sở cho giá tăng ngắn hạn."}

# ------------------------------------------------------------ 1. chuẩn hóa bảng
mac = {"tac_dong": "Thuận lợi", "do_tin_cay": "Cao", "yeu_to": [], "tin_chinh": TIN, "tin_dn": [], "rui_ro": "x",
       "danh_gia_tac_dong": DG}
vmk = rules.kiem_vi_mo(mac, "2026-12-09")
g = rules.danh_gia_vi_mo(mac, VM, vmk)["danh_gia_tac_dong"]
k = g["kenh"][0] if g["kenh"] else {}
check("kênh: số, ngày, nguồn, trạng thái do Python điền từ bảng chính thức (AI ghi 9,9% bị thay bằng 4,05%/năm)",
      k.get("so_lieu") == "4,05%/năm" and k.get("ky") == "2026-12-07" and k.get("nguon") == "Ngân hàng Nhà nước"
      and k.get("trang_thai") == "AVAILABLE", k)
check("kênh dẫn chỉ tiêu chưa có số (tỷ giá liên ngân hàng NOT_AVAILABLE) bị bỏ, ghi lý do",
      len(g["kenh"]) == 1 and "usd_vnd_interbank" in " ".join(g.get("ghi_chu", [])), g)
check("đủ hai loại bằng chứng (1 chỉ tiêu chính thức, 2 tin): giữ mức của agent, tin cậy Cao",
      (g["ngan_han"], g["trung_dai_han"], g["muc_do"], g["do_tin_cay"]) == ("Trung tính", "Tích cực", "Trung bình", "Cao")
      and g["bang_chung"] == {"du_lieu_chinh_thuc": 1, "tin_tuc": 2}, g)
check("bảng ghi rõ vai trò: hỗ trợ, không đổi điểm hay khuyến nghị", "không đổi" in g["vai_tro"])

# 2 loại bằng chứng: chỉ dữ liệu chính thức, không tin
mac0 = {**mac, "tin_chinh": [], "tac_dong": "Bất lợi", "do_tin_cay": "Thấp"}
vmk0 = rules.kiem_vi_mo(mac0, "2026-12-09")
g0 = rules.danh_gia_vi_mo(mac0, VM, vmk0)["danh_gia_tac_dong"]
check("0 tin nhưng có dữ liệu chính thức: VẪN đánh giá được (quy tắc 2 tin không phủ nhận dữ liệu chính thức)",
      g0["trung_dai_han"] == "Tích cực" and g0["bang_chung"]["tin_tuc"] == 0, g0)
check("chỉ một loại bằng chứng: tin cậy tối đa Trung bình", g0["do_tin_cay"] == "Trung bình", g0)
check("cổng tính vào nhãn KHÔNG đổi: kết luận theo tin vẫn 'Chưa đủ bằng chứng' khi dưới 2 tin",
      vmk0["hien_thi"] == "Chưa đủ bằng chứng" and vmk0["do_tin_cay"] == "Thấp", vmk0)

# không có gì
gx = rules.danh_gia_vi_mo({**mac0, "danh_gia_tac_dong": {**DG, "kenh": [{"ma": "usd_vnd_interbank", "kenh": "x"}]}},
                          VM, vmk0)["danh_gia_tac_dong"]
check("không dữ liệu chính thức dùng được và dưới 2 tin: Chưa đủ cơ sở, tin cậy Thấp, không có kết luận",
      gx["ngan_han"] == gx["trung_dai_han"] == "Chưa đủ cơ sở" and gx["do_tin_cay"] == "Thấp" and gx["ket_luan"] is None, gx)
gm = rules.danh_gia_vi_mo({**mac, "danh_gia_tac_dong": None}, VM, vmk)["danh_gia_tac_dong"]
check("agent không trả bảng: Chưa đủ cơ sở, ghi lý do", gm["ngan_han"] == "Chưa đủ cơ sở" and "không trả" in gm["ghi_chu"][0], gm)
ge = rules.danh_gia_vi_mo({**mac, "danh_gia_tac_dong": {**DG, "ngan_han": "Thuận lợi lắm"}}, VM, vmk)["danh_gia_tac_dong"]
check("mức ngoài 4 mức cho phép -> Chưa đủ cơ sở", ge["ngan_han"] == "Chưa đủ cơ sở" and ge["trung_dai_han"] == "Tích cực", ge)

# số cũ
vm_cu = [dict(o, status="STALE") if o["indicator"] == "interbank_on" else o for o in VM]
gc = rules.danh_gia_vi_mo(mac, vm_cu, vmk)["danh_gia_tac_dong"]
check("chỉ tiêu là số cũ: kênh ghi số cũ, tin cậy tối đa Trung bình", gc["kenh"][0]["so_cu"] and gc["do_tin_cay"] == "Trung bình", gc)

# Rất tích cực cần bằng chứng tương xứng; mức độ khác độ tin cậy
gr = rules.danh_gia_vi_mo({**mac0, "danh_gia_tac_dong": {**DG, "trung_dai_han": "Rất tích cực", "do_tin_cay": "Thấp",
                                                          "muc_do": "Lớn"}}, VM, vmk0)["danh_gia_tac_dong"]
check("'Rất tích cực' với tin cậy Thấp -> hạ về 'Tích cực'", gr["trung_dai_han"] == "Tích cực", gr)
check("mức độ ảnh hưởng Lớn đi cùng tin cậy Thấp được (hai thước đo tách riêng)", gr["muc_do"] == "Lớn" and gr["do_tin_cay"] == "Thấp", gr)

# ------------------------------------------------------------ 2. không đổi điểm FA, nhãn, luật
for sym in ("VCB", "HPG"):
    code, d = api.to_contract(load_case(sym, False))
    today = (d.get("price") or {}).get("date")
    kq = agents.kiem_soat.kiem_tra(d, today)
    fc = agents.cham_fa.cham(d, kq)
    inp = agents.build_inputs(sym, d, today, kq, fc)
    dt = inp["macro"].get("dac_thu_dn") or {}
    check(f"{sym}: Agent Vĩ mô nhận đặc thù DN và danh sách dữ liệu không có (nợ ngoại tệ...)",
          "nợ vay ngoại tệ" in dt.get("khong_co_du_lieu", []) and dt.get("nganh"), dt)
    fa = agents.gop_fa({}, fc)
    ta = agents.gop_ta({"xu_huong": "Tăng", "dong_tien": "Vào", "rsi": 55}, inp["ta"].get("code"))
    m_cu = {k2: v for k2, v in mac.items() if k2 != "danh_gia_tac_dong"}
    r1 = agents.tong_hop(d, copy.deepcopy(fa), copy.deepcopy(m_cu), copy.deepcopy(ta), kq, fc, today)
    for dg_thu in ({**DG, "ngan_han": "Rất tích cực", "trung_dai_han": "Rất tích cực"},
                   {**DG, "ngan_han": "Bất lợi", "trung_dai_han": "Bất lợi", "muc_do": "Lớn"}):
        r2 = agents.tong_hop(d, copy.deepcopy(fa), copy.deepcopy({**m_cu, "danh_gia_tac_dong": dg_thu}),
                             copy.deepcopy(ta), kq, fc, today)
        same = json.dumps(r1[2], sort_keys=True, default=str) == json.dumps(r2[2], sort_keys=True, default=str)
        check(f"{sym}: bảng đánh giá {dg_thu['trung_dai_han']} KHÔNG đổi nhãn ngắn hạn, dài hạn, lý do",
              same, (r1[2].get("hanh_dong"), r2[2].get("hanh_dong")))
    qd = r1[2]
    m2 = rules.danh_gia_vi_mo(agents.them_bien_so_nganh(copy.deepcopy(mac), d, qd), VM, qd.get("vi_mo_kiem_tra"))
    check(f"{sym}: chuẩn hóa sau quyết định không sửa quyết định", json.dumps(qd, sort_keys=True, default=str)
          == json.dumps(r1[2], sort_keys=True, default=str))
    check(f"{sym}: điểm FA không đổi", fa.get("diem_bctc") == fc.get("diem_bctc"))
    p = agents.cio_input(sym, d, fa, m2, r1[0], r1[1], qd, kq)
    check(f"{sym}: CIO nhận bảng đánh giá (không nhận bảng số gốc)",
          "danh_gia_tac_dong" in p["vi_mo"] and "so_lieu_chinh_thuc" not in p["vi_mo"], list(p["vi_mo"]))
    txt = ("📊 <b>X</b>\n⚡ <b>NGẮN HẠN: QUAN SÁT (0%)</b>\n🏛 <b>TRUNG-DÀI HẠN: THEO DÕI</b>\n• <b>Vì sao:</b> a\n"
           "1⃣ <b>CƠ BẢN (6/10)</b>\n• a\n2⃣ <b>VĨ MÔ & NGÀNH (Thuận lợi, tin cậy Cao)</b>\n• a\n3⃣ <b>KỸ THUẬT</b>\n• a\n🚪 x")
    s = rules.sua_cio(txt, qd, fa, r1[0], r1[1], m2)
    check(f"{sym}: dòng 2⃣ do Python in từ bảng (ngắn hạn, trung-dài hạn, ảnh hưởng, tin cậy)",
          "2⃣ <b>VĨ MÔ & NGÀNH (ngắn hạn trung tính · trung-dài hạn tích cực · ảnh hưởng trung bình · tin cậy cao)</b>" in s, s)

    sl = rules.sua_cio(txt.replace("• a\n3⃣", "• Dữ liệu cập nhật thường xuyên, nguồn NHNN\n3⃣"), qd, fa, r1[0], r1[1],
                       {"loi": "JSON lỗi", "bien_so_nganh": ["tăng trưởng tín dụng"]})
    check(f"{sym}: Agent Vĩ mô lỗi -> Python ghi 'chưa có đánh giá', bỏ câu AI tự viết, giữ biến số ngành",
          "VĨ MÔ & NGÀNH (chưa có đánh giá)" in sl and "cập nhật thường xuyên" not in sl and "tăng trưởng tín dụng" in sl, sl)

# ------------------------------------------------------------ 3. không tìm kiếm được tin
mk = rules.vi_mo_khong_tim_kiem(mac)
check("không tìm kiếm được tin: bỏ tin, vẫn giữ bảng (kênh chỉ dẫn số chính thức)", mk["tin_chinh"] == [] and mk.get("danh_gia_tac_dong"))
gk = rules.danh_gia_vi_mo(mk, VM, rules.kiem_vi_mo(mk, "2026-12-09"))["danh_gia_tac_dong"]
check("không tìm kiếm: đánh giá dựa dữ liệu chính thức, 0 tin, tin cậy tối đa Trung bình",
      gk["bang_chung"]["tin_tuc"] == 0 and gk["do_tin_cay"] == "Trung bình", gk)

# ------------------------------------------------------------ 3b. số lệch, xu hướng liên ngân hàng
check("số lệch: kỳ 1 tháng 7.1% gắn mã qua đêm 4,05 -> bỏ diễn giải", rules._so_lech("kỳ hạn 1 tháng ở mức 7.1%/năm", 4.05))
check("số lệch: số kỳ hạn ('6 tháng') không bị coi là số lệch", not rules._so_lech("ổn định 6 tháng", 4.05))
check("số lệch: tỷ giá 25.694 đồng khớp", not rules._so_lech("tỷ giá 25.694 đồng/USD", 25694))
_mac_lech = copy.deepcopy(mac)
_mac_lech["danh_gia_tac_dong"] = copy.deepcopy(DG)
_mac_lech["danh_gia_tac_dong"]["kenh"][0]["dien_giai"] = "kỳ hạn 1 tháng 7,1% tạo áp lực chi phí vốn"
_g = rules.danh_gia_vi_mo(_mac_lech, VM, rules.kiem_vi_mo(_mac_lech, "2026-12-09"))["danh_gia_tac_dong"]
check("diễn giải có số lệch bị bỏ, kênh và số chính thức vẫn giữ, có ghi chú",
      _g["kenh"] and _g["kenh"][0]["dien_giai"] is None and _g["kenh"][0]["so_lieu"]
      and any("không khớp" in x for x in _g.get("ghi_chu") or []), _g)

import datetime as _dt  # noqa: E402
from vi_mo import nguon_lnh as _NL  # noqa: E402
import vi_mo as _VMOD  # noqa: E402
_goc = json.load(open(os.path.join("vi_mo", "mau", "lnh.json"), encoding="utf-8"))["items"][0]
_items = []
for i in range(7):  # 7 ngày giao dịch, mới nhất 07/12 qua đêm 4,05; 5 phiên trước 4,55
    it = copy.deepcopy(_goc)
    ngay = _dt.date(2026, 12, 7) - _dt.timedelta(days=i)
    it["datePublished"] = f"{ngay + _dt.timedelta(days=1)}T02:00:00Z"
    for f in it["contentFields"]:
        if f["name"] == "ngayApDung":
            f["contentFieldValue"]["data"] = f"{ngay - _dt.timedelta(days=1)}T17:00:00Z"
        if f["name"] == "laiSuatThiTruongNganHangs" and f["nestedContentFields"][0]["contentFieldValue"]["data"] == "Qua đêm":
            f["nestedContentFields"][1]["contentFieldValue"]["data"] = f"{4.05 + i * 0.1:.2f}".replace(".", ",")
    _items.append(it)
_now = _dt.datetime(2026, 12, 9, 10, tzinfo=_dt.timezone(_dt.timedelta(hours=7)))
_obs = {o["indicator"]: o for o in _NL.doc_lnh(json.dumps({"items": _items}), _now, _now)}
_on = _obs["interbank_on"]
check("xu hướng liên ngân hàng: so với 5 phiên trước (02/12, 4,55%) -> -0,5 điểm %",
      _on.get("so_sanh_ngay") == "2026-12-02" and _on.get("so_sanh_gia_tri") == 4.55 and _on.get("thay_doi_diem_pct") == -0.5, _on)
_txt = json.dumps(_VMOD.cho_agent(list(_obs.values())), ensure_ascii=False)
check("agent nhận so_voi_truoc dạng chữ", "-0.5 điểm % so với 2026-12-02 (4.55%)" in _txt, _txt[:600])
_obs3 = {o["indicator"]: o for o in _NL.doc_lnh(json.dumps({"items": _items[:3]}), _now, _now)}
check("không đủ 6 phiên thì không so sánh (không đoán xu hướng)", "thay_doi_diem_pct" not in _obs3["interbank_on"], _obs3["interbank_on"])

# ------------------------------------------------------------ 4. prompt và schema
pr = open(os.path.join("agents", "macro", "prompt.txt"), encoding="utf-8").read()
check("prompt Vĩ mô: hai khung thời gian, 4 mức, mức độ khác độ tin cậy, hai loại bằng chứng, xét DN cụ thể",
      all(x in pr for x in ("1-3 tháng", "6-24 tháng", "Rất tích cực", "Hai thứ khác nhau", "Dữ liệu chính thức",
                            "Tin tức", "dac_thu_dn", "KHÔNG khẳng định DN vay USD")))
sch = json.load(open(os.path.join("agents", "macro", "output.schema.json"), encoding="utf-8"))
mau = {**mac, "danh_gia_tac_dong": {k2: v for k2, v in DG.items()}}
mau["danh_gia_tac_dong"]["kenh"] = [{k3: v for k3, v in DG["kenh"][0].items() if k3 != "so_lieu"}]
check("schema Vĩ mô nhận bảng đánh giá mẫu", agents.validate(mau, sch) == [], agents.validate(mau, sch))
cio = open(os.path.join("agents", "cio", "prompt.txt"), encoding="utf-8").read()
check("prompt CIO: dùng bảng làm yếu tố hỗ trợ, không đổi hành động; chép đúng số, ngày, nguồn",
      "HỖ TRỢ" in cio and "không đổi hành động" in cio and "ky (ngày dữ liệu)" in cio)

print("\nTẤT CẢ ĐẠT" if not LOI else f"\n{len(LOI)} BÀI LỖI")
sys.exit(1 if LOI else 0)
