"""Dò vòng 5: lãi suất trên cổng mới sbv.gov.vn (trang Lãi suất, bản tin hoạt động ngân hàng trong tuần). Chỉ đọc."""
import re, io, time, urllib.request, html as H
from urllib.parse import urljoin

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def get(url, raw=False):
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40) as r:
            b = r.read()
            print(f"OK  {r.status} {len(b):>8} {time.time()-t:4.1f}s {r.headers.get('Content-Type','')[:30]} {url[:150]}")
            return b if raw else b.decode("utf-8", "ignore")
    except Exception as e:  # noqa: BLE001
        print(f"ERR {time.time()-t:4.1f}s {url[:150]} :: {e}")
    return b"" if raw else ""


def clean(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


home = get("https://www.sbv.gov.vn/")
pages = {}
for href, inner in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', home, re.S | re.I):
    t = clean(inner)
    if t in ("Lãi suất", "Thông tin về hoạt động ngân hàng trong tuần", "Nghiệp vụ thị trường mở", "Hoạt động thị trường tiền tệ"):
        pages.setdefault(t, urljoin("https://sbv.gov.vn/", H.unescape(href)))
print(pages)
from urllib.parse import quote, urlsplit, urlunsplit
def enc(u):
    p = urlsplit(u); return urlunsplit((p.scheme, p.netloc, quote(p.path), p.query, p.fragment))

for t, u in pages.items():
    b = get(enc(u))
    s = clean(b)
    k = s.find("Lãnh đạo NHNN qua các thời kỳ", s.find("Lãnh đạo NHNN qua các thời kỳ") + 10)
    print(f"   [{t}] {s[k:k+1500] if k > 0 else s[-1500:]}")
    arts = sorted(set(re.findall(r'href="(https://sbv\.gov\.vn/w/[^"]+|/w/[^"]+)"', b)))[:8]
    for a in arts:
        print("   bài", H.unescape(a)[:200])
    if t == "Thông tin về hoạt động ngân hàng trong tuần" and arts:
        a = enc(urljoin("https://sbv.gov.vn/", H.unescape(arts[0])))
        bb = get(a)
        ss = clean(bb)
        for kk in ("liên ngân hàng", "qua đêm", "Qua đêm", "lãi suất"):
            for m in list(re.finditer(kk, ss))[:2]:
                print(f"   <{kk}> {ss[max(0,m.start()-300):m.start()+600]}")
        for l in sorted(set(re.findall(r'href="([^"]*documents/20117[^"]*)"', bb)))[:5]:
            print("   pdf", l[:200])
            pdf = get(enc(urljoin("https://sbv.gov.vn/", H.unescape(l))), raw=True)
            if pdf[:4] == b"%PDF":
                try:
                    from pypdf import PdfReader
                    txt = " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(pdf)).pages[:3])
                    txt = re.sub(r"\s+", " ", txt)
                    i = txt.lower().find("liên ngân hàng")
                    print("   PDF text:", txt[max(0, i-300):i+1500] if i >= 0 else txt[:1500])
                except Exception as e:  # noqa: BLE001
                    print("   pdf lỗi", e)
            break
