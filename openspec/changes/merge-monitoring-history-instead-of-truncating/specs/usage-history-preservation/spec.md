# Spec Delta

## Purpose

Bảo đảm việc nạp dữ liệu từ `data/` không làm mất số liệu đã có trong database, đặc biệt là các ngày đã trượt khỏi cửa sổ lưu giữ của Google.

## ADDED Requirements

### Requirement: Nạp Monitoring giữ phép đo đã có
Nạp Monitoring SHALL thêm phép đo chưa có và MUST NOT xoá phép đo chỉ có trong database. Phép đo có ở cả hai SHALL giữ giá trị lớn hơn. Một phép đo được nhận ra bằng toàn bộ nhãn của dòng thô, không chỉ các cột bảng lưu.

#### Scenario: File mới thiếu các ngày cũ
- **WHEN** database có 22/01–04/11 và file chỉ có 10/07–04/11
- **THEN** mọi ngày từ 22/01 đến 09/07 giữ nguyên số dòng và tổng giá trị

#### Scenario: File cũ thiếu các ngày mới
- **WHEN** database có đến 04/11 và file chỉ có đến 05/10
- **THEN** các ngày sau 05/10 giữ nguyên

#### Scenario: File mới nối thêm ngày
- **WHEN** file có các ngày sau ngày cuối của database
- **THEN** các ngày đó được thêm vào

#### Scenario: Ngày ở mép cửa sổ bị cắt cụt
- **WHEN** file có một ngày với ít dòng hoặc giá trị nhỏ hơn database
- **THEN** database giữ đủ dòng và giá trị lớn hơn, và lệnh nạp in cảnh báo nêu project, ngày, số dòng hai bên

#### Scenario: Google báo số muộn
- **WHEN** file có giá trị lớn hơn cho một phép đo đã có
- **THEN** database nhận giá trị lớn hơn

#### Scenario: Ngày đã có, file mới đầy đủ hơn
- **WHEN** một (project, ngày) đã có trong database và file có thêm phép đo hoặc giá trị lớn hơn cho ngày đó
- **THEN** database có cả phép đo cũ lẫn phép đo mới, phép đo trùng nhận giá trị lớn hơn, không đếm đôi

#### Scenario: Nạp lại cùng một file
- **WHEN** chạy lệnh nạp hai lần liên tiếp
- **THEN** lần hai không đổi số dòng hay tổng giá trị

#### Scenario: Hai phép đo chỉ khác nhãn không được lưu
- **WHEN** hai dòng thô giống mọi cột bảng lưu nhưng khác nhãn
- **THEN** database giữ cả hai dòng

#### Scenario: Thiếu hẳn một project
- **WHEN** file không có project mà database đang có
- **THEN** số của project đó giữ nguyên và có cảnh báo

### Requirement: Chuyển đổi dữ liệu Monitoring đã nạp
Dòng được nạp trước change này SHALL chỉ được thay khi file đang nạp phủ đủ mọi cặp (project, ngày) của chúng; không thì lệnh nạp MUST dừng mà không ghi gì.

#### Scenario: File đủ
- **WHEN** lần nạp đầu dùng bản gộp đầy đủ
- **THEN** số dòng và tổng giá trị theo từng (project, ngày) không giảm

#### Scenario: File thiếu
- **WHEN** lần nạp đầu dùng file thiếu ngày
- **THEN** lệnh dừng, nêu các ngày thiếu, database không đổi

### Requirement: Dựng lại không xoá lịch sử
`rebuild_db.py` SHALL chạy được trên database trống và database đã có dữ liệu mà không xoá trắng bảng lịch sử hay bảng giá. Danh mục mâu thuẫn mã định danh với database MUST làm lệnh dừng.

#### Scenario: Chạy hai lần
- **WHEN** chạy hai lần trên cùng `data/`
- **THEN** cả hai thành công và số liệu lần hai bằng lần một

#### Scenario: Mã model bị đánh số lại
- **WHEN** danh mục gán một `model_id` đang có cho tên model khác
- **THEN** lệnh dừng và không đổi gì

### Requirement: Nguồn có file đầy đủ chỉ thay phần file có
Với hoá đơn (khối là project và ngày), TLA Contract và Ralli (khối là ngày), lệnh nạp SHALL thay đúng các khối có trong file, file mới thắng kể cả khi số nhỏ hơn, và MUST giữ các khối không có trong file.

#### Scenario: File mới thiếu các khối cũ
- **WHEN** file chỉ có một phần các ngày hoặc project đang có
- **THEN** các khối còn lại giữ nguyên

#### Scenario: Số bị chỉnh giảm
- **WHEN** một dòng trong khối có giá trị nhỏ hơn database
- **THEN** database nhận giá trị trong file

### Requirement: Dòng biến mất phải được xác nhận
Khi một khối trong file thiếu dòng mà database đang có, lệnh nạp MUST dừng trước khi ghi và liệt kê các dòng đó, trừ khi người chạy truyền `--accept-removed`.

#### Scenario: File bị thiếu dòng
- **WHEN** khối mới không có một dòng mà khối cũ có
- **THEN** lệnh dừng, nêu dòng đó, dữ liệu cũ còn nguyên

#### Scenario: Nguồn thật sự bỏ dòng
- **WHEN** chạy lại với `--accept-removed`
- **THEN** cả khối được thay đúng theo file

### Requirement: Độ trễ theo ngày không bị bản kéo cụt đè
Nạp độ trễ Monitoring SHALL giữ ngày không có trong file, và với ngày trùng chỉ thay khi file có số mẫu bằng hoặc lớn hơn.

#### Scenario: Bản kéo sau ít mẫu hơn
- **WHEN** database có ngày 100 mẫu và file có 3 mẫu cho ngày đó
- **THEN** database giữ số của 100 mẫu

### Requirement: Tài khoản giữ nguyên mã
Nạp danh bạ MUST NOT xoá tài khoản hay đổi mã của tài khoản đã có.

#### Scenario: Nạp lại danh bạ trên dữ liệu đang có
- **WHEN** chạy dựng lại trên database đã có dữ liệu
- **THEN** mọi tên đăng nhập giữ nguyên `account_id`

### Requirement: So sánh trước và sau khi dựng
`rebuild_db.py` SHALL ghi lại ngày đầu, ngày cuối và số dòng của từng nguồn trước khi chạy, so lại sau khi chạy, và MUST kết thúc lỗi nếu nguồn nào co lại mà không có `--accept-removed`.

#### Scenario: Một nguồn co lại
- **WHEN** số dòng hoặc khoảng ngày của một nguồn nhỏ đi sau lượt chạy
- **THEN** lệnh kết thúc lỗi và nêu nguồn, khoảng ngày, số dòng trước và sau
