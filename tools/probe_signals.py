"""Dò độ đủ dữ liệu VCI cho các khoản mục 'dấu hiệu báo trước' (chỉ để dò, không dùng trong bot).
In: mỗi mã, mỗi section: số quý, khoảng kỳ; mỗi trường: nhãn, số quý có số (khác 0) trong 8 và 24 quý gần nhất, giá trị mới nhất (tỷ)."""
import json, sys, time, urllib.request
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Accept-Language": "vi-VN,vi;q=0.9",
     "Referer": "https://trading.vietcap.com.vn/", "Origin": "https://trading.vietcap.com.vn"}
IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
def call(url):
    req = urllib.request.Request(url, headers=H)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, (e.read()[:200])
    except Exception as e:
        return 0, str(e)
SECTIONS = ["INCOME_STATEMENT", "BALANCE_SHEET", "CASH_FLOW", "NOTE"]
for sym in sys.argv[1:]:
    print(f"\n######## {sym}")
    c, meta = call(f"{IQ}/company/{sym}/financial-statement/metrics")
    lab = {}
    if c == 200 and isinstance(meta, dict):
        for sec, items in (meta.get("data") or {}).items():
            print(f"  metrics[{sec}] {len(items)} trường")
            for it in items:
                if it.get("field"):
                    lab.setdefault(it["field"], (it.get("titleVi") or "")[:70])
    else:
        print("  metrics HTTP", c, str(meta)[:200])
    for sec in SECTIONS:
        c, d = call(f"{IQ}/company/{sym}/financial-statement?section={sec}")
        if c != 200 or not isinstance(d, dict) or not d.get("data"):
            print(f"== {sec}: HTTP {c} {str(d)[:200]}"); continue
        q = [r for r in (d["data"].get("quarters") or []) if 1 <= int(r.get("lengthReport") or 0) <= 4]
        y = d["data"].get("years") or []
        q.sort(key=lambda r: (int(r["yearReport"]), int(r["lengthReport"])), reverse=True)
        print(f"== {sec}: {len(q)} quý ({q[-1]['yearReport']}Q{q[-1]['lengthReport']} -> {q[0]['yearReport']}Q{q[0]['lengthReport']}) ; {len(y)} năm" if q else f"== {sec}: 0 quý, {len(y)} năm, keys {list(d['data'].keys())}")
        if not q:
            if y: print("   keys năm", list(y[0].keys())[:40])
            continue
        fields = [k for k in q[0].keys() if k[:1].isalpha() and any(ch.isdigit() for ch in k) and k not in ("yearReport", "lengthReport")]
        info = [k for k in q[0].keys() if k not in fields]
        print("   cột thông tin:", info)
        for f in sorted(fields, key=lambda s: (s.rstrip("0123456789"), int("".join(ch for ch in s if ch.isdigit()) or 0))):
            v = [r.get(f) for r in q]
            ok = lambda xs: sum(1 for x in xs if isinstance(x, (int, float)) and x != 0)
            n8, n24, nall = ok(v[:8]), ok(v[:24]), ok(v)
            if nall == 0:
                continue
            last = v[0]
            last_s = f"{last/1e9:,.1f}" if isinstance(last, (int, float)) and abs(last) > 1e6 else str(last)
            print(f"   {f:8s}|{n8:2d}/8|{n24:2d}/24|{nall:2d}| {last_s:>12s} | {lab.get(f, '?')}")
        time.sleep(0.3)
