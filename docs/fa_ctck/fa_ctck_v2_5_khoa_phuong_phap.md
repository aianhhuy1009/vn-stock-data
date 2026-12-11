# Bộ FA công ty chứng khoán v2.5: khóa phương pháp và tiêu chí nghiệm thu TRƯỚC khi chạy

(Bản chép từ dự án "Phan tich tai chinh multi", file thiet_ke/fa_ctck_v2_5_khoa_phuong_phap.md, bản 09/12/2026, chưa có bổ sung theo phần II của Anh.)

Bản này viết ngày 09/12/2026, trước khi chạy bất kỳ phép thử nào của v2.5.

Sau khi Anh duyệt, em sẽ lưu bản này vào nhánh `claude/do-ctck`. Ngày lưu trên GitHub sẽ chứng minh bản được khóa trước khi có kết quả. Từ đó trở đi:
- Em không đổi công thức, ngưỡng hay định nghĩa sau khi đã thấy kết quả.
- Nếu phát hiện code làm sai so với bản này, em sửa code cho đúng bản này và ghi lại vào mục 8.
- Em không sửa bản này để kết quả trông đẹp hơn.

## 1. Mẫu và dữ liệu

**Mẫu chính:** 10 mã đang dùng (SSI, VND, HCM, VCI, MBS, SHS, VIX, FTS, BSI, ORS).

**Mẫu mở rộng: chọn theo quy tắc, không chọn tay.**
- Danh sách gốc là mọi mã được SSI xếp cùng ngành ICB cấp 4 với SSI (Môi giới chứng khoán) vào ngày 09/12/2026, tổng 43 mã. Nguồn là SSI, để không phụ thuộc VCI.
- 33 mã ngoài mẫu chính ghi trong `tools/mau_ctck_mo_rong.txt`.
- Một mã được giữ khi có ít nhất 20 quý BCTC trên VCI theo mẫu công ty chứng khoán (có nos445 hoặc nos446) và có LNTT (isa16).
- Mã không đạt quy tắc thì bị loại. Em không thay bằng mã khác.
- Báo cáo ghi rõ: số mã trong danh sách gốc, số mã được giữ, mã bị loại và lý do.

**Kết quả lọc mẫu mở rộng (chỉ kiểm độ đủ dữ liệu, chưa chấm gì; dữ liệu do kiểm tra tự động trên GitHub lấy về ngày 09/12):**
- 29 trên 33 mã được giữ.
- 4 mã bị loại vì chưa đủ 20 quý theo mẫu công ty chứng khoán: HBS (19 quý), VPX (19), LPS (9), KAI (8).
- Mẫu kiểm định gồm 39 mã: 10 mã mẫu chính và 29 mã mẫu mở rộng.

**Hạn chế phải ghi trong báo cáo:**
1. Thiên lệch sống sót: chỉ có doanh nghiệp đang niêm yết, không có doanh nghiệp đã hủy niêm yết.
2. Số VCI là số hiện tại. Nếu doanh nghiệp đã trình bày lại số cũ thì em không lấy được số gốc đã công bố lúc đó.
3. Chưa dựng lại được giá chưa điều chỉnh của quá khứ, nên phần định giá không được kiểm ngoài mẫu.

Nếu sau này có dữ liệu doanh nghiệp đã hủy niêm yết từ nguồn khác, em sẽ kiểm trên một tập riêng, không trộn vào mẫu chính.

**Thời điểm:**
- Chấm tại quý t chỉ dùng số đến hết quý t.
- Với các mốc năm, ngày chấm là 31/12/Y và dùng BCTC quý 3/Y, quý gần nhất đã công bố trước ngày đó.
- Kết quả "sau" là số của quý t+4. Số này chỉ dùng để đối chiếu, không dùng để chấm.
- Các quý được chấm: từ quý thứ 9 có dữ liệu của mỗi mã đến 2026Q3. Các quý có kết quả sau: đến 2025Q3.

## 2. Hai phiên bản chạy song song trên cùng dữ liệu

- **Bản đang dùng làm mốc (v2.4):** giữ nguyên như file `fa_cong_ty_chung_khoan_v2_4.md`, commit `5d4e82e`.
- **Bản thử thách (v2.5):** giống v2.4, chỉ thay nhóm 1 và nhóm 2 như mục 3. Nhóm 3, 4, 5 và phần định giá giữ nguyên.

## 3. Công thức v2.5 (khóa)

### 3.1 Nhóm 1: tăng trưởng so với ngành cùng quý

- g = tăng trưởng LNST cổ đông mẹ 4 quý so với 4 quý cùng kỳ (như v2.4).
- g_nganh = trung vị g của mọi mã trong mẫu (chính và mở rộng) tại cùng quý. Chỉ lấy mã có LNST 4 quý cùng kỳ dương. Cần ít nhất 8 mã; nếu ít hơn thì nhóm 1 là N/A, không phải 0.
- Chênh = g − g_nganh, tính bằng điểm %.

Luật chấm:
- **+1:** chênh > +15 điểm %, g > 0, và qua đủ các kiểm tra chất lượng của v2.4 (lợi nhuận đã thực hiện cũng tăng; phần tăng không chủ yếu nhờ lãi chưa thực hiện).
- **−1:** chênh < −15 điểm % và g < 0.
- **0:** các trường hợp còn lại.

Các trường hợp đặc biệt giữ như v2.4:
- Nền 4 quý cùng kỳ ≤ 0: lỗ thành lãi thì 0, tiếp tục lỗ thì −1.
- Nền thấp (dưới 1% vốn chủ): 0.

Báo cáo luôn hiện cả g, g_nganh và số mã dùng để tính trung vị.

### 3.2 Nhóm 2: ROE hiện tại và ROE qua chu kỳ

- ROE 4 quý (R4): như v2.4, LNST mẹ 4 quý chia vốn chủ bình quân.
- ROE qua chu kỳ (R12): trung vị của 12 giá trị R4 liền nhau đến quý t, phủ khoảng 15 quý lợi nhuận. Thiếu 12 giá trị thì R12 là N/A, nhóm 2 chấm như v2.4 và ghi "chưa đủ 12 quý".

Luật chấm:
- **+1:** R4 > 15% và R12 > 15%, đồng thời không bị chặn bởi luật nào dưới đây.
- **−1:** R4 < 8% và R12 < 8%.
- **0:** các trường hợp còn lại.

Các luật chặn +1:
- Giữ hai luật của v2.4: nợ có lãi/vốn chủ ≥ 2,0; ROE tăng từ 3 điểm % trở lên mà ROA không tăng.
- Thêm luật mới: lãi đánh giá lại 8 quý (trước thuế) > 30% LNTT 8 quý. Hai số cùng cơ sở trước thuế nên không cần giả định thuế. Ngưỡng 30% là ngưỡng Anh đã chốt cho nhóm 3.

Dòng xu hướng (chỉ hiển thị, không cộng trừ):
- R4 − R12 ≥ +3 điểm %: "đang cải thiện".
- R4 − R12 ≤ −3 điểm %: "đang suy yếu".
- Còn lại: "tương đối ổn định".
- Nếu trong 4 quý vốn chủ tăng trên 20% do phát hành, ghi thêm: "ROE giảm một phần do tăng vốn".

ROE loại lãi đánh giá lại (chỉ hiển thị, ghi rõ ƯỚC TÍNH):
- Công thức: (LNST 4 quý − 80% × lãi đánh giá lại 4 quý × LNST mẹ/LNST) / vốn chủ bình quân.
- Thuế suất 20% là giả định, được lưu cùng kết quả.
- Nếu LNST ≤ 0 hoặc thiếu số đánh giá lại thì ghi "KHÔNG XÁC ĐỊNH".

## 4. Định nghĩa dùng để nghiệm thu (khóa)

**Điểm cao:** tổng điểm ≥ 7.

**Điểm thấp:** tổng điểm < 6. Đây là mức bot gắn nhãn CHƯA PHÙ HỢP.

**Lợi nhuận chất lượng thấp tại thời điểm chấm:** có ít nhất một trong ba điều sau:
- Lãi đánh giá lại > 30% LNTT 8 quý.
- Lỗ các quý tự doanh lỗ ≥ 10% LNTT 8 quý, và có ít nhất 2 quý lỗ.
- LNTT 8 quý ≤ 2% vốn chủ bình quân.

**Rủi ro tài chính nghiêm trọng tại thời điểm chấm:** có ít nhất một trong các điều sau:
- Vốn chủ âm.
- Vốn chủ dưới 10% tổng tài sản.
- Nợ có lãi/vốn chủ > 2,5.
- Margin tách được và margin/vốn chủ > 1,8.
- Nhóm 3 bị −1.
- LNST 4 quý ≤ 0.

**Doanh nghiệp yếu tại thời điểm chấm:** LNST 4 quý ≤ 0, hoặc LNST 4 quý giảm từ 50% trở lên so với cùng kỳ.

**Doanh nghiệp trở nên yếu (sự kiện sau):** tại quý t+4, LNST 4 quý ≤ 0 hoặc ROE 4 quý < 5%. Em dùng mức tuyệt đối để không gọi cả ngành là "yếu" chỉ vì thị trường đi xuống.

**Được nhận diện:** tại quý t, điểm < 6, hoặc báo cáo hiện ít nhất một rủi ro nghiêm trọng ở trên.

## 5. Tiêu chí nghiệm thu (khóa)

Mỗi tiêu chí báo riêng cho v2.4 và v2.5, và riêng cho mẫu chính, mẫu mở rộng, toàn bộ.

**A. Phân loại chất lượng**
- A1: trong các lần điểm cao, tỷ lệ có lợi nhuận chất lượng thấp hoặc rủi ro nghiêm trọng phải ≤ 20%. Em coi trên 20% là "thường xuyên".
- A2: mọi lần doanh nghiệp yếu tại thời điểm chấm phải có điểm < 6 hoặc cảnh báo rõ. Yêu cầu 100%; liệt kê từng trường hợp sót.
- A3: mọi lần có rủi ro nghiêm trọng phải hiện ra ngay cạnh điểm tổng, dù điểm cao. Yêu cầu 100%; đếm số lần điểm ≥ 7 mà vẫn có rủi ro nghiêm trọng.

**B. Liên hệ với kết quả kinh doanh** (không yêu cầu tương quan dương mọi năm)
- Chỉ số chính: trong từng quý, xếp hạng điểm của các mã, rồi so với xếp hạng ROE 4 quý ở t+4; lấy trung bình các quý. So trong cùng quý để bỏ phần chu kỳ chung của thị trường.
- Báo thêm, không dùng làm điều kiện: tương quan với LNST tuyệt đối ở t+4 (lãi hay lỗ), với tăng trưởng LNST, theo từng mốc năm và gộp.
- Tương quan âm kéo dài và có hệ thống được định nghĩa là: hệ số với ROE t+4 dưới −0,3 ở ít nhất 3 trong 4 mốc năm, hoặc chỉ số chính dưới −0,2. Nếu xảy ra, em phải tìm nguyên nhân trước khi đề xuất khóa.
- Liệt kê đủ mọi trường hợp điểm ≥ 7 mà LNST năm sau giảm từ 30% trở lên, và điểm < 6 mà LNST năm sau tăng từ 50% trở lên. Mỗi trường hợp ghi là do chu kỳ chung (trung vị ngành cùng chiều) hay do riêng doanh nghiệp.

**C. Phát hiện doanh nghiệp yếu**
- Báo số sự kiện yếu, số được nhận diện trước 4 quý, số bị bỏ sót (liệt kê từng trường hợp) và số báo động nhầm.
- Báo tỷ lệ phát hiện (trong các sự kiện yếu, bao nhiêu được nhận diện) và độ chính xác (trong các lần nhận diện, bao nhiêu đúng là yếu sau đó).
- Đếm cả theo lần chấm và theo đợt (các quý liền nhau của cùng một mã tính là một đợt).

**D. Chu kỳ (Anh thêm ngày 09/12; chỉ báo cáo, không dùng để chọn phiên bản)**

Giai đoạn của ngành tại quý t, xác định chỉ bằng số đến quý t:
- **Hưng phấn:** trung vị R4 của ngành trừ trung vị R12 của ngành ≥ +5 điểm %.
- **Suy giảm hoặc đáy:** hiệu số đó ≤ −5 điểm %.
- **Bình thường:** các trường hợp còn lại.

Hai câu hỏi cần trả lời:
- D1. Có tránh đánh giá quá cao doanh nghiệp ở đỉnh chu kỳ không? Đo bằng tỷ lệ điểm ≥ 7 trong các quý hưng phấn của v2.4 so với v2.5. Liệt kê các trường hợp điểm ≥ 7 ở quý hưng phấn mà 4 quý sau doanh nghiệp trở nên yếu.
- D2. Có nhận diện được doanh nghiệp phục hồi từ đáy mà nền tài chính vẫn an toàn không? Xét các quý suy giảm hoặc đáy. "Phục hồi an toàn" là: không có rủi ro nghiêm trọng tại t, và ROE 4 quý ở t+4 ≥ 10%. Đo tỷ lệ các trường hợp này có điểm ≥ 6, tức là không bị xếp CHƯA PHÙ HỢP.

Nguyên tắc ghi vào báo cáo: điểm FA trả lời câu "doanh nghiệp có chất lượng tài chính và khả năng tồn tại tốt không". Định giá và chu kỳ là hai lớp riêng. P/B thấp đi cùng ROE suy giảm không tự động có nghĩa là rẻ.

## 6. Luật chọn phiên bản (khóa trước)

v2.5 thay v2.4 ở nhóm 1-2 khi đạt đủ ba điều kiện so với v2.4:
- (1) Chỉ số chính của B không thấp hơn v2.4.
- (2) Tỷ lệ phát hiện ở C không thấp hơn v2.4 quá 5 điểm %.
- (3) Tỷ lệ A1 không cao hơn v2.4 quá 5 điểm %.

Nếu không đạt thì giữ v2.4 và ghi lý do. Em vẫn tách riêng tác động của nhóm 1 và nhóm 2 để Anh tham khảo, nhưng chỉ quyết định theo cả gói.

A2 và A3 là điều kiện của cả hai phiên bản. Trường hợp nào sót thì sửa phần hiển thị cảnh báo, không sửa điểm.

Nếu một tiêu chí không kiểm được vì thiếu dữ liệu, kết luận sẽ ghi "hoàn thành trong phạm vi dữ liệu hiện có, còn hạn chế cần theo dõi", không ghi "đã chứng minh".

## 7. Thứ tự làm

1. Anh duyệt bản này.
2. Lưu bản này lên GitHub.
3. Thu dữ liệu mẫu mở rộng: đã xong, chỉ kiểm độ đủ dữ liệu, chưa chấm.
4. Chạy và gửi kết quả.
5. Hoàn thiện P/B và 5 lớp đánh giá.
6. Gửi v2.5 kèm bảng so với v2.4.

## 8. Nhật ký sửa lỗi code sau khi khóa

(trống)
