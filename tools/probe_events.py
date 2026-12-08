"""Dò endpoint lịch sự kiện (thưởng, chia tách, phát hành) của VCI cho CTP (thưởng 20%, GDKHQ 2026-10-20)."""
import json, sys
sys.path.insert(0, ".")
from vci_client import IQ, _req

S = sys.argv[1] if len(sys.argv) > 1 else "CTP"
B = f"{IQ}/events?ticker={S}"
urls = [B + q for q in (
    "&fromDate=20260101&toDate=20261231", "&fromDate=2026-01-01&toDate=2026-12-31",
    "&fromDate=2026-01-01T00:00:00&toDate=2026-12-31T00:00:00", "&from=2026-01-01&to=2026-12-31",
    "&fromDate=2026-01-01&toDate=2026-12-31&page=0&size=50", "&eventCode=DIV,ISS&fromDate=20260101&toDate=20261231",
    "&fromDate=1735689600000&toDate=1798761600000")]
for u in urls:
    try:
        d = _req(u, retries=0)
        s = json.dumps(d, ensure_ascii=False)
        print("OK ", u.split("/v1/")[-1], len(s), s[:1500].replace("\n", " "))
        if "share" in s.lower() or "event" in s.lower():
            for k in ("issueShare", "outstandingShare", "shareOutstanding", "listedShare", "eventCode", "exrightDate"):
                i = s.find(k)
                if i >= 0:
                    print("   ", k, "->", s[max(0, i - 50):i + 150])
    except Exception as e:  # noqa: BLE001
        print("ERR", u.split("/v1/")[-1], e)
