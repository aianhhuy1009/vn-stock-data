"""Dò lần 2 cho bộ FA công ty chứng khoán (góp ý của Anh 09/12): nhãn theo từ khóa, độ đủ 8 quý
của từng trường cần dùng cho 10 mã, số quý gần nhất. Chỉ để dò, không dùng trong bot."""
import json, sys, time, urllib.request
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Referer": "https://trading.vietcap.com.vn/",
     "Origin": "https://trading.vietcap.com.vn"}
IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
TU_KHOA = ["khả dụng", "an toàn", "rủi ro", "vay dài", "trái phiếu", "hoàn nhập", "thu nhập khác", "chi phí khác",
           "phải thu", "dự phòng", "ký quỹ", "ứng trước", "tiền gửi", "chứng chỉ tiền gửi", "thuê tài chính",
           "nợ thuê", "vay", "khách hàng", "đánh giá lại", "chưa thực hiện", "lỗ suy giảm"]
TRUONG = {
    "BALANCE_SHEET": ["bsa1", "bsa8", "bsa53", "bsa54", "bsa55", "bsa56", "bsa67", "bsa71", "bsa78", "bsa84",
                      "bss215", "bss217", "bss226", "bss238", "bss239", "bss240", "bss241", "bss242", "bss243",
                      "bss247", "bss248", "bss249", "bss250", "bss251", "bss255", "bss135"],
    "INCOME_STATEMENT": ["isa1", "isa11", "isa12", "isa13", "isa14", "isa16", "isa20", "iss42", "iss115", "iss117",
                         "iss120", "iss124", "iss126", "iss148", "iss153", "iss154", "iss168"],
    "NOTE": ["nos395", "nos396", "nos446", "nos447", "nos149", "nos150", "nos152", "nos122", "nos125"],
}


def get(url):
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=20) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            print("  LỖI", url.split("v1/")[-1], e); time.sleep(2)
    return None


syms = sys.argv[1:] or ["SSI", "VND", "HCM", "VCI", "MBS", "SHS", "VIX", "FTS", "BSI", "ORS"]
d = (get(f"{IQ}/company/{syms[0]}/financial-statement/metrics") or {}).get("data") or {}
lb = {}
for sec, items in d.items():
    for it in items:
        lb.setdefault(it.get("field"), (sec, it.get("titleVi") or ""))
print("Số trường có nhãn:", len(lb))
print("\n==== NHÃN THEO TỪ KHÓA (chỉ mã iss/bss/nos/isa/bsa)")
for k, (sec, t) in sorted(lb.items(), key=lambda x: str(x[0])):
    if str(k)[:3] in ("iss", "bss", "nos", "isa", "bsa") and any(w in t.lower() for w in TU_KHOA):
        print(f"  {k} [{sec}] {t}")
for k in sorted({f for v in TRUONG.values() for f in v}):
    print(f"  nhãn {k}: {lb.get(k, ('?', '?'))[1]}")

for sym in syms:
    print(f"\n######## {sym}")
    st = (get(f"{IQ}/company/{sym}/statistics-financial") or {}).get("data") or []
    pbs = [x for x in st if x.get("pb")]
    print(f"  statistics-financial: {len(st)} dòng, có P/B {len(pbs)}, ROE gần nhất",
          [(x.get('yearReport'), x.get('quarter'), round(x.get('roe') or 0, 4), round(x.get('pb') or 0, 2)) for x in sorted(st, key=lambda x: (x.get('yearReport') or 0, x.get('quarter') or 0))[-2:]])
    for sec, fields in TRUONG.items():
        dd = (get(f"{IQ}/company/{sym}/financial-statement?section={sec}") or {}).get("data") or {}
        qs = [x for x in dd.get("quarters") or [] if str(x.get("lengthReport")) in ("1", "2", "3", "4")]
        qs.sort(key=lambda x: (x.get("yearReport"), x.get("lengthReport")), reverse=True)
        if not qs:
            print(f"  {sec}: không có quý"); continue
        q8 = qs[:8]
        print(f"  {sec} mới nhất {qs[0].get('yearReport')}Q{qs[0].get('lengthReport')}")
        for f in fields:
            vals = [x.get(f) for x in q8]
            co = sum(1 for v in vals if v not in (None, 0))
            v0 = vals[0]
            print(f"    {f}: {('%.0f' % (v0 / 1e9)) + ' tỷ' if isinstance(v0, (int, float)) else v0} | khác 0 ở {co}/8 quý")
