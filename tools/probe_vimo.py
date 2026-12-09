"""In mẫu thật (base64) ra log để làm dữ liệu test offline: đoạn HTML tỷ giá NHNN, danh sách bài CPI, trang bài, Excel CPI."""
import base64, gzip, re, sys, time, urllib.request
sys.path.insert(0, ".")
from vi_mo import nguon_nso

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40) as r:
        return r.read()


def dump(name, b):
    z = base64.b64encode(gzip.compress(b, mtime=0)).decode()
    print(f"@@BEGIN {name} {len(b)}")
    for i in range(0, len(z), 200):
        print("@@" + z[i:i + 200])
    print(f"@@END {name}")


h = get("https://sbv.gov.vn/t%E1%BB%B7-gi%C3%A1").decode("utf-8", "ignore")
i = h.find("công bố tỷ giá trung tâm")
dump("ty_gia_doan.html", h[max(0, i - 4000):i + 12000].encode())
time.sleep(2)
w = get(nguon_nso.WP)
dump("wp_cpi.json", w)
import json
bai = nguon_nso.tim_bai(json.loads(w))
print("BAI", [(b["published_at"], b["url"]) for b in bai])
p = get(bai[0]["url"]).decode("utf-8", "ignore")
links = re.findall(r'<a [^>]*href="[^"]+\.(?:xlsx|docx)"[^>]*>.*?</a>', p, re.S)
dump("bai_cpi_links.html", "\n".join(links).encode())
x = nguon_nso.link_excel(p)
print("XLSX", x)
dump("cpi.xlsx", get(x))
# bài tháng trước (để test bài cũ)
for b in bai[1:2]:
    pp = get(b["url"]).decode("utf-8", "ignore")
    xx = nguon_nso.link_excel(pp)
    print("XLSX_TRUOC", b["published_at"], xx)
    if xx:
        dump("cpi_truoc.xlsx", get(xx))
