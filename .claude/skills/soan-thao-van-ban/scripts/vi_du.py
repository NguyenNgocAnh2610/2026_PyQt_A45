"""Ví dụ dùng vanban.py, đồng thời là bài tự thử của skill. Nội dung giả, chỉ minh họa cách gọi hàm.

Chạy: python vi_du.py <thư mục kết quả>   -> bao_cao.docx, cong_van.docx, quyet_dinh.docx, bien_ban.docx
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from vanban import VanBan

LOI = ('Đây là đoạn văn minh họa có độ dài đủ hai dòng để kiểm tra thụt đầu dòng 1.27 cm, giãn dòng 1.2 và căn đều '
       'hai bên của phần lời văn trong văn bản.')


def bao_cao(ra, anh):
    vb = VanBan()
    vb.bia('Báo cáo kết quả thử nghiệm', 'Thiết bị minh họa', 'Tên cơ quan ban hành', 'Tên cơ quan chủ quản',
           [('Đơn vị thực hiện', ''), ('Người thực hiện', '')], 'Hà Nội, tháng 12 năm 2026')
    vb.muc_luc()
    vb.danh_muc_hinh()
    vb.danh_muc_bang(sang_trang=False)
    vb.chuong('Mở đầu', danh_so=False)
    vb.doan(LOI)
    vb.chuong('Tổng quan')
    vb.muc('Cấu trúc hệ thống')
    vb.doan_tham_chieu('Cấu trúc được trình bày ở {h_cautruc}, thông số ghi trong {b_thongso}.')
    vb.ma('h_cautruc').hinh(anh, 'Sơ đồ cấu trúc', rong=11)
    vb.tieu_muc('Yêu cầu kỹ thuật')
    vb.diem('Yêu cầu thứ nhất.', 'Yêu cầu thứ hai.', 'Yêu cầu thứ ba.', 'Yêu cầu thứ tư.', 'Yêu cầu thứ năm.')
    vb.gach('Ý cấp một ' + LOI, ('Ý cấp một có ý con:', ['Ý con thứ nhất;', 'Ý con thứ hai.']))
    vb.ma('b_thongso').bang('Thông số chính', ['TT', 'Thông số', 'Giá trị'],
                            [['Nhóm điện'], ['1', 'Điện áp', '10 – 12 V'], ['2', 'Dòng điện', '1.5 A']],
                            rong=[1, 5, 3], canh_giua=(0, 2))
    vb.chuong('Tính toán')
    vb.muc('Công thức')
    vb.doan('Điện áp ra được tính theo công thức:')
    vb.cong_thuc('U_ra=(R_2/R_1)×(U_1-U_2)', [('U_1, U_2', 'điện áp vào, V'), ('R_1, R_2', 'điện trở, Ω')])
    vb.cong_thuc('y=√(a^2+b^2)')
    vb.hinh(anh, 'Kết quả đo', rong=8)
    vb.bang('Kết quả', ['Lần', 'Giá trị'], [['1', '2.0'], ['2', '2.1']], canh_giua=(0, 1))
    vb.chuong('Kết luận', danh_so=False)
    vb.doan(LOI)
    vb.phu_luc('Số liệu đo chi tiết')
    vb.bang('Số liệu', ['Lần', 'Giá trị'], [['1', '2.0']], canh_giua=(0, 1))
    vb.phu_luc('Danh sách thiết bị')
    vb.bang('Thiết bị', ['TT', 'Tên'], [['1', 'Đồng hồ']], rong=[1, 5], canh_giua=(0,))
    return vb.luu(ra / 'bao_cao.docx', ghi_de=True)


def cong_van(ra):
    vb = VanBan(danh_so_chuong=False)
    vb.quoc_hieu('Tên cơ quan ban hành', 'Tên cơ quan chủ quản', '5', 'TCQ-KT', 'Hà Nội', (5, 2, 2026),
                 'phối hợp thử nghiệm thiết bị')
    vb.kinh_gui('Viện A', 'Công ty B')
    vb.doan(LOI)
    vb.gach('Nội dung thứ nhất;', 'Nội dung thứ hai.')
    vb.ket('Trân trọng đề nghị quý cơ quan phối hợp thực hiện')
    vb.chu_ky('Phó Giám đốc', 'Nguyễn Văn A', 'KT. GIÁM ĐỐC', ['Như trên', 'Phòng Kế hoạch', 'Lưu: VT, KT. B.03'])
    return vb.luu(ra / 'cong_van.docx', ghi_de=True)


def quyet_dinh(ra):
    vb = VanBan(danh_so_chuong=False)
    vb.quoc_hieu('Tên cơ quan ban hành', 'Tên cơ quan chủ quản', '', 'QĐ-TCQ', 'Hà Nội', (None, 12, 2026))
    vb.ten_loai('Quyết định', 'Về việc thành lập tổ nghiệm thu')
    vb.quyet_dinh('Giám đốc tên cơ quan ban hành')
    vb.can_cu('Căn cứ văn bản quy định chức năng, nhiệm vụ', 'Theo đề nghị của Trưởng phòng Kỹ thuật')
    vb.quyet_dinh()
    vb.dieu(noi_dung='Thành lập tổ nghiệm thu gồm các thành viên sau đây:')
    vb.khoan('Tổ trưởng;', 'Thư ký.')
    vb.dieu(noi_dung='Quyết định này có hiệu lực kể từ ngày ký.')
    vb.ket('Các đơn vị liên quan chịu trách nhiệm thi hành Quyết định này')
    vb.chu_ky('Giám đốc', 'Nguyễn Văn A', noi_nhan=['Như Điều 2', 'Lưu: VT, KT'])
    return vb.luu(ra / 'quyet_dinh.docx', ghi_de=True)


def bien_ban(ra):
    vb = VanBan(danh_so_chuong=False)
    vb.quoc_hieu('Tên cơ quan ban hành', 'Tên cơ quan chủ quản', '', 'BB-TCQ')
    vb.ten_loai('Biên bản', 'Họp nghiệm thu thiết bị')
    vb.doan('Thời gian bắt đầu: [cần bổ sung].', 'Địa điểm: [cần bổ sung].')
    vb.chuong('Nội dung')
    vb.doan(LOI)
    vb.bang('Kết quả', ['Nội dung', 'Đánh giá'], [['Đo điện áp', 'Đạt']])
    vb.ket('Cuộc họp kết thúc vào [cần bổ sung]')
    vb.hai_chu_ky(('Thư ký', 'Trần Văn B'), ('Chủ tọa', 'Nguyễn Văn A'), ['Thành viên dự họp', 'Lưu: VT, Hồ sơ'])
    return vb.luu(ra / 'bien_ban.docx', ghi_de=True)


if __name__ == '__main__':
    ra = Path(sys.argv[1])
    ra.mkdir(parents=True, exist_ok=True)
    anh = ra / 'anh_mau.png'
    img = Image.new('RGB', (900, 360), 'white')
    ImageDraw.Draw(img).rectangle((60, 60, 840, 300), outline='black', width=4)
    img.save(anh)
    for f in (bao_cao(ra, anh), cong_van(ra), quyet_dinh(ra), bien_ban(ra)):
        print(f.name)
