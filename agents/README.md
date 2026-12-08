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
- Vào: thông tin mã, BCTC 6 quý (có CFO từng quý), CFO 4 quý và CFO/LNST, P/E, P/B, ROE, chỉ số ngân hàng (NIM, NPL, CASA, CIR, LLR), P/E và P/B trung bình 5 năm.
- Chấm điểm: bắt đầu 5, cộng/trừ theo tiêu chí ngành; cờ đỏ nặng thì tối đa 6. Định giá so với trung bình 5 năm (Rẻ: thấp hơn ≥15% và LNST còn tăng; Đắt: cao hơn >20%).
- Ra: `nganh`, `diem_bctc` 1-10, `dinh_gia` Rẻ/Hợp lý/Đắt, `diem_manh` (≤2), `co_do` (≤3), `tom_tat`.
- Biến ghi đè: `GEMINI_MODEL_FA`, `AGENT_TIMEOUT`, `GEMINI_THINKING`.

**Vĩ mô & Tin tức** (`macro/`)
- Vào: thông tin mã, ngày hôm nay. Tự tìm tin 30 ngày bằng Google Search (bị 429 thì chạy lại không tìm kiếm).
- Chấm 3 lớp: vĩ mô chung 30%, chu kỳ ngành 50%, sự kiện doanh nghiệp 20%.
- Ra: `tac_dong` Thuận lợi/Trung tính/Bất lợi, `yeu_to` (≤2), `tin_chinh` (≤2, dạng "dd/mm: ..."), `rui_ro`.
- Biến ghi đè: `GEMINI_MODEL_MACRO`, `AGENT_TIMEOUT`, `GEMINI_THINKING`, `GEMINI_SEARCH`.

**Kỹ thuật** (`ta/`)
- Vào: giá, EMA9, WMA45, RSI14, khối lượng và TB20, hỗ trợ, kháng cự, đỉnh/đáy 20, 60 phiên và 52 tuần.
- Ra: `xu_huong` Tăng/Đi ngang/Giảm, `dong_tien` Vào/Trung tính/Ra, `rsi`, `entry` [thấp, cao] hoặc null, `sl`, `tp` [tp1, tp2], `rr`, `tin_hieu`.
- Sau agent này, code tự tính lại % cắt lỗ và R:R (`kiem_tra_ta`): cắt lỗ ≤ 7%, R:R ≥ 2.
- Biến ghi đè: `GEMINI_MODEL_TA`, `AGENT_TIMEOUT`, `GEMINI_THINKING`.

**CIO** (`cio/`)
- Vào: 3 gói JSON trên và `kiem_tra_ta`.
- Ra: bản tin 📊 🕒 🎯 1⃣ 2⃣ 3⃣ ⚠ (thẻ <b>, <i>), tối đa 200 từ theo prompt, code cắt cứng ở 220 từ.
- Hành động do code chọn (xem mục dưới). Ma trận 7 ô theo điểm FA (≥7, 6-6,9, dưới 6) × vĩ mô × xu hướng TA. Hành động và tỷ trọng: MUA CHUẨN VỊ THẾ 20-30%, MUA THĂM DÒ 10-20%, LƯỚT SÓNG NGẮN 5-10% (SL ≤5%), QUAN SÁT 0%, ĐỨNG NGOÀI/BÁN 0%.
- Luật hạ bậc: định giá Đắt, SL/R:R không đạt (code kiểm tra), RSI trên 70, cờ đỏ nặng.
- Biến ghi đè: `GEMINI_MODEL_CIO`, `CIO_TIMEOUT`, `GEMINI_THINKING`.

## v4.1 (08/12/2026): Python tính và quyết định, AI phân tích và diễn đạt

Luồng: lấy dữ liệu VCI (20 quý BCTC, 40 quý P/E) → **Agent 0** `kiem_soat.py` → **chấm FA** `cham_fa.py` → 3 agent AI → `rules.py` → CIO viết lời.

- `fin_metrics.py` (gốc repo): TTM, TTM trước, tăng trưởng TTM, CAGR 3 và 5 năm (tách khỏi TTM), CFO/LNST 4 và 8 quý, biên gộp, nợ vay, các quý bất thường. AI chỉ nhận kết quả này, không nhận quý thô.
- `vci_client.loai_so_lieu`: so 4 quý với số cả năm. Lũy kế thì trừ hai kỳ ra số riêng quý; không đối chiếu được thì ghi "chưa xác nhận", không đoán theo quý 4.
- Nguồn từng nhóm dữ liệu ở `meta.nguon` (`nguon`, `lay_luc`, `ky`, `cong_bo`, `thieu`). Thiếu thì ghi thiếu, không thay nguồn khác.
- **Agent 0** (`kiem_soat.kiem_tra`): Đạt / Cảnh báo / Không đạt. Không đạt thì dừng, không gọi AI. Cảnh báo thì `khong_cham` liệt kê phần không được chấm (VD thiếu CFO thì không chấm dòng tiền; dưới 8 quý thì không so TTM).
- **Chấm FA** (`cham_fa.cham`): 5 điểm gốc, mỗi nhóm tiêu chí cộng hoặc trừ tối đa 1. Cờ đỏ nặng thì tối đa 6. Định giá 4 nhãn: Rẻ / Hợp lý / Đắt / **Chưa đủ dữ liệu**. Chất lượng lợi nhuận: Tốt / Trung bình / Yếu / Chưa đủ dữ liệu. Điểm này ghi đè điểm của agent FA.
- **Hai kết luận** (`rules.quyet_dinh`) cho cùng một bộ dữ liệu, nhà đầu tư tự chọn:
  - Ngắn hạn (vài tuần đến 3 tháng): ma trận cũ + phủ quyết: cờ đỏ nặng, dòng tiền Ra, Đắt hạ một bậc, không có entry hoặc SL trên 7% hoặc R:R dưới 2 hoặc vùng entry rộng trên 2%, RSI trên 70 hạ một bậc, trên 75 tối đa Quan sát. FA từ 6 khi hạ bậc thì bỏ qua Lướt sóng. Có mức lỗ tài khoản dự kiến = tỷ trọng cao nhất × % SL, kèm nhắc giá có thể gap.
  - Trung-dài hạn (6-24 tháng): TÍCH LŨY / CHỜ GIÁ HẤP DẪN / THEO DÕI / CHƯA PHÙ HỢP / CHƯA ĐỦ DỮ LIỆU, kèm điều kiện thoát bằng số (FA dưới 6, cờ đỏ nặng, LNST 4 quý giảm 2 kỳ liền, thủng hỗ trợ lớn kèm dòng tiền Ra) và cờ "đã xảy ra".
  - Vĩ mô "Thuận lợi" chỉ được tính khi có ít nhất 2 tin có ngày, nguồn, URL trong 30 ngày; thiếu thì độ tin cậy Thấp. Tin doanh nghiệp loại Kiểm toán ngoại trừ, Vi phạm pháp lý, Cảnh báo/kiểm soát: ngắn hạn tối đa Quan sát, dài hạn tối đa Theo dõi.
  - Không có ô vị thế cá nhân; dòng cố định cho người đang nắm giữ: quản trị theo giá vốn, SL trong báo cáo là mốc kỹ thuật tham khảo.

### Giai đoạn 3: engine kỹ thuật (`ta_engine.py`)
- Python gán xu hướng (giá, EMA9 so với WMA45) và dòng tiền (KL từ 1,5 lần TB20 kèm giá tăng/giảm).
- Python dò ứng viên VSA trên 20 phiên (No Demand, No Supply, Stopping Volume, Selling Climax, Upthrust, SOS, SOW), gợi ý chỉ khi có từ 2 phiên cùng chiều trong 10 phiên.
- Python lập phương án Entry/SL từ hỗ trợ, EMA9, WMA45 (cách giá tối đa 3%) và bứt phá đỉnh 20 phiên; `rules.ke_hoach` tính TP, R:R; phương án không đạt bị loại trước khi đưa AI.
- Agent Kỹ thuật chỉ chọn `phuong_an` (id hoặc null) và diễn giải VSA. Chọn id không hợp lệ thì coi như không mua; AI lỗi thì dùng phương án R:R cao nhất.

## Luật tính bằng code (`rules.py`, 0 token)

Giữa 3 agent và CIO, code làm những phần cần chính xác tuyệt đối:
- **Chọn TP:** TP1 = mức kháng cự gần nhất phía trên vùng entry (gồm kháng cự, đỉnh 20 và 60 phiên), TP2 = mức kế tiếp. Sau đó tính % cắt lỗ và R:R. Cần cắt lỗ ≤ 7% và R:R ≥ 2.
- **Chọn hành động:** áp ma trận FA × Vĩ mô × Kỹ thuật và luật hạ bậc (định giá Đắt, R:R/SL không đạt, RSI trên 70). CIO chỉ viết lời, không được đổi hành động. Nếu CIO viết sai dòng KHUYẾN NGHỊ thì code sửa lại.
- FA 6-6,9 + giá giảm: ĐỨNG NGOÀI, nhưng nếu giá đã về vùng hỗ trợ (cách hỗ trợ gần nhất hoặc đáy 20 phiên không quá 3%) thì QUAN SÁT.
- Ngưỡng nằm ở đầu `rules.py`: `SL_MAX = 7`, `RR_MIN = 2`, `RSI_MAX = 70`, `VUNG_MUA = 3`, bảng tỷ trọng `TY_TRONG`.

## Ca thử

`cases/FPT.json`, `VCB.json`, `HPG.json`: dữ liệu thật chụp ngày 07/12/2026. `cases/expect.json`: kết quả nên ra theo đúng luật trong prompt (VD VCB và HPG đang giảm nên Kỹ thuật phải ra "Giảm", entry null, CIO không được khuyến nghị MUA; FPT có CFO/LNST 0,49 nên FA phải nêu cờ đỏ dòng tiền).

Chạy thử:
- Trên điện thoại: Actions > "Chạy thử agent" > Run workflow, chọn agent và mã. Mỗi PR sửa `agents/` cũng tự chạy. Kết quả ở trang Summary. Cần thêm secret `GEMINI_API_KEY` một lần.
- Trên máy: `python -m agents.run_case all FPT VCB HPG` (thêm `--live` để lấy dữ liệu mới, `--dry` để chỉ xem đầu vào).
- Test offline: `python test_agents.py` kiểm tra cấu hình, schema, và việc prompt có nhắc đủ các khóa đầu ra.
