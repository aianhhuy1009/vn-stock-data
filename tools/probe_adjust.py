"""Dò xem giá VCI (gap-chart) có điều chỉnh theo sự kiện quyền không.
Cách: lấy mã có phát hành cổ phiếu thưởng/cổ tức cổ phiếu, in giá quanh ngày GDKHQ.
Giá CHƯA điều chỉnh: phiên GDKHQ giảm gần đúng tỷ lệ pha loãng (vượt biên độ sàn).
Giá ĐÃ điều chỉnh: phiên GDKHQ biến động bình thường, các phiên trước bị nhân hệ số.
python3 tools/probe_adjust.py CTP:2026-10-20:0.2 BKC:2026-07-23:0.286763"""
import sys
sys.path.insert(0, ".")
import pandas as pd  # noqa: E402
from vci_client import VCIBackend as Vci  # noqa: E402

for arg in sys.argv[1:]:
    sym, ngay, tl = arg.split(":")
    ex = pd.Timestamp(ngay)
    df = Vci(sym).ohlcv((ex - pd.Timedelta(days=20)).date().isoformat(), (ex + pd.Timedelta(days=10)).date().isoformat())
    if df.empty:
        print(sym, "không có dữ liệu"); continue
    df["chg"] = df["close"].pct_change() * 100
    w = df[(df.time >= ex - pd.Timedelta(days=7)) & (df.time <= ex + pd.Timedelta(days=5))]
    print(f"=== {sym} GDKHQ {ngay}, tỷ lệ {tl} -> nếu chưa điều chỉnh, giá giảm khoảng {(1 - 1 / (1 + float(tl))) * 100:.1f}%")
    print(w[["time", "open", "high", "low", "close", "volume", "chg"]].to_string(index=False))
