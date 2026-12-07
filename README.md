# Tầng dữ liệu (0 token)

- `fetch_data.py`: lấy dữ liệu bằng vnstock và tính chỉ báo. Chạy thử: `python fetch_data.py FPT --pretty`
- `api.py`: API cho n8n theo hợp đồng `/n8n/HUONG_DAN.md`: `GET /analyze?symbol=FPT` với header `X-API-Key`, và `GET /health`.
- `test_offline.py`: chạy thử bằng dữ liệu giả lập, không cần mạng.
- `render.yaml`: triển khai lên Render (khóa DATA_API_KEY được Render tự sinh, chép sang node "Cấu hình" của n8n).

Mã HTTP: 200 có dữ liệu, 404 `SYMBOL_NOT_FOUND`, 400 mã sai định dạng, 401 sai khóa, 502 nguồn dữ liệu lỗi.
Cache: kết quả 10 phút trong RAM (`RESULT_CACHE_TTL`), dữ liệu thô BCTC 6 giờ trên đĩa.

Chống ngủ (Render free ngủ sau 15 phút không có request, đánh thức mất 30-60 giây, vượt mức chờ 7 giây của n8n):
dùng cron-job.org (làm được trên điện thoại) gọi `https://<app>.onrender.com/health` mỗi 10 phút.

Chú ý: `exchange` và `name` có thể null nếu nguồn không trả; `valuation.pe_industry` luôn null (chưa có nguồn).
