"""Mở .docx bằng Word ẩn: dựng công thức, cập nhật số hình/bảng, mục lục, danh mục; lưu lại và (tùy chọn) xuất PDF/ảnh.

Chạy: python cap_nhat.py van_ban.docx [--pdf van_ban.pdf] [--anh thu_muc_anh]
Cần Windows có Microsoft Word và pywin32. --anh cần pymupdf. Chỉ đóng phiên Word do script mở.
"""
import argparse
import sys
import tempfile
from pathlib import Path


def cap_nhat(docx, pdf=None):
    import win32com.client
    word = win32com.client.DispatchEx('Word.Application')
    try:
        word.Visible, word.DisplayAlerts = False, 0
        doc = word.Documents.Open(str(Path(docx).resolve()), AddToRecentFiles=False)
        for i in range(1, doc.OMaths.Count + 1):
            doc.OMaths.Item(i).BuildUp()
        doc.Fields.Update()                      # số hình, bảng, công thức rồi tới tham chiếu
        doc.Repaginate()
        for _ in range(2):                       # lần 2: mục lục dài ra có thể làm lệch số trang
            for ds in (doc.TablesOfContents, doc.TablesOfFigures):
                for i in range(1, ds.Count + 1):
                    ds.Item(i).Update()
            doc.Repaginate()
        loi = [f.Code.Text.strip() for f in doc.Fields
               if f.Type != 9 and any(s in f.Result.Text for s in ('Error!', 'Lỗi!', 'No table of', 'Không tìm thấy'))]  # 9 = TC, không có kết quả
        trang = doc.ComputeStatistics(2)
        doc.Save()
        if pdf:
            doc.ExportAsFixedFormat(str(Path(pdf).resolve()), 17)
        doc.Close(False)
        return trang, loi
    finally:
        word.Quit(0)                             # 0 = không lưu, kể cả khi lỗi giữa chừng


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('docx')
    ap.add_argument('--pdf')
    ap.add_argument('--anh', help='thư mục lưu ảnh từng trang để kiểm tra bằng mắt')
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tam:
        pdf = a.pdf or (str(Path(tam) / 'xem.pdf') if a.anh else None)
        trang, loi = cap_nhat(a.docx, pdf)
        if a.anh:
            import pymupdf
            thu_muc = Path(a.anh)
            thu_muc.mkdir(parents=True, exist_ok=True)
            with pymupdf.open(pdf) as d:
                for i, page in enumerate(d, 1):
                    page.get_pixmap(dpi=80).save(str(thu_muc / f'trang_{i:02d}.png'))
    print(f'Đã cập nhật: {trang} trang.')
    for code in loi:
        print('LỖI trường:', code)
    return 1 if loi else 0


if __name__ == '__main__':
    sys.exit(main())
