"""Chạy thử offline: giả lập dữ liệu kiểu VCI (cột tiếng Việt, ratio MultiIndex, tiền VND thô)."""
import json, sys, time, os
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["CACHE_OFF"] = "1"
import fetch_data as fd

rng = np.random.default_rng(1)
def quarters(n=10):
    out, y, q = [], 2025, 3
    for _ in range(n):
        out.append((y, q)); q -= 1
        if q == 0: y, q = y - 1, 4
    return out

class MockBackend:
    mode = "mock"
    def __init__(self, bank=False): self.bank = bank
    def ohlcv(self, start, end):
        d = pd.bdate_range(end="2025-12-05", periods=270)
        c = 100 * np.exp(np.cumsum(rng.normal(0.001, 0.015, len(d))))
        return pd.DataFrame({"time": d, "open": c*0.99, "high": c*1.01, "low": c*0.98,
                             "close": c, "volume": rng.integers(1e6, 5e6, len(d))})
    def income(self):
        rows = []
        for i, (y, q) in enumerate(quarters()):
            g = 1.15 ** (-(i / 4))
            rows.append({"CP": "XYZ", "Năm": y, "Kỳ": q,
                "Doanh thu (Tỷ đồng)": 10_000e9 * g, "Tăng trưởng doanh thu (%)": 0.1,
                "Lợi nhuận gộp": 3_800e9 * g, "Thu nhập lãi thuần": 9_000e9 * g,
                "Chi phí dự phòng rủi ro tín dụng": -1_200e9 * g,
                "Lợi nhuận sau thuế của Cổ đông công ty mẹ (Tỷ đồng)": 2_000e9 * g})
        return pd.DataFrame(rows)
    def balance(self):
        return pd.DataFrame([{"CP": "XYZ", "Năm": y, "Kỳ": q,
            "TỔNG CỘNG TÀI SẢN (Tỷ đồng)": 70_000e9, "VỐN CHỦ SỞ HỮU (Tỷ đồng)": 30_000e9,
            "Vay và nợ thuê tài chính ngắn hạn (Tỷ đồng)": 8_000e9,
            "Vay và nợ thuê tài chính dài hạn (Tỷ đồng)": 2_000e9} for y, q in quarters()])
    def ratio(self):
        cols = pd.MultiIndex.from_tuples([("Meta","CP"),("Meta","Năm"),("Meta","Kỳ"),
            ("Chỉ tiêu định giá","P/E"),("Chỉ tiêu định giá","P/B"),("Chỉ tiêu định giá","EPS (VND)"),
            ("Chỉ tiêu định giá","Vốn hóa (Tỷ đồng)"),("Chỉ tiêu khả năng sinh lợi","ROE (%)"),
            ("Chỉ tiêu khả năng sinh lợi","Biên lợi nhuận ròng (%)"),("Chỉ tiêu cơ cấu nguồn vốn","Nợ/VCSH")])
        return pd.DataFrame([["XYZ", y, q, 18.2, 4.1, 5600, 180_000e9, 0.265, 0.2, 0.33] for y, q in quarters()], columns=cols)
    def profile(self):
        return pd.DataFrame([{"symbol": "XYZ", "icb_name2": "Ngân hàng" if self.bank else "Công nghệ Thông tin",
                              "icb_name3": "Ngân hàng" if self.bank else "Phần mềm & Dịch vụ Máy tính"}])

for bank in (False, True):
    t = time.time()
    out = fd.get_snapshot("XYZ", backend=MockBackend(bank))
    s = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    print(json.dumps(out, ensure_ascii=False, indent=1) if not bank else s)
    print(f"--> bank={bank} {len(s)} ký tự, {(time.time()-t)*1000:.0f} ms\n")
