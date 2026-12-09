# Dấu hiệu báo trước (giai đoạn 1, thiết kế v9)

Giai đoạn 1 đã nghiệm thu (PR 20). Từ 09/12 kết quả hiển thị kèm báo cáo bot Telegram và webapp (`hien_thi.py`, `truc_tiep.py`):
chỉ hiển thị, ghi "thử nghiệm, chưa kiểm chứng"; không đổi điểm FA, nhãn khuyến nghị; không gửi cho agent AI (0 token); không dự báo EPS.
Tắt nhanh: biến môi trường `DAU_HIEU_BAO_TRUOC=0` trên Render.

- `truc_tiep.py`: lấy nguyên văn VCI (4 phần BCTC kể cả thuyết minh, nhãn, hồ sơ) giống repo ảnh chụp, chạy `chay`, đệm 6 giờ.
- `hien_thi.py`: bản gọn cho hợp đồng dữ liệu (`dau_hieu_bao_truoc`), dòng 🔎 Telegram (lời thường, không mã, bỏ trọng yếu Nhỏ),
  thuật ngữ webapp (mã là gì, cách tính; ngưỡng đọc từ config).

- Dữ liệu: ảnh chụp VCI trong repo riêng `aianhhuy1009/vn-stock-snapshots` (`data/<MÃ>/index.jsonl` + file `.json.gz`).
  `du_lieu.chon_anh_chup(root, ma, den_ngay)` trả đúng bản nhà đầu tư thấy vào ngày đó.
- Ngưỡng thử nghiệm: `config/nguong_thu_nghiem.json` (có phiên bản và lịch sử đổi). Code không viết cứng ngưỡng.
- `thong_ke.py`: lớp 1 (P90 phía tăng, P10 phía giảm, 3 MAD ghi cao/thấp hơn trung vị, mốc 8/12/20 quan sát, MAD quá nhỏ).
- `chi_so.py`: EBIT lõi, EBITDA, lãi vay, nợ vay, nợ vay ròng theo bảng cân đối (kèm thành phần), CFO, DIO/DSO/DPO,
  đẳng thức nợ vay, tăng nguyên giá TSCĐ trong cửa sổ (noc37 lũy kế từ đầu năm, đã xác minh bằng đẳng thức).
- `dau_hieu.py`: A1-SX, A3, A4, B1, B2, B4 (sản xuất), B5, B6, B7 (hai cờ a, b), B8 (chỉ ghi chú).
- `bang_chi_bao.py`: bảng chỉ báo kèm quan sát lớp 1 để đối chiếu tay.

Đối chiếu tay: `python3 tools/doi_chieu.py HPG 2026Q3 --snap ../vn-stock-snapshots/data --out doi_chieu.md`
Bài kiểm: `python3 test_dau_hieu.py`

Chưa làm (sau khi HPG khớp): nhóm A1-BĐS, A2, A5, A6, C1-C4 và chạy 9 mã còn lại.
