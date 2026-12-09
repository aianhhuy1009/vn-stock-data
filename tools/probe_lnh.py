"""Dò nguồn lãi suất liên ngân hàng chính thức từ máy chủ Mỹ, lượt 2 (chỉ dò, chưa tích hợp; Anh dặn 09/12/2026).
Lượt 1: trang mới https://sbv.gov.vn/vi/lãi-suất-thị-trường-liên-ngân-hàng trả 200 nhưng chưa thấy số;
data.sbv.gov.vn là ứng dụng một trang (Angular), /api/3 (CKAN) 404. NHNN chặn 403 "No server" khi gọi dồn.
Lượt 2: đọc kỹ nội dung chính, biểu mẫu, đường gọi dữ liệu ẩn; đọc file JS của data.sbv.gov.vn tìm đường API.
"""
from __future__ import annotations

import html as H
import re
import ssl
import time
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
CTX = ssl.create_default_context()
Q = urllib.parse.quote


def lay(url, cho=6, timeout=25, raw=False):
    time.sleep(cho)  # NHNN chặn khi gọi dồn
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "vi,en"})
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            b = r.read(6_000_000)
            print(f"\n=== {url}\n    {r.status} {r.headers.get('Content-Type')} {len(b)}B {time.time()-t0:.1f}s -> {r.geturl()}")
            return b if raw else b.decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        print(f"\n=== {url}\n    LỖI {type(e).__name__}: {str(e)[:200]} ({time.time()-t0:.1f}s)")
        return None


def chu(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s)))


def soi(url, h):
    t = chu(h)
    i = t.find("Tìm kiếm Từ ngày")
    if i < 0:
        i = t.find("Lãi suất thị trường liên ngân hàng Tìm")
    print("    NỘI DUNG CHÍNH:", t[max(0, i - 100):i + 2500] if i >= 0 else "(không thấy mốc)")
    for m in re.finditer(r"<form[^>]*>", h, re.I):
        print("    [form]", m.group(0)[:300])
    for m in re.finditer(r'<input[^>]+name="([^"]+)"[^>]*>', h, re.I):
        if "_lai" in m.group(1).lower() or "date" in m.group(1).lower() or "ngay" in m.group(1).lower() or "p_p" in m.group(1):
            print("    [input]", m.group(0)[:250])
    seen = set()
    for m in re.finditer(r"(p_p_id=[^&\"'\s]+|p_p_resource_id=[^&\"'\s]+|/o/[A-Za-z0-9_\-/.]+|/api/[A-Za-z0-9_\-/.]+|"
                         r"[A-Za-z0-9_\-/.:]+\.(?:json|xlsx|xls|csv|xml)\b|portlet_[A-Za-z0-9_]+)", h):
        v = m.group(0)
        if v not in seen and len(seen) < 60:
            seen.add(v)
            print("    [đường]", v[:200])
    for m in re.finditer(r"<table[^>]*>.*?</table>", h, re.S | re.I):
        print("    [bảng]", chu(m.group(0))[:800])
    for kw in ("Bản quyền", "bản quyền", "ghi rõ nguồn", "Ghi rõ nguồn", "trích dẫn"):
        j = t.find(kw)
        if j >= 0:
            print(f"    [{kw}]", t[max(0, j - 150):j + 250])
            break


def main():
    u = "https://sbv.gov.vn/vi/" + Q("lãi-suất-thị-trường-liên-ngân-hàng")
    h = lay(u, cho=0)
    if h:
        soi(u, h)
        open("/tmp/lnh.html", "w").write(h)
    for slug in ("lãi-suất-nhnn-quy-định", "lãi-suất1"):
        u = "https://sbv.gov.vn/vi/" + Q(slug)
        h = lay(u)
        if h:
            soi(u, h)
    # data.sbv.gov.vn: ứng dụng Angular -> tìm file main.*.js, đọc đường API
    h = lay("https://data.sbv.gov.vn/", cho=1)
    if h:
        js = re.findall(r'src="([^"]+\.js)"', h)
        print("    scripts:", js)
        for s in [x for x in js if "main" in x][:1]:
            b = lay(urllib.parse.urljoin("https://data.sbv.gov.vn/", s), cho=1)
            if b:
                api = sorted(set(re.findall(r"[\"'`](https?://[^\"'`\s]{6,120}|/api[^\"'`\s]{0,120})[\"'`]", b)))
                print("    đường API trong JS:", len(api))
                for a in api[:80]:
                    print("      ", a)
                for kw in ("lien-ngan-hang", "liên ngân hàng", "interbank", "lai-suat", "lãi suất", "dataset", "dieu-khoan"):
                    for m in list(re.finditer(re.escape(kw), b, re.I))[:3]:
                        print(f"    [{kw}]", b[max(0, m.start() - 150):m.end() + 150].replace("\n", " "))


if __name__ == "__main__":
    main()
