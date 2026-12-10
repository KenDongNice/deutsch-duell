# Deutsch & English Duel

Game đối kháng học tiếng Đức và tiếng Anh. Đối thủ nói một câu trong một tình huống, bạn chọn A, B, C hoặc D trong 8 hoặc 5 giây, mỗi hiệp 10, 15 hoặc 20 câu: đúng thì tung đòn, sai thì bị đánh mất máu.

- 2 ngôn ngữ: tiếng Đức (Berlin) và tiếng Anh (London)
- 4 cấp độ A1, A2, B1, B2, mỗi cấp 30 câu, có giải thích bằng tiếng Việt
- 4 nhân vật hoạt hình để chọn, combo, kỷ lục riêng cho từng chế độ
- Cài được lên điện thoại như app (PWA), chơi được khi mất mạng

Toàn bộ game nằm trong `index.html`, không cần build. Câu hỏi nằm trong mảng `QD` (tiếng Đức) và `QE` (tiếng Anh).

## Bảng xếp hạng

Bảng xếp hạng dùng Supabase (miễn phí). Chạy `supabase.sql` trong SQL Editor của Supabase, rồi điền `url` và `key` (anon public) vào dòng `const LB={url:'',key:''};` trong `index.html`. Để trống thì bảng xếp hạng tự ẩn.
