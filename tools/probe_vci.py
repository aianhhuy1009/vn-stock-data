"""Gọi thử các endpoint VCI và in cấu trúc trả về (chỉ để dò)."""
import json, sys, time, urllib.request
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Accept-Language": "vi-VN,vi;q=0.9",
     "Referer": "https://trading.vietcap.com.vn/", "Origin": "https://trading.vietcap.com.vn",
     "Content-Type": "application/json"}
IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
def call(url, body=None):
    t = time.time()
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=H,
                                 method="POST" if body else "GET")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read(); code = r.status
    except urllib.error.HTTPError as e:
        raw = e.read(); code = e.code
    except Exception as e:
        print(f"  LỖI {e}"); return None
    print(f"  HTTP {code} {len(raw)}B {int((time.time()-t)*1000)}ms")
    try: return json.loads(raw)
    except Exception: print("  ", raw[:300]); return None
def show(x, depth=0, maxd=3):
    pad = "  " * (depth + 2)
    if isinstance(x, dict):
        for k, v in list(x.items())[:60]:
            if isinstance(v, (dict, list)) and depth < maxd:
                print(f"{pad}{k}: {type(v).__name__}({len(v)})"); show(v, depth+1, maxd)
            else: print(f"{pad}{k}: {str(v)[:100]}")
    elif isinstance(x, list) and x:
        show(x[0], depth, maxd)
for sym in sys.argv[1:] or ["FPT", "VCB"]:
    print(f"\n######## {sym}")
    print("== OHLC"); d = call("https://trading.vietcap.com.vn/api/chart/OHLCChart/gap-chart",
        {"timeFrame": "ONE_DAY", "symbols": [sym], "to": int(time.time()), "countBack": 300})
    if isinstance(d, list) and d:
        r = d[0]; print("  keys", list(r.keys()), "n", len(r.get("c", [])), "last c", r.get("c", [])[-3:], "t", r.get("t", [])[-2:], "v", r.get("v", [])[-2:])
    print("== details"); show(call(f"{IQ}/company/details?ticker={sym}"), maxd=1)
    print("== statistics-financial"); d = call(f"{IQ}/company/{sym}/statistics-financial")
    if d: show({"data0": (d.get("data") or [None])[0], "n": len(d.get("data") or [])}, maxd=1)
    print("== income"); d = call(f"{IQ}/company/{sym}/financial-statement?section=INCOME_STATEMENT")
    if d and d.get("data"):
        q = d["data"].get("quarters", []); print("  n quarters", len(q)); show(q[0] if q else {}, maxd=0)
    print("== balance"); d = call(f"{IQ}/company/{sym}/financial-statement?section=BALANCE_SHEET")
    if d and d.get("data"): q = d["data"].get("quarters", []); print("  n", len(q), "keys", list(q[0].keys())[:15] if q else None)
    if sym == (sys.argv[1:] or ["FPT"])[0] or sym == "VCB":
        print("== metrics (nhãn)"); d = call(f"{IQ}/company/{sym}/financial-statement/metrics")
        if d and d.get("data"):
            for k, v in d["data"].items():
                print(f"  [{k}] {len(v)} trường")
                for it in v[:45]: print(f"    {it.get('field')}: {it.get('titleVi')} | {it.get('titleEn')}")
