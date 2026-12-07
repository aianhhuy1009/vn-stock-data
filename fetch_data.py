#!/usr/bin/env python3
"""
Tầng dữ liệu 0 token cho bot phân tích cổ phiếu VN.

Dùng:
    python fetch_data.py FPT            # in JSON gọn ra stdout
    python fetch_data.py VCB --pretty   # in JSON dễ đọc
    from fetch_data import get_snapshot; get_snapshot("HPG")

Output: một dict/JSON gọn gồm ngành ICB, BCTC 4-8 quý, định giá (P/E, P/B, ROE)
và chỉ báo kỹ thuật tính sẵn (EMA9, WMA45, RSI14, Vol TB20, hỗ trợ/kháng cự).

GIẢ ĐỊNH (đánh dấu [GĐ] trong code):
  [GĐ1] vnstock có 2 kiểu API: Unified UI (v4+: Market/Fundamental/Reference) và
        kiểu cũ v3 (Vnstock().stock(...)). Script thử v4 trước, lỗi thì lùi về v3.
  [GĐ2] Nguồn mặc định VCI (đủ BCTC + ratio theo quý). Đổi bằng env VNSTOCK_SOURCE.
  [GĐ3] Tên cột BCTC/ratio thay đổi theo phiên bản/ngôn ngữ, nên dò cột bằng từ khóa
        (không dấu) thay vì tên cứng. Thiếu cột nào thì trả null, không làm hỏng JSON.
  [GĐ4] Giá VCI tính theo nghìn đồng (VD 125.3 = 125.300đ). Giữ nguyên đơn vị đó.
  [GĐ5] Số tiền BCTC quy về tỷ đồng: nếu số liệu thô có độ lớn > 1e7 thì chia 1e9.
  [GĐ6] ROE/biên LN: nếu |giá trị| <= 1.5 coi là dạng thập phân và nhân 100 ra %.
  [GĐ7] Hỗ trợ/kháng cự = đáy/đỉnh swing (fractal 5 nến) trong 120 phiên gần nhất,
        lấy 2 mức gần giá nhất mỗi phía, gộp các mức cách nhau < 1.5%.
"""
from __future__ import annotations

import json
import os
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import numpy as np
import pandas as pd

SOURCE = os.getenv("VNSTOCK_SOURCE", "VCI")
N_QUARTERS = int(os.getenv("N_QUARTERS", "6"))       # 4-8 quý, mặc định 6
PRICE_DAYS = int(os.getenv("PRICE_DAYS", "400"))      # ngày lịch, ~270 phiên: đủ cho WMA45 + 52 tuần
CALL_TIMEOUT = float(os.getenv("CALL_TIMEOUT", "8"))  # giây cho mỗi lệnh gọi dữ liệu
CACHE_DIR = os.getenv("CACHE_DIR", "/tmp/vn_cache")
TTL_FUND = 6 * 3600   # BCTC/ratio/ngành: 6 giờ
TTL_PRICE = 120       # giá: 2 phút


# ----------------------------------------------------------------------------
# Tiện ích
# ----------------------------------------------------------------------------
def _norm(s) -> str:
    """Bỏ dấu, chữ thường, để dò tên cột."""
    s = str(s).replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


def _flatten_cols(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = [str(c[-1]) if str(c[-1]).strip() else str(c[0]) for c in df.columns]
    return df


def _find_col(df: pd.DataFrame, *patterns, exclude=()):
    """Tìm cột đầu tiên chứa đủ mọi từ khóa trong 1 pattern. pattern = chuỗi hoặc tuple."""
    cols = {c: _norm(c) for c in df.columns}
    for p in patterns:
        keys = (p,) if isinstance(p, str) else p
        for c, n in cols.items():
            if all(_norm(k) in n for k in keys) and not any(_norm(e) in n for e in exclude):
                return c
    return None


def _num(x, nd=2):
    try:
        if x is None or pd.isna(x):
            return None
        return round(float(x), nd)
    except (TypeError, ValueError):
        return None


def _to_bn(series: pd.Series) -> pd.Series:
    """[GĐ5] quy về tỷ đồng."""
    s = pd.to_numeric(series, errors="coerce")
    if s.abs().median(skipna=True) > 1e7:
        s = s / 1e9
    return s


def _to_pct(v):
    """[GĐ6] thập phân -> %."""
    v = _num(v, 4)
    if v is None:
        return None
    return round(v * 100, 2) if abs(v) <= 1.5 else round(v, 2)


def _cache_get(key, ttl):
    if os.getenv("CACHE_OFF"):
        return None
    path = os.path.join(CACHE_DIR, key + ".pkl")
    try:
        if time.time() - os.path.getmtime(path) < ttl:
            return pd.read_pickle(path)
    except (OSError, Exception):
        pass
    return None


def _cache_put(key, df):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        df.to_pickle(os.path.join(CACHE_DIR, key + ".pkl"))
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Backend vnstock [GĐ1]
# ----------------------------------------------------------------------------
class Backend:
    """Bọc vnstock để phần còn lại không phụ thuộc phiên bản."""

    def __init__(self, symbol: str, source: str = SOURCE):
        self.symbol, self.source = symbol, source
        self.mode = None
        try:
            from vnstock import Market, Fundamental, Reference  # v4+ Unified UI
            self._m, self._f, self._r = Market(), Fundamental(), Reference()
            self.mode = "v4"
        except Exception:
            from vnstock import Vnstock  # v3
            self._s = Vnstock().stock(symbol=symbol, source=source)
            self.mode = "v3"

    def _v3stock(self):
        if not hasattr(self, "_s"):
            from vnstock import Vnstock
            self._s = Vnstock().stock(symbol=self.symbol, source=self.source)
        return self._s

    def ohlcv(self, start: str, end: str) -> pd.DataFrame:
        if self.mode == "v4":
            try:
                return self._m.equity.ohlcv(symbol=self.symbol, start=start, end=end)
            except Exception:
                pass
        return self._v3stock().quote.history(start=start, end=end, interval="1D")

    def _fin_v4(self, name):
        fn = getattr(self._f.equity, name)
        for kw in ({"period": "quarter", "lang": "vi"}, {"period": "quarter"}):
            try:
                return fn(symbol=self.symbol, **kw)
            except TypeError:
                continue
        raise RuntimeError(name)

    def income(self) -> pd.DataFrame:
        if self.mode == "v4":
            try:
                return self._fin_v4("income_statement")
            except Exception:
                pass
        return self._v3stock().finance.income_statement(period="quarter", lang="vi", dropna=True)

    def balance(self) -> pd.DataFrame:
        if self.mode == "v4":
            try:
                return self._fin_v4("balance_sheet")
            except Exception:
                pass
        return self._v3stock().finance.balance_sheet(period="quarter", lang="vi", dropna=True)

    def ratio(self) -> pd.DataFrame:
        if self.mode == "v4":
            try:
                return self._fin_v4("ratio")
            except Exception:
                pass
        return self._v3stock().finance.ratio(period="quarter", lang="vi", dropna=True)

    def profile(self) -> pd.DataFrame:
        if self.mode == "v4":
            for fn in ("info", "overview"):
                try:
                    return getattr(self._r.company, fn)(symbol=self.symbol)
                except Exception:
                    continue
        return self._v3stock().company.overview()


# ----------------------------------------------------------------------------
# Chỉ báo kỹ thuật (tự tính, không phụ thuộc thư viện TA)
# ----------------------------------------------------------------------------
def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def wma(s: pd.Series, n: int) -> pd.Series:
    w = np.arange(1, n + 1, dtype=float)
    return s.rolling(n).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()      # Wilder
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100)


def support_resistance(df: pd.DataFrame, lookback=120, k=2, merge_pct=1.5):
    """[GĐ7] fractal swing high/low."""
    d = df.tail(lookback).reset_index(drop=True)
    hi, lo, close = d["high"].values, d["low"].values, float(d["close"].iloc[-1])
    highs, lows = [], []
    for i in range(k, len(d) - k):
        if hi[i] == hi[i - k:i + k + 1].max():
            highs.append(hi[i])
        if lo[i] == lo[i - k:i + k + 1].min():
            lows.append(lo[i])

    def merge(levels):
        out = []
        for v in sorted(levels):
            if out and abs(v - out[-1]) / out[-1] * 100 < merge_pct:
                out[-1] = (out[-1] + v) / 2
            else:
                out.append(v)
        return out

    levels = merge(highs + lows)
    sup = sorted([v for v in levels if v < close], reverse=True)[:2]
    res = sorted([v for v in levels if v > close])[:2]
    if not sup:
        sup = [float(d["low"].min())]
    if not res:
        res = [float(d["high"].max())]
    return [round(v, 2) for v in sup], [round(v, 2) for v in res]


def technicals(px: pd.DataFrame) -> dict:
    px = px.copy()
    px.columns = [_norm(c) for c in px.columns]
    for c in ("open", "high", "low", "close", "volume"):
        px[c] = pd.to_numeric(px[c], errors="coerce")
    tcol = "time" if "time" in px.columns else px.columns[0]
    px = px.dropna(subset=["close"]).sort_values(tcol).reset_index(drop=True)
    if len(px) < 50:
        return {"error": f"chỉ có {len(px)} phiên, không đủ tính WMA45"}

    c, v = px["close"], px["volume"]
    e9, w45, r14, v20 = ema(c, 9), wma(c, 45), rsi(c, 14), v.rolling(20).mean()
    last = len(px) - 1
    close = float(c.iloc[last])
    sup, res = support_resistance(px)
    y = px.tail(250)

    if close > e9.iloc[last] > w45.iloc[last]:
        trend = "tang"
    elif close < e9.iloc[last] < w45.iloc[last]:
        trend = "giam"
    else:
        trend = "di_ngang"
    # EMA9 cắt WMA45 trong 5 phiên gần nhất
    diff = (e9 - w45).tail(6).values
    cross = None
    if np.sign(diff[0]) != np.sign(diff[-1]):
        cross = "cat_len" if diff[-1] > 0 else "cat_xuong"

    return {
        "date": str(px[tcol].iloc[last])[:10],
        "close": _num(close),
        "chg_1d_pct": _num((close / c.iloc[last - 1] - 1) * 100),
        "chg_20d_pct": _num((close / c.iloc[last - 20] - 1) * 100),
        "ema9": _num(e9.iloc[last]),
        "wma45": _num(w45.iloc[last]),
        "ema9_slope_5d_pct": _num((e9.iloc[last] / e9.iloc[last - 5] - 1) * 100),
        "cross_5d": cross,
        "rsi14": _num(r14.iloc[last], 1),
        "vol": int(v.iloc[last]),
        "vol_ma20": int(v20.iloc[last]),
        "vol_ratio": _num(v.iloc[last] / v20.iloc[last]),
        "high_52w": _num(y["high"].max()),
        "low_52w": _num(y["low"].min()),
        "support": sup,
        "resistance": res,
        "trend": trend,
    }


# ----------------------------------------------------------------------------
# BCTC & định giá [GĐ3]
# ----------------------------------------------------------------------------
def _period_labels(df: pd.DataFrame) -> pd.Series:
    yc = _find_col(df, "nam", "year", "yearreport")
    qc = _find_col(df, "ky", "quarter", "lengthreport", exclude=("ky han",))
    if yc is not None and qc is not None:
        y = pd.to_numeric(df[yc], errors="coerce").fillna(0).astype(int)
        q = pd.to_numeric(df[qc], errors="coerce").fillna(0).astype(int)
        return y.astype(str) + "Q" + q.astype(str), y * 10 + q
    # fallback: index là kỳ
    lab = pd.Series(df.index.astype(str), index=df.index)
    return lab, pd.Series(range(len(df)), index=df.index)


def _prep_fin(df: pd.DataFrame) -> pd.DataFrame:
    df = _flatten_cols(df).reset_index(drop=False)
    df = df.loc[:, ~pd.Index(df.columns).duplicated()]
    lab, key = _period_labels(df)
    df["_p"], df["_k"] = lab.values, key.values
    df = df[df["_k"] > 0] if (df["_k"] > 0).any() else df
    # giữ thêm 4 quý để tính YoY, chỉ xuất N_QUARTERS quý
    return df.sort_values("_k", ascending=False).head(N_QUARTERS + 4).reset_index(drop=True)


def is_bank(icb: dict) -> bool:
    return "ngan hang" in _norm(" ".join(str(v) for v in icb.values())) or "bank" in _norm(
        " ".join(str(v) for v in icb.values()))


def financials(inc: pd.DataFrame | None, bal: pd.DataFrame | None, bank: bool) -> dict:
    out = {"unit": "ty_dong", "quarters": []}
    if inc is None or inc.empty:
        return out
    inc = _prep_fin(inc)

    if bank:
        rev_c = _find_col(inc, ("thu nhap lai thuan",), ("net interest income",),
                          ("tong thu nhap hoat dong",))
    else:
        rev_c = _find_col(inc, ("doanh thu thuan",), ("doanh thu", "ty"), ("doanh thu",),
                          ("net revenue",), ("revenue",), exclude=("tang truong", "growth", "%"))
    np_c = _find_col(inc, ("loi nhuan sau thue", "cong ty me"), ("lnst", "cong ty me"),
                     ("attributable to parent",), ("loi nhuan sau thue",), ("net profit",),
                     ("net income",), exclude=("tang truong", "growth", "%"))
    gp_c = None if bank else _find_col(inc, ("loi nhuan gop",), ("gross profit",))
    pv_c = _find_col(inc, ("du phong rui ro tin dung",), ("chi phi du phong",),
                     ("provision",)) if bank else None

    rev = _to_bn(inc[rev_c]) if rev_c else None
    npat = _to_bn(inc[np_c]) if np_c else None
    gp = _to_bn(inc[gp_c]) if gp_c else None
    pv = _to_bn(inc[pv_c]) if pv_c else None

    # tổng tài sản, VCSH, nợ vay theo kỳ
    bal_map = {}
    if bal is not None and not bal.empty:
        b = _prep_fin(bal)
        ta_c = _find_col(b, ("tong cong tai san",), ("tong tai san",), ("total assets",))
        eq_c = _find_col(b, ("von chu so huu",), ("total equity",), ("owner", "equity"),
                         exclude=("no phai tra va", "liabilities and"))
        debt_c = None if bank else _find_col(b, ("vay", "ngan han"), ("short-term borrowings",))
        ldebt_c = None if bank else _find_col(b, ("vay", "dai han"), ("long-term borrowings",))
        for i, row in b.iterrows():
            debt = sum(float(x) for x in (_to_bn(b[c]).iloc[i] for c in (debt_c, ldebt_c) if c)
                       if pd.notna(x)) if (debt_c or ldebt_c) else None
            bal_map[row["_p"]] = {
                "assets": _num(_to_bn(b[ta_c]).iloc[i], 0) if ta_c else None,
                "equity": _num(_to_bn(b[eq_c]).iloc[i], 0) if eq_c else None,
                "debt": _num(debt, 0) if debt is not None else None,
            }

    keys = inc["_k"].tolist()
    for i, p in enumerate(inc["_p"][:N_QUARTERS]):
        q = {"p": p}
        if rev is not None:
            q["rev"] = _num(rev.iloc[i], 0)
        if npat is not None:
            q["npat"] = _num(npat.iloc[i], 0)
        if gp is not None and rev is not None and rev.iloc[i]:
            q["gm_pct"] = _num(gp.iloc[i] / rev.iloc[i] * 100, 1)
        if pv is not None:
            q["provision"] = _num(pv.iloc[i], 0)
        # YoY: cùng quý năm trước (key - 10)
        if keys[i] > 100 and (keys[i] - 10) in keys:
            j = keys.index(keys[i] - 10)
            for name, ser in (("rev", rev), ("npat", npat)):
                if ser is not None and pd.notna(ser.iloc[j]) and ser.iloc[j] > 0:
                    q[f"{name}_yoy"] = _num((ser.iloc[i] / ser.iloc[j] - 1) * 100, 1)
        if i == 0:  # bảng CĐKT chỉ lấy quý mới nhất cho gọn token
            q.update({k: v for k, v in bal_map.get(p, {}).items() if v is not None})
        out["quarters"].append({k: v for k, v in q.items() if v is not None})

    # LNST 4 quý gần nhất (TTM)
    if npat is not None and len(npat.dropna()) >= 4:
        out["npat_ttm"] = _num(npat.iloc[:4].sum(), 0)
    return out


def valuation(rt: pd.DataFrame | None, bank: bool) -> dict:
    if rt is None or rt.empty:
        return {}
    r = _prep_fin(rt).iloc[0]
    df1 = r.to_frame().T

    def g(*pats, pct=False, nd=2):
        c = _find_col(df1, *pats)
        return (_to_pct(r[c]) if pct else _num(r[c], nd)) if c else None

    out = {
        "period": r["_p"],
        "pe": g(("p/e",), ("price_to_earnings",)),
        "pb": g(("p/b",), ("price_to_book",)),
        "ps": g(("p/s",)),
        "ev_ebitda": g(("ev/ebitda",)),
        "roe_pct": g(("roe",), ("return_on_equity",), pct=True),
        "roa_pct": g(("roa",), ("return_on_assets",), pct=True),
        "eps": g(("eps",), nd=0),
        "bvps": g(("bvps",), nd=0),
        "mcap_bn": None,
        "de": None if bank else g(("no/vcsh",), ("debt", "equity"), ("debt_to_equity",)),
        "net_margin_pct": None if bank else g(("bien loi nhuan rong",), ("net_profit_margin",),
                                              ("net profit margin",), pct=True),
        "current_ratio": None if bank else g(("chi so thanh toan hien hanh",), ("current ratio",)),
    }
    c = _find_col(df1, ("von hoa",), ("market capital",), ("market_cap",))
    if c:
        out["mcap_bn"] = _num(_to_bn(pd.Series([r[c]])).iloc[0], 0)
    if bank:  # chỉ số đặc thù ngân hàng nếu nguồn có
        out.update({
            "nim_pct": g(("nim",), pct=True),
            "casa_pct": g(("casa",), pct=True),
            "npl_pct": g(("no xau",), ("npl",), pct=True),
            "llr_pct": g(("bao phu no xau",), ("loan loss",), pct=True),
            "car_pct": g(("car",), pct=True),
        })
    return {k: v for k, v in out.items() if v is not None}


def valuation_hist(rt: pd.DataFrame | None, n=20) -> dict:
    """Trung bình P/E, P/B 5 năm (20 quý) từ bảng ratio, bỏ giá trị âm/ngoại lai."""
    if rt is None or rt.empty:
        return {}
    df = _flatten_cols(rt).reset_index(drop=False)
    df = df.loc[:, ~pd.Index(df.columns).duplicated()]
    _, key = _period_labels(df)
    df = df.assign(_k=key.values).sort_values("_k", ascending=False).head(n)
    out = {}
    for name, pats in (("pe_5y_avg", (("p/e",), ("price_to_earnings",))),
                       ("pb_5y_avg", (("p/b",), ("price_to_book",)))):
        c = _find_col(df, *pats)
        if c:
            v = pd.to_numeric(df[c], errors="coerce")
            v = v[(v > 0) & (v < 200)]
            if len(v) >= 4:
                out[name] = _num(v.mean())
                out[name.replace("avg", "n")] = int(len(v))
    return out


def company_info(pf: pd.DataFrame | None) -> dict:
    if pf is None or len(pf) == 0 or not isinstance(pf, pd.DataFrame):
        return {}
    pf = _flatten_cols(pf)
    row, out = pf.iloc[0], {}
    for k, pats in (("exchange", (("exchange",), ("san",), ("comgroupcode",))),
                    ("name", (("organ_name",), ("company_name",), ("short_name",), ("ten",),
                              ("name",)))):
        c = _find_col(pf, *pats, exclude=("icb", "en_"))
        if c and pd.notna(row[c]) and str(row[c]).strip():
            out[k] = str(row[c]).strip()
    return out


def icb_info(pf: pd.DataFrame | None) -> dict:
    if pf is None or len(pf) == 0:
        return {}
    pf = _flatten_cols(pf) if isinstance(pf, pd.DataFrame) else pd.DataFrame([pf])
    row = pf.iloc[0]
    out = {}
    for lvl in ("2", "3", "4"):
        c = _find_col(pf, (f"icb_name{lvl}",), (f"icb name {lvl}",), (f"industry_level{lvl}",))
        if c and pd.notna(row[c]):
            out[f"l{lvl}"] = str(row[c])
    if not out:
        c = _find_col(pf, ("industry",), ("nganh",))
        if c and pd.notna(row[c]):
            out["l2"] = str(row[c])
    return out


# ----------------------------------------------------------------------------
# Điểm vào chính
# ----------------------------------------------------------------------------
def _safe(fn, key, ttl):
    cached = _cache_get(key, ttl)
    if cached is not None:
        return cached, None
    try:
        df = fn()
        if df is not None and len(df):
            _cache_put(key, df)
        return df, None
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {str(e)[:120]}"


def _safe_ta(px) -> dict:
    if px is None or len(px) == 0:
        return {"error": "khong co gia"}
    try:
        return technicals(px)
    except Exception as e:  # noqa: BLE001
        return {"error": f"loi tinh TA: {type(e).__name__}"}


def get_snapshot(symbol: str, backend: Backend | None = None) -> dict:
    t0 = time.time()
    sym = symbol.strip().upper()
    be = backend or Backend(sym)
    end = date.today()
    start = end - timedelta(days=PRICE_DAYS)

    jobs = {
        "px": (lambda: be.ohlcv(start.isoformat(), end.isoformat()), TTL_PRICE),
        "inc": (be.income, TTL_FUND),
        "bal": (be.balance, TTL_FUND),
        "rt": (be.ratio, TTL_FUND),
        "pf": (be.profile, 7 * 24 * 3600),
    }
    res, errs = {}, {}
    with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        futs = {k: ex.submit(_safe, fn, f"{sym}_{k}_{SOURCE}", ttl) for k, (fn, ttl) in jobs.items()}
        for k, f in futs.items():
            try:
                res[k], err = f.result(timeout=CALL_TIMEOUT)
            except Exception as e:  # timeout
                res[k], err = None, f"timeout>{CALL_TIMEOUT}s" if not str(e) else str(e)[:120]
            if err:
                errs[k] = err

    icb = icb_info(res.get("pf"))
    bank = is_bank(icb)
    out = {
        "symbol": sym,
        "icb": icb,
        "sector_type": "bank" if bank else "non_bank",
        "company": company_info(res.get("pf")),
        "valuation": {**valuation(res.get("rt"), bank), **valuation_hist(res.get("rt"))},
        "fin": financials(res.get("inc"), res.get("bal"), bank),
        "ta": _safe_ta(res.get("px")),
        "meta": {"src": SOURCE, "api": be.mode, "price_unit": "nghin_dong",
                 "ms": int((time.time() - t0) * 1000)},
    }
    if errs:
        out["meta"]["errors"] = errs
    return out


def main(argv):
    if len(argv) < 2:
        print("Dùng: python fetch_data.py <MÃ> [--pretty]", file=sys.stderr)
        return 2
    data = get_snapshot(argv[1])
    kw = {"ensure_ascii": False, "default": str}
    print(json.dumps(data, indent=2, **kw) if "--pretty" in argv
          else json.dumps(data, separators=(",", ":"), **kw))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
