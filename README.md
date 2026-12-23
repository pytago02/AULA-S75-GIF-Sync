# AULA S75 GIF Sync

Tự lấy video TikTok theo chủ đề, #hashtag hoặc @tài khoản, chuyển thành GIF và đổi GIF trên
màn hình bàn phím **AULA S75 Pro** theo lịch (mặc định mỗi ngày một lần). Ứng dụng cho Windows,
giao diện kiểu Windows 11.

> Ứng dụng không chính thức, không liên quan tới AULA. Dùng giao thức USB do cộng đồng tìm hiểu (xem cuối trang).

## Tải về

**[⬇ Tải bản mới nhất: AulaGifSync-v1.1.0-win64.zip](https://github.com/pytago02/AULA-S75-GIF-Sync/releases/download/v1.1.0/AulaGifSync-v1.1.0-win64.zip)**
(Windows 10/11, 64-bit, khoảng 105 MB)

Các phiên bản: [trang Releases](https://github.com/pytago02/AULA-S75-GIF-Sync/releases)

## Ảnh chụp

| Trang chủ: xem trước GIF trước khi gửi | Chọn video từ hashtag / tài khoản |
|---|---|
| ![Trang chủ](docs/screenshots/home.png) | ![Chọn video](docs/screenshots/browse.png) |
| **Nguồn & chủ đề** | **GIF** |
| ![Nguồn & chủ đề](docs/screenshots/source.png) | ![GIF](docs/screenshots/gif.png) |
| **Lịch đổi** | **Bàn phím** |
| ![Lịch đổi](docs/screenshots/schedule.png) | ![Bàn phím](docs/screenshots/device.png) |

Giao diện tự theo chế độ sáng/tối của Windows.

## Cài đặt

1. Giải nén file zip vào một thư mục cố định, ví dụ `C:\AulaGifSync`. Đừng để trong Downloads rồi xoá đi,
   vì tính năng chạy cùng Windows trỏ vào thư mục này.
2. Mở `AulaGifSync.exe`. Không cần cài Python hay thư viện gì thêm.
3. Lần đầu Windows có thể hiện "Windows protected your PC" (file chưa ký số). Bấm **More info → Run anyway**.

Cần có Microsoft Edge (Windows có sẵn) hoặc Google Chrome để đọc trang hashtag TikTok.

## Sử dụng

1. **Nguồn & chủ đề:** tick các chủ đề (Dance, Gái xinh, Cosplay, Mèo...), hoặc nhập riêng mỗi dòng một mục:
   ```
   #dance        → video theo hashtag
   @khanh        → video của tài khoản
   gái xinh      → không có # hay @ thì coi là hashtag (tự bỏ dấu: #gaixinh)
   ```
2. **GIF:** chọn màn dọc 135×240 (hợp video TikTok) hoặc ngang 240×135, số khung hình/giây, độ dài.
3. **Lịch đổi:** số ngày giữa hai lần đổi (tối thiểu 1) và giờ đổi. **Tự chạy cùng Windows** được bật sẵn
   ở lần mở đầu tiên để GIF tự đổi theo lịch; tắt ở đây nếu không muốn.
4. **Bàn phím:** cắm phím bằng **dây USB-C** và gạt sang chế độ có dây, bấm **Kiểm tra kết nối**.
5. Ở **Trang chủ**, bấm **Tìm GIF mới**: app tạo GIF để **xem trước**. Ưng thì bấm **Gửi xuống phím**,
   không thì **Video khác** hoặc **Bỏ qua**.
6. Muốn tự chọn video: mở trang **Chọn video**, chọn một hashtag/tài khoản (hoặc gõ `#cat`, `@nasa`), bấm
   **Tải danh sách** rồi bấm vào video muốn dùng. Video đã dùng được đánh dấu "đã dùng".

Khi chạy ngầm theo lịch, app tự chọn video và gửi luôn (không có bước xem trước).

### Lưu ý về bàn phím

- Màn hình **chỉ đổi được khi cắm dây USB-C**. Qua dongle 2.4G hay Bluetooth thì firmware không cho, driver
  chính hãng cũng vậy. Đến giờ đổi mà chưa cắm dây: GIF vẫn được tạo sẵn và tự gửi khi bạn cắm dây.
- Màn hình chứa tối đa **141 khung hình**. Gửi mất khoảng 1,7 giây mỗi khung
  (mặc định 12 khung/giây × 10 giây = 120 khung ≈ 3,5 phút). **Đừng rút dây khi đang gửi.**
  Nếu lỡ rút, cắm lại rồi bấm **Gửi GIF hiện tại xuống phím** ở trang Bàn phím.
- Video dài hơn 10 giây: tăng "Độ dài tối đa", hoặc giảm khung hình/giây (ví dụ 8 khung/giây × 17 giây ≈ 136 khung).

### Dữ liệu

Cài đặt, log và GIF nằm ở `%APPDATA%\AulaGifSync`. Gỡ ứng dụng: tắt **Tự chạy cùng Windows**, rồi xoá thư mục
ứng dụng và thư mục dữ liệu này.

## Chạy từ mã nguồn

Cần Python 3.10+:

```bat
git clone https://github.com/pytago02/AULA-S75-GIF-Sync.git
cd AULA-S75-GIF-Sync
run.bat
```

`run.bat` tự tạo môi trường ảo và cài thư viện ở lần chạy đầu. Dòng lệnh:
`python main.py --once` (đổi một lần), `python main.py --background` (chạy ngầm).

Đóng gói exe: `build.bat` → `dist\AulaGifSync\AulaGifSync.exe` và `dist\AulaGifSync-v<phiên bản>-win64.zip`.

## Giao thức USB

AULA không công bố giao thức màn hình. Ứng dụng dùng giao thức cộng đồng đã tìm hiểu từ driver chính hãng
(chi tiết trong `aula_gif/protocol_s75.py`):

- [paulcoding810/open-aula](https://github.com/paulcoding810/open-aula)
- [tahmidxp96/aula-s75-pro-web-driver](https://github.com/tahmidxp96/aula-s75-pro-web-driver)
- [WalissonCF/aula-s75pro-gif](https://github.com/WalissonCF/aula-s75pro-gif), dựa trên
  [pedrovrima/aula-ea75max](https://github.com/pedrovrima/aula-ea75max)

## Lưu ý khác

- TikTok hay thay đổi trang web; nếu lấy video lỗi, hãy tải bản mới ở trang Releases.
- Video chỉ dùng để hiển thị trên bàn phím của bạn. Đừng đăng lại nội dung của người khác.

## Giấy phép

[MIT](LICENSE)
