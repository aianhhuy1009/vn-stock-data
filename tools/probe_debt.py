"""Dò (chỉ để dò, không dùng trong bot): bsa56, bsa71, noc67, noc96 có trùng nhau không.
In nhãn và giá trị 4 quý gần nhất của mọi trường bảng cân đối và thuyết minh có chữ vay, trái phiếu, thuê, đến hạn."""
import json, sys, time, urllib.request
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Referer": "https://trading.vietcap.com.vn/",
     "Origin": "https://trading.vietcap.com.vn"}
IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=25) as r:
                return json.loads(r.read())
        except Exception as e:
            print("  lỗi", url[-60:], e); time.sleep(3)
    return {}
KEYS = ("vay", "trái phiếu", "thuê", "đến hạn", "nợ dài hạn")
for sym in sys.argv[1:]:
    print(f"\n######## {sym}")
    lab = {}
    for sec, items in ((get(f"{IQ}/company/{sym}/financial-statement/metrics").get("data")) or {}).items():
        for it in items:
            if it.get("field"):
                lab.setdefault(it["field"], (sec, it.get("titleVi") or ""))
    data = {}
    for sec in ("BALANCE_SHEET", "NOTE"):
        q = [r for r in ((get(f"{IQ}/company/{sym}/financial-statement?section={sec}").get("data") or {}).get("quarters") or [])
             if 1 <= int(r.get("lengthReport") or 0) <= 4]
        for r in q:
            data.setdefault((int(r["yearReport"]), int(r["lengthReport"])), {}).update({k: v for k, v in r.items() if isinstance(v, (int, float))})
    ks = sorted(data, reverse=True)[:4]
    print("  kỳ:", ks)
    fs = [f for f, (s, t) in lab.items() if f[:3] in ("bsa", "noc") and any(k in t.lower() for k in KEYS)]
    for f in ("bsa56", "bsa71", "noc67", "noc96"):
        if f not in fs: fs.insert(0, f)
    for f in sorted(set(fs), key=lambda s: (s[:3], int("".join(c for c in s if c.isdigit()) or 0))):
        v = [data[k].get(f) for k in ks]
        if not any(v): continue
        print(f"  {f:7s} " + " ".join(f"{(x or 0)/1e9:>10,.0f}" for x in v) + f" | {lab.get(f, ('?', '?'))[1][:90]}")
    k = ks[0]; d = data[k]; g = lambda f: (d.get(f) or 0) / 1e9
    print(f"  KIỂM {k}: bsa56={g('bsa56'):,.0f} noc67={g('noc67'):,.0f} (noc67<=bsa56: {g('noc67') <= g('bsa56') + 0.5}); "
          f"bsa56+bsa71={g('bsa56')+g('bsa71'):,.0f} noc96={g('noc96'):,.0f} (noc96<=tổng vay: {g('noc96') <= g('bsa56')+g('bsa71') + 0.5})")
    time.sleep(0.5)
