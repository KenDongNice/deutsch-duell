# Xưởng Edit

App tự dựng video hàng loạt, chạy ngay trên máy tính. Không tốn token, không cần mạng cho các tính năng chính.

Thả file quay gốc vào, chọn kiểu video, đi ngủ. App tự cắt khoảng lặng, cắt câu nói vấp / nói lại, lên phụ đề chạy theo lời nói, tiêu đề hook, nhạc nền, chuẩn âm lượng -14 LUFS rồi xuất MP4 1080x1920. Muốn chỉnh tay thì mở Cửa sổ Editor (giống CapCut).

## Cài và mở app

Cần **Python 3.10+** và **ffmpeg**.

- **Windows**: bấm đúp `Mo app (Windows).bat`. Lần đầu nó tự cài ffmpeg (qua winget) và thư viện, xong tự mở trình duyệt.
- **Mac**: bấm chuột phải `Mo app (Mac).command` → Open. Cần Homebrew để cài ffmpeg.
- Cách tay: `pip install -r requirements.txt` rồi `python run.py`, mở http://127.0.0.1:8765

Lần đầu dựng video, app tải bộ nghe lời nói Whisper (model `medium` ~1.5GB) về máy, các lần sau dùng offline. Máy yếu thì đổi sang `small` trong ⚙ Cài đặt (nhanh hơn nhưng nghe tiếng Việt kém hơn). Trên máy 4 nhân, `medium` nghe 30 giây video mất khoảng 1 phút 20 giây.

## Tính năng

**Trang chính**
- 6 phong cách có sẵn: Talking head, Review sản phẩm, Unboxing, Vlog, EDIT VIDEO AI, Review tối giản
- Phong cách riêng: sửa 1 video trong Editor rồi bấm "★ Tạo Phong cách Edit mới", lần sau chọn kiểu đó app dựng y như vậy
- Dựng hàng loạt: thả nhiều file, mỗi file thành 1 video (hoặc gộp thành 1), app làm lần lượt trong nền
- Ghi yêu cầu cho app: "voice tốc độ x1,2", "cắt khoảng lặng kỹ hơn", "phụ đề vàng", "không nhạc", "chữ to", "vuông 1:1"...
- Tự kiểm tra sau khi xuất: thời lượng trước/sau, âm lượng LUFS, độ phân giải, số đoạn đã bỏ, ảnh kiểm tra chữ có che mặt không

**Cửa sổ Editor**
- Bàn cắt: kéo thả đổi chỗ cảnh, kéo mép cắt dài ngắn, tách / xoá trái / xoá phải / nhân đôi / tắt tiếng, tốc độ từng cảnh x0.5 → x3
- Đoạn đã bỏ: nghe lại từng đoạn app đã cắt (khoảng lặng, tiếng đệm, nói lại), thấy tiếc thì bấm "Lấy lại"
- Phụ đề tự động chạy theo lời nói, sửa chữ ngay trong ô, 7 kiểu (trắng viền đen, vàng viền đen, nền đen, nền trắng, hồng pastel, viền hồng, mint), đổi font / độ đậm / cỡ / màu / vị trí
- Bật / tắt riêng từng loại chữ: tiêu đề, nhãn, phụ đề (tắt không mất, bật lại là về như cũ)
- Tiêu đề mở đầu nhiều dòng, mỗi dòng màu / cỡ / độ đậm riêng; chữ minh hoạ có nền pastel
- Thay chữ hàng loạt (app nghe nhầm tên riêng), tick "Nhớ cho video sau" để lần sau tự sửa
- Sticker theo chủ đề (sao tim hoa, cảm xúc, chữ nhấn, mẹ và bé...), tải sticker / ảnh / video của bạn lên làm lớp phủ
- Hiệu ứng cảnh (zoom nhấn, zoom chậm, rung), chuyển cảnh mờ chồng, 8 bộ lọc màu, làm đẹp (mịn da, sáng da, làm nét)
- Âm thanh: âm lượng giọng, tốc độ cả video, lọc tạp âm, 5 nhạc nền tự sáng tác (không dính bản quyền), tự hạ nhạc khi đang nói
- Khung hình 9:16 / 1:1 / 16:9 / 4:5 (phần thừa lấp nền mờ), màn kết "bye bye" bỏ được bằng 1 nút
- Hoàn tác / làm lại, tự lưu, phím tắt (Space, Ctrl+B, Delete, Ctrl+Z)

Màn xem trước dùng cùng font và cùng cỡ chữ với bản xuất, nên thấy sao xuất ra vậy.

## AI (không bắt buộc)

Mặc định app chạy offline: cắt dựa trên nhịp lời nói (khoảng lặng, tiếng đệm "ờ, à, ừm", từ lặp "cái cái", câu nói lại giống câu sau). Nếu muốn app đọc hiểu nội dung để bỏ cả đoạn lan man, tự viết tiêu đề hook và gợi ý chữ minh hoạ, bật "Nhờ Claude đọc hiểu video" trong ⚙ Cài đặt và đăng nhập bằng `ant auth login` (hoặc dán API key). Mỗi video chỉ gửi phần chữ đã nghe được (không gửi hình, tiếng).

## Nhạc riêng

Bỏ file `.mp3` vào thư mục `music/`. Đặt tên `vui_tuoi.mp3`, `em_chill.mp3`, `soi_dong.mp3`, `nhe_nhang.mp3`, `sang_trong.mp3` để thay nhạc có sẵn, hoặc tên bất kỳ để thêm bài mới (hiện ở mục Âm thanh trong Editor).

## Dữ liệu nằm ở đâu

Mọi thứ nằm trong thư mục `data/` cạnh app: file gốc, video đã xuất (`data/projects/<mã>/out/`), cài đặt. Xoá video trong app sẽ xoá thư mục của nó.

## Cấu trúc code

- `app/analysis.py`: nghe lời nói (faster-whisper), tìm chỗ vấp / nói lại / khoảng lặng, dựng bản cắt đầu tiên
- `app/render.py`: biến bản dựng thành 1 lệnh ffmpeg (cắt, tốc độ, nền mờ, bộ lọc, lớp phủ, chữ ASS, trộn nhạc, loudnorm)
- `app/timeline.py`: quy đổi giờ file gốc ↔ giờ video dựng (bản JS giống hệt trong `static/editor.js`)
- `app/styles.py`: 6 phong cách, kiểu phụ đề, font, bộ lọc
- `app/projects.py`: lưu dự án, hàng đợi chạy nền
- `app/static/`: giao diện (trang chính + Editor)

Font kèm theo (Be Vietnam Pro, Paytone One, Chakra Petch, Mali, Itim, Pacifico, Lobster) dùng giấy phép SIL Open Font License, xem `fonts/OFL.txt`.
