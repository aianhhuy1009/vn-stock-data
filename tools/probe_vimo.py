"""Chạy thật module vi_mo từ máy chủ Mỹ (giống Render Oregon): lấy tỷ giá, CPI, lãi suất; ghi lịch sử vào thư mục tạm
2 lần (lần 2 không được thêm dòng); in thời gian và dòng Telegram. Dùng khi nghi nguồn đổi cấu trúc."""
import json, os, sys, tempfile, time
sys.path.insert(0, ".")
import vi_mo
from vi_mo import kho

t0 = time.time()
bang = vi_mo.thu_thap()
print(f"thu_thap: {time.time() - t0:.1f}s")
for x in vi_mo.bang_hien_thi(bang):
    if x["ma"].startswith("cpi_g") and not x["ma"].endswith("_yoy"):
        continue
    print(f"  {x['trang_thai']:<18} {x['ten'][:60]:<60} {x['gia_tri']:<16} kỳ {x['ky']} công bố {x['ngay_cong_bo']} "
          f"{x.get('van_ban') or ''} {x.get('ghi_chu') or ''}")
d = tempfile.mkdtemp()
p = os.path.join(d, "quan_sat.jsonl")
m1 = kho.ghi_them(kho.doc_file(p), bang); kho.noi_file(p, m1)
time.sleep(3)
bang2 = vi_mo.thu_thap()
m2 = kho.ghi_them(kho.doc_file(p), bang2); kho.noi_file(p, m2)
print(f"lịch sử: lần 1 thêm {len(m1)} dòng, lần 2 thêm {len(m2)} dòng (phải là 0)")
print("Telegram:", vi_mo.dong_telegram(bang))
loi = [o for o in bang if o["status"] in ("INVALID", "SOURCE_UNAVAILABLE")]
print("LỖI:", json.dumps(loi, ensure_ascii=False) if loi else "không")
sys.exit(1 if loi or m2 else 0)
