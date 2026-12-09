"""Dò vòng 7: tải từng tệp Excel/SDMX trên NSDP (kể cả tệp NHNN), xem kỳ dữ liệu mới nhất. Chỉ đọc."""
import re, io, time, urllib.request, html as H
from urllib.parse import urljoin, quote

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def fix(u):
    u = u.replace("\\", "/").replace("/./", "/")
    return quote(u, safe=":/?&=%")


def get(url, to=45):
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=to) as r:
            b = r.read()
            print(f"OK  {r.status} {len(b):>8}B {time.time()-t:4.1f}s {r.headers.get('Content-Type','')[:35]} {r.url[:150]}")
            return b
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code} {time.time()-t:4.1f}s {url[:150]}")
    except Exception as e:  # noqa: BLE001
        print(f"ERR {time.time()-t:4.1f}s {url[:150]} :: {e}")
    return b""


def clean(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def show(b):
    if b[:2] == b"PK":
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(b), data_only=True, read_only=True)
        for ws in wb.worksheets[:2]:
            rows = [r for r in ws.iter_rows(values_only=True) if any(x not in (None, "") for x in r)]
            print("   sheet", ws.title, len(rows))
            for row in rows[:10] + rows[-4:]:
                print("     ", [str(x)[:28] for x in row if x not in (None, "")][:14])
    elif b[:4] == b"\xd0\xcf\x11\xe0":
        import xlrd
        wb = xlrd.open_workbook(file_contents=b)
        ws = wb.sheet_by_index(0)
        print("   xls", ws.name, ws.nrows, ws.ncols)
        for r in list(range(min(10, ws.nrows))) + list(range(max(10, ws.nrows - 4), ws.nrows)):
            print("     ", [str(x)[:28] for x in ws.row_values(r) if x not in ("", None)][:14])
    elif b"Obs" in b[:200000] or b.lstrip()[:5] == b"<?xml":
        s = b.decode("utf-8", "ignore")
        series = re.findall(r"<Series\b([^>]*)>(.*?)</Series>", s, re.S)
        print("   SDMX series:", len(series))
        for attrs, body in series[:12]:
            obs = re.findall(r'TIME_PERIOD="([^"]+)"[^>]*OBS_VALUE="([^"]*)"', body)
            a = re.sub(r"\s+", " ", attrs)[:220]
            print("    ", a, "| n=", len(obs), "| cuối", obs[-2:])
    else:
        print("   text:", clean(b.decode("utf-8", "ignore"))[:400])


home = get("https://nsdp.nso.gov.vn/").decode("utf-8", "ignore")
rows = re.findall(r"<tr\b.*?</tr>", home, re.S | re.I)
for tr in rows:
    hrefs = re.findall(r'href="([^"]+)"', tr)
    hrefs = [h for h in hrefs if re.search(r"xls|xml|ShowProperty", h, re.I)]
    if not hrefs:
        continue
    label = clean(tr)[:160]
    if not re.search(r"giá|lãi|Lãi|Tỷ|CPI|tiền|Ngân hàng|NHNN|SBV|ShowProperty|hối đoái|Lạm", label + " ".join(hrefs)):
        continue
    print("\n######", label)
    for h in hrefs:
        u = fix(urljoin("https://nsdp.nso.gov.vn/", H.unescape(h)))
        b = get(u)
        if b:
            try:
                show(b)
            except Exception as e:  # noqa: BLE001
                print("   đọc lỗi", e, b[:120])
