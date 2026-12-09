"""Dò lần 3 (bản v2.1 bộ FA công ty chứng khoán): in chuỗi quý thô của các trường cần dùng, mỗi mã một dòng JSON,
để tính ROE 5 năm, tự doanh đã/chưa thực hiện, dự phòng cho vay, và kiểm SHS, HCM. Chỉ để dò."""
import json, sys, time, urllib.request
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Referer": "https://trading.vietcap.com.vn/",
     "Origin": "https://trading.vietcap.com.vn"}
IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
F = {
    "INCOME_STATEMENT": ["isa1", "isa11", "isa16", "isa20", "isa22", "iss115", "iss116", "iss117", "iss118", "iss120",
                         "iss124", "iss125", "iss126", "iss127", "iss148", "iss153", "iss154", "iss168"],
    "BALANCE_SHEET": ["bsa7", "bsa8", "bsa53", "bsa54", "bsa78", "bsa80", "bss215", "bss217", "bss218", "bss219",
                      "bss220", "bss221", "bss222", "bss224", "bss225", "bss226", "bss238", "bss242", "bss250"],
    "NOTE": ["nos287", "nos289", "nos309", "nos340", "nos445", "nos446", "nos447", "nos448", "nos494", "nos498",
             "nos505", "nos510", "nos512", "nos515", "nos520", "nos521", "nos522", "nos541", "nos542", "nos543",
             "nos544", "nos545", "nos546", "nos547", "nos486", "nos487"],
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
    st = (get(f"{IQ}/company/{sym}/statistics-financial") or {}).get("data") or []
    out["stat"] = sorted([[x.get("yearReport"), x.get("quarter"), x.get("roe"), x.get("roa"), x.get("pb")] for x in st],
                         key=lambda r: (r[0] or 0, r[1] or 0))
    for sec, fs in F.items():
        d = (get(f"{IQ}/company/{sym}/financial-statement?section={sec}") or {}).get("data") or {}
        qs = [x for x in d.get("quarters") or [] if str(x.get("lengthReport")) in ("1", "2", "3", "4")]
        qs.sort(key=lambda x: (x.get("yearReport"), x.get("lengthReport")))
        out[sec] = {"ky": [f"{x.get('yearReport')}Q{x.get('lengthReport')}" for x in qs[-28:]]}
        for f in fs:
            out[sec][f] = [x.get(f) for x in qs[-28:]]
    print("JSON " + json.dumps(out, ensure_ascii=False))
