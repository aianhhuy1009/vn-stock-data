# Bot phân tích cổ phiếu VN + tầng dữ liệu

## Bot Telegram (miễn phí, không cần n8n)

`bot.py` chạy ngay trong dịch vụ `api.py` trên Render: Telegram gửi tin tới webhook, bot lấy dữ liệu (0 token),
gọi 3 agent Gemini song song (FA, Vĩ mô + Google Search, Kỹ thuật), rồi agent CIO (Gemini) viết báo cáo tối đa 220 từ.

Bật bot: trên Render, vào dịch vụ > Environment, thêm 3 biến rồi Save (Render tự deploy lại):

| Biến | Lấy ở đâu |
|---|---|
| `TELEGRAM_BOT_TOKEN` | @BotFather > /newbot |
| `GEMINI_API_KEY` | aistudio.google.com/apikey |
| `ALLOWED_CHAT_IDS` | Để trống lúc đầu, nhắn bất kỳ cho bot, bot trả về chat id của bạn, điền vào đây |

Webhook tự đăng ký khi khởi động (dùng `RENDER_EXTERNAL_URL`). Đường dẫn và secret suy ra từ token.

Đổi model không cần sửa code: `GEMINI_MODEL_FA`, `GEMINI_MODEL_MACRO`, `GEMINI_MODEL_TA`, `GEMINI_MODEL_CIO`
(mặc định đều là `gemini-3.5-flash-lite`), `GEMINI_FALLBACK_MODELS` (mặc định `gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash`: model chính quá tải 503 thì thử lại sau 1 giây, rồi lần lượt chuyển sang các model này; hết hạn mức hay lỗi máy chủ cũng vậy), `GEMINI_THINKING` (mặc định `low`), `GEMINI_SEARCH` (mặc định `true`; Google Search trên Gemini 3+ không có trong gói miễn phí, bị 429 thì bot tự chạy lại không tìm kiếm và tạm tắt 1 giờ),
`AGENT_TIMEOUT` (12 giây), `CIO_TIMEOUT` (15 giây), `MAX_WORDS` (220), `SHOW_TIMING` (true).
Mỗi báo cáo tốn 4 lượt gọi Gemini. Nhắn `/kiemtra` cho bot để xem model nào khóa API của bạn dùng được.
Đổi tài khoản Gemini: tạo khóa mới ở aistudio.google.com/apikey bằng tài khoản kia, dán vào `GEMINI_API_KEY` trên Render, Save. Hạn mức thật của khóa API xem ở aistudio.google.com/rate-limit.
Mỗi agent là một thư mục riêng trong `agents/` (prompt, thông số, schema vào/ra), xem bảng thông số ở `agents/README.md`. Chạy thử từng agent với dữ liệu thật: Actions > "Chạy thử agent". Test giả lập: `python test_bot.py`, `python test_agents.py`.

## Tầng dữ liệu (0 token)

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
