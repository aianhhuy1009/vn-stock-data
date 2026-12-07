# Thông số 4 agent

Mỗi agent một thư mục: `prompt.txt` (system prompt), `config.json` (thông số), `input.schema.json` (dữ liệu vào), `output.schema.json` (khung đầu ra). Sửa agent nào thì chỉ sửa thư mục đó. Biến môi trường trên Render vẫn được ưu tiên hơn `config.json`.

## Tóm tắt

| | FA | Vĩ mô | Kỹ thuật | CIO |
|---|---|---|---|---|
| Model | 3.5-flash-lite | 3.5-flash-lite | 3.5-flash-lite | 3.5-flash-lite |
| Thinking | low | low | low | low |
| Temperature | mặc định | mặc định | mặc định | mặc định |
| Token ra tối đa | 4096 | 4096 | 4096 | 4096 |
| Timeout | 12s | 12s | 12s | 15s |
| Google Search | không | có | không | không |
| Đầu ra | JSON | JSON | JSON | văn bản |
| Giới hạn từ | 120 | 120 | 100 | 220 |

Model dự phòng chung khi model chính lỗi 503/429/404/5xx: `GEMINI_FALLBACK_MODELS` (mặc định 3.5-flash-lite, 3.1-flash-lite, 3.6-flash). Mỗi báo cáo tốn 4 lượt gọi.

## Từng agent

**FA & Định giá** (`fa/`)
- Vào: thông tin mã, BCTC 6 quý, P/E, P/B, ROE, chỉ số ngân hàng (NIM, NPL, CASA, CIR, LLR), P/E và P/B trung bình 5 năm.
- Ra: `nganh`, `diem_bctc` 1-10, `dinh_gia` Rẻ/Hợp lý/Đắt, `diem_manh` (≤2), `co_do` (≤3), `tom_tat`.
- Biến ghi đè: `GEMINI_MODEL_FA`, `AGENT_TIMEOUT`, `GEMINI_THINKING`.

**Vĩ mô & Tin tức** (`macro/`)
- Vào: thông tin mã, ngày hôm nay. Tự tìm tin 30 ngày bằng Google Search (bị 429 thì chạy lại không tìm kiếm).
- Ra: `tac_dong` Tích cực/Trung tính/Tiêu cực, `yeu_to` (≤2), `tin_chinh` (≤3, dạng "dd/mm: ..."), `rui_ro`.
- Biến ghi đè: `GEMINI_MODEL_MACRO`, `AGENT_TIMEOUT`, `GEMINI_THINKING`, `GEMINI_SEARCH`.

**Kỹ thuật** (`ta/`)
- Vào: giá, EMA9, WMA45, RSI14, khối lượng và TB20, hỗ trợ, kháng cự, đỉnh đáy 52 tuần.
- Ra: `xu_huong` Tăng/Đi ngang/Giảm, `dong_tien` Vào/Trung tính/Ra, `rsi`, `entry` [thấp, cao] hoặc null, `sl`, `tp` [tp1, tp2], `rr`, `tin_hieu`.
- Sau agent này, code tự tính lại % cắt lỗ và R:R (`kiem_tra_ta`): cắt lỗ ≤ 7%, R:R ≥ 2.
- Biến ghi đè: `GEMINI_MODEL_TA`, `AGENT_TIMEOUT`, `GEMINI_THINKING`.

**CIO** (`cio/`)
- Vào: 3 gói JSON trên và `kiem_tra_ta`.
- Ra: báo cáo 7 dòng 📊 🏢 🌏 📈 🎯 ⚖️ ⚠️, tối đa 200 từ theo prompt, code cắt cứng ở 220 từ.
- Ma trận: FA (Tốt ≥7, TB 5-6, Yếu ≤4) × xu hướng TA, rồi 5 luật hạ bậc (định giá Đắt, vĩ mô Tiêu cực, cờ đỏ nặng, RSI>75, R:R hoặc SL không đạt).
- Biến ghi đè: `GEMINI_MODEL_CIO`, `CIO_TIMEOUT`, `GEMINI_THINKING`.

## Ca thử

`cases/FPT.json`, `VCB.json`, `HPG.json`: dữ liệu thật chụp ngày 07/12/2026. `cases/expect.json`: kết quả nên ra theo đúng luật trong prompt (VD VCB và HPG đang giảm nên Kỹ thuật phải ra "Giảm", entry null, CIO không được MUA).

Chạy thử:
- Trên điện thoại: Actions > "Chạy thử agent" > Run workflow, chọn agent và mã. Kết quả ở trang Summary. Cần thêm secret `GEMINI_API_KEY` một lần.
- Trên máy: `python -m agents.run_case all FPT VCB HPG` (thêm `--live` để lấy dữ liệu mới, `--dry` để chỉ xem đầu vào).
- Test offline: `python test_agents.py` kiểm tra cấu hình, schema, và việc prompt có nhắc đủ các khóa đầu ra.
