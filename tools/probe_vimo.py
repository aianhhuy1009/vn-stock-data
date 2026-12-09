"""Dò khả năng lấy tự động số vĩ mô từ nguồn chính thức (NHNN, Cục Thống kê) + Vietstock, WiData.
Chạy trên máy chủ Mỹ (GitHub Actions) để giống Render Oregon. Chỉ đọc, mỗi URL 1 lần."""
import re, sys, time, json, urllib.request, urllib.error, ssl

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
CTX = ssl.create_default_context()
CTX_NOVERIFY = ssl._create_unverified_context()


def get(url, n=600, verify=True):
    t = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "vi,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=CTX if verify else CTX_NOVERIFY) as r:
            b = r.read()
            print(f"OK  {r.status} {len(b):>8}B {time.time()-t:4.1f}s {r.headers.get('Content-Type','')[:40]} {url}")
            return b
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code} {time.time()-t:4.1f}s {url} :: {e.read()[:200]!r}")
    except Exception as e:  # noqa: BLE001
        print(f"ERR {time.time()-t:4.1f}s {url} :: {type(e).__name__} {e}")
        if verify and "CERTIFICATE" in str(e).upper():
            print("   (thử lại không kiểm chứng chỉ chỉ để biết trang có phản hồi)")
            return get(url, n, verify=False)
    return None


def links(b, pat):
    s = b.decode("utf-8", "ignore")
    out = sorted(set(re.findall(r'href="([^"]+)"', s)))
    return [u for u in out if re.search(pat, u, re.I)]


def text(b, n=800):
    s = b.decode("utf-8", "ignore")
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s)[:n]


print("===== robots.txt")
for h in ("https://www.sbv.gov.vn", "https://sbv.gov.vn", "https://www.nso.gov.vn", "https://finance.vietstock.vn", "https://widata.vn"):
    b = get(h + "/robots.txt")
    if b:
        print("   ", b[:700].decode("utf-8", "ignore").replace("\n", " | "))

print("===== NHNN trang chủ")
for home in ("https://www.sbv.gov.vn/", "https://sbv.gov.vn/vi/", "https://sbv.gov.vn/"):
    b = get(home)
    if b:
        for u in links(b, r"ty-gia|lai-suat|lien-ngan|thong-ke|tygia|laisuat|thi-truong")[:60]:
            print("   link", u)
        i = b.decode("utf-8", "ignore").lower().find("tỷ giá trung tâm")
        print("   ctx tỷ giá trung tâm:", text(b[max(0, i-3000):i+3000], 600) if i >= 0 else "không thấy")
        break

for u in ("https://sbv.gov.vn/vi/ty-gia", "https://sbv.gov.vn/vi/ty-gia-trung-tam", "https://sbv.gov.vn/vi/lai-suat",
          "https://sbv.gov.vn/vi/lai-suat-thi-truong-lien-ngan-hang", "https://sbv.gov.vn/vi/lai-suat-dieu-hanh",
          "https://www.sbv.gov.vn/webcenter/portal/vi/menu/rm/ty-gia", "https://sbv.gov.vn/documents/d/sbv_portal/580116"):
    b = get(u)
    if b:
        print("   text:", text(b, 500))
        for l in links(b, r"ty-gia|lai-suat|lien-ngan|api|json|\.xls|\.pdf|documents")[:25]:
            print("   link", l)

print("===== Cục Thống kê")
b = get("https://www.nso.gov.vn/cpi-vi/")
if b:
    for l in links(b, r"chi-so-gia-tieu-dung")[:6]:
        print("   post", l)
for u in ("https://www.nso.gov.vn/wp-json/wp/v2/posts?search=chi%20so%20gia%20tieu%20dung&per_page=3&_fields=id,date,link,title",
          "https://www.nso.gov.vn/feed/", "https://www.nso.gov.vn/cpi-vi/feed/"):
    b = get(u)
    if b:
        print("   ", b[:900].decode("utf-8", "ignore").replace("\n", " "))
post = "https://www.nso.gov.vn/tin-tuc-thong-ke/2026/12/chi-so-gia-tieu-dung-chi-so-gia-vang-va-chi-so-gia-do-la-my-thang-muoi-mot-va-muoi-mot-thang-nam-2026/"
b = get(post)
if b:
    for l in links(b, r"\.xlsx?|\.docx?|\.pdf"):
        print("   file", l)
    s = text(b, 200000)
    i = s.find("Chỉ số giá tiêu dùng (CPI)")
    print("   đoạn CPI:", s[i:i+700] if i >= 0 else s[:400])
x = get("https://www.nso.gov.vn/wp-content/uploads/2026/12/So-lieu-CPI-chi-so-gia-vang-chi-so-gia-USD-thang-11-va-11-thang-2026.xlsx")
if x:
    try:
        import io, openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(x), data_only=True)
        for ws in wb.worksheets[:4]:
            print("   sheet", ws.title, ws.max_row, ws.max_column)
            for row in ws.iter_rows(min_row=1, max_row=14, values_only=True):
                vals = [v for v in row if v not in (None, "")]
                if vals:
                    print("     ", vals[:9])
    except Exception as e:  # noqa: BLE001
        print("   xlsx lỗi", e)

print("===== Vietstock, WiData")
for u in ("https://finance.vietstock.vn/vi-mo/du-lieu", "https://finance.vietstock.vn/dieu-khoan-su-dung",
          "https://widata.vn/", "https://mcp.widata.vn/mcp"):
    b = get(u)
    if b and "dieu-khoan" in u:
        s = text(b, 100000)
        for k in ("sao chép", "thu thập", "tự động", "robot", "crawl", "thương mại"):
            i = s.lower().find(k)
            if i >= 0:
                print("   ", k, "->", s[max(0, i-200):i+250])
