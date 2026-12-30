## ADDED Requirements

### Requirement: Các lần sửa hạn mức cùng lúc đều được giữ

Khi nhiều yêu cầu sửa hạn mức của cùng một khoá tới cùng lúc, worker SHALL thực hiện lần lượt từng yêu cầu, mỗi yêu cầu bắt đầu từ kết quả của yêu cầu trước. Mỗi lần sửa MUST để lại một dòng trong `quota_log`. Việc này MUST NOT bị từ chối chỉ vì đang có một lần triển khai Gateway.

#### Scenario: Hai người cộng thêm cùng lúc
- **WHEN** hạn mức đang là 40 và hai người cùng cộng thêm 10
- **THEN** hạn mức là 60 và nhật ký có đủ hai dòng, mỗi dòng nêu đúng người sửa
