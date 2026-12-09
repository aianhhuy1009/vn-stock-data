"""Dò vòng 2: trang thống kê NHNN (tỷ giá trung tâm, lãi suất liên ngân hàng, lãi suất điều hành). Chỉ đọc."""
import re, io, time, json, urllib.request, urllib.error, html as H

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def get(url):
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25) as r:
            b = r.read()
            print(f"OK  {r.status} {len(b):>8}B {time.time()-t:4.1f}s {r.headers.get('Content-Type','')[:45]} {url}")
            return b
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code} {url}")
    except Exception as e:  # noqa: BLE001
        print(f"ERR {url} :: {e}")
    return None


def text(b):
    s = b.decode("utf-8", "ignore")
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", H.unescape(s))


def around(s, keys, w=500, maxn=3):
    for k in keys:
        n = 0
        for m in re.finditer(re.escape(k), s, re.I):
            print(f"   [{k}] ...{s[max(0, m.start()-150):m.start()+w]}")
            n += 1
            if n >= maxn:
                break


def xlsx(b, rows=14):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(b), data_only=True)
    for ws in wb.worksheets[:3]:
        print("   sheet", ws.title, ws.max_row, ws.max_column)
        for row in ws.iter_rows(min_row=1, max_row=rows, values_only=True):
            v = [x for x in row if x not in (None, "")]
            if v:
                print("     ", v[:10])


home = get("https://www.sbv.gov.vn/")
if home:
    s = text(home)
    around(s, ["Tỷ giá trung tâm", "Lãi suất tái cấp vốn", "liên ngân hàng", "Lãi suất", "USD"], 600, 2)
    raw = home.decode("utf-8", "ignore")
    for m in sorted(set(re.findall(r'["\'](/o/[^"\']+|/api/[^"\']+|[^"\']*(?:tygia|ty-gia|exchange|laisuat|interest)[^"\']*)["\']', raw, re.I)))[:40]:
        print("   ref", m[:200])

for u in ("https://sbv.gov.vn/vi/du-lieu-thong-ke", "https://sbv.gov.vn/vi/thong-ke-mot-so-chi-tieu-co-ban"):
    b = get(u)
    if not b:
        continue
    s = text(b)
    i = s.find("Skip to Main Content")
    around(s, ["Tỷ giá", "Lãi suất", "liên ngân hàng", "tái cấp vốn"], 500, 3)
    raw = b.decode("utf-8", "ignore")
    ls = sorted(set(re.findall(r'href="([^"]+)"', raw)))
    for l in ls:
        if re.search(r"documents|ty-gia|lai-suat|lien-ngan|thong-ke|\.xls|\.pdf", l, re.I) and "sbv_portal/" not in l[-12:]:
            print("   link", l[:220])
    for m in sorted(set(re.findall(r'["\'](/o/[^"\']{5,160})["\']', raw)))[:30]:
        print("   ref", m)

b = get("https://sbv.gov.vn/documents/d/sbv_portal/580116")
if b:
    xlsx(b, 20)

for u in ("https://sbv.gov.vn/o/headless-delivery/v1.0/sites/20117/structured-contents?search=t%E1%BB%B7%20gi%C3%A1%20trung%20t%C3%A2m&pageSize=3",
          "https://sbv.gov.vn/sitemap.xml"):
    b = get(u)
    if b:
        s = b.decode("utf-8", "ignore")
        print("   ", s[:600].replace("\n", " "))
        for l in re.findall(r"<loc>([^<]*(?:ty-gia|lai-suat|thong-ke|lien-ngan)[^<]*)</loc>", s, re.I)[:40]:
            print("   loc", l)
