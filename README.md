# Bot phân tích cổ phiếu VN + tầng dữ liệu

## Bot Telegram (không cần n8n)

`bot.py` chạy ngay trong dịch vụ `api.py` trên Render: Telegram gửi tin tới webhook, bot lấy dữ liệu (0 token),
gọi 3 agent song song (FA, Vĩ mô + tìm tin, Kỹ thuật), rồi agent CIO viết báo cáo tối đa 360 từ.
Có `ANTHROPIC_API_KEY` thì dùng Claude (Haiku 5.5 cho 3 agent, Sonnet 5.5 cho CIO, Vĩ mô tìm tin bằng web search của Claude);
agent nào lỗi hoặc hết credit thì tự chạy lại bằng Gemini. Không có khóa Claude thì chạy toàn Gemini như cũ.

Bật bot: trên Render, vào dịch vụ > Environment, thêm 3 biến rồi Save (Render tự deploy lại):

| Biến | Lấy ở đâu |
|---|---|
| `TELEGRAM_BOT_TOKEN` | @BotFather > /newbot |
| `ANTHROPIC_API_KEY` | platform.claude.com > API keys (trả trước, nạp tối thiểu 5 USD) |
| `GEMINI_API_KEY` | aistudio.google.com/apikey (dự phòng; cần ít nhất 1 trong 2 khóa) |
| `ALLOWED_CHAT_IDS` | Để trống lúc đầu, nhắn bất kỳ cho bot, bot trả về chat id của bạn, điền vào đây |

Webhook tự đăng ký khi khởi động (dùng `RENDER_EXTERNAL_URL`). Đường dẫn và secret suy ra từ token.

Đổi model không cần sửa code: `GEMINI_MODEL_FA`, `GEMINI_MODEL_MACRO`, `GEMINI_MODEL_TA`, `GEMINI_MODEL_CIO`
(mặc định đều là `gemini-3.5-flash-lite`), `GEMINI_FALLBACK_MODELS` (mặc định `gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash`: model chính quá tải 503 thì thử lại sau 1 giây, rồi lần lượt chuyển sang các model này; hết hạn mức hay lỗi máy chủ cũng vậy), `GEMINI_THINKING` (mặc định `low`), `GEMINI_SEARCH` (mặc định `true`; Google Search trên Gemini 3+ không có trong gói miễn phí, bị 429 thì bot tự chạy lại không tìm kiếm và tạm tắt 1 giờ),
`AGENT_TIMEOUT` (12 giây), `CIO_TIMEOUT` (15 giây), `MAX_WORDS` (360), `SHOW_TIMING` (true).
Mỗi báo cáo tốn 4 lượt gọi Gemini. Nhắn `/kiemtra` cho bot để xem model nào khóa API của bạn dùng được.
Đổi tài khoản Gemini: tạo khóa mới ở aistudio.google.com/apikey bằng tài khoản kia, dán vào `GEMINI_API_KEY` trên Render, Save. Hạn mức thật của khóa API xem ở aistudio.google.com/rate-limit.
Claude: `LLM_PROVIDER` (`auto` mặc định, `claude` = không lùi về Gemini, `gemini` = tắt Claude), `CLAUDE_MODEL_FA/_MACRO/_TA/_CIO`
(mặc định `claude-haiku-5-5`, CIO `claude-sonnet-5-5`; đặt CIO thành `claude-haiku-5-5` để rẻ hơn), `CLAUDE_EFFORT` (`low`),
`CLAUDE_SEARCH_MAX_USES` (2 lượt tìm/báo cáo, 0,01 USD/lượt), `CLAUDE_TIMEOUT_MACRO` (20 giây vì có tìm tin). Ước tính khoảng 0,03 đến 0,05 USD/báo cáo.
Mỗi agent là một thư mục riêng trong `agents/` (prompt, thông số, schema vào/ra), xem bảng thông số ở `agents/README.md`. Chạy thử từng agent với dữ liệu thật: Actions > "Chạy thử agent". Test giả lập: `python test_bot.py`, `python test_agents.py`.

## Webapp cho nhóm nhỏ (bản thử)

Trang web ở chính địa chỉ dịch vụ (`https://vn-data-api-us.onrender.com/`), chạy chung với bot, không thêm dịch vụ nào. Người dùng nhập mã truy cập, gõ mã cổ phiếu và nhận báo cáo: khuyến nghị (do `agents/rules.py` quyết định), thẻ đèn xanh/vàng/đỏ cho từng chỉ số, biểu đồ giá và lợi nhuận, các tab Cơ bản, Vĩ mô, Kỹ thuật. Bản chuyên sâu thêm agent `giai_thich` viết diễn giải cho người mới.

- Mã nguồn: `web.py` (API, giới hạn, ngân sách, đèn chỉ số), `store.py` (đệm/đếm, Redis hoặc RAM), `web/` (trang tĩnh, không thư viện ngoài), `agents/giai_thich/`.
- Khóa AI chỉ ở máy chủ. Chống lạm dụng: mã truy cập theo người, lượt/người/ngày, lượt/IP/ngày, khóa IP nhập sai mã 10 lần, trần chi tiêu ngày/tháng (hết trần báo "mai quay lại"), đệm báo cáo theo mã đến 0h giờ VN.
- Đèn chỉ số dùng đúng ngưỡng trong prompt FA, TA và `rules.py`, chỉ để trình bày, không đổi khuyến nghị.
- Chi phí đo từ `usage` của từng lượt gọi Claude (`llm_claude.cost_usd`), xem tổng ở `GET /web/api/stats` (header `X-API-Key: DATA_API_KEY`).

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `WEB_ACCESS_CODES` | (trống = tắt web) | `Ten1:ma1,Ten2:ma2`, mỗi người một mã |
| `WEB_USER_PER_DAY` | 5 | báo cáo mới mỗi người mỗi ngày (xem lại mã đã có trong ngày không tính) |
| `WEB_DEEP_PER_DAY` | 2 | trong đó bản chuyên sâu |
| `WEB_IP_PER_DAY` | 10 | báo cáo mới mỗi IP mỗi ngày |
| `WEB_BUDGET_DAY_USD` | 0.5 | trần chi tiêu AI của web mỗi ngày |
| `WEB_BUDGET_MONTH_USD` | 10 | trần chi tiêu AI của web mỗi tháng |
| `REDIS_URL` | (trống = RAM) | Render Key Value `vn-web-kv` để đệm/đếm không mất khi dịch vụ ngủ |
| `WEB_ALLOWED_ORIGINS` | (trống) | chỉ cần khi đặt trang ở tên miền khác (Cloudflare Pages) |

Test offline: `python test_web.py` (giả lập AI, không tốn tiền).

## Số vĩ mô chính thức (0 token)

`vi_mo/` lấy số vĩ mô bằng Python, AI chỉ diễn giải (Anh duyệt 09/12/2026):

| Chỉ tiêu | Nguồn | Cách lấy |
|---|---|---|
| Tỷ giá trung tâm USD/VND | Ngân hàng Nhà nước, trang tỷ giá sbv.gov.vn | tự động, đệm 6 giờ |
| CPI (so với tháng trước, cùng kỳ, tháng 12, bình quân), lạm phát cơ bản, 11 nhóm hàng | Cục Thống kê, file Excel kèm bài công bố hằng tháng | tự động, đệm 24 giờ |
| Lãi suất tái cấp vốn, tái chiết khấu, cho vay qua đêm | `config/lai_suat_dieu_hanh.json`: số quyết định, ngày ký, ngày hiệu lực, quyết định bị thay thế, danh sách nguồn có loại (ORIGINAL_SBV_DOCUMENT văn bản gốc NHNN > OFFICIAL_GOVERNMENT_CONFIRMATION Cổng Thông tin điện tử Chính phủ > REFERENCE_TEXT bản đăng lại, chỉ tham chiếu) và nhật ký rà soát | nhập tay khi NHNN đổi: THÊM mục mới, không sửa mục cũ. Thiếu nguồn chính thức hoặc chuỗi thay thế đứt -> INVALID. Quá 60 ngày chưa rà soát -> STALE "cần rà soát" |
| Lãi suất bình quân liên ngân hàng: qua đêm, 1 tuần, 2 tuần, 1, 3, 6, 9 tháng, kèm doanh số | Ngân hàng Nhà nước, JSON công khai mà trang "Lãi suất thị trường liên ngân hàng" tự gọi (`/o/headless-delivery/v1.0/content-structures/3450260/structured-contents`), NHNN đăng chậm ~1 ngày làm việc | tự động, đệm 6 giờ; kỳ hạn không đăng thì NOT_PUBLISHED, không bù |
| Đối chiếu lãi suất điều hành | trang "Lãi suất NHNN quy định" (structure 3450482) | tự động; lệch mức hoặc số quyết định với cấu hình -> STALE "cần rà soát" (không tự đổi theo web) |
| Tỷ giá USD/VND liên ngân hàng | chưa có nguồn chính thức có cấu trúc | luôn NOT_AVAILABLE, không suy diễn |

- 6 trạng thái: AVAILABLE, STALE (số cũ), NOT_PUBLISHED, SOURCE_UNAVAILABLE, NOT_AVAILABLE, INVALID. Thiếu số thì value rỗng, không bao giờ là 0.
- Số cũ: tỷ giá và lãi suất liên ngân hàng quá 3 ngày làm việc (ngày nghỉ Tết, nghỉ bù điền ở `config/ngay_nghi_vn.json` theo văn bản Chính phủ/Bộ Nội vụ, mỗi năm ghi số văn bản và đường dẫn; từ tháng 10 nếu năm sau chưa có lịch thì nhắc cập nhật); CPI qua ngày 10 chưa có tháng trước.
- Point-in-time: chỉ dùng số có ngày công bố trước thời điểm phân tích. Lịch sử lưu ở repo vn-stock-snapshots (`data/vi_mo/`), chỉ nối thêm.
- Telegram có 1 dòng 🌐 do Python in; lệnh `/vimo` xem đủ bảng; webapp tab Vĩ mô có mục "Số liệu chính thức"; `GET /vimo` (X-API-Key).
- `/health` làm ấm đệm ở luồng nền. Tắt cả phần này: biến `VI_MO=off`.
- Bản v4.2 (Anh duyệt 09/12/2026): Agent Vĩ mô trả thêm `danh_gia_tac_dong` cho từng cổ phiếu: ngắn hạn (1-3 tháng) và trung-dài hạn (6-24 tháng) theo 4 mức (Rất tích cực, Tích cực, Trung tính, Bất lợi; thiếu cơ sở thì "Chưa đủ cơ sở"), mức độ ảnh hưởng (Nhỏ, Trung bình, Lớn) tách khỏi độ tin cậy, kênh tác động gắn mã chỉ tiêu chính thức. `agents/rules.danh_gia_vi_mo` điền số, ngày, nguồn, trạng thái từ bảng chính thức, bỏ kênh không có số, đếm hai loại bằng chứng (dữ liệu chính thức, tin tức). Bảng chỉ hỗ trợ CIO và hiển thị: KHÔNG vào điểm FA, nhãn, luật khuyến nghị (cổng "từ 2 tin" của nhãn giữ nguyên). Test: `python test_vi_mo_tac_dong.py`.
- Test: `python test_vi_mo.py` (mẫu thật trong `vi_mo/mau/`). Chạy thật từ máy chủ Mỹ: Actions > "Dò nguồn vĩ mô chính thức".
- `vi_mo/` và `config/` được chép sang repo vn-stock-snapshots (`tools/`): sửa ở đây rồi chép sang.

## Sổ khuyến nghị bất biến (bước 2 Multi v5.0.1, mặc định TẮT)

`so_khuyen_nghi.py`: mỗi khuyến nghị MỚI (Telegram hoặc webapp; báo cáo lấy từ đệm không tính) được ghi vào repo riêng
tư vn-stock-snapshots, nhánh `so-khuyen-nghi`, thành một commit chỉ THÊM hai file:

- `so_khuyen_nghi/ban_ghi/<YYYY-MM>/<id>.json`: mã, kênh, thời điểm (UTC và giờ VN), giá tham chiếu và ngày giá,
  nhãn ngắn hạn và trung-dài hạn, tỷ trọng, điểm FA và điểm thành phần, định giá, cờ đỏ, kỹ thuật, toàn bộ quyết định
  `rules.quyet_dinh`, chất lượng dữ liệu (Agent 0, kỳ BCTC, ngày công bố), mã băm dữ liệu vào, mô hình AI từng agent,
  phiên bản (commit Render, luật CTCK, dấu hiệu, vĩ mô, giá trị các biến cờ không bí mật).
- `so_khuyen_nghi/ho_so/<YYYY-MM>/<id>.json.gz`: dữ liệu vào nguyên vẹn, đầu vào và đầu ra từng agent, chấm FA,
  Agent 0, quyết định, văn bản CIO: đủ để tái tạo khuyến nghị.

Không sửa, không xóa: kiểm đường dẫn chưa có trước khi ghi, cập nhật nhánh không force (bị lệch thì làm lại trên đầu nhánh
mới). Ghi ở luồng nền, lỗi chỉ in log `SO_KN_LOI` kèm dòng `SO_KN_BAN_GHI {...}` để khôi phục; không làm lỗi hay chậm báo cáo.

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SO_KHUYEN_NGHI` | `0` | `1` để bật |
| `SO_KN_GITHUB_TOKEN` | (trống) | bí mật: fine-grained token chỉ cho repo vn-stock-snapshots, quyền Contents: Read and write |
| `SO_KN_REPO` | `aianhhuy1009/vn-stock-snapshots` | |
| `SO_KN_NHANH` | `so-khuyen-nghi` | nhánh phải có sẵn; code không tự tạo nhánh |

Test: `python test_so_khuyen_nghi.py` (giả lập AI và GitHub, không gọi mạng).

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
