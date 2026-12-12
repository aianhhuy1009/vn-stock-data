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
  [GĐ1] Gọi thẳng API công khai của VCI (vci_client.py), không dùng vnstock vì gói
        vnstock đang bị PyPI cách ly (12/2026). API không chính thức, có thể đổi.
  [GĐ2] P/E, P/B, ROE... lấy từ statistics-financial của VCI, là chỉ số TTM theo quý.
  [GĐ3] Tên cột BCTC/ratio thay đổi theo phiên bản/ngôn ngữ, nên dò cột bằng từ khóa
        (không dấu) thay vì tên cứng. Thiếu cột nào thì trả null, không làm hỏng JSON.
  [GĐ4] VCI trả giá theo đồng; script chia 1000 để ra nghìn đồng (47.25 = 47.250đ).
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

SOURCE = "VCI"
N_QUARTERS = int(os.getenv("N_QUARTERS", "8"))       # số quý xuất ra bảng/biểu đồ webapp
N_STORE = int(os.getenv("N_STORE", "20"))             # số quý dùng để tính chỉ số (tối đa nguồn có)
PRICE_DAYS = int(os.getenv("PRICE_DAYS", "400"))      # ngày lịch, ~270 phiên: đủ cho WMA45 + 52 tuần
CALL_TIMEOUT = float(os.getenv("CALL_TIMEOUT", "8"))  # giây cho mỗi lệnh gọi dữ liệu
CACHE_DIR = os.getenv("CACHE_DIR", "/tmp/vn_cache")
TTL_FUND = 6 * 3600   # BCTC/ratio/ngành: 6 giờ
TTL_PRICE = 120       # giá: 2 phút
DAU_HIEU_BAT = os.getenv("DAU_HIEU_BAO_TRUOC", "1") != "0"  # tắt nhanh bằng biến môi trường nếu cần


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
            return pd.read_pickle(path)  # đọc được cả pickle thường (dict của dấu hiệu báo trước)
    except (OSError, Exception):
        pass
    return None


def _cache_put(key, df):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        if hasattr(df, "to_pickle"):
            df.to_pickle(os.path.join(CACHE_DIR, key + ".pkl"))
        else:
            import pickle
            with open(os.path.join(CACHE_DIR, key + ".pkl"), "wb") as fh:
                pickle.dump(df, fh)
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Nguồn dữ liệu: gọi thẳng API VCI (xem vci_client.py)
# ----------------------------------------------------------------------------
from vci_client import VCIBackend as Backend, apply_labels  # noqa: E402
import fin_metrics as fm  # noqa: E402
import ta_engine  # noqa: E402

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


CHART_DAYS = 120


def _dang_giao_dich(ngay) -> bool:
    """Phiên cuối là hôm nay và chưa tới 15h giờ Việt Nam (khối lượng chưa đủ phiên)."""
    from datetime import datetime, timezone
    now = datetime.now(timezone(timedelta(hours=7)))
    return str(ngay)[:10] == now.date().isoformat() and now.hour < 15


BIEN_DO_TOI_DA = 15.0   # % biên độ sàn rộng nhất (UPCOM); vượt mức này trong 1 phiên = nghi chưa điều chỉnh giá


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
    # EMA, WMA, RSI, VSA đều tính trên CÙNG một chuỗi OHLCV từ VCI (gap-chart), giá đã điều chỉnh sự kiện
    # quyền (đã dò). Lớp chặn thêm: bước nhảy vượt biên độ sàn (trên 15%/phiên) trong 60 phiên là dữ liệu
    # bất thường -> gắn cờ để Agent 0 không phân tích kỹ thuật.
    chg = c.pct_change() * 100
    nhay = [{"ngay": str(px[tcol].iloc[i])[:10], "pct": round(float(chg.iloc[i]), 1)}
            for i in range(max(1, len(px) - 60), len(px)) if abs(chg.iloc[i]) > BIEN_DO_TOI_DA]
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
        "gia_nhay_bat_thuong": nhay,
        "nguon_gia": "VCI gap-chart OHLCV",
        # Đã dò 08/12/2026 (CTP thưởng 20%, BKC 28,7%, CEO cổ tức 5%): giá VCI ĐÃ điều chỉnh theo sự kiện quyền
        # (khớp giá điều chỉnh của SSI), khối lượng KHÔNG nhân hệ số. tools/probe_adjust.py để dò lại.
        "gia_dieu_chinh": "da_dieu_chinh",
        "khoi_luong_dieu_chinh": "chua_dieu_chinh",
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
        "high_20d": _num(px["high"].tail(20).max()),
        "low_20d": _num(px["low"].tail(20).min()),
        "high_60d": _num(px["high"].tail(60).max()),
        "low_60d": _num(px["low"].tail(60).min()),
        "high_52w": _num(y["high"].max()),
        "low_52w": _num(y["low"].min()),
        "support": sup,
        "resistance": res,
        "trend": trend,
        # ứng viên VSA 20 phiên (Python). Phiên hôm nay chưa đóng cửa (trước 15h giờ VN) thì bỏ,
        # vì khối lượng mới một phần phiên làm sai No Supply/No Demand.
        "vsa": ta_engine.vsa_ung_vien((px.iloc[:-1] if _dang_giao_dich(px[tcol].iloc[last]) else px)
                                      .rename(columns={tcol: "time"})),
        "phien_dang_giao_dich": _dang_giao_dich(px[tcol].iloc[last]),
        # Chuỗi cho biểu đồ webapp (không gửi cho agent): [ngày, đóng cửa, EMA9, WMA45, khối lượng]
        "chart": [[str(px[tcol].iloc[i])[:10], _num(c.iloc[i]), _num(e9.iloc[i]), _num(w45.iloc[i]),
                   int(v.iloc[i]) if pd.notna(v.iloc[i]) else None]
                  for i in range(max(0, len(px) - CHART_DAYS), len(px))],
    }


# ----------------------------------------------------------------------------
# BCTC & định giá [GĐ3]
# ----------------------------------------------------------------------------
def _period_labels(df: pd.DataFrame) -> pd.Series:
    exact = {_norm(c): c for c in df.columns}
    yc = next((exact[k] for k in ("nam", "year", "yearreport") if k in exact), None)
    qc = next((exact[k] for k in ("ky", "quarter", "lengthreport") if k in exact), None)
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
    # giữ thêm 4 quý để tính YoY và TTM của quý xa nhất
    df = df.sort_values("_k", ascending=False)
    # kỳ trùng (nguồn trả 2 dòng cùng quý) chỉ giữ dòng đầu, để không cộng một quý hai lần
    df = df[~df["_k"].duplicated()] if (df["_k"] > 0).all() else df
    return df.head(max(N_QUARTERS, N_STORE) + 4).reset_index(drop=True)


def is_bank(icb: dict) -> bool:
    return "ngan hang" in _norm(" ".join(str(v) for v in icb.values())) or "bank" in _norm(
        " ".join(str(v) for v in icb.values()))


def cfo_by_period(cf: pd.DataFrame | None) -> dict:
    """Lưu chuyển tiền thuần từ hoạt động kinh doanh (CFO) theo quý, tỷ đồng."""
    if cf is None or cf.empty:
        return {}
    c = _prep_fin(cf)
    col = _find_col(c, ("luu chuyen tien", "san xuat kinh doanh"),
                    ("luu chuyen tien thuan", "kinh doanh"), ("luu chuyen tien", "hoat dong kinh doanh"),
                    ("net cash", "operating"),
                    exclude=("truoc", "thay doi von luu dong", "before"))
    if not col:
        return {}
    v = _to_bn(c[col])
    return {p: _num(v.iloc[i], 0) for i, p in enumerate(c["_p"]) if pd.notna(v.iloc[i])}


def financials(inc: pd.DataFrame | None, bal: pd.DataFrame | None, bank: bool,
               cf: pd.DataFrame | None = None) -> dict:
    out = {"unit": "ty_dong", "quarters": []}
    if inc is None or inc.empty:
        return out
    so_quy_nguon = int(len(inc))  # số dòng quý nguồn trả về, trước khi cắt
    inc = _prep_fin(inc)

    if bank:
        rev_c = _find_col(inc, ("tong thu nhap hoat dong",), ("thu nhap lai thuan",),
                          ("net interest income",))
        nii_c = _find_col(inc, ("thu nhap lai thuan",))
    else:
        rev_c = _find_col(inc, ("doanh thu thuan",), ("doanh thu", "ty"), ("doanh thu",),
                          ("net revenue",), ("revenue",), exclude=("tang truong", "growth", "%"))
    np_c = _find_col(inc, ("loi nhuan sau thue", "cong ty me"), ("lnst", "cong ty me"),
                     ("co dong cua cong ty me",), ("loi nhuan cua co dong", "cong ty me"),
                     ("attributable to parent",), ("loi nhuan sau thue",), ("net profit",),
                     ("net income",), exclude=("tang truong", "growth", "%"))
    gp_c = None if bank else _find_col(inc, ("loi nhuan gop",), ("gross profit",))
    pv_c = _find_col(inc, ("trich lap du phong",), ("du phong ton that tin dung",),
                     ("du phong rui ro tin dung",), ("chi phi du phong",), ("provision",),
                     exclude=("truoc khi", "before")) if bank else None
    nii = _to_bn(inc[nii_c]) if bank and nii_c else None
    # CIR 4 quý (PR 35): chỉ đúng dòng tổng thu nhập hoạt động (không lấy thu nhập lãi thuần thay) và dòng
    # lợi nhuận thuần hoạt động trước dự phòng; chi phí hoạt động = hiệu hai dòng, không gồm dự phòng.
    toi_c = _find_col(inc, ("tong thu nhap hoat dong",)) if bank else None
    ppop_c = _find_col(inc, ("truoc khi trich lap du phong",), ("truoc chi phi du phong",),
                       ("truoc du phong",), exclude=("thue",)) if bank else None
    toi = ppop = None
    if toi_c and ppop_c:  # cùng một hệ số quy đổi cho cả hai dòng, để tỷ lệ không lệch đơn vị
        toi, ppop = pd.to_numeric(inc[toi_c], errors="coerce"), pd.to_numeric(inc[ppop_c], errors="coerce")
        if toi.abs().median(skipna=True) > 1e7:
            toi, ppop = toi / 1e9, ppop / 1e9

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

    cfo = cfo_by_period(cf)
    keys = inc["_k"].tolist()
    hist = []  # toàn bộ quý (tối đa N_STORE + 4), mới nhất trước: để Python tính chỉ số
    for i, p in enumerate(inc["_p"]):
        h = {"p": p, "k": int(keys[i])}
        for name, ser in (("rev", rev), ("npat", npat), ("gp", gp), ("provision", pv), ("nii", nii),
                          ("toi", toi), ("ppop", ppop)):
            if ser is not None and pd.notna(ser.iloc[i]):
                h[name] = float(ser.iloc[i])
        if p in cfo:
            h["cfo"] = cfo[p]
        h.update({k: v for k, v in bal_map.get(p, {}).items() if v is not None})
        hist.append(h)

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
        if nii is not None:
            q["nii"] = _num(nii.iloc[i], 0)
        if p in cfo:
            q["cfo"] = cfo[p]
        # YoY: cùng quý năm trước (key - 10)
        if keys[i] > 100 and (keys[i] - 10) in keys:
            j = keys.index(keys[i] - 10)
            for name, ser in (("rev", rev), ("npat", npat)):
                if ser is not None and pd.notna(ser.iloc[j]) and ser.iloc[j] > 0:
                    q[f"{name}_yoy"] = _num((ser.iloc[i] / ser.iloc[j] - 1) * 100, 1)
        if i == 0:  # bảng CĐKT chỉ lấy quý mới nhất cho gọn
            q.update({k: v for k, v in bal_map.get(p, {}).items() if v is not None})
        out["quarters"].append({k: v for k, v in q.items() if v is not None})

    store = hist[:N_STORE + 4]  # tối đa 24 quý: 20 quý = 5 năm, thêm 4 quý để có TTM ở mốc gốc (CAGR 5 năm)
    out["so_quy_luu"] = len(store)
    out["so_quy_hop_le"] = fm.so_quy_hop_le(store)   # quý liền nhau tính từ quý mới nhất, có doanh thu và LNST
    out["so_quy"] = min(len(hist), N_STORE)          # tương thích hợp đồng cũ
    out["lien_tiep"] = fm.lien_tiep(store)
    out["chi_so"] = fm.tong_hop(store, bank)
    out["chi_so"].update(so_quy=out["so_quy"], so_quy_luu=out["so_quy_luu"], so_quy_hop_le=out["so_quy_hop_le"])
    out["so_quy_nguon"] = so_quy_nguon
    out["chi_so"]["so_quy_nguon"] = so_quy_nguon
    out["bat_thuong"] = fm.bat_thuong(store, bank)
    if bank:  # CIR 4 quý: chỉ là dữ liệu; vào hợp đồng chấm FA hay không do cờ CIR_HOP_DONG ở api.py
        out["cir"] = fm.cir_ttm(store, str(inc["_loai_so"].iloc[0]) if "_loai_so" in inc.columns else None)
    # Tương thích hợp đồng cũ
    for k in ("npat_ttm", "cfo_ttm", "cfo_to_npat"):
        if out["chi_so"].get(k) is not None:
            out[k] = out["chi_so"][k]
    if "_loai_so" in inc.columns:
        out["loai_so"] = str(inc["_loai_so"].iloc[0])
    if "_cong_bo" in inc.columns and pd.notna(inc["_cong_bo"].iloc[0]):
        out["cong_bo"] = str(inc["_cong_bo"].iloc[0])[:10]
    return out


def valuation(rt: pd.DataFrame | None, bank: bool, frac: bool = False) -> dict:
    """frac=True: nguồn trả tỷ lệ dạng phân số (0.26 = 26%), luôn nhân 100."""
    if rt is None or rt.empty:
        return {}
    r = _prep_fin(rt).iloc[0]
    df1 = r.to_frame().T

    def g(*pats, pct=False, nd=2):
        c = _find_col(df1, *pats)
        if not c or _num(r[c], 6) in (None, 0):
            return None
        if pct and frac:
            return _num(float(r[c]) * 100, 2)
        return _to_pct(r[c]) if pct else _num(r[c], nd)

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
            "cir_pct": g(("cir",), pct=True),
            "casa_pct": g(("casa",), pct=True),
            "npl_pct": g(("no xau",), ("npl",), pct=True),
            "llr_pct": g(("bao phu no xau",), ("loan loss",), pct=True),
            "car_pct": g(("car",), pct=True),
        })
    return {k: v for k, v in out.items() if v is not None}


def valuation_hist(rt: pd.DataFrame | None, n=20) -> dict:
    """P/E, P/B lịch sử từ bảng chỉ số quý của VCI (statistics-financial: VCI tự tính P/E, P/B từng quý,
    Python không suy P/B từ P/E). Lấy tối đa 20 quý gần nhất, loại kỳ âm, bằng 0 hoặc ngoại lai
    (P/E trên 100, P/B trên 20), rồi tính trung vị (dùng để so) và trung bình (tham khảo).
    Trả kèm số quan sát hợp lệ / tổng số quý để báo cáo ghi rõ."""
    if rt is None or rt.empty:
        return {}
    df = _flatten_cols(rt).reset_index(drop=False)
    df = df.loc[:, ~pd.Index(df.columns).duplicated()]
    _, key = _period_labels(df)
    df = df.assign(_k=key.values).sort_values("_k", ascending=False).head(n)
    out = {}
    for ten, pats, tran in (("pe", (("p/e",), ("price_to_earnings",)), 100),
                            ("pb", (("p/b",), ("price_to_book",)), 20)):
        c = _find_col(df, *pats)
        if not c:
            continue
        v = pd.to_numeric(df[c], errors="coerce")
        hop_le = v[(v > 0) & (v <= tran)]
        out[f"{ten}_hist_tong"] = int(v.notna().sum())
        if len(hop_le) >= 4:
            out[f"{ten}_hist_med"] = _num(hop_le.median())
            out[f"{ten}_5y_avg"] = _num(hop_le.mean())       # giữ tên cũ cho hợp đồng cũ
            out[f"{ten}_5y_n"] = int(len(hop_le))
            out[f"{ten}_hist_nguon"] = "VCI statistics-financial, chỉ số từng quý"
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


def vci_view(pf) -> dict:
    """Khuyến nghị của chuyên viên VCI (nếu có) - tham khảo cho agent FA."""
    if not isinstance(pf, pd.DataFrame) or pf.empty:
        return {}
    r = pf.iloc[0]
    out = {"rating": r.get("vci_rating"), "target": _num(r.get("vci_target_price")),
           "as_of": r.get("vci_rating_date")}
    return {k: v for k, v in out.items() if v is not None and not (isinstance(v, float) and pd.isna(v))}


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
def _cache_time(key) -> float:
    try:
        return os.path.getmtime(os.path.join(CACHE_DIR, key + ".pkl"))
    except OSError:
        return time.time()


def _safe(fn, key, ttl):
    """Trả (dữ liệu, lỗi, thời điểm lấy từ nguồn)."""
    cached = _cache_get(key, ttl)
    if cached is not None:
        return cached, None, _cache_time(key)
    try:
        df = fn()
        if df is not None and len(df):
            _cache_put(key, df)
        return df, None, time.time()
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {str(e)[:120]}", time.time()


def _iso(ts: float) -> str:
    """Giờ Việt Nam, dạng 2026-12-08T09:15:00+07:00."""
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts, timezone(timedelta(hours=7))).isoformat(timespec="seconds")


VOL_PHIEN_SAU_SU_KIEN = 20


def khoi_luong_su_kien(px, ev, loi: bool) -> dict:
    """Giá VCI đã điều chỉnh, khối lượng thì KHÔNG. Sau sự kiện làm đổi số cổ phiếu, TB20 khối lượng còn
    chứa phiên trước sự kiện nên tỷ lệ KL/TB20 bị méo.
    Cách đếm (vòng 5, anh chốt): đếm PHIÊN GIAO DỊCH, không đếm ngày lịch. Phiên thứ 1 = phiên giao dịch đầu tiên
    có ngày bằng hoặc sau ngày sự kiện (ngày nghỉ thì là phiên kế tiếp). Phiên 1 đến 20 bị chặn
    (vsa_volume_unreliable = True: không dùng khối lượng cho VSA, dòng tiền, bứt phá); từ phiên 21 dùng lại.
    Nhiều sự kiện gần nhau: tính từ sự kiện gần nhất. Ngày sự kiện = ngày không hưởng quyền; không có thì
    ngày niêm yết bổ sung, ghi rõ nguon_ngay.
    Không lấy được lịch sự kiện: None và khoi_luong_dieu_chinh = 'chua_xac_nhan' (không mặc định là ổn)."""
    if loi or ev is None or px is None or not len(px):
        return {"vsa_volume_unreliable": None, "khoi_luong_dieu_chinh": "chua_xac_nhan",
                "su_kien_co_phieu": [], "khoi_luong_ghi_chu": "khối lượng chưa xác nhận điều chỉnh (không lấy được lịch sự kiện)"}
    tcol = "time" if "time" in px.columns else px.columns[0]
    ngay_gd = sorted(pd.to_datetime(px[tcol]).dt.strftime("%Y-%m-%d").tolist())
    cuoi = ngay_gd[-1]
    gan = []
    for _, e in ev.iterrows():
        d = str(e["ngay"])[:10]
        if d > cuoi:
            continue
        n = sum(1 for x in ngay_gd if x >= d)  # phiên hiện tại là phiên thứ n kể từ sự kiện
        if n <= 60:
            gan.append({"ngay": d, "phien_1": next(x for x in ngay_gd if x >= d), "loai": e.get("loai"),
                        "ti_le": e.get("ti_le"), "tieu_de": e.get("tieu_de"),
                        "nguon_ngay": e.get("nguon_ngay") or "ngày không hưởng quyền", "phien_thu": n})
    gan.sort(key=lambda g: g["phien_thu"])
    unrel = bool(gan) and gan[0]["phien_thu"] <= VOL_PHIEN_SAU_SU_KIEN  # sự kiện gần nhất quyết định
    out = {"vsa_volume_unreliable": unrel, "khoi_luong_dieu_chinh": "chua_dieu_chinh", "su_kien_co_phieu": gan}
    if unrel:
        x = gan[0]
        out["khoi_luong_ghi_chu"] = (f"{x['tieu_de'] or 'sự kiện cổ phiếu'}, {x['nguon_ngay']} {x['ngay']}: phiên hiện tại là "
                                     f"phiên thứ {x['phien_thu']}/{VOL_PHIEN_SAU_SU_KIEN}, khối lượng chưa điều chỉnh, "
                                     "không dùng cho VSA và dòng tiền")
    return out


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
        "pf": (be.profile, 24 * 3600),
    }
    if hasattr(be, "cashflow"):
        jobs["cf"] = (be.cashflow, TTL_FUND)
    if hasattr(be, "events"):
        jobs["ev"] = (lambda: be.events((end - timedelta(days=120)).isoformat(), end.isoformat()), 6 * 3600)
    if hasattr(be, "labels"):
        jobs["lab"] = (lambda: pd.Series(be.labels()), 7 * 24 * 3600)
    if DAU_HIEU_BAT and getattr(be, "mode", None) == "vci":
        # dấu hiệu báo trước (thử nghiệm): Python, 0 token; chỉ hiển thị, không vào agent AI hay điểm FA
        from dau_hieu import truc_tiep as dh_truc_tiep
        jobs["dh"] = (lambda: dh_truc_tiep.tinh(sym), TTL_FUND)
    res, errs, got = {}, {}, {}
    with ThreadPoolExecutor(max_workers=len(jobs)) as ex:
        futs = {k: ex.submit(_safe, fn, f"{sym}_{k}_{SOURCE}", ttl) for k, (fn, ttl) in jobs.items()}
        for k, f in futs.items():
            try:
                res[k], err, got[k] = f.result(timeout=CALL_TIMEOUT)
            except Exception as e:  # timeout
                res[k], err = None, f"timeout>{CALL_TIMEOUT}s" if not str(e) else str(e)[:120]
            if err:
                errs[k] = err
    dh_loi = errs.pop("dh", None)  # thiếu dấu hiệu không làm hỏng báo cáo, không tính là lỗi nguồn

    lab = res.get("lab")
    labels = lab.to_dict() if isinstance(lab, pd.Series) else None
    for k in ("inc", "bal", "cf"):
        res[k] = apply_labels(res.get(k), labels)
    pf = res.get("pf")
    icb = icb_info(pf)
    bank = is_bank(icb) or bool(isinstance(pf, pd.DataFrame) and len(pf) and "is_bank" in pf
                                and bool(pf["is_bank"].iloc[0]))
    fin = financials(res.get("inc"), res.get("bal"), bank, res.get("cf"))
    ta = _safe_ta(res.get("px"))
    if "error" not in ta:
        ta.update(khoi_luong_su_kien(res.get("px"), res.get("ev"), "ev" in errs or "ev" not in jobs))
        if ta.get("vsa_volume_unreliable"):
            # VSA dựa vào khối lượng: trong 20 phiên sau sự kiện cổ phiếu không đọc VSA
            ta["vsa"] = {"ung_vien": [], "goi_y": "Chưa đủ dữ liệu", "xac_nhan": False,
                         "so_phien_tang": 0, "so_phien_giam": 0, "ly_do": ta.get("khoi_luong_ghi_chu")}
        elif ta.get("su_kien_co_phieu"):
            # sự kiện đã qua 20 phiên nhưng còn trong 40 phiên: dò lại VSA, bỏ phiên mẫu có TB20 vắt qua sự kiện
            px_ = res["px"].copy()
            px_.columns = [_norm(c) for c in px_.columns]
            tc_ = "time" if "time" in px_.columns else px_.columns[0]
            px_ = px_.sort_values(tc_).reset_index(drop=True)
            if ta.get("phien_dang_giao_dich"):
                px_ = px_.iloc[:-1]
            ta["vsa"] = ta_engine.vsa_ung_vien(px_.rename(columns={tc_: "time"}),
                                               su_kien=[x["ngay"] for x in ta["su_kien_co_phieu"]])
    val = {**valuation(res.get("rt"), bank, getattr(be, "ratio_fraction", False)), **valuation_hist(res.get("rt"))}

    def src(keys, ky=None, cong_bo=None, ok=True):
        """Nguồn từng nhóm dữ liệu. Thiếu thì ghi thiếu, không thay bằng nguồn khác."""
        ts = [got[k] for k in keys if k in got and res.get(k) is not None]
        return {"nguon": SOURCE if ok and ts else None, "lay_luc": _iso(min(ts)) if ts else None,
                "ky": ky, "cong_bo": cong_bo, "thieu": not (ok and ts)}

    nguon = {
        "gia": src(["px"], ky=ta.get("date"), ok="error" not in ta),
        "bctc": src(["inc", "bal", "cf"], ky=fin.get("chi_so", {}).get("den_ky"), cong_bo=fin.get("cong_bo"),
                    ok=bool(fin.get("quarters"))),
        "dinh_gia": src(["rt"], ky=val.get("period"), ok=bool(val)),
        "ho_so": src(["pf"], ok=bool(icb)),
        "tin_tuc": {"nguon": "web search (agent Vĩ mô)", "lay_luc": None, "ky": "30 ngày", "cong_bo": None,
                    "thieu": None},
    }
    out = {
        "symbol": sym,
        "icb": icb,
        "sector_type": "bank" if bank else "non_bank",
        "company": company_info(pf),
        "vci_view": vci_view(pf),
        "valuation": val,
        "fin": fin,
        "ta": ta,
        "meta": {"src": SOURCE, "nguon": nguon, "api": getattr(be, "mode", "?"), "price_unit": "nghin_dong",
                 "ms": int((time.time() - t0) * 1000)},
    }
    if errs:
        out["meta"]["errors"] = errs
    if "dh" in jobs:
        out["dau_hieu"] = res.get("dh") if isinstance(res.get("dh"), dict) else None
        if dh_loi or out["dau_hieu"] is None:
            out["dau_hieu_loi"] = dh_loi or "không có kết quả"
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
