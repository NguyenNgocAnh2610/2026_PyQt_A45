---
name: soan-thao-van-ban
description: Soạn văn bản tiếng Việt thành file Word (.docx) đúng thể thức Nghị định 30/2020/NĐ-CP và quy ước riêng của người dùng (A4, Times New Roman 14, lề 3.5/1.5/2.5/2.0, mục lục động, danh mục hình/bảng, đánh số theo chương). Dùng khi người dùng yêu cầu viết, soạn, trình bày lại, sửa thể thức hoặc kiểm tra báo cáo, thuyết minh, tờ trình, công văn, quyết định, kế hoạch, thông báo, biên bản, quy trình, đề án hay bất kỳ tài liệu Word nào của project, kể cả khi không nhắc tới Nghị định 30.
argument-hint: "<loại văn bản và nội dung cần soạn | kiểm tra <file.docx>>"
---

# Soạn thảo văn bản theo Nghị định 30/2020/NĐ-CP

Skill này thay cho skill docx chung khi tạo văn bản tiếng Việt trong project. Thứ tự ưu tiên khi có mâu thuẫn:
yêu cầu trong lần soạn đó, rồi quy ước riêng dưới đây, rồi Nghị định 30.

## Quy ước riêng của người dùng (bắt buộc)

1. Khổ A4; Times New Roman 14, màu đen; lề trái 3.5, phải 1.5, trên 2.5, dưới 2.0 cm; căn đều hai bên.
2. Mục lục động, mọi đề mục dùng Heading. Hình và bảng có kiểu tên riêng, in nghiêng; tên bảng ở trên bảng, tên hình ở
   dưới hình; có danh mục hình ảnh và danh mục bảng.
3. Đánh số đề mục tối đa 1.1.1; nhỏ hơn dùng a), b), c). Hình, bảng, công thức đánh số theo chương: Hình 1.1, Bảng 1.1, (1.1).
4. Đoạn thụt đầu dòng 1.27 cm; giãn dòng 1.2; trước 0 pt, sau 6 pt. Các ý dùng dấu "-", ý con dùng dấu "+".
5. Không bôi đậm từ, cụm từ trong lời văn. Chỉ đậm chỗ thể thức yêu cầu: đề mục, tên loại, tên cơ quan, "Điều n.", chức vụ,
   họ tên người ký, dòng đầu của bảng.
6. Bảng AutoFit Window (rộng 100 %), không tô nền dòng đầu.
7. Chỉ dùng dấu gạch ngắn "-", không dùng gạch dài, kể cả khoảng số và dấu trừ.

`scripts/vanban.py` đã cài sẵn các điều trên; không tự định dạng lại bằng tay.

## Quy trình

1. Xác định loại văn bản, nơi nhận, nội dung. Đọc nguồn thật (mã nguồn, tài liệu, số liệu) trước khi viết. Thông tin chỉ
   người dùng biết (tên cơ quan, số hiệu, người ký, địa danh, ngày) mà chưa có: ghi `[cần bổ sung: ...]` và báo lại, không tự
   đặt ra. Không bịa số liệu, căn cứ pháp lý hay kết quả thử nghiệm. Số, ngày do văn thư cấp thì để trống.
2. Đọc [references/the-thuc-nd30.md](references/the-thuc-nd30.md) khi soạn văn bản có quốc hiệu, chữ ký, nơi nhận (mẫu từng
   loại, ký hiệu, ký thay, phụ lục). Đọc [references/viet-hoa.md](references/viet-hoa.md) khi có tên riêng, chức danh, viện dẫn.
3. Viết script dựng văn bản trong thư mục tạm, gọi `vanban.py` (xem mục dưới, ví dụ đủ bốn loại ở `scripts/vi_du.py`).
4. Cập nhật trường và xem ảnh từng trang:
   ```bash
   python scripts/cap_nhat.py <file.docx> --anh <thư mục tạm>
   python scripts/kiem_tra.py <file.docx>          # thêm --ngan với văn bản không cần mục lục
   ```
   Sửa hết mọi dòng LỖI, rồi mở ảnh các trang để soát: tràn dòng, hình mờ, trang gần trống, đề mục nằm cuối trang, bảng bị
   cắt. `kiem_tra.py` không thay được bước nhìn ảnh.
5. Lưu file cuối vào nơi người dùng chỉ định (mặc định gốc project), không ghi đè file có sẵn khi chưa được đồng ý. Báo: đường
   dẫn, số trang, các chỗ `[cần bổ sung]`, chỗ nào phải lệch quy ước và vì sao.

Môi trường: cần `python-docx`, `Pillow`, `pywin32`, `pymupdf` và Microsoft Word. Trên máy này dùng Python base của Anaconda
(`python` trong Git Bash), không phải `qt_env`. Đặt `PYTHONIOENCODING=utf-8`, chạy `python -B`. Không đóng Word của người dùng.

## Chọn bố cục

| Loại | Cách dựng |
|---|---|
| Báo cáo kỹ thuật, thuyết minh, đề án, hướng dẫn dài | `VanBan()`: bìa, mục lục, danh mục hình, danh mục bảng, Mở đầu, các chương, Kết luận, phụ lục |
| Công văn, thông báo, tờ trình, kế hoạch ngắn, biên bản, giấy mời | `VanBan(danh_so_chuong=False)`: quốc hiệu, nội dung, chữ ký; không mục lục; đề mục (nếu có) là 1., 1.1., 1.1.1. |
| Quyết định, quy chế, quy định, nghị quyết | `VanBan(danh_so_chuong=False)` với `dieu()`, `khoan()`, `diem()`, `de_muc_nd30()` |

Văn bản hành chính dài trên khoảng 5 trang và có đề mục thì vẫn thêm mục lục. Chỉ thêm danh mục hình/bảng khi có hình/bảng.

## Cách gọi thư viện

```python
import sys; sys.path.insert(0, r'.claude/skills/soan-thao-van-ban/scripts')
from vanban import VanBan

vb = VanBan()
vb.bia('Báo cáo tổng kết', 'Giá thử A45', co_quan='', thong_tin=[('Người thực hiện', '')], noi_thoi_gian='Hà Nội, tháng 12 năm 2026')
vb.muc_luc(); vb.danh_muc_hinh(); vb.danh_muc_bang(sang_trang=False)
vb.chuong('Mở đầu', danh_so=False); vb.doan('...')
vb.chuong('Tổng quan')                      # CHƯƠNG 1. TỔNG QUAN
vb.muc('Cấu trúc')                          # 1.1.
vb.tieu_muc('Khối nguồn')                   # 1.1.1.
vb.diem('ý một;', 'ý hai.')                 # a) b) c) d) đ)
vb.gach('Ý một.', ('Ý hai:', ['ý con;', 'ý con.']))   # "-" và "+"
vb.doan_tham_chieu('Sơ đồ ở {h_nguon}, số liệu ở {b_nguon}.')   # tự cập nhật số
vb.ma('h_nguon').hinh('so_do.png', 'Sơ đồ khối nguồn', rong=14)
vb.ma('b_nguon').bang('Thông số nguồn', ['TT', 'Nguồn', 'Điện áp'], [['1', 'DC', '5 V']], rong=[1, 4, 2], canh_giua=(0, 2))
vb.cong_thuc('U=I×R', [('I', 'dòng điện, A'), ('R', 'điện trở, Ω')])     # dạng tuyến tính: (a+b)/c, x_1^2, √(a+b)
vb.chuong('Kết luận', danh_so=False)
vb.phu_luc('Số liệu đo')
vb.luu('bao_cao.docx')
```

Văn bản hành chính: `quoc_hieu`, `ten_loai`, `kinh_gui`, `can_cu`, `quyet_dinh`, `dieu`, `khoan`, `ket` (đoạn cuối có "./."),
`chu_ky`, `hai_chu_ky`, `kem_theo`. Nhắc tới hình, bảng trong lời văn trước khi đặt nó, dùng `doan_tham_chieu`.

- Hình, bảng, công thức phải nằm trong chương có đánh số hoặc phụ lục; đặt trong Mở đầu, Kết luận sẽ báo lỗi.
- Văn bản là một phần của báo cáo lớn hơn: `VanBan(nhan_chuong='')`, bỏ bìa, Mở đầu, Kết luận; đề mục lớn là "1. TÊN",
  hình, bảng vẫn đánh số 1.1. Gọi `muc_luc(sang_trang=False)` để mục lục ở trang đầu.
- Sơ đồ khối, lưu đồ: vẽ bằng `scripts/drawio.py` (xem đầu file), ra `.drawio` để người dùng sửa ở app.diagrams.net và `.png`
  để chèn. Chèn đúng bề rộng `xuat()` trả về thì chữ trong hình là Times New Roman 12 pt ở mọi hình. Không dùng PIL/matplotlib.
- Hình bị đẩy sang trang sau để lại khoảng trống: đưa đoạn giải thích lên trước hình.
- Báo cáo không nêu chân, giắc, địa chỉ thanh ghi và chức năng không dùng, trừ khi được yêu cầu.
- Bảng nhiều cột mới hạ `co_chu=13`. Bảng quá rộng thì chuyển sang phụ lục hoặc đảo hàng, cột.
- Chữ trong hình tự vẽ phải đọc được khi in (tương đương từ 9 pt trở lên), tiếng Việt, cùng thuật ngữ với lời văn.

## Văn phong

- Viết rõ, khách quan, câu đủ chủ ngữ và vị ngữ; mỗi đoạn một ý; kết luận hoặc việc cần làm đặt trước chi tiết.
- Một khái niệm dùng một tên xuyên suốt. Chữ viết tắt ghi đầy đủ ở lần đầu.
- Số thập phân trong project dùng dấu chấm (12.5 V); có dấu cách giữa số và đơn vị.
- Dùng gạch đầu dòng cho danh sách thật sự song song; lập luận thì viết thành đoạn văn.
- Phân biệt rõ điều đã đo, đã kiểm chứng với giá trị danh định, mô phỏng hoặc dự kiến.

## Chỗ quy ước riêng khác Nghị định 30

- Chương dùng chữ số Ả Rập và tiêu đề cùng dòng ("CHƯƠNG 1. TỔNG QUAN") để đánh số 1.1, Hình 1.1 theo chương; Nghị định dùng
  số La Mã, tiêu đề ở dòng dưới. Với quyết định, quy chế, quy định phải đúng Nghị định thì dùng `de_muc_nd30()`.
- Bìa, mục lục, danh mục, tên hình, tên bảng không có trong Nghị định; làm theo quy ước riêng.
- Các giá trị lề, cỡ chữ, thụt dòng, giãn dòng của người dùng đều nằm trong khoảng Nghị định cho phép.
