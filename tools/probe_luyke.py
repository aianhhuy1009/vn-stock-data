"""Dò vì sao loai_so_lieu trả chua_xac_nhan: in, từng năm, tỷ lệ khớp tổng 4 quý và quý 4 với số cả năm."""
import sys
import pandas as pd
sys.path.insert(0, ".")
from vci_client import IQ, _req, _fields, loai_so_lieu

for sym in sys.argv[1:]:
    for sec in ("INCOME_STATEMENT", "CASH_FLOW"):
        d = (_req(f"{IQ}/company/{sym}/financial-statement?section={sec}") or {}).get("data") or {}
        q, y = pd.DataFrame(d.get("quarters") or []), pd.DataFrame(d.get("years") or [])
        print(f"== {sym} {sec}: quarters={len(q)} years={len(y)} ycols={list(y.columns)[:8]}")
        if y.empty:
            continue
        print("  lengthReport năm:", sorted(set(y.get("lengthReport", pd.Series()).tolist()))[:6])
        q = q[pd.to_numeric(q["lengthReport"], errors="coerce").between(1, 4)]
        print("  loai:", loai_so_lieu(q, y)[0])
        cols = [c for c in _fields(q) if c in y.columns]
        for yr, g in list(q.groupby("yearReport"))[-4:]:
            ks = sorted(pd.to_numeric(g["lengthReport"]).astype(int))
            yy = y[y["yearReport"] == yr]
            if yy.empty or ks != [1, 2, 3, 4]:
                print(f"  {yr}: kỳ {ks}, có năm={not yy.empty}")
                continue
            g = g.set_index(pd.to_numeric(g["lengthReport"]).astype(int))
            n = t = l = 0
            vi = []
            for c in cols:
                a = pd.to_numeric(yy[c], errors="coerce").iloc[0]
                v = pd.to_numeric(g[c], errors="coerce")
                if pd.isna(a) or abs(a) < 1 or v.isna().any():
                    continue
                n += 1
                ok = abs(v.sum() - a) <= 0.03 * abs(a)
                t += ok
                l += abs(v.loc[4] - a) <= 0.03 * abs(a)
                if not ok and len(vi) < 4:
                    vi.append(f"{c}: tổng4q={v.sum():.0f} năm={a:.0f} q4={v.loc[4]:.0f}")
            print(f"  {yr}: n={n} khớp_tổng={t} khớp_q4={l}; lệch: {vi}")
