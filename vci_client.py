"""
Client gọi thẳng API công khai của Vietcap (VCI), không cần vnstock.
Chỉ dùng thư viện chuẩn + pandas.

Endpoint (dò ngày 07/12/2026, API không chính thức nên có thể đổi):
  POST https://trading.vietcap.com.vn/api/chart/OHLCChart/gap-chart          giá ngày
  GET  {IQ}/company/details?ticker=FPT                                        tên, ngành, sàn
  GET  {IQ}/company/FPT/statistics-financial                                  P/E, P/B, ROE... TTM theo quý
  GET  {IQ}/company/FPT/financial-statement?section=INCOME_STATEMENT          BCTC (mã trường isa1...)
  GET  {IQ}/company/FPT/financial-statement?section=BALANCE_SHEET
  GET  {IQ}/company/FPT/financial-statement/metrics                           nhãn tiếng Việt của mã trường
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

import pandas as pd

IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
CHART = "https://trading.vietcap.com.vn/api/chart/OHLCChart/gap-chart"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/131.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "vi-VN,vi;q=0.9",
    "Referer": "https://trading.vietcap.com.vn/",
    "Origin": "https://trading.vietcap.com.vn",
    "Content-Type": "application/json",
}
EXCHANGE_MAP = {"VNINDEX": "HOSE", "HOSE": "HOSE", "HNXINDEX": "HNX", "HNX": "HNX",
                "HNXUPCOMINDEX": "UPCOM", "UPCOM": "UPCOM"}
# statistics-financial -> nhãn mà fetch_data.valuation() dò được
RATIO_LABELS = {
    "yearReport": "Năm", "quarter": "Kỳ", "pe": "P/E", "pb": "P/B", "ps": "P/S",
    "evToEbitda": "EV/EBITDA", "roe": "ROE", "roa": "ROA", "marketCap": "Vốn hóa",
    "debtToEquity": "Nợ/VCSH", "afterTaxProfitMargin": "Biên lợi nhuận ròng",
    "grossMargin": "Biên lợi nhuận gộp", "currentRatio": "Chỉ số thanh toán hiện hành",
    "netInterestMargin": "NIM", "casaRatio": "CASA", "npl": "Nợ xấu",
    "loansLossReservesToNPLs": "Bao phủ nợ xấu", "car": "CAR", "cir": "CIR",
}
PRICE_DIV = 1000.0  # VCI trả giá theo đồng; hợp đồng n8n dùng nghìn đồng


class VCIError(RuntimeError):
    pass


def _req(url: str, body: dict | None = None, timeout: float = 8.0, retries: int = 1):
    data = json.dumps(body).encode() if body is not None else None
    last = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=HEADERS,
                                     method="POST" if data else "GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            last = VCIError(f"HTTP {e.code} {url.split('/v1/')[-1][:60]}")
            if e.code < 500:
                break
        except Exception as e:  # noqa: BLE001  (timeout, mạng)
            last = VCIError(f"{type(e).__name__}: {e}")
        time.sleep(0.3 * (attempt + 1))
    raise last


class VCIBackend:
    mode = "vci"
    ratio_fraction = True  # roe, npl... trả dạng phân số

    def __init__(self, symbol: str):
        self.symbol = symbol.upper()

    # --- giá ---------------------------------------------------------------
    def ohlcv(self, start: str, end: str) -> pd.DataFrame:
        days = (pd.Timestamp(end) - pd.Timestamp(start)).days
        count = max(60, int(days * 0.7))  # ~phiên giao dịch
        to = int(pd.Timestamp(end).timestamp()) + 86400
        d = _req(CHART, {"timeFrame": "ONE_DAY", "symbols": [self.symbol], "to": to,
                         "countBack": count})
        if not d or not d[0].get("c"):
            return pd.DataFrame()
        r = d[0]
        df = pd.DataFrame({
            "time": pd.to_datetime(pd.to_numeric(r["t"]), unit="s") + pd.Timedelta(hours=7),
            "open": pd.to_numeric(r["o"]) / PRICE_DIV, "high": pd.to_numeric(r["h"]) / PRICE_DIV,
            "low": pd.to_numeric(r["l"]) / PRICE_DIV, "close": pd.to_numeric(r["c"]) / PRICE_DIV,
            "volume": pd.to_numeric(r["v"]),
        })
        df["time"] = df["time"].dt.normalize()
        return df

    # --- lịch sự kiện làm đổi số cổ phiếu (thưởng, cổ tức cổ phiếu, phát hành, chia tách) ---------------
    def events(self, start: str, end: str) -> pd.DataFrame:
        """VCI events (đã dò 08/12: tools/probe_events.py). Chỉ giữ sự kiện làm đổi số cổ phiếu lưu hành,
        ngày = ngày không hưởng quyền (exrightDate), không có thì ngày niêm yết bổ sung (listingDate).
        Cột: ngay, loai, ti_le, tieu_de. Rỗng = nguồn trả lời và không có sự kiện."""
        f, t = pd.Timestamp(start).strftime("%Y%m%d"), pd.Timestamp(end).strftime("%Y%m%d")
        d = (_req(f"{IQ}/events?ticker={self.symbol}&fromDate={f}&toDate={t}&page=0&size=200") or {})
        if not d.get("successful", True) and d.get("data") is None:
            raise VCIError(f"events: {d.get('exception') or d.get('msg')}")
        rows = []
        for e in ((d.get("data") or {}).get("content") or []):
            code, title = str(e.get("eventCode") or ""), str(e.get("eventTitleVi") or "")
            co_phieu = code == "ISS" or (e.get("category") == "DIVIDEND" and "cổ phiếu" in title.lower()
                                         and "tiền" not in title.lower())
            ngay = e.get("exrightDate") or e.get("listingDate")
            nguon = "ngày không hưởng quyền" if e.get("exrightDate") else "ngày niêm yết bổ sung (thay thế)"
            if co_phieu and ngay:
                rows.append({"ngay": str(ngay)[:10], "loai": code, "ti_le": e.get("exerciseRatio"), "tieu_de": title,
                             "nguon_ngay": nguon})
        return pd.DataFrame(rows, columns=["ngay", "loai", "ti_le", "tieu_de", "nguon_ngay"])

    # --- hồ sơ -------------------------------------------------------------
    def profile(self) -> pd.DataFrame:
        d = (_req(f"{IQ}/company/details?ticker={self.symbol}") or {}).get("data")
        if not d or not d.get("ticker"):
            return pd.DataFrame()
        grp = str(d.get("comGroupCode") or "").upper()
        return pd.DataFrame([{
            "symbol": d.get("ticker"),
            "organ_name": d.get("viOrganName") or d.get("enOrganName"),
            "exchange": EXCHANGE_MAP.get(grp, grp or None),
            "icb_name2": d.get("sectorVn"),
            "icb_code4": d.get("icbCodeLv4"),
            "com_type": d.get("comTypeCode"),
            "is_bank": bool(d.get("isBank") or d.get("bank")),
            "vci_rating": d.get("rating"),
            "vci_target_price": (d.get("targetPrice") or 0) / PRICE_DIV or None,
            "vci_rating_date": d.get("ratingAsOf"),
        }])

    # --- chỉ số ------------------------------------------------------------
    def ratio(self) -> pd.DataFrame:
        d = (_req(f"{IQ}/company/{self.symbol}/statistics-financial") or {}).get("data") or []
        if not d:
            return pd.DataFrame()
        df = pd.DataFrame(d)
        if "ratioType" in df.columns and (df["ratioType"] == "RATIO_TTM").any():
            df = df[df["ratioType"] == "RATIO_TTM"]
        if "yearReport" not in df.columns and "year" in df.columns:
            df["yearReport"] = df["year"]
        keep = [c for c in RATIO_LABELS if c in df.columns]
        df = df[keep].rename(columns=RATIO_LABELS)
        # VCI trả 0 cho chỉ số không áp dụng (VD CAR, CASA ở công ty thường): coi là trống
        num = [c for c in df.columns if c not in ("Năm", "Kỳ")]
        df[num] = df[num].apply(pd.to_numeric, errors="coerce").replace(0, float("nan"))
        # VCI để dấu âm cho CIR và tỷ lệ bao phủ nợ xấu: lấy trị tuyệt đối
        for c in ("CIR", "Bao phủ nợ xấu"):
            if c in df.columns:
                df[c] = df[c].abs()
        return df

    # --- BCTC --------------------------------------------------------------
    def labels(self) -> dict:
        """mã trường -> tên tiếng Việt (theo loại hình công ty của mã này)."""
        d = (_req(f"{IQ}/company/{self.symbol}/financial-statement/metrics") or {}).get("data") or {}
        out = {}
        for items in d.values():
            for it in items:
                if it.get("field") and it.get("titleVi") and it["field"] not in out:
                    out[it["field"]] = it["titleVi"]
        return out

    def _statement(self, section: str) -> pd.DataFrame:
        d = (_req(f"{IQ}/company/{self.symbol}/financial-statement?section={section}") or {}).get("data") or {}
        q = d.get("quarters") or []
        if not q:
            return pd.DataFrame()
        df = pd.DataFrame(q)
        df = df[pd.to_numeric(df["lengthReport"], errors="coerce").between(1, 4)].copy()
        # Giữ nguyên số gốc nguồn trả về (không ghi đè); bản dùng để tính nằm ở df trả ra.
        if not hasattr(self, "so_goc"):
            self.so_goc = {}
        self.so_goc[section] = df.copy()
        # Số riêng từng quý hay lũy kế? Đối chiếu với số cả năm, không đoán theo quý 4.
        if section != "BALANCE_SHEET":
            loai, df = loai_so_lieu(df, pd.DataFrame(d.get("years") or []))
        else:
            loai = "thoi_diem"  # bảng cân đối là số dư cuối kỳ, không cộng dồn
        df["_loai_so"] = loai
        return df.rename(columns={"yearReport": "Năm", "lengthReport": "Kỳ", "publicDate": "_cong_bo"})

    def income(self) -> pd.DataFrame:
        return self._statement("INCOME_STATEMENT")

    def balance(self) -> pd.DataFrame:
        return self._statement("BALANCE_SHEET")

    def cashflow(self) -> pd.DataFrame:
        return self._statement("CASH_FLOW")


def _fields(df: pd.DataFrame) -> list[str]:
    """Các cột số liệu BCTC (isa1, cfa2...), bỏ cột thông tin."""
    return [c for c in df.columns if re.fullmatch(r"[a-z]{2,4}\d+", str(c))]


def loai_so_lieu(qdf: pd.DataFrame, ydf: pd.DataFrame, tol: float = 0.03, so_nam: int = 2) -> tuple[str, pd.DataFrame]:
    """So 4 quý của từng năm với số cả năm (lengthReport 5) trên mọi trường có số.
    Tổng 4 quý khớp số năm -> 'rieng_quy'. Quý 4 khớp số năm -> 'luy_ke' và tính lại số riêng
    từng quý bằng phép trừ hai kỳ liền nhau trong năm. Không đủ căn cứ -> 'chua_xac_nhan'.
    Chỉ xét `so_nam` năm đủ 4 quý gần nhất: số các năm cũ hay bị nguồn trình bày lại (VHM, VIC 2023
    lệch nhiều dòng) nên không dùng để kết luận cách ghi số hiện nay; mỗi năm xét phải tự đạt 80%."""
    if qdf.empty or ydf.empty or "yearReport" not in ydf.columns:
        return "chua_xac_nhan", qdf
    ydf = ydf[pd.to_numeric(ydf.get("lengthReport", 5), errors="coerce").fillna(5) == 5]
    cols = [c for c in _fields(qdf) if c in ydf.columns]
    nam = []  # (tong, luy, n) từng năm, mới nhất trước
    for y, g in sorted(qdf.groupby("yearReport"), key=lambda t: -int(t[0])):
        if sorted(pd.to_numeric(g["lengthReport"]).astype(int)) != [1, 2, 3, 4]:
            continue
        yr = ydf[ydf["yearReport"] == y]
        if yr.empty:
            continue
        g = g.set_index(pd.to_numeric(g["lengthReport"]).astype(int))
        tong = luy = n = 0
        for c in cols:
            a = pd.to_numeric(yr[c], errors="coerce").iloc[0]
            v = pd.to_numeric(g[c], errors="coerce")
            if pd.isna(a) or abs(a) < 1 or v.isna().any():
                continue
            n += 1
            tong += abs(v.sum() - a) <= tol * abs(a)
            luy += abs(v.loc[4] - a) <= tol * abs(a) and abs(v.loc[4] - v.sum()) > tol * abs(a)
        if n >= 3:  # mỗi năm cần ít nhất 3 dòng số để so (thực tế VCI có trên 20 dòng)
            nam.append((tong, luy, n))
        if len(nam) == so_nam:
            break
    if not nam:
        return "chua_xac_nhan", qdf
    if all(t / n >= 0.8 for t, _, n in nam):
        return "rieng_quy", qdf
    if all(l / n >= 0.8 for _, l, n in nam):
        out = qdf.copy()  # bản sao: số gốc qdf không bị ghi đè
        out = out.sort_values(["yearReport", "lengthReport"])
        ky = pd.to_numeric(out["lengthReport"]).astype(int)
        ky_truoc = ky.groupby(out["yearReport"]).shift(1)
        # chỉ trừ khi quý liền trước trong cùng năm có mặt; hở quý thì để trống, không đoán
        lien = (ky == 1) | (ky_truoc == ky - 1)
        for c in _fields(out):
            v = pd.to_numeric(out[c], errors="coerce")
            prev = v.groupby(out["yearReport"]).shift(1)
            out[c] = (v - prev.fillna(0)).where(lien)
        return "luy_ke", out
    return "chua_xac_nhan", qdf


def apply_labels(df: pd.DataFrame | None, labels: dict | None) -> pd.DataFrame | None:
    """Đổi cột mã (isa3, bsa53...) sang tên tiếng Việt; bỏ cột toàn 0 (không áp dụng)."""
    if df is None or df.empty or not labels:
        return df
    meta = {"Năm", "Kỳ", "_loai_so", "_cong_bo"}
    codes = [c for c in df.columns if c in labels]
    nz = [c for c in codes if pd.to_numeric(df[c], errors="coerce").fillna(0).abs().sum() > 0]
    out = df[[c for c in df.columns if c in meta] + nz].rename(columns=labels)
    return out.loc[:, ~out.columns.duplicated()]
