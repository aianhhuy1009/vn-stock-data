"""Lưu ảnh chụp dữ liệu BCTC VCI theo ngày lấy (thiết kế dấu hiệu báo trước v9, mục 12A).

Chỉ dùng thư viện chuẩn, để chạy được trong repo ảnh chụp riêng mà không cài gì.
API VCI không cần khóa: script không đọc, không ghi token hay khóa nào.

Mỗi mã, mỗi lần chạy:
  - lấy nguyên văn 5 phần (cân đối, kết quả kinh doanh, lưu chuyển tiền, thuyết minh số NOTE,
    chỉ số statistics-financial) + nhãn trường (metrics) + hồ sơ công ty;
  - tính dấu vân nội dung (sha256 trên JSON chuẩn hóa) = mã phiên bản dữ liệu;
  - chỉ ghi file mới khi nội dung đổi so với bản gần nhất (gzip, mtime=0 để cùng nội dung ra cùng byte);
  - luôn thêm một dòng vào index.jsonl (ngày lấy, phiên bản, đổi hay không), để biết
    "ngày D nhà đầu tư thấy bản nào".

Cách dùng:  python3 tools/snapshot_vci.py --out data HPG FPT ...
            python3 tools/snapshot_vci.py --out data --theo-lich      (tự bỏ qua ngoài lịch)
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

SCHEMA = "snapshot-v1"
IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "vi-VN,vi;q=0.9",
    "Referer": "https://trading.vietcap.com.vn/",
    "Origin": "https://trading.vietcap.com.vn",
}
SECTIONS = ["BALANCE_SHEET", "INCOME_STATEMENT", "CASH_FLOW", "NOTE"]
MA_KIEM_THU = ["FPT", "VCB", "HPG", "VHM", "HAH", "NLG", "SSI", "VND", "HCM", "MBS"]
VN = dt.timezone(dt.timedelta(hours=7))

# Mùa BCTC (giờ VN): chạy mỗi ngày; ngoài mùa chỉ chạy thứ Hai. (tháng, ngày từ, ngày đến)
MUA_BCTC = [(1, 15, 31), (2, 1, 29), (3, 1, 31), (4, 1, 30), (5, 1, 20),
            (7, 15, 31), (8, 1, 31), (10, 15, 31), (11, 1, 20)]


def trong_mua(d: dt.date) -> bool:
    return any(d.month == m and a <= d.day <= b for m, a, b in MUA_BCTC)


def call(url: str, retries: int = 2, timeout: float = 30.0):
    last = None
    for i in range(retries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code < 500:
                break
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"{url.split('/v1/')[-1]}: {last}")


def lay_ma(sym: str) -> dict:
    raw = {}
    for sec in SECTIONS:
        d = call(f"{IQ}/company/{sym}/financial-statement?section={sec}")
        if not isinstance(d, dict) or not (d.get("data") or {}).get("quarters"):
            raise RuntimeError(f"{sym} {sec}: không có số quý")
        raw[sec] = d["data"]
        time.sleep(0.3)
    raw["RATIO"] = (call(f"{IQ}/company/{sym}/statistics-financial") or {}).get("data")
    raw["METRICS"] = (call(f"{IQ}/company/{sym}/financial-statement/metrics") or {}).get("data")
    raw["PROFILE"] = (call(f"{IQ}/company/details?ticker={sym}") or {}).get("data")
    return raw


def ky_bao_cao(raw: dict) -> list[dict]:
    """Bảng kỳ báo cáo: mỗi quý một dòng, ngày công bố theo VCI của từng phần.
    official_publish_date để trống: chưa có nguồn chính thức đã xác minh (sở giao dịch, CBTT DN)."""
    ky = {}
    for sec in SECTIONS:
        for r in raw[sec].get("quarters") or []:
            y, q = int(r.get("yearReport") or 0), int(r.get("lengthReport") or 0)
            if not (1 <= q <= 4):
                continue
            k = ky.setdefault(f"{y}Q{q}", {"report_period": f"{y}Q{q}", "public_date_vci": {},
                                         "official_publish_date": None, "official_publish_source": None})
            k["public_date_vci"][sec] = r.get("publicDate")
            k.setdefault("update_date_vci", {})[sec] = r.get("updateDate")
    return sorted(ky.values(), key=lambda k: (int(k["report_period"][:4]), int(k["report_period"][-1])))


def dau_van(raw: dict) -> str:
    s = json.dumps(raw, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def ban_gan_nhat(idx_path: str):
    if not os.path.exists(idx_path):
        return None
    last = None
    with open(idx_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                e = json.loads(line)
                if e.get("file"):
                    last = e
    return last


def ghi_ma(root: str, sym: str, now: dt.datetime) -> dict:
    raw = lay_ma(sym)
    ver = dau_van(raw)
    folder = os.path.join(root, sym)
    os.makedirs(folder, exist_ok=True)
    idx = os.path.join(folder, "index.jsonl")
    prev = ban_gan_nhat(idx)
    ky = ky_bao_cao(raw)
    entry = {"fetched_at": now.isoformat(timespec="seconds"), "symbol": sym, "data_version": ver,
             "schema": SCHEMA, "latest_period": ky[-1]["report_period"] if ky else None,
             "changed": prev is None or prev["data_version"] != ver}
    if entry["changed"]:
        fn = f"{now:%Y-%m-%d}_{ver}.json.gz"
        doc = {"schema": SCHEMA, "symbol": sym, "fetched_at": entry["fetched_at"], "data_version": ver,
               "source": "VCI iq-insight-service (API không chính thức)", "periods": ky, "raw": raw}
        body = json.dumps(doc, ensure_ascii=False, sort_keys=True).encode()
        with open(os.path.join(folder, fn), "wb") as f:
            f.write(gzip.compress(body, compresslevel=9, mtime=0))
        entry["file"] = fn
        entry["bytes_gz"] = os.path.getsize(os.path.join(folder, fn))
        entry["bytes_raw"] = len(body)
    else:
        entry["file"] = None
        entry["same_as"] = prev["file"]
    with open(idx, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    ap.add_argument("--theo-lich", action="store_true", help="ngoài mùa BCTC chỉ chạy thứ Hai")
    ap.add_argument("symbols", nargs="*")
    a = ap.parse_args(argv)
    now = dt.datetime.now(VN)
    if a.theo_lich and not trong_mua(now.date()) and now.weekday() != 0:
        print(f"{now:%Y-%m-%d}: ngoài mùa BCTC và không phải thứ Hai, bỏ qua")
        return 0
    syms = [s.upper() for s in (a.symbols or MA_KIEM_THU)]
    loi = 0
    for s in syms:
        try:
            e = ghi_ma(a.out, s, now)
            print(f"{s}: {e['data_version']} {'MỚI ' + e['file'] if e['changed'] else 'không đổi'}"
                  f" kỳ mới nhất {e['latest_period']}"
                  + (f" {e['bytes_gz']/1024:.0f} KB gz / {e['bytes_raw']/1024:.0f} KB" if e.get("bytes_gz") else ""))
        except Exception as ex:  # noqa: BLE001  (một mã lỗi không làm hỏng mã khác)
            loi += 1
            print(f"{s}: LỖI {ex}", file=sys.stderr)
        time.sleep(0.5)
    return 1 if loi == len(syms) else 0


if __name__ == "__main__":
    sys.exit(main())
