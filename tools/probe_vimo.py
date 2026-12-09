"""Dò vòng 3: tìm đúng trang Tỷ giá trung tâm, Lãi suất NHNN quy định, Lãi suất liên ngân hàng trên sbv.gov.vn. Chỉ đọc."""
import re, time, urllib.request, urllib.error, html as H
from urllib.parse import urljoin

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def get(url):
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25) as r:
            b = r.read().decode("utf-8", "ignore")
            print(f"OK  {r.status} {len(b):>8} {time.time()-t:4.1f}s {url[:160]}")
            return b
    except Exception as e:  # noqa: BLE001
        print(f"ERR {url[:160]} :: {e}")
    return ""


def clean(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


home = get("https://www.sbv.gov.vn/")
i = home.find("tyGiaValues")
print("---- JS biểu đồ tỷ giá trang chủ:")
print(re.sub(r"\s+", " ", home[max(0, i-1500):i+1200]))
j = home.find("25,694")
print("---- quanh ô tỷ giá:", re.sub(r"\s+", " ", home[max(0, j-1500):j+400]) if j > 0 else "-")

anchors = re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', home, re.S | re.I)
want = {}
for href, inner in anchors:
    t = clean(inner)
    if re.search(r"Tỷ giá trung tâm|Lãi suất NHNN quy định|Lãi suất thị trường liên ngân hàng|Tỷ giá tham khảo|Diễn biến tỷ giá|Xem chi tiết", t):
        u = urljoin("https://sbv.gov.vn/", H.unescape(href))
        print("A", t[:90], "->", u[:200])
        if "Xem chi tiết" not in t or "ty" in u.lower():
            want.setdefault(t[:40], u)

for t, u in list(want.items())[:8]:
    b = get(u)
    if not b:
        continue
    s = clean(b)
    k = s.find("Trang chủ ×")
    body = s[k + 2000:] if k > 0 else s
    for key in ("Tỷ giá trung tâm", "Lãi suất", "Qua đêm", "Tái cấp vốn", "Ngày", "USD"):
        for m in list(re.finditer(re.escape(key), body))[:2]:
            print(f"   [{key}] {body[max(0, m.start()-120):m.start()+450]}")
    for l in sorted(set(re.findall(r'href="([^"]*(?:documents/|\.xls|\.pdf|asset_publisher)[^"]*)"', b)))[:12]:
        if "sbv_portal/" in l and len(l) < 60:
            continue
        print("   link", H.unescape(l)[:220])
    for m in sorted(set(re.findall(r'(/o/[a-zA-Z-]+/[^"\'\s]*(?:api|rate|ty|lai)[^"\'\s]*)', b, re.I)))[:10]:
        print("   api?", m[:200])
