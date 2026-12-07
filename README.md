# Tầng dữ liệu (0 token)

- `vci_client.py`: gọi thẳng API công khai của Vietcap (VCI), không cần vnstock (gói vnstock đang bị PyPI cách ly).
- `fetch_data.py`: gom dữ liệu và tính chỉ báo. Chạy thử: `python fetch_data.py FPT --pretty`
- `tools/probe_vci.py`: dò lại endpoint VCI khi API đổi (chạy bằng workflow "Dò API VCI").
- `.github/workflows/test-data.yml`: chạy thử FPT, VCB, HPG với dữ liệu thật mỗi lần đẩy code (Actions > Run workflow để thử mã khác).
- `api.py`: API cho n8n theo hợp đồng `/n8n/HUONG_DAN.md`: `GET /analyze?symbol=FPT` với header `X-API-Key`, và `GET /health`.
- `test_offline.py`: chạy thử bằng dữ liệu giả lập, không cần mạng.
- `render.yaml`: triển khai lên Render (khóa DATA_API_KEY được Render tự sinh, chép sang node "Cấu hình" của n8n).

Mã HTTP: 200 có dữ liệu, 404 `SYMBOL_NOT_FOUND`, 400 mã sai định dạng, 401 sai khóa, 502 nguồn dữ liệu lỗi.
Cache: kết quả 10 phút trong RAM (`RESULT_CACHE_TTL`), dữ liệu thô BCTC 6 giờ trên đĩa.

Chống ngủ (Render free ngủ sau 15 phút không có request, đánh thức mất 30-60 giây, vượt mức chờ 7 giây của n8n):
dùng cron-job.org (làm được trên điện thoại) gọi `https://<app>.onrender.com/health` mỗi 10 phút.

Chú ý: `valuation.pe_industry` luôn null (chưa có nguồn). `valuation.vci_view` là khuyến nghị và giá mục tiêu của chuyên viên VCI.
Đã đối chiếu doanh thu, LNST công ty mẹ FPT quý 3/2025 và 3/2026 với SSI: khớp.
Thời gian thật (GitHub Actions, máy ở Mỹ): 2-3 giây lần đầu mỗi mã, dưới 0,5 giây khi có cache.
