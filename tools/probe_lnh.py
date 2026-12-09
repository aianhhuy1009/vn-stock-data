"""Dò nguồn lãi suất liên ngân hàng chính thức từ máy chủ Mỹ, lượt 4 (chỉ dò, chưa tích hợp; Anh dặn 09/12/2026).
Lượt 3: trang NHNN gọi JSON công khai (Liferay headless-delivery, không cần đăng nhập):
  GET https://sbv.gov.vn/o/headless-delivery/v1.0/content-structures/3450260/structured-contents?pageSize=100&sort=datePublished:desc
Lượt 4: gọi thử JSON đó: số bản ghi, ngày sớm nhất, cấu trúc một bản ghi; tìm mã cấu trúc của trang lãi suất NHNN quy định.
"""
from __future__ import annotations

import json
import re
import ssl
import time
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
CTX = ssl.create_default_context()
BASE = "https://sbv.gov.vn/o/headless-delivery/v1.0/content-structures/{}/structured-contents"


def lay(url, cho=8):
    time.sleep(cho)
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", "Accept-Language": "vi"})
        with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
            b = r.read(20_000_000)
            print(f"\n=== {url}\n    {r.status} {r.headers.get('Content-Type')} {len(b)}B {time.time()-t0:.1f}s")
            return b.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        print(f"\n=== {url}\n    LỖI HTTP {e.code}: {e.read(400).decode('utf-8','replace')[:400]}")
    except Exception as e:  # noqa: BLE001
        print(f"\n=== {url}\n    LỖI {type(e).__name__}: {str(e)[:200]}")
    return None


def gon(it):
    out = {"id": it.get("id"), "title": it.get("title"), "datePublished": it.get("datePublished"),
           "dateModified": it.get("dateModified"), "friendlyUrlPath": it.get("friendlyUrlPath")}
    for f in it.get("contentFields") or []:
        if f.get("nestedContentFields"):
            out.setdefault(f["name"], []).append({n["name"]: (n.get("contentFieldValue") or {}).get("data")
                                                  for n in f["nestedContentFields"]})
        else:
            out[f["name"]] = (f.get("contentFieldValue") or {}).get("data")
    return out


def tom(ma, n_in=3):
    s = lay(BASE.format(ma) + "?pageSize=100&sort=datePublished:desc", cho=0 if ma == 3450260 else 8)
    if not s:
        return
    d = json.loads(s)
    items = d.get("items") or []
    print("    totalCount", d.get("totalCount"), "lastPage", d.get("lastPage"), "items", len(items))
    print("    khóa bản ghi:", sorted(items[0].keys()) if items else None)
    for it in items[:n_in]:
        print("    MỚI:", json.dumps(gon(it), ensure_ascii=False)[:1500])
    if items:
        print("    CŨ NHẤT trang 1:", json.dumps(gon(items[-1]), ensure_ascii=False)[:600])
    return d


def main():
    d = tom(3450260)
    if d and (d.get("lastPage") or 1) > 1:
        s = lay(BASE.format(3450260) + f"?pageSize=100&sort=datePublished:desc&page={d['lastPage']}")
        if s:
            it = (json.loads(s).get("items") or [])
            if it:
                print("    CŨ NHẤT toàn bộ:", json.dumps(gon(it[-1]), ensure_ascii=False)[:600])
    # mã cấu trúc lãi suất NHNN quy định
    h = lay("https://sbv.gov.vn/vi/" + urllib.parse.quote("lãi-suất-nhnn-quy-định"))
    if h:
        ma = sorted(set(re.findall(r"content-structures/(\d+)", h)))
        print("    mã cấu trúc trên trang LS NHNN quy định:", ma)
        for m in ma:
            if m != "3450260":
                tom(int(m), n_in=2)


if __name__ == "__main__":
    main()
