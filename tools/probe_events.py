"""Dò endpoint lịch sự kiện (thưởng, chia tách, phát hành) của VCI cho CTP (thưởng 20%, GDKHQ 2026-10-20)."""
import json, sys
sys.path.insert(0, ".")
from vci_client import IQ, _req

S = sys.argv[1] if len(sys.argv) > 1 else "CTP"
urls = [
    f"{IQ}/company/{S}/events", f"{IQ}/company/{S}/event", f"{IQ}/company/{S}/corporate-actions",
    f"{IQ}/company/{S}/dividend", f"{IQ}/company/{S}/dividends", f"{IQ}/company/{S}/news",
    f"{IQ}/events?ticker={S}", f"{IQ}/company/events?ticker={S}", f"{IQ}/company/{S}/share-issue",
    f"{IQ}/company/{S}/events?page=0&size=20", f"{IQ}/company/details?ticker={S}",
    f"{IQ}/company/{S}/statistics-financial",
]
for u in urls:
    try:
        d = _req(u, retries=0)
        s = json.dumps(d, ensure_ascii=False)
        print("OK ", u.split("/v1/")[-1], len(s), s[:700].replace("\n", " "))
        if "share" in s.lower() or "event" in s.lower():
            for k in ("issueShare", "outstandingShare", "shareOutstanding", "listedShare", "eventCode", "exrightDate"):
                i = s.find(k)
                if i >= 0:
                    print("   ", k, "->", s[max(0, i - 50):i + 150])
    except Exception as e:  # noqa: BLE001
        print("ERR", u.split("/v1/")[-1], e)
