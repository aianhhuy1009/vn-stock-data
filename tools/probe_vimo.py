"""Tải mẫu thật (tỷ giá NHNN, bài CPI Cục Thống kê, file Excel CPI tháng 10 và 11/2026) để làm dữ liệu test offline. Chỉ đọc."""
import os, sys, time, json, urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
OUT = sys.argv[1] if len(sys.argv) > 1 else "mau"
os.makedirs(OUT, exist_ok=True)


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=40) as r:
        return r.read()


urls = {
    "ty_gia.html": "https://sbv.gov.vn/t%E1%BB%B7-gi%C3%A1",
    "wp_cpi.json": "https://www.nso.gov.vn/wp-json/wp/v2/posts?search=ch%E1%BB%89%20s%E1%BB%91%20gi%C3%A1%20ti%C3%AAu%20d%C3%B9ng&per_page=6&_fields=id,date,modified,link,title,content",
    "cpi_2026_11.xlsx": "https://www.nso.gov.vn/wp-content/uploads/2026/12/So-lieu-CPI-chi-so-gia-vang-chi-so-gia-USD-thang-11-va-11-thang-2026.xlsx",
}
for name, u in urls.items():
    b = get(u)
    open(os.path.join(OUT, name), "wb").write(b)
    print(name, len(b))
    time.sleep(2)
posts = json.load(open(os.path.join(OUT, "wp_cpi.json")))
import re
for p in posts:
    t = re.sub("<[^>]+>", "", p["title"]["rendered"])
    links = re.findall(r'href="([^"]+\.xlsx)"', p["content"]["rendered"])
    print(p["date"], t[:90], links)
    if "Mười v" in t or "tháng Mười và" in t.lower() or "muoi-va-muoi-thang" in p["link"]:
        if links:
            b = get(links[0]); open(os.path.join(OUT, "cpi_2026_10.xlsx"), "wb").write(b); print("cpi_2026_10", len(b))
