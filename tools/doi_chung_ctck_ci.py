"""Chạy trên CI (sandbox không gọi được VCI). Với mỗi mã công ty chứng khoán:
1) chấm bằng bộ FA hiện tại của bot (cham_fa.cham, coi như doanh nghiệp thường) để làm mốc;
2) in chuỗi thô TẤT CẢ các quý + các năm VCI có, và statistics-financial, để chấm v2 / v2.2 ngoài bot.
Không động vào bot. Mỗi mã một dòng 'JSON {...}'."""
import json, sys, time, urllib.request
from datetime import datetime
sys.path.insert(0, ".")
import api, agents.kiem_soat, agents.cham_fa  # noqa: E402

H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Referer": "https://trading.vietcap.com.vn/",
     "Origin": "https://trading.vietcap.com.vn"}
IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
F = {
    "INCOME_STATEMENT": ["isa1", "isa11", "isa16", "isa20", "isa22", "iss42", "iss115", "iss116", "iss117", "iss118",
                         "iss120", "iss124", "iss125", "iss126", "iss127", "iss148", "iss153", "iss154", "iss168"],
    "BALANCE_SHEET": ["bsa2", "bsa1", "bsa7", "bsa53", "bsa54", "bsa55", "bsa78", "bsa80", "bsa84", "bsa210",
                      "bss215", "bss217", "bss224", "bss225", "bss226", "bss238", "bss239", "bss240", "bss241",
                      "bss242", "bss243", "bss247", "bss248", "bss249", "bss250", "bss255"],
    "NOTE": ["nos149", "nos150", "nos152", "nos445", "nos446", "nos447", "nos498"],
}


def get(url):
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=25) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            print("  LỖI", url.split("v1/")[-1], e, file=sys.stderr); time.sleep(2)
    return None


for sym in sys.argv[1:] or ["SSI", "VND", "HCM", "VCI", "MBS", "SHS", "VIX", "FTS", "BSI", "ORS"]:
    out = {"sym": sym}
    try:
        code, d = api.analyze(sym)
        today = (d.get("price") or {}).get("date") or datetime.now().strftime("%Y-%m-%d")
        kq = agents.kiem_soat.kiem_tra(d, today)
        fa = agents.cham_fa.cham(d, kq)
        out["hien_tai"] = {"http": code, "kq_loi": kq.get("loi_du_lieu"), "kq_canh_bao": kq.get("canh_bao"), "khong_cham_kq": kq.get("khong_cham"), "nhom": agents.cham_fa.nhom_nganh(d), "dq": kq.get("data_quality"),
                           **{k: fa.get(k) for k in ("diem_bctc", "dinh_gia", "dinh_gia_so_lieu", "chat_luong_loi_nhuan",
                                                     "co_do_nang_ly_do", "tieu_chi", "tieu_chi_bi_tru", "khong_cham")}}
    except Exception as e:  # noqa: BLE001
        out["hien_tai"] = {"loi": f"{type(e).__name__}: {e}"}
    st = (get(f"{IQ}/company/{sym}/statistics-financial") or {}).get("data") or []
    out["stat"] = [{k: x.get(k) for k in ("yearReport", "quarter", "ratioType", "pb", "roe", "marketCap",
                                          "numberOfSharesMktCap")} for x in st]
    for sec, fs in F.items():
        dd = (get(f"{IQ}/company/{sym}/financial-statement?section={sec}") or {}).get("data") or {}
        out[sec + "_keys"] = list(dd.keys())
        for nhom in ("quarters", "years"):
            rows = dd.get(nhom) or []
            rows = sorted(rows, key=lambda x: (x.get("yearReport") or 0, x.get("lengthReport") or 0))
            out[f"{sec}_{nhom}"] = [{"ky": f"{x.get('yearReport')}Q{x.get('lengthReport')}", **{f: x.get(f) for f in fs}}
                                    for x in rows]
    print("JSON " + json.dumps(out, ensure_ascii=False, default=str))
