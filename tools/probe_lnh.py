"""Dò nguồn lãi suất liên ngân hàng chính thức từ máy chủ Mỹ, lượt 3 (chỉ dò, chưa tích hợp; Anh dặn 09/12/2026).
Lượt 2: https://sbv.gov.vn/vi/lãi-suất1 có sẵn bảng HTML: lãi suất NHNN quy định + lãi suất BQ liên ngân hàng
(Qua đêm, 1 tuần, 2 tuần, 1, 3, 6, 9 tháng, doanh số). Trang /vi/lãi-suất-thị-trường-liên-ngân-hàng dựng bảng bằng
JS (Liferay, trường thoihan, laiSuatBQLienNganHang, doanhSo). data.sbv.gov.vn có chặn bot (Imperva), không thấy API.
Lượt 3: lấy ngày áp dụng của bảng, ghi chú, và đường gọi dữ liệu lịch sử (Từ ngày - Đến ngày).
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


def lay(url, cho=6, timeout=25):
    time.sleep(cho)
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "vi,en", "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            b = r.read(6_000_000)
            print(f"\n=== {url}\n    {r.status} {r.headers.get('Content-Type')} {len(b)}B {time.time()-t0:.1f}s")
            return b.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        print(f"\n=== {url}\n    LỖI HTTP {e.code}: {e.read(400).decode('utf-8','replace')[:400]} ({time.time()-t0:.1f}s)")
    except Exception as e:  # noqa: BLE001
        print(f"\n=== {url}\n    LỖI {type(e).__name__}: {str(e)[:200]} ({time.time()-t0:.1f}s)")
    return None


def chu(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", s)))


def soi_trang(h):
    # bảng + 600 ký tự chữ quanh mỗi bảng (ngày áp dụng, ghi chú)
    for m in re.finditer(r"<table[^>]*>.*?</table>", h, re.S | re.I):
        t = chu(m.group(0))
        if "liên" in t or "Loại lãi suất" in t:
            truoc = chu(h[max(0, m.start() - 3000):m.start()])[-500:]
            sau = chu(h[m.end():m.end() + 4000])[:700]
            print("    [TRƯỚC BẢNG]", truoc)
            print("    [BẢNG]", t)
            print("    [SAU BẢNG]", sau)
    # đoạn script gọi dữ liệu
    for m in re.finditer(r"<script[^>]*>(.*?)</script>", h, re.S | re.I):
        s = m.group(1)
        if re.search(r"nestedContentFields|laiSuatBQ|loaiLaiSuat|structured|headless|fetch\(", s):
            for k in re.finditer(r"(fetch\([^;]{0,400}|[\"'`][^\"'`]*(?:headless|structured|/o/)[^\"'`]*[\"'`]|"
                                 r"contentStructureId[^,;]{0,80}|siteId[^,;]{0,80}|groupId[^,;]{0,80}|"
                                 r"filter[^,;]{0,200}|p_auth[^,;]{0,60}|Authorization[^,;]{0,80}|x-csrf[^,;]{0,80})", s, re.I):
                print("    [script]", k.group(0)[:450].replace("\n", " "))
            print("    [script đầu]", re.sub(r"\s+", " ", s)[:1500])
    for kw in ("Bản quyền", "ghi rõ nguồn", "Ghi rõ nguồn"):
        t = chu(h)
        j = t.find(kw)
        if j >= 0:
            print(f"    [{kw}]", t[max(0, j - 200):j + 300])


def main():
    for slug in ("lãi-suất1", "lãi-suất-thị-trường-liên-ngân-hàng"):
        h = lay("https://sbv.gov.vn/vi/" + Q(slug), cho=0 if slug == "lãi-suất1" else 8)
        if h:
            soi_trang(h)


if __name__ == "__main__":
    main()
