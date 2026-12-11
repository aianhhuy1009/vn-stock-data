# Bộ FA công ty chứng khoán v2.5: khóa phương pháp và tiêu chí nghiệm thu TRƯỚC khi chạy

**Phiên bản v2.5.1, sửa ngày 11/12/2026 (cập nhật lần 2 cùng ngày, sau khi Anh chọn phương án (a) cho cờ đỏ nặng).** Bản gốc v2.5 ngày 09/12/2026 giữ nguyên ở file `fa_ctck_v2_5_khoa_phuong_phap.md` để đối chiếu. Bản nháp 11/12 (`fa_ctck_v2_5_khoa_phuong_phap_11_12.md`) được thay bằng bản này. **Anh duyệt và chốt 6 chỗ [⚑ Anh chốt 11/12] ngày 11/12/2026; bản này là bản khóa, lưu lên nhánh `claude/do-ctck` cùng ngày, trước khi chạy phép thử v2.5 nào trên 39 mã.**

**Những gì đổi so với bản 09/12.** Mọi chỗ đổi đều có dấu [v2.5.1]. Công thức, ngưỡng và tiêu chí khác giữ nguyên từng chữ (đối chiếu ở mục 10).
1. LNTT 8 quý ≤ 0: mục 3.2 (chặn +1, không tự trừ 1) và mục 4 (lợi nhuận chất lượng thấp). Anh chốt 11/12.
2. Tối thiểu 8 mã hợp lệ, dưới 8 ghi KHÔNG ĐỦ DỮ LIỆU: mục 5.B và 5.D. Anh chốt 11/12.
3. Cùng tập mã cho R4 và R12: mục 5.D. Anh chốt 11/12.
4. Các quý nặng như nhau, đồng hạng theo hạng trung bình, báo kèm số quý, trung vị, nhỏ nhất, lớn nhất, số mã trung bình: mục 5.B. Anh chốt 11/12.
5. Đợt suy yếu và cách tính phát hiện trước 4 quý: mục 4 và 5.C. Anh chốt 11/12.
6. Mẫu số của A1: mục 5.A (em đề xuất, Anh chốt 11/12).
7. Hạn chế mẫu theo ICB hiện tại: mục 1, hạn chế số 4.
8. Sửa chữ cho khớp luật nhãn mới của PR 32: mục 4 và 5.D. Không đổi công thức (xem mục 10).
9. [v2.5.1, cập nhật 11/12 lần 2] Ghi luật nhãn PR 32 theo phương án (a) Anh chốt: cờ đỏ nặng đã xác nhận ưu tiên toàn hệ thống. Chỉ sửa chữ ở mục 4 và mục 10. Không đổi công thức, ngưỡng hay tiêu chí nghiệm thu.

6 chỗ trước đây có dấu ⚑ (phương án em đề xuất) Anh đã chốt cả 6 như đề xuất ngày 11/12/2026. Trong bài, các chỗ này ghi [⚑ Anh chốt 11/12]. Danh sách ở mục 11.

Bản này viết ngày 09/12/2026, trước khi chạy bất kỳ phép thử nào của v2.5.

Anh đã duyệt ngày 11/12/2026; bản này được lưu vào nhánh `claude/do-ctck`. Ngày lưu trên GitHub chứng minh bản được khóa trước khi có kết quả. Từ đó trở đi:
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
4. [v2.5.1] Phân ngành theo ICB hiện tại: danh sách gốc là phân ngành ICB cấp 4 của SSI tại ngày 09/12/2026 và được dùng cho mọi quý trong quá khứ. Mã từng là công ty chứng khoán nhưng nay đã đổi ngành (hoặc đã hủy niêm yết) không có trong mẫu; mã mới chuyển sang ngành này được tính cả những quý trước khi chuyển. Em không dựng lại được phân ngành tại từng thời điểm. Báo cáo ghi rõ hạn chế này, và trung vị ngành ở mục 3.1 và mục D là "trung vị của mẫu theo ICB hiện tại", không phải trung vị ngành đúng tại thời điểm đó.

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
- [v2.5.1, Anh chốt 11/12] Nếu LNTT 8 quý > 0: tính tỷ lệ lãi đánh giá lại 8 quý / LNTT 8 quý và áp ngưỡng 30% như trên.
- [v2.5.1, Anh chốt 11/12] Nếu LNTT 8 quý = 0 hoặc âm: không tính tỷ lệ phần trăm (mẫu số không dương nên tỷ lệ không còn ý nghĩa kinh tế), và luật này **chặn +1 nhóm 2**. Chặn +1 **không** có nghĩa tự động trừ 1 điểm: nhóm 2 khi đó chỉ có thể là 0 hoặc −1, theo đúng luật −1 ở trên.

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

**Điểm thấp:** tổng điểm < 6.
- [v2.5.1] Bản 09/12 ghi thêm "Đây là mức bot gắn nhãn CHƯA PHÙ HỢP". Câu này không còn đúng hoàn toàn: theo luật nhãn Anh chốt 11/12 (PR 32), công ty chứng khoán điểm 5 không có cờ đỏ nặng được xếp THEO DÕI. Nghiệm thu dùng **điểm** (< 6), không dùng nhãn, nên định nghĩa và mọi tiêu chí dùng nó giữ nguyên. Luật nhãn không cộng, không trừ điểm, không đi vào A, B, C, D.
- [v2.5.1, cập nhật 11/12 lần 2] Luật nhãn của bot theo phương án (a) Anh chốt, xét từ trên xuống: (1) có ít nhất một cờ đỏ nặng đã xác nhận thì CHƯA PHÙ HỢP, bất kể điểm, mọi ngành; (2) không có cờ: điểm ≤ 4 thì CHƯA PHÙ HỢP, điểm 5 thì THEO DÕI (trung tính hay bù trừ, riêng công ty chứng khoán), điểm ≥ 6 theo luật nhãn hiện hành. "Cờ đỏ nặng đã xác nhận" là cờ của bot (Python tính từ BCTC, hoặc tin doanh nghiệp Python đã đối chiếu văn bản gốc và tự xếp cấp nặng), **khác** danh sách "rủi ro tài chính nghiêm trọng" dưới đây. Luật này chỉ đổi nhãn, không đổi điểm, không đi vào A, B, C, D.

**Lợi nhuận chất lượng thấp tại thời điểm chấm:** có ít nhất một trong ba điều sau:
- Lãi đánh giá lại > 30% LNTT 8 quý.
- Lỗ các quý tự doanh lỗ ≥ 10% LNTT 8 quý, và có ít nhất 2 quý lỗ.
- LNTT 8 quý ≤ 2% vốn chủ bình quân.

[v2.5.1, Anh chốt 11/12] Khi LNTT 8 quý = 0 hoặc âm: lần chấm đó được xếp là **lợi nhuận chất lượng thấp**. Hai tỷ lệ đầu không tính (ghi "không áp dụng, LNTT 8 quý ≤ 0"), không coi là đạt hay không đạt. Điều này khớp với điều kiện thứ ba (LNTT 8 quý ≤ 0 thì cũng ≤ 2% vốn chủ dương). Nếu vốn chủ bình quân ≤ 0 thì lần chấm đó vẫn là lợi nhuận chất lượng thấp, và đồng thời là rủi ro nghiêm trọng (vốn chủ âm).

**Rủi ro tài chính nghiêm trọng tại thời điểm chấm:** có ít nhất một trong các điều sau:
- Vốn chủ âm.
- Vốn chủ dưới 10% tổng tài sản.
- Nợ có lãi/vốn chủ > 2,5.
- Margin tách được và margin/vốn chủ > 1,8.
- Nhóm 3 bị −1.
- LNST 4 quý ≤ 0.

**Doanh nghiệp yếu tại thời điểm chấm:** LNST 4 quý ≤ 0, hoặc LNST 4 quý giảm từ 50% trở lên so với cùng kỳ.

**Doanh nghiệp trở nên yếu (sự kiện sau):** tại quý t+4, LNST 4 quý ≤ 0 hoặc ROE 4 quý < 5%. Em dùng mức tuyệt đối để không gọi cả ngành là "yếu" chỉ vì thị trường đi xuống.

[v2.5.1] **Quý yếu:** quý s mà doanh nghiệp thỏa đúng điều kiện trên tại chính quý s (LNST 4 quý ≤ 0 hoặc ROE 4 quý < 5%). Điều kiện không đổi, chỉ đặt tên để dùng ở mục 5.C.

**Được nhận diện:** tại quý t, điểm < 6, hoặc báo cáo hiện ít nhất một rủi ro nghiêm trọng ở trên. [v2.5.1] Dùng điểm, không dùng nhãn: công ty chứng khoán điểm 5 được xếp THEO DÕI vẫn tính là được nhận diện vì điểm < 6. [v2.5.1, cập nhật 11/12 lần 2] Nhãn CHƯA PHÙ HỢP do cờ đỏ nặng của bot (phương án a) cũng không làm một lần chấm thành "được nhận diện"; chỉ điểm < 6 hoặc rủi ro nghiêm trọng ở danh sách trên mới tính.

## 5. Tiêu chí nghiệm thu (khóa)

Mỗi tiêu chí báo riêng cho v2.4 và v2.5, và riêng cho mẫu chính, mẫu mở rộng, toàn bộ.

**A. Phân loại chất lượng**
- A1: trong các lần điểm cao, tỷ lệ có lợi nhuận chất lượng thấp hoặc rủi ro nghiêm trọng phải ≤ 20%. Em coi trên 20% là "thường xuyên".
  - [v2.5.1] **Mẫu số:** số lần chấm (mỗi mã, mỗi quý t là một lần) có điểm ≥ 7 của chính phiên bản đang xét, trong mọi quý được chấm (mục 1, đến 2026Q3). A1 chỉ dùng số tại quý t nên không cần kết quả t+4. **Tử số:** các lần trong mẫu số có ít nhất một điều kiện lợi nhuận chất lượng thấp hoặc rủi ro nghiêm trọng.
  - Lần chấm không xác định được cả hai loại điều kiện vì thiếu số thì không vào mẫu số, đếm riêng và liệt kê [⚑ Anh chốt 11/12]. Nếu số lần này vượt 10% mẫu số, báo thêm tỷ lệ theo kịch bản xấu nhất (coi các lần đó là có vấn đề).
  - Luôn báo dạng "tử số/mẫu số = tỷ lệ", kèm số mã khác nhau trong mẫu số. Nếu mẫu số dưới 10 thì ghi "mẫu nhỏ" bên cạnh, nhưng luật chọn phiên bản ở mục 6 vẫn dùng đúng con số này [⚑ Anh chốt 11/12].
- A2: mọi lần doanh nghiệp yếu tại thời điểm chấm phải có điểm < 6 hoặc cảnh báo rõ. Yêu cầu 100%; liệt kê từng trường hợp sót.
- A3: mọi lần có rủi ro nghiêm trọng phải hiện ra ngay cạnh điểm tổng, dù điểm cao. Yêu cầu 100%; đếm số lần điểm ≥ 7 mà vẫn có rủi ro nghiêm trọng.

**B. Liên hệ với kết quả kinh doanh** (không yêu cầu tương quan dương mọi năm)
- Chỉ số chính: trong từng quý, xếp hạng điểm của các mã, rồi so với xếp hạng ROE 4 quý ở t+4; lấy trung bình các quý. So trong cùng quý để bỏ phần chu kỳ chung của thị trường.
  - [v2.5.1] **Cách tính từng quý:** hệ số Spearman giữa điểm tại t và ROE 4 quý tại t+4 của các mã có đủ cả hai số trong quý đó.
  - **Đồng hạng** [v2.5.1, Anh chốt 11/12]: điểm là số nguyên nên đồng hạng nhiều. Các mã bằng điểm nhận hạng trung bình của nhóm (ví dụ ba mã cùng đứng hạng 2, 3, 4 thì mỗi mã hạng 3). Hệ số tính bằng tương quan Pearson trên các hạng này, không dùng công thức rút gọn 1 − 6Σd²/(n(n²−1)) vì công thức đó sai khi có đồng hạng. ROE đồng hạng xử lý cùng cách.
  - **Quý được tính** [v2.5.1, Anh chốt 11/12]: có ít nhất **8 mã hợp lệ** (đủ cả điểm tại t và ROE 4 quý tại t+4), và điểm không giống hệt nhau ở mọi mã (khi đó hệ số không xác định).
  - **Dưới 8 mã hợp lệ:** không tính Spearman của quý đó, ghi **KHÔNG ĐỦ DỮ LIỆU**. Không thay bằng 0. Không lấy hệ số của quý trước để thay. Quý đó không vào trung bình. Mọi quý bị loại được đếm và ghi lý do.
  - **Gộp các quý** [v2.5.1, Anh chốt 11/12]: trung bình cộng, mỗi quý nặng như nhau, không theo số mã. Ví dụ ba quý có 10, 20 và 35 mã với hệ số 0,30; 0,20; 0,10 thì chỉ số chính là (0,30 + 0,20 + 0,10)/3 = 0,20. Lý do: B đo khả năng phân biệt doanh nghiệp trong một quý điển hình, không để vài quý nhiều mã chi phối.
  - **Báo kèm** [v2.5.1, Anh chốt 11/12]: số quý hợp lệ, trung vị Spearman, giá trị nhỏ nhất và lớn nhất, số mã trung bình mỗi quý, và số quý có hệ số dương. Người đọc nhờ đó biết kết quả ổn định hay chỉ do vài quý tạo ra.
  - **So v2.4 với v2.5:** chỉ dùng các quý tính được ở cả hai phiên bản, để điều kiện (1) ở mục 6 so trên cùng tập quý.
  - Mẫu chính chỉ có 10 mã nên ngưỡng 8 mã có thể loại nhiều quý; số quý còn lại được ghi rõ.
- Báo thêm, không dùng làm điều kiện: tương quan với LNST tuyệt đối ở t+4 (lãi hay lỗ), với tăng trưởng LNST, theo từng mốc năm và gộp.
- Tương quan âm kéo dài và có hệ thống được định nghĩa là: hệ số với ROE t+4 dưới −0,3 ở ít nhất 3 trong 4 mốc năm, hoặc chỉ số chính dưới −0,2. Nếu xảy ra, em phải tìm nguyên nhân trước khi đề xuất khóa.
- Liệt kê đủ mọi trường hợp điểm ≥ 7 mà LNST năm sau giảm từ 30% trở lên, và điểm < 6 mà LNST năm sau tăng từ 50% trở lên. Mỗi trường hợp ghi là do chu kỳ chung (trung vị ngành cùng chiều) hay do riêng doanh nghiệp.

**C. Phát hiện doanh nghiệp yếu**
- Báo số sự kiện yếu, số được nhận diện trước 4 quý, số bị bỏ sót (liệt kê từng trường hợp) và số báo động nhầm.
- Báo tỷ lệ phát hiện (trong các sự kiện yếu, bao nhiêu được nhận diện) và độ chính xác (trong các lần nhận diện, bao nhiêu đúng là yếu sau đó).
- Đếm cả theo lần chấm và theo đợt.
  - [v2.5.1, Anh chốt 11/12] **Đợt suy yếu:**
    - Một đợt bắt đầu tại quý đầu tiên doanh nghiệp thỏa điều kiện quý yếu (mục 4). Gọi quý đó là s0.
    - Các quý yếu liên tiếp của cùng một mã được gộp thành một đợt. Một đợt là một sự kiện, không phải nhiều sự kiện.
    - Doanh nghiệp có nhiều đợt suy yếu thì mỗi đợt tính riêng, khi giữa hai đợt có ít nhất một quý không thỏa điều kiện yếu.
    - Quý thiếu số liệu không phải quý "không yếu": hai chuỗi quý yếu chỉ cách nhau bởi quý thiếu số liệu được gộp làm một đợt [⚑ Anh chốt 11/12].
  - [v2.5.1, Anh chốt 11/12] **Phát hiện trước 4 quý:** một đợt được tính là phát hiện trước 4 quý nếu tại thời điểm chấm cách đầu đợt đúng 4 quý (quý s0 − 4), hệ thống đã có điểm < 6 hoặc rủi ro nghiêm trọng (mục 4).
    - Nếu chỉ nhận diện được từ quý s0 trở đi, tức là khi sự kiện đã xảy ra, thì **không** tính là phát hiện trước 4 quý. Đó là nhận diện đồng thời, báo riêng.
    - Ví dụ: chấm quý 1/2023 có cảnh báo; quý 1/2024 doanh nghiệp bắt đầu yếu và còn yếu ở quý 2/2024, quý 3/2024. Đây là một đợt (s0 = quý 1/2024) và được phát hiện trước 4 quý.
    - Đợt mà quý s0 − 4 không được chấm (chưa đủ 8 quý dữ liệu trước đó, hoặc s0 là quý đầu tiên có số của mã nên không biết đợt bắt đầu từ lúc nào) thì không vào tỷ lệ phát hiện. Đếm riêng và liệt kê [⚑ Anh chốt 11/12].
  - **Tỷ lệ phát hiện theo đợt** = số đợt được phát hiện trước 4 quý / số đợt có quý s0 − 4 được chấm. Liệt kê từng đợt bị bỏ sót.
  - **Báo động nhầm:** lần chấm t được nhận diện mà t+4 không phải quý yếu. Theo đợt: chuỗi quý t liền nhau được nhận diện của cùng một mã là một đợt cảnh báo; đợt cảnh báo là báo động nhầm khi không quý t nào trong đợt có t+4 là quý yếu. Độ chính xác theo đợt = số đợt cảnh báo có ít nhất một quý t+4 yếu / tổng số đợt cảnh báo.
  - **Mốc thời gian:** quý yếu s xét đến 2026Q3; thời điểm chấm s0 − 4 và mọi quý t của báo động nhầm xét đến 2025Q3 (để đã có t+4). Đợt còn kéo dài ở 2026Q3 ghi "đợt chưa kết thúc"; việc này không ảnh hưởng phát hiện vì chỉ xét đầu đợt.
  - **Theo lần chấm** (báo kèm): trong các lần chấm t có t+4 là quý yếu, bao nhiêu lần t được nhận diện.
  - **Tỷ lệ dùng cho điều kiện (2) ở mục 6:** em đề xuất dùng tỷ lệ **theo đợt** như trên, vì Anh đã chốt một đợt là một sự kiện; tỷ lệ theo lần chấm báo kèm [⚑ Anh chốt 11/12]. (Bản nháp 11/12 em đề xuất ngược lại; em đổi đề xuất cho khớp quyết định gộp đợt của Anh.)

**D. Chu kỳ (Anh thêm ngày 09/12; chỉ báo cáo, không dùng để chọn phiên bản)**

Giai đoạn của ngành tại quý t, xác định chỉ bằng số đến quý t:
- **Hưng phấn:** trung vị R4 của ngành trừ trung vị R12 của ngành ≥ +5 điểm %.
- **Suy giảm hoặc đáy:** hiệu số đó ≤ −5 điểm %.
- **Bình thường:** các trường hợp còn lại.

[v2.5.1, Anh chốt 11/12] **Cùng tập mã cho R4 và R12:** trung vị R4 và trung vị R12 của ngành tại quý t lấy trên **cùng một tập mã**, gồm các mã có đủ cả R4 và R12 (đủ 12 giá trị R4) tại quý t. Mã chỉ có R4 không vào cả hai trung vị. Không được lấy trung vị R4 trên một tập (ví dụ 35 mã) rồi trừ trung vị R12 trên tập khác (ví dụ 18 mã), vì khi đó chênh lệch có thể đến từ khác biệt mẫu chứ không phải chu kỳ.
- Tập mã là toàn bộ mẫu (39 mã), dùng chung cho mẫu chính và mẫu mở rộng khi báo D [⚑ Anh chốt 11/12].
- [v2.5.1, Anh chốt 11/12] Cần ít nhất **8 mã hợp lệ** cho trung vị R4, trung vị R12 và việc xếp giai đoạn. Dưới 8 mã: không tính trung vị và không xếp giai đoạn, ghi **KHÔNG ĐỦ DỮ LIỆU**. Không thay bằng 0. Không lấy giai đoạn hay trung vị của quý trước để thay. Quý đó không vào D1, D2.
- Báo cáo ghi số mã dùng ở từng quý.

Hai câu hỏi cần trả lời:
- D1. Có tránh đánh giá quá cao doanh nghiệp ở đỉnh chu kỳ không? Đo bằng tỷ lệ điểm ≥ 7 trong các quý hưng phấn của v2.4 so với v2.5. Liệt kê các trường hợp điểm ≥ 7 ở quý hưng phấn mà 4 quý sau doanh nghiệp trở nên yếu.
- D2. Có nhận diện được doanh nghiệp phục hồi từ đáy mà nền tài chính vẫn an toàn không? Xét các quý suy giảm hoặc đáy. "Phục hồi an toàn" là: không có rủi ro nghiêm trọng tại t, và ROE 4 quý ở t+4 ≥ 10%. Đo tỷ lệ các trường hợp này có điểm ≥ 6. [v2.5.1] Bản 09/12 ghi thêm "tức là không bị xếp CHƯA PHÙ HỢP"; em bỏ vế này vì luật nhãn chuyển tiếp (PR 32) xếp công ty chứng khoán điểm 5 không cờ đỏ nặng là THEO DÕI. Thước đo vẫn là điểm ≥ 6, không đổi.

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

## 9. Nhật ký bổ sung trước khi khóa

- 11/12/2026, bản nháp: bổ sung theo 5 điểm phần II của Anh (LNTT 8 quý ≤ 0; mẫu số A1; Spearman từng quý và đồng hạng; gộp đợt ở C; cùng tập mã R4/R12; hạn chế ICB hiện tại).
- 11/12/2026, v2.5.1: ghi đúng quyết định Anh chốt cho 4 điểm (LNTT 8 quý ≤ 0; tối thiểu 8 mã và KHÔNG ĐỦ DỮ LIỆU; các quý nặng như nhau; đợt suy yếu và phát hiện trước 4 quý); sửa chữ ở mục 4 và 5.D cho khớp luật nhãn chuyển tiếp của PR 32. Chưa chạy phép thử nào của v2.5 trên 39 mã. Không đổi công thức, ngưỡng hay tiêu chí khác.
- 11/12/2026, v2.5.1 cập nhật lần 2: Anh chọn phương án (a) cho cờ đỏ nặng của bot. Ghi luật nhãn mới ở mục 4 và mục 10.2; ghi rõ luật này không đổi định nghĩa "được nhận diện". Chưa chạy phép thử nào của v2.5 trên 39 mã. Không đổi công thức, ngưỡng hay tiêu chí nghiệm thu.
- 11/12/2026, khóa: Anh chốt cả 6 chỗ ⚑ như đề xuất. Không đổi nội dung nào khác. Lưu lên nhánh `claude/do-ctck`.

## 10. Kiểm tra trước khi chạy (Anh yêu cầu 11/12)

**10.1 Công thức không đổi ngoài nội dung đã duyệt.** Em so từng dòng bản này với bản 09/12. Ngoài các chỗ có dấu [v2.5.1], không dòng nào ở mục 1 đến mục 7 thay đổi. Cụ thể giữ nguyên:
- Mẫu 39 mã và quy tắc lọc; mốc thời gian chấm và t+4.
- Công thức nhóm 1 (chênh ±15 điểm %, ít nhất 8 mã cho g_nganh, dưới 8 thì N/A).
- Công thức nhóm 2 (R4, R12, ngưỡng 15% và 8%, hai luật chặn của v2.4, ngưỡng 30% lãi đánh giá lại).
- Định nghĩa điểm cao, điểm thấp, rủi ro nghiêm trọng, doanh nghiệp yếu, sự kiện sau.
- Ngưỡng A1 20%, A2 và A3 100%, ngưỡng tương quan âm, ngưỡng ±5 điểm % của D, luật chọn phiên bản ở mục 6.
Chỗ đổi duy nhất có tác động đến con số là LNTT 8 quý ≤ 0 (chặn +1 nhóm 2, xếp lợi nhuận chất lượng thấp), đúng như Anh chốt.

**10.2 Các quy tắc N/A, cảnh báo và nhãn không tạo ra điểm giả.**
- Chỉ tiêu N/A bị loại khỏi phép tính, không được gán +1, 0 hay −1: g_nganh dưới 8 mã thì nhóm 1 là N/A (mục 3.1); thiếu 12 giá trị R4 thì nhóm 2 chấm như v2.4 và ghi "chưa đủ 12 quý" (mục 3.2).
- LNTT 8 quý ≤ 0 chỉ chặn +1, không tự trừ điểm (mục 3.2).
- Dưới 8 mã hợp lệ thì ghi KHÔNG ĐỦ DỮ LIỆU, không thay bằng 0, không mượn số quý trước (mục 5.B, 5.D).
- Luật nhãn chuyển tiếp của PR 32, kể cả phương án (a) cờ đỏ nặng ưu tiên toàn hệ thống, chỉ đổi nhãn, không đổi điểm; nghiệm thu dùng điểm (mục 4). Trong code PR 32 có test xác nhận nhóm N/A không cộng, không trừ, không dồn sang nhóm khác, và điểm 5 trung tính hay bù trừ vẫn hiện "Điểm FA dưới 6" ở dòng rà soát.
- Cảnh báo (dòng ⚖️, nợ vay/vốn chủ kèm "ngưỡng 1,5 đang N/A") chỉ để hiển thị, không vào điểm.

**10.3 Toàn bộ điều kiện nghiệm thu được khóa trước khi xem kết quả 39 mã.**
- Chưa chạy phép thử v2.5 nào trên mẫu 39 mã. Việc đã làm trên mẫu mở rộng chỉ là kiểm độ đủ dữ liệu ngày 09/12 (mục 1).
- Kiểm thử ngày 11/12 trên 10 mã là kiểm tích hợp bản vá PR 32 (bộ chấm đang chạy cho bot), không phải v2.5, và không tính A, B, C, D.
- 6 chỗ ⚑ ở mục 11 Anh đã chốt ngày 11/12/2026, trước khi chạy. Bản này được lưu lên GitHub (nhánh `claude/do-ctck`) rồi mới chạy, để ngày lưu chứng minh bản được khóa trước khi có kết quả.

## 11. Sáu chỗ ⚑: Anh chốt cả 6 như đề xuất ngày 11/12/2026

1. **Mẫu số A1 (mục 5.A):** lần chấm thiếu số đến mức không xác định được cả hai loại điều kiện thì không vào mẫu số, đếm riêng; nếu vượt 10% mẫu số thì báo thêm tỷ lệ kịch bản xấu nhất.
2. **A1 mẫu nhỏ (mục 5.A):** mẫu số dưới 10 thì ghi "mẫu nhỏ" nhưng luật chọn phiên bản vẫn dùng đúng con số đó.
3. **Quý thiếu số liệu trong đợt suy yếu (mục 5.C):** không tách đợt; hai chuỗi quý yếu chỉ cách nhau bởi quý thiếu số liệu được gộp làm một đợt.
4. **Đợt không biết đầu đợt (mục 5.C):** đợt mà quý s0 − 4 không được chấm thì không vào tỷ lệ phát hiện, đếm riêng và liệt kê.
5. **Tỷ lệ dùng cho điều kiện (2) ở mục 6 (mục 5.C):** dùng tỷ lệ theo đợt; tỷ lệ theo lần chấm báo kèm.
6. **Tập mã cho giai đoạn chu kỳ (mục 5.D):** toàn bộ 39 mã, dùng chung khi báo D cho mẫu chính và mẫu mở rộng.
