"""Dò số VCI cho công ty chứng khoán (chỉ để dò, không dùng trong bot): nhãn trường, giá trị quý gần nhất,
các tỷ số statistics-financial. Dùng để thiết kế bộ tiêu chí FA riêng cho nhóm chứng khoán (Anh chọn 09/12)."""
import json, sys, time, urllib.request
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Referer": "https://trading.vietcap.com.vn/",
     "Origin": "https://trading.vietcap.com.vn"}
IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"


def get(url):
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=20) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            print("  LỖI", url.split("v1/")[-1], e); time.sleep(2)
    return None


def nhan(sym):
    d = (get(f"{IQ}/company/{sym}/financial-statement/metrics") or {}).get("data") or {}
    out = {}
    for sec, items in d.items():
        for it in items:
            out.setdefault(it.get("field"), (sec, it.get("titleVi")))
    return out


syms = sys.argv[1:] or ["ORS", "SSI", "VND", "HCM", "VCI", "MBS"]
lb = nhan(syms[0])
print("Số trường có nhãn:", len(lb))
for sym in syms:
    print(f"\n######## {sym}")
    det = (get(f"{IQ}/company/details?ticker={sym}") or {}).get("data") or {}
    print("  icb:", {k: v for k, v in det.items() if "icb" in k.lower() or "sector" in k.lower()})
    st = (get(f"{IQ}/company/{sym}/statistics-financial") or {}).get("data") or []
    if st:
        q = st[0]
        print("  == statistics-financial (dòng đầu, khác 0):", {k: v for k, v in q.items() if v not in (0, None, "")})
    for sec in ("INCOME_STATEMENT", "BALANCE_SHEET", "CASH_FLOW", "NOTE"):
        d = (get(f"{IQ}/company/{sym}/financial-statement?section={sec}") or {}).get("data") or {}
        qs = [x for x in d.get("quarters") or [] if str(x.get("lengthReport")) in ("1", "2", "3", "4")]
        if not qs:
            print(f"  == {sec}: không có quý"); continue
        qs.sort(key=lambda x: (x.get("yearReport"), x.get("lengthReport")), reverse=True)
        q = qs[0]
        print(f"  == {sec} {q.get('yearReport')}Q{q.get('lengthReport')} ({len(qs)} quý)")
        if sym != syms[0] and sym not in ("SSI",):
            ma = [k for k, v in q.items() if isinstance(v, (int, float)) and v and k[:3] in ("isa", "iss", "bsa", "bss", "cfa", "cfs", "nos")]
            print("    mã khác 0:", len(ma)); continue
        for k, v in q.items():
            if isinstance(v, (int, float)) and v and k[:3] in ("isa", "iss", "bsa", "bss", "cfa", "cfs", "nos"):
                print(f"    {k}: {lb.get(k, ('?', '?'))[1]} = {v:,.0f}")
