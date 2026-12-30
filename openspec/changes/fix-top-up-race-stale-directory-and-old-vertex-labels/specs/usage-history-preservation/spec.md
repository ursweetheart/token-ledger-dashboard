## ADDED Requirements

### Requirement: Người đã rời danh bạ thôi được đếm là được cấp

Sau khi nạp danh bạ của Ralli hoặc TLA Contract, chỉ người có trong file vừa nạp SHALL được đếm là người được cấp tài khoản của agent đó. Tài khoản và số liệu sử dụng của người đã rời đi MUST giữ nguyên. Danh sách người dùng SHALL chỉ hiện người đã rời đi khi họ có số liệu sử dụng.

#### Scenario: Một người nghỉ việc
- **WHEN** file mới không còn một người mà database đang có trong danh bạ
- **THEN** người đó không còn trong mẫu số của tỷ lệ áp dụng, còn `account_id` và số liệu cũ giữ nguyên

#### Scenario: Người đã nghỉ chưa từng dùng
- **WHEN** người đã rời danh bạ không có số liệu sử dụng nào
- **THEN** người đó không có trong danh sách người dùng và không được đếm vào nhóm "chưa từng dùng"

#### Scenario: Người đó quay lại
- **WHEN** lần nạp sau có lại người đó
- **THEN** người đó trở lại danh bạ với đúng `account_id` cũ
