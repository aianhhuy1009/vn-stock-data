"""Dò nguồn lãi suất liên ngân hàng chính thức từ máy chủ Mỹ (chỉ dò, chưa tích hợp; Anh dặn 09/12/2026).
  1. data.sbv.gov.vn (dữ liệu mở NHNN): có trang, có API (CKAN?), có bộ dữ liệu lãi suất liên ngân hàng?
  2. sbv.gov.vn trang mới: trang lãi suất liên ngân hàng (giống trang tỷ giá đã dùng)?
In mã trạng thái, loại nội dung, đoạn chữ quanh từ khóa, liên kết liên quan, robots.txt, điều khoản sử dụng.
"""
from __future__ import annotations

import html as H
import re
import ssl
import time
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
KW = re.compile(r"liên ngân hàng|lien-ngan-hang|qua đêm|interbank|lãi suất|lai-suat|l%C3%A3i|điều khoản|bản quyền|"
                r"giấy phép|license|api", re.I)
CTX = ssl.create_default_context()
DA_XEM: set[str] = set()


def lay(url, n=2500, timeout=25):
    if url in DA_XEM:
        return None
    DA_XEM.add(url)
    time.sleep(1.5)  # NHNN chặn khi gọi dồn
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "vi,en"})
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            b = r.read(3_000_000)
            print(f"\n=== {url}\n    {r.status} {r.headers.get('Content-Type')} {len(b)}B {time.time()-t0:.1f}s -> {r.geturl()}")
            return b.decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        print(f"\n=== {url}\n    LỖI {type(e).__name__}: {str(e)[:200]} ({time.time()-t0:.1f}s)")
        return None


def chu(html):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s)))


def tom_tat(url, html, n_doan=8, n_link=40):
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    print("    title:", (m.group(1).strip() if m else "")[:150])
    t = chu(html)
    doan = 0
    for k in re.finditer(r"liên ngân hàng|qua đêm|interbank", t, re.I):
        print("    …", t[max(0, k.start() - 200):k.end() + 300])
        doan += 1
        if doan >= n_doan:
            break
    links = []
    for href, txt in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, re.S | re.I):
        txt = chu(txt).strip()
        full = urllib.parse.urljoin(url, H.unescape(href))
        if KW.search(urllib.parse.unquote(full)) or KW.search(txt):
            links.append((txt[:80], full))
    for txt, full in list(dict.fromkeys(links))[:n_link]:
        print(f"    [link] {txt} -> {full}")
    return [f for _, f in links]


def main():
    # ---- 1. data.sbv.gov.vn
    for u in ["https://data.sbv.gov.vn/robots.txt", "https://data.sbv.gov.vn/", "http://data.sbv.gov.vn/"]:
        h = lay(u)
        if h:
            print(h[:1500] if u.endswith("robots.txt") else "")
            if not u.endswith("robots.txt"):
                tom_tat(u, h)
    for u in ["https://data.sbv.gov.vn/api/3/action/package_list",
              "https://data.sbv.gov.vn/api/3/action/package_search?q=" + urllib.parse.quote("lãi suất liên ngân hàng"),
              "https://data.sbv.gov.vn/dataset", "https://data.sbv.gov.vn/api"]:
        h = lay(u)
        if h:
            print("   ", h[:1500].replace("\n", " "))
    # ---- 2. sbv.gov.vn
    h = lay("https://sbv.gov.vn/robots.txt")
    if h:
        print(h[:1500])
    ung = []
    for u in ["https://sbv.gov.vn/", "https://www.sbv.gov.vn/",
              "https://sbv.gov.vn/" + urllib.parse.quote("lãi-suất"),
              "https://sbv.gov.vn/" + urllib.parse.quote("lãi-suất-liên-ngân-hàng"),
              "https://sbv.gov.vn/" + urllib.parse.quote("lãi-suất-thị-trường-liên-ngân-hàng"),
              "https://sbv.gov.vn/" + urllib.parse.quote("tỷ-giá")]:
        h = lay(u)
        if h:
            ung += tom_tat(u, h)
    # đi theo liên kết có chữ liên ngân hàng / lãi suất (tối đa 8 trang)
    ung = [u for u in dict.fromkeys(ung) if "sbv.gov.vn" in u and re.search(
        r"li[eê]n|lai|l%C3%A3i|l%c3%a3i|interbank|qua", urllib.parse.unquote(u), re.I)]
    for u in ung[:8]:
        h = lay(u)
        if h:
            tom_tat(u, h, n_link=15)
    # trang điều khoản / bản quyền
    for u in ["https://sbv.gov.vn/" + urllib.parse.quote("điều-khoản-sử-dụng"), "https://data.sbv.gov.vn/terms"]:
        h = lay(u)
        if h:
            t = chu(h)
            i = max(t.lower().find("điều khoản"), 0)
            print("    ", t[i:i + 1200])
    # ---- 3. trang cũ (đối chứng)
    lay("https://dttktt.sbv.gov.vn/webcenter/portal/vi/menu/rm/ls/lsttlnh", timeout=15)


if __name__ == "__main__":
    main()
