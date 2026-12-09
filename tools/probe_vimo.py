"""Dò vòng 4: trang tỷ giá sbv.gov.vn/tỷ-giá, cổng cũ dttktt.sbv.gov.vn (lãi suất), bài diễn biến tỷ giá tuần. Chỉ đọc."""
import re, time, socket, urllib.request, html as H
from urllib.parse import quote

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def get(url, to=60):
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=to) as r:
            b = r.read().decode("utf-8", "ignore")
            print(f"OK  {r.status} {len(b):>8} {time.time()-t:4.1f}s {url[:150]}")
            return b
    except Exception as e:  # noqa: BLE001
        print(f"ERR {time.time()-t:4.1f}s {url[:150]} :: {e}")
    return ""


def clean(s):
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


for host in ("dttktt.sbv.gov.vn", "www.sbv.gov.vn"):
    try:
        ip = socket.gethostbyname(host)
        print("DNS", host, ip)
        for port in (443, 80):
            s = socket.socket(); s.settimeout(15); t = time.time()
            try:
                s.connect((ip, port)); print(f"   TCP {port} mở {time.time()-t:.1f}s")
            except Exception as e:  # noqa: BLE001
                print(f"   TCP {port} lỗi {e}")
            finally:
                s.close()
    except Exception as e:  # noqa: BLE001
        print("DNS lỗi", host, e)

for u in ("http://dttktt.sbv.gov.vn/webcenter/portal/vi/menu/rm/ls/lsttlnh",
          "https://dttktt.sbv.gov.vn/webcenter/portal/vi/menu/rm/ls/lsttlnh"):
    b = get(u, 40)
    if b:
        s = clean(b)
        for k in ("Qua đêm", "Ngày áp dụng", "Lãi suất bình quân"):
            i = s.find(k)
            if i >= 0:
                print(f"   [{k}] {s[max(0,i-200):i+700]}")

b = get("https://sbv.gov.vn/" + quote("tỷ-giá"))
if b:
    s = clean(b)
    for k in ("Tỷ giá trung tâm", "USD", "Ngày", "áp dụng"):
        for m in list(re.finditer(re.escape(k), s))[2:5]:
            print(f"   [{k}] {s[max(0,m.start()-150):m.start()+500]}")
    for m in sorted(set(re.findall(r'(/o/[^"\'\s]+)', b)))[:80]:
        if not re.search(r"\.(css|js|png|jpg|svg)|adaptive-media|frontend|classic-theme|__liferay__", m):
            print("   o", m[:200])
    for m in re.findall(r"(?:fetch|ajax|url)\s*[:(]\s*['\"]([^'\"]+)['\"]", b)[:20]:
        print("   xhr", m[:200])
