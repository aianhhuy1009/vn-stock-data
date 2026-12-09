"""Dò vòng 6: NSDP (nsdp.nso.gov.vn), tệp Excel/SDMX tỷ giá, lãi suất, CPI. Chỉ đọc."""
import re, io, time, socket, urllib.request, html as H
from urllib.parse import urljoin, urlsplit

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def get(url, to=40):
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=to) as r:
            b = r.read()
            print(f"OK  {r.status} {len(b):>8}B {time.time()-t:4.1f}s {r.headers.get('Content-Type','')[:40]} {r.url[:170]}")
            return b
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code} {time.time()-t:4.1f}s {url[:170]}")
    except Exception as e:  # noqa: BLE001
        print(f"ERR {time.time()-t:4.1f}s {url[:170]} :: {e}")
    return b""


def clean(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def show(b, url):
    head = b[:300]
    if b[:2] == b"PK":
        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(b), data_only=True, read_only=True)
            for ws in wb.worksheets[:2]:
                print("   sheet", ws.title)
                rows = list(ws.iter_rows(values_only=True))
                for row in rows[:12] + [("...",)] + rows[-6:]:
                    v = [x for x in row if x not in (None, "")]
                    if v:
                        print("     ", [str(x)[:40] for x in v[:12]])
        except Exception as e:  # noqa: BLE001
            print("   xlsx lỗi", e)
    elif b[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        try:
            import xlrd
            wb = xlrd.open_workbook(file_contents=b)
            ws = wb.sheet_by_index(0)
            print("   xls", ws.name, ws.nrows, ws.ncols)
            for r in list(range(min(12, ws.nrows))) + list(range(max(12, ws.nrows - 6), ws.nrows)):
                v = [str(x)[:40] for x in ws.row_values(r) if x not in ("", None)]
                if v:
                    print("     ", v[:12])
        except Exception as e:  # noqa: BLE001
            print("   xls lỗi", e)
    elif b.lstrip()[:1] == b"<" and b"<html" not in b[:500].lower():
        s = b.decode("utf-8", "ignore")
        print("   XML", re.sub(r"\s+", " ", s[:800]))
        obs = re.findall(r'<(?:\w+:)?Obs\b[^>]*>', s)
        print("   số Obs:", len(obs), "| cuối:", obs[-3:] if obs else "")
        if not obs:
            print("   đuôi:", re.sub(r"\s+", " ", s[-800:]))
    else:
        print("   text:", clean(b.decode("utf-8", "ignore"))[:600])


for host in ("nsdp.nso.gov.vn",):
    try:
        ip = socket.gethostbyname(host); print("DNS", host, ip)
    except Exception as e:  # noqa: BLE001
        print("DNS lỗi", e)

seen = set()
pages = ["https://nsdp.nso.gov.vn/", "https://nsdp.nso.gov.vn/index.htm", "http://nsdp.nso.gov.vn/"]
files = []
for p in pages:
    b = get(p)
    if not b:
        continue
    s = b.decode("utf-8", "ignore")
    print("   tiêu đề:", clean(s)[:300])
    for href, inner in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', s, re.S | re.I):
        u = urljoin(p, H.unescape(href))
        t = clean(inner)
        if u in seen:
            continue
        seen.add(u)
        print("   A", t[:50], "->", u[:200])
        if re.search(r"xls|sdmx|xml|excel|metadata|\.csv", u + " " + t, re.I):
            files.append((t, u))
    break

# trang con có thể nằm theo nhóm
row_ctx = []
for t, u in files[:60]:
    if re.search(r"exchange|rate|interest|cpi|price|tỷ|lãi|giá|er_|ir_|EXR|INR|CPI|lsu|tygia", u + t, re.I) or len(files) < 40:
        b = get(u)
        if b:
            show(b, u)
