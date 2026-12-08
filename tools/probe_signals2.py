"""Dò thử: các khoản mục bảng cân đối (số dư cuối kỳ, không bị lũy kế) quý mới nhất so 4 và 8 quý trước. Chỉ để dò."""
import json, sys, urllib.request
H = {"User-Agent": "Mozilla/5.0 Chrome/131", "Accept": "application/json", "Referer": "https://trading.vietcap.com.vn/",
     "Origin": "https://trading.vietcap.com.vn"}
IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
def get(sym, sec):
    with urllib.request.urlopen(urllib.request.Request(f"{IQ}/company/{sym}/financial-statement?section={sec}", headers=H), timeout=20) as r:
        q = [x for x in json.loads(r.read())["data"]["quarters"] if 1 <= int(x.get("lengthReport") or 0) <= 4]
    return {(int(x["yearReport"]), int(x["lengthReport"])): x for x in q}
ITEMS = ["bsa2", "bsa9", "bsa13", "bsa16", "bsa56", "bsa58", "bsa170", "bsa61", "bsa71", "bsa76", "bsa167", "bsa188", "bsa78",
         "noc19", "noc67", "noc96", "bsb104", "bsb113", "bsb265", "nob40", "nob41", "nob42", "nob43", "nob44"]
for sym in sys.argv[1:]:
    bs, no = get(sym, "BALANCE_SHEET"), get(sym, "NOTE")
    ks = sorted(bs, reverse=True)
    k0 = ks[0]; k4 = (k0[0] - 1, k0[1]); k8 = (k0[0] - 2, k0[1])
    print(f"\n## {sym} {k0} so {k4} và {k8}")
    for f in ITEMS:
        src = no if f.startswith("no") else bs
        v = [src.get(k, {}).get(f) for k in (k0, k4, k8)]
        if not v[0]:
            continue
        g = lambda a, b: f"{(a/b-1)*100:+.0f}%" if a and b and b > 0 else "?"
        print(f"  {f:7s} {v[0]/1e9:>12,.0f} | 4Q trước {(v[1] or 0)/1e9:>10,.0f} ({g(v[0], v[1])}) | 8Q trước {(v[2] or 0)/1e9:>10,.0f} ({g(v[0], v[2])})")
    # 8 quý gần nhất của người mua trả trước, tồn kho, XDCB dở dang
    for f in ("bsa58", "bsa16", "bsa188", "bsb265"):
        row = [bs.get(k, {}).get(f) for k in ks[:8]]
        if any(row):
            print(f"  8Q {f}: " + " ".join(f"{(x or 0)/1e9:,.0f}" for x in row))
