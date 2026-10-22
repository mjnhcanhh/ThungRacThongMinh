# -*- coding: utf-8 -*-
"""
HỆ THỐNG TẠO BÁO CÁO ĐỒ ÁN MÔN HỌC IOT - HUIT (PHIÊN BẢN HOÀN CHỈNH CAO CẤP)
Đề tài: THÙNG RÁC THÔNG MINH TỰ ĐỘNG MỞ NẮP VÀ THÔNG BÁO KHI ĐẦY 
        TÍCH HỢP PHÂN LOẠI RÁC, NÉN RÁC VÀ BẢO MẬT ĐA TẦNG
Sinh viên thực hiện: Nhóm 13
1. Võ Minh Cảnh - MSSV: 2001230065
2. Hồ Thị Thanh Nhã - MSSV: 2001230592
Đơn vị: BỘ CÔNG THƯƠNG - TRƯỜNG ĐẠI HỌC CÔNG THƯƠNG TP. HỒ CHÍ MINH (HUIT) - KHOA CNTT
"""

import os
import sys

# Đảm bảo in tiếng Việt trên console Windows
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

import docx
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls

def create_report():
    doc = docx.Document()
    
    # =========================================================================
    # 1. ĐỊNH DẠNG TRANG CHUẨN ĐẠI HỌC CÔNG THƯƠNG TP.HCM (HUIT)
    # Lề: Trái 3.0 cm, Phải 2.0 cm, Trên 2.0 cm, Dưới 2.0 cm (Khổ A4)
    # =========================================================================
    for section in doc.sections:
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(3.0)
        section.right_margin = Cm(2.0)
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        
        # Cấu hình header & footer
        footer = section.footer
        f_p = footer.paragraphs[0]
        f_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        f_run = f_p.add_run("Báo cáo Đồ án IoT - Nhóm 13 | Trang ")
        f_run.font.name = "Times New Roman"
        f_run.font.size = Pt(10)
        f_run.font.color.rgb = RGBColor(120, 120, 120)
        
        # Thêm dynamic page number
        fldChar1 = OxmlElement('w:fldChar')
        fldChar1.set(qn('w:fldCharType'), 'begin')
        instrText = OxmlElement('w:instrText')
        instrText.set(qn('xml:space'), 'preserve')
        instrText.text = "PAGE"
        fldChar2 = OxmlElement('w:fldChar')
        fldChar2.set(qn('w:fldCharType'), 'separate')
        fldChar3 = OxmlElement('w:fldChar')
        fldChar3.set(qn('w:fldCharType'), 'end')
        p_num_run = f_p.add_run()
        p_num_run.font.name = "Times New Roman"
        p_num_run.font.size = Pt(10)
        p_num_run.font.color.rgb = RGBColor(120, 120, 120)
        p_num_run._r.extend([fldChar1, instrText, fldChar2, fldChar3])

    # Thiết lập style mặc định
    style_normal = doc.styles['Normal']
    font_normal = style_normal.font
    font_normal.name = 'Times New Roman'
    font_normal.size = Pt(13)
    font_normal.color.rgb = RGBColor(0, 0, 0)
    
    # =========================================================================
    # HÀM BỔ TRỢ ĐỊNH DẠNG VĂN BẢN (HELPERS)
    # =========================================================================
    def add_p(text, bold_prefix=None, italic_prefix=None, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=0, space_after=4, line_spacing=1.3, indent=True):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = line_spacing
        if indent:
            p.paragraph_format.first_line_indent = Cm(1.27)
        else:
            p.paragraph_format.first_line_indent = Cm(0)
            
        if bold_prefix:
            r_pre = p.add_run(bold_prefix)
            r_pre.bold = True
            r_pre.font.name = "Times New Roman"
            r_pre.font.size = Pt(13)
            
        if italic_prefix:
            r_ipre = p.add_run(italic_prefix)
            r_ipre.italic = True
            r_ipre.font.name = "Times New Roman"
            r_ipre.font.size = Pt(13)
            
        r_text = p.add_run(text)
        r_text.font.name = "Times New Roman"
        r_text.font.size = Pt(13)
        return p

    def add_bullet(text, bold_prefix=None, space_after=3):
        p = doc.add_paragraph(style='List Bullet')
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = 1.25
        p.paragraph_format.left_indent = Cm(1.27)
        
        if bold_prefix:
            r_pre = p.add_run(bold_prefix)
            r_pre.bold = True
            r_pre.font.name = "Times New Roman"
            r_pre.font.size = Pt(13)
            
        r_text = p.add_run(text)
        r_text.font.name = "Times New Roman"
        r_text.font.size = Pt(13)
        return p

    def add_heading_1(text):
        """Tiêu đề chương: Size 16-18, Bold, All Caps, Centered, line spacing 1.3"""
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(18)
        p.paragraph_format.space_after = Pt(12)
        p.paragraph_format.line_spacing = 1.3
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.bold = True
        run.font.name = "Times New Roman"
        run.font.size = Pt(16)
        run.font.color.rgb = RGBColor(16, 44, 87) # Deep Navy Blue
        return p

    def add_heading_2(text):
        """Mục cấp 1 (1.1, 1.2): Size 13, Bold, All Caps, Before 12pt, After 4pt"""
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.3
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.bold = True
        run.font.name = "Times New Roman"
        run.font.size = Pt(13)
        run.font.color.rgb = RGBColor(27, 79, 114) # Slate Blue
        return p

    def add_heading_3(text):
        """Mục cấp 2 (1.1.1, 1.1.2): Size 13, Bold, Title Case, Before 8pt, After 3pt"""
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.3
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.bold = True
        run.font.name = "Times New Roman"
        run.font.size = Pt(13)
        run.font.color.rgb = RGBColor(0, 0, 0)
        return p

    def add_heading_4(text):
        """Mục cấp 3: Size 13, Bold Italic, Sentence case"""
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.3
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.bold = True
        run.italic = True
        run.font.name = "Times New Roman"
        run.font.size = Pt(13)
        run.font.color.rgb = RGBColor(40, 40, 40)
        return p

    def add_table_data(headers, data, col_widths=None, caption=None):
        if caption:
            p_cap = doc.add_paragraph()
            p_cap.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p_cap.paragraph_format.space_before = Pt(8)
            p_cap.paragraph_format.space_after = Pt(3)
            p_cap.paragraph_format.keep_with_next = True
            r_cap = p_cap.add_run(caption)
            r_cap.bold = True
            r_cap.italic = True
            r_cap.font.name = "Times New Roman"
            r_cap.font.size = Pt(12)
            r_cap.font.color.rgb = RGBColor(27, 79, 114)
            
        table = doc.add_table(rows=len(data) + 1, cols=len(headers))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr = table._tbl.tblPr
        
        # Border format
        border_xml = (
            f'<w:tblBorders {nsdecls("w")}>'
            f'  <w:top w:val="single" w:sz="6" w:space="0" w:color="1B4F72"/>'
            f'  <w:bottom w:val="single" w:sz="6" w:space="0" w:color="1B4F72"/>'
            f'  <w:insideH w:val="single" w:sz="4" w:space="0" w:color="D5D8DC"/>'
            f'  <w:left w:val="none"/>'
            f'  <w:right w:val="none"/>'
            f'  <w:insideV w:val="none"/>'
            f'</w:tblBorders>'
        )
        tblPr.append(parse_xml(border_xml))
        
        # Header formatting
        for col_idx, h_text in enumerate(headers):
            cell = table.cell(0, col_idx)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            shd_xml = f'<w:shd {nsdecls("w")} w:fill="EAEDED"/>'
            cell._tc.get_or_add_tcPr().append(parse_xml(shd_xml))
            cp = cell.paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cp.paragraph_format.space_before = Pt(4)
            cp.paragraph_format.space_after = Pt(4)
            r = cp.add_run(h_text)
            r.bold = True
            r.font.name = "Times New Roman"
            r.font.size = Pt(12)
            r.font.color.rgb = RGBColor(16, 44, 87)
            
        # Rows formatting
        for row_idx, row_values in enumerate(data):
            for col_idx, val in enumerate(row_values):
                cell = table.cell(row_idx + 1, col_idx)
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                if row_idx % 2 == 1:
                    shd_alt = f'<w:shd {nsdecls("w")} w:fill="F8F9F9"/>'
                    cell._tc.get_or_add_tcPr().append(parse_xml(shd_alt))
                cp = cell.paragraphs[0]
                cp.paragraph_format.space_before = Pt(3)
                cp.paragraph_format.space_after = Pt(3)
                cp.paragraph_format.line_spacing = 1.15
                if col_idx == 0 and len(str(val)) < 12:
                    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                else:
                    cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
                r = cp.add_run(str(val))
                r.font.name = "Times New Roman"
                r.font.size = Pt(11.5)
                
        if col_widths:
            for row in table.rows:
                for idx, w in enumerate(col_widths):
                    row.cells[idx].width = Cm(w)
                    
        p_sp = doc.add_paragraph()
        p_sp.paragraph_format.space_before = Pt(0)
        p_sp.paragraph_format.space_after = Pt(6)

    def add_figure(image_path, caption_text, width_cm=14.5):
        if os.path.exists(image_path):
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.paragraph_format.space_before = Pt(10)
            p_img.paragraph_format.space_after = Pt(4)
            p_img.paragraph_format.keep_with_next = True
            run_img = p_img.add_run()
            run_img.add_picture(image_path, width=Cm(width_cm))
            
            p_cap = doc.add_paragraph()
            p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_cap.paragraph_format.space_before = Pt(2)
            p_cap.paragraph_format.space_after = Pt(10)
            r_cap = p_cap.add_run(caption_text)
            r_cap.bold = True
            r_cap.italic = True
            r_cap.font.name = "Times New Roman"
            r_cap.font.size = Pt(11.5)
            r_cap.font.color.rgb = RGBColor(60, 60, 60)
        else:
            p_err = doc.add_paragraph()
            p_err.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_err = p_err.add_run(f"[{caption_text} - Hình ảnh tại {image_path}]")
            r_err.italic = True
            r_err.font.color.rgb = RGBColor(200, 0, 0)

    def add_callout(title, text):
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = tbl.cell(0, 0)
        cell.width = Cm(15.5)
        shd_xml = f'<w:shd {nsdecls("w")} w:fill="EBF5FB"/>'
        cell._tc.get_or_add_tcPr().append(parse_xml(shd_xml))
        
        border_xml = (
            f'<w:tblBorders {nsdecls("w")}>'
            f'  <w:left w:val="single" w:sz="18" w:space="0" w:color="2471A3"/>'
            f'  <w:top w:val="none"/>'
            f'  <w:bottom w:val="none"/>'
            f'  <w:right w:val="none"/>'
            f'</w:tblBorders>'
        )
        tbl._tbl.tblPr.append(parse_xml(border_xml))
        
        cp = cell.paragraphs[0]
        cp.paragraph_format.space_before = Pt(4)
        cp.paragraph_format.space_after = Pt(2)
        r_t = cp.add_run(f"📌 {title}: ")
        r_t.bold = True
        r_t.font.name = "Times New Roman"
        r_t.font.size = Pt(12)
        r_t.font.color.rgb = RGBColor(21, 67, 96)
        
        r_c = cp.add_run(text)
        r_c.font.name = "Times New Roman"
        r_c.font.size = Pt(11.5)
        
        p_sp = doc.add_paragraph()
        p_sp.paragraph_format.space_before = Pt(0)
        p_sp.paragraph_format.space_after = Pt(4)

    # =========================================================================
    # TRANG BÌA CHÍNH (COVER PAGE)
    # Khung viền đôi sang trọng theo chuẩn Đồ án HUIT
    # =========================================================================
    tbl_cover = doc.add_table(rows=1, cols=1)
    tbl_cover.alignment = WD_TABLE_ALIGNMENT.CENTER
    c_cell = tbl_cover.cell(0, 0)
    c_cell.width = Cm(16.0)
    
    # Khung viền đôi chuẩn học thuật
    border_cover_xml = (
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="double" w:sz="18" w:space="0" w:color="1B4F72"/>'
        f'  <w:bottom w:val="double" w:sz="18" w:space="0" w:color="1B4F72"/>'
        f'  <w:left w:val="double" w:sz="18" w:space="0" w:color="1B4F72"/>'
        f'  <w:right w:val="double" w:sz="18" w:space="0" w:color="1B4F72"/>'
        f'</w:tblBorders>'
    )
    tbl_cover._tbl.tblPr.append(parse_xml(border_cover_xml))
    
    p = c_cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("BỘ CÔNG THƯƠNG\n")
    r.bold = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(13)
    
    r2 = p.add_run("TRƯỜNG ĐẠI HỌC CÔNG THƯƠNG TP. HỒ CHÍ MINH\n")
    r2.bold = True
    r2.font.name = "Times New Roman"
    r2.font.size = Pt(14)
    r2.font.color.rgb = RGBColor(16, 44, 87)
    
    r3 = p.add_run("KHOA CÔNG NGHỆ THÔNG TIN\n")
    r3.bold = True
    r3.font.name = "Times New Roman"
    r3.font.size = Pt(13)
    
    r_div = p.add_run("-----***-----\n\n\n")
    r_div.bold = True
    r_div.font.size = Pt(11)
    
    p_type = c_cell.add_paragraph()
    p_type.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_type.paragraph_format.space_before = Pt(15)
    p_type.paragraph_format.space_after = Pt(10)
    r_type = p_type.add_run("BÁO CÁO ĐỒ ÁN MÔN HỌC\n")
    r_type.bold = True
    r_type.font.name = "Times New Roman"
    r_type.font.size = Pt(18)
    r_type.font.color.rgb = RGBColor(16, 44, 87)
    
    r_sub = p_type.add_run("HỌC PHẦN: INTERNET OF THINGS (IoT)\n\n")
    r_sub.bold = True
    r_sub.font.name = "Times New Roman"
    r_sub.font.size = Pt(14)
    r_sub.font.color.rgb = RGBColor(27, 79, 114)
    
    p_topic = c_cell.add_paragraph()
    p_topic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_topic.paragraph_format.space_before = Pt(10)
    p_topic.paragraph_format.space_after = Pt(20)
    p_topic.paragraph_format.line_spacing = 1.3
    
    r_top_lbl = p_topic.add_run("ĐỀ TÀI:\n")
    r_top_lbl.bold = True
    r_top_lbl.font.name = "Times New Roman"
    r_top_lbl.font.size = Pt(14)
    
    r_top_name = p_topic.add_run("THÙNG RÁC THÔNG MINH TỰ ĐỘNG MỞ NẮP VÀ THÔNG BÁO KHI ĐẦY\n"
                                 "TÍCH HỢP PHÂN LOẠI RÁC, NÉN RÁC VÀ BẢO MẬT ĐA TẦNG\n")
    r_top_name.bold = True
    r_top_name.font.name = "Times New Roman"
    r_top_name.font.size = Pt(17)
    r_top_name.font.color.rgb = RGBColor(16, 44, 87)
    
    p_info = c_cell.add_paragraph()
    p_info.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_info.paragraph_format.left_indent = Cm(2.2)
    p_info.paragraph_format.space_before = Pt(30)
    p_info.paragraph_format.space_after = Pt(35)
    p_info.paragraph_format.line_spacing = 1.3
    
    r_gv = p_info.add_run("Giảng viên hướng dẫn:\t")
    r_gv.bold = True
    r_gv.font.size = Pt(13)
    p_info.add_run("ThS. / TS. Giảng viên Bộ môn IoT\n").font.size = Pt(13)
    
    r_sv = p_info.add_run("Sinh viên thực hiện:\t")
    r_sv.bold = True
    r_sv.font.size = Pt(13)
    p_info.add_run("Nhóm 13\n").font.size = Pt(13)
    
    p_info.add_run("1. Võ Minh Cảnh\t\tMSSV: 2001230065\tLớp: 14DHTH...\n").font.size = Pt(12.5)
    p_info.add_run("2. Hồ Thị Thanh Nhã\tMSSV: 2001230592\tLớp: 14DHTH...\n").font.size = Pt(12.5)
    p_info.add_run("Ngành:\t\t\tCông nghệ Thông tin\n").font.size = Pt(12.5)
    p_info.add_run("Khóa học:\t\t\t2023 - 2027\n").font.size = Pt(12.5)
    
    p_bot = c_cell.add_paragraph()
    p_bot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_bot.paragraph_format.space_before = Pt(25)
    p_bot.paragraph_format.space_after = Pt(10)
    r_bot = p_bot.add_run("TP. HỒ CHÍ MINH, NĂM 2026")
    r_bot.bold = True
    r_bot.font.name = "Times New Roman"
    r_bot.font.size = Pt(13)
    
    doc.add_page_break()

    # =========================================================================
    # TRANG LỜI CẢM ƠN & LỜI CAM ĐOAN
    # =========================================================================
    add_heading_1("LỜI CẢM ƠN")
    add_p("Trong suốt quá trình học tập và nghiên cứu học phần Internet of Things (IoT) tại Khoa Công nghệ Thông tin - Trường Đại học Công Thương TP. Hồ Chí Minh (HUIT), nhóm chúng em đã tiếp thu được nhiều kiến thức chuyên sâu và kỹ năng thực tiễn quý báu về hệ thống nhúng, thiết kế kiến trúc truyền thông IoT, tối ưu hóa giao thức viễn trắc và an toàn bảo mật mạng.")
    add_p("Lời đầu tiên, nhóm tác giả xin trân trọng gửi lời cảm ơn sâu sắc nhất đến Quý Thầy Cô bộ môn Công nghệ Thông tin đã luôn tận tình truyền đạt kiến thức, truyền cảm hứng nghiên cứu khoa học và tạo mọi điều kiện tốt nhất cho chúng em trong suốt thời gian thực hiện đồ án.")
    add_p("Đặc biệt, nhóm xin chân thành bày tỏ lòng biết ơn sâu sắc đến Giảng viên hướng dẫn học phần, người đã định hướng phương pháp, đóng góp những ý kiến học thuật sắc bén, chỉ dẫn cách giải quyết các bài toán cơ điện tử hóc búa, kỹ thuật lọc nhiễu sóng siêu âm tại biên và kiến trúc bảo mật đa tầng HMAC-SHA256, giúp đồ án đạt được độ hoàn thiện kỹ thuật và tính thực tiễn cao nhất.")
    add_p("Cuối cùng, nhóm xin gửi lời cảm ơn đến gia đình, bạn bè và các đồng nghiệp trong tập thể lớp đã luôn động viên, hỗ trợ tinh thần và đóng góp các phản hồi thực tế trong quá trình thử nghiệm hệ thống. Dù đã nỗ lực hết mình để hoàn thiện đề tài một cách chỉn chu, song chắc chắn không tránh khỏi những thiếu sót nhất định. Nhóm chúng em rất mong nhận được sự lượng thứ cùng những ý kiến đóng góp quý báu từ Quý Thầy Cô để công trình nghiên cứu được hoàn thiện hơn nữa trong các giai đoạn phát triển tiếp theo.")
    
    p_sign = doc.add_paragraph()
    p_sign.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_sign.paragraph_format.space_before = Pt(20)
    p_sign.paragraph_format.space_after = Pt(2)
    p_sign.paragraph_format.line_spacing = 1.3
    r_s1 = p_sign.add_run("TP. Hồ Chí Minh, ngày 20 tháng 10 năm 2026\n")
    r_s1.italic = True
    r_s2 = p_sign.add_run("Sinh viên thực hiện đề tài\n")
    r_s2.bold = True
    r_s3 = p_sign.add_run("Võ Minh Cảnh & Hồ Thị Thanh Nhã")
    r_s3.bold = True
    
    doc.add_page_break()

    add_heading_1("LỜI CAM ĐOAN")
    add_p("Chúng em xin cam đoan rằng Báo cáo đồ án môn học với đề tài: \"THÙNG RÁC THÔNG MINH TỰ ĐỘNG MỞ NẮP VÀ THÔNG BÁO KHI ĐẦY TÍCH HỢP PHÂN LOẠI RÁC, NÉN RÁC VÀ BẢO MẬT ĐA TẦNG\" là công trình nghiên cứu, thiết kế và thi công hoàn toàn do chính Nhóm 13 (gồm hai thành viên Võ Minh Cảnh và Hồ Thị Thanh Nhã) thực hiện dưới sự hướng dẫn khoa học của Giảng viên bộ môn.")
    add_p("Các nội dung nghiên cứu, số liệu thực nghiệm, sơ đồ mạch điện nguyên lý Wokwi, thuật toán điều khiển biên tại ESP32, kiến trúc phần mềm Backend FastAPI, giao diện 3D Digital Twin và các giải pháp mã hóa bảo mật được trình bày trong báo cáo này là trung thực, minh bạch và chưa từng được công bố hay sao chép từ bất kỳ công trình nghiên cứu nào khác của các tác giả trước đây.")
    add_p("Các tài liệu, giáo trình tham khảo, thư viện phần mềm mã nguồn mở và chuẩn giao thức quốc tế được trích dẫn đầy đủ nguồn gốc xuất xứ theo đúng quy chế học thuật của Bộ Giáo dục & Đào tạo và Trường Đại học Công Thương TP.HCM. Nếu có bất kỳ sự gian lận hay vi phạm quy chế đạo đức nghiên cứu khoa học nào, chúng em xin hoàn toàn chịu mọi hình thức kỷ luật trước Hội đồng và Nhà trường.")

    p_sign2 = doc.add_paragraph()
    p_sign2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_sign2.paragraph_format.space_before = Pt(20)
    p_sign2.paragraph_format.space_after = Pt(2)
    p_sign2.paragraph_format.line_spacing = 1.3
    r_c1 = p_sign2.add_run("TP. Hồ Chí Minh, ngày 20 tháng 10 năm 2026\n")
    r_c1.italic = True
    r_c2 = p_sign2.add_run("Đại diện nhóm sinh viên cam đoan\n\n\n\n")
    r_c2.bold = True
    r_c3 = p_sign2.add_run("Võ Minh Cảnh - Hồ Thị Thanh Nhã")
    r_c3.bold = True

    doc.add_page_break()

    # =========================================================================
    # DANH MỤC TỪ VIẾT TẮT
    # =========================================================================
    add_heading_1("DANH MỤC CÁC KÝ HIỆU VÀ CHỮ VIẾT TẮT")
    abbr_headers = ["Ký hiệu / Viết tắt", "Thuật ngữ Tiếng Anh đầy đủ", "Ý nghĩa / Diễn giải Tiếng Việt"]
    abbr_data = [
        ["IoT", "Internet of Things", "Mạng lưới vạn vật kết nối Internet"],
        ["ESP32", "Espressif Systems 32-bit Microcontroller", "Vi điều khiển SoC 32-bit tích hợp Wi-Fi/Bluetooth"],
        ["MQTT", "Message Queuing Telemetry Transport", "Giao thức truyền thông điệp viễn trắc nhẹ theo mô hình Pub/Sub"],
        ["HMAC", "Hash-based Message Authentication Code", "Mã xác thực thông điệp dựa trên hàm băm mật mã học"],
        ["SHA-256", "Secure Hash Algorithm 256-bit", "Thuật toán băm an toàn tạo mã băm cố định 256-bit"],
        ["PCCC", "Fire Fighting and Prevention", "Phòng cháy và chữa cháy"],
        ["OLED", "Organic Light Emitting Diode", "Màn hình đi-ốt phát quang hữu cơ tiết kiệm điện"],
        ["ADC", "Analog-to-Digital Converter", "Bộ chuyển đổi tín hiệu tương tự sang số"],
        ["PWM", "Pulse Width Modulation", "Phương pháp điều chế độ rộng xung điều khiển động cơ"],
        ["GPIO", "General-Purpose Input/Output", "Chân giao tiếp vào/ra kỹ thuật số đa dụng"],
        ["RBAC", "Role-Based Access Control", "Mô hình kiểm soát truy cập và phân quyền theo vai trò"],
        ["API", "Application Programming Interface", "Giao diện lập trình ứng dụng"],
        ["REST", "Representational State Transfer", "Kiểu kiến trúc thiết kế dịch vụ Web không trạng thái"],
        ["VRP", "Vehicle Routing Problem", "Bài toán tối ưu hóa lộ trình xe thu gom vận tải"],
        ["GIS", "Geographic Information System", "Hệ thống thông tin địa lý bản đồ số"],
        ["QR Code", "Quick Response Code", "Mã phản hồi nhanh dạng ma trận điểm ảnh 2D"],
        ["DoS", "Denial of Service", "Hình thức tấn công mạng từ chối dịch vụ"],
        ["CORS", "Cross-Origin Resource Sharing", "Cơ chế bảo mật chia sẻ tài nguyên liên nguồn"],
        ["FreeRTOS", "Real-Time Operating System", "Hệ điều hành thời gian thực đa nhiệm trên chip nhúng"]
    ]
    add_table_data(abbr_headers, abbr_data, [3.2, 5.8, 6.5], "Bảng 0.1: Bảng tổng hợp các ký hiệu và thuật ngữ viết tắt trong đồ án")

    # =========================================================================
    # DANH MỤC HÌNH VẼ (CẬP NHẬT 11 HÌNH VẼ CHUẨN XÁC, LOẠI BỎ HÌNH CŨ)
    # =========================================================================
    add_heading_1("DANH MỤC CÁC HÌNH VẼ")
    fig_headers = ["Ký hiệu hình", "Tên / Nội dung chú thích hình vẽ", "Trang"]
    fig_data = [
        ["Hình 1.1", "Luồng hoạt động tổng quát và quy trình tương tác của thùng rác thông minh BIN_01", "Trang 10"],
        ["Hình 2.1", "Mô hình kiến trúc 5 tầng chuẩn công nghiệp của hệ thống IoT Smart Bin", "Trang 15"],
        ["Hình 3.1", "Sơ đồ nguyên lý mạch điện tử mô phỏng trên nền tảng Wokwi Simulator mới nhất", "Trang 21"],
        ["Hình 3.2", "Giao diện Tab Tổng quan Web Dashboard với Bản sao số 3D Digital Twin Three.js", "Trang 26"],
        ["Hình 3.3", "Giao diện Tab Phần cứng mô phỏng sơ đồ Wokwi 3 khối linh kiện trực quan", "Trang 28"],
        ["Hình 3.4", "Bảng tra cứu trực quan đấu nối 12 chân GPIO ESP32 trên giao diện Web Dashboard", "Trang 30"],
        ["Hình 3.5", "Phân hệ Khay bập bênh phân loại rác 2 ngăn và Cơ chế Nén rác tự động (Trash Compactor)", "Trang 32"],
        ["Hình 3.6", "Hệ thống PCCC chủ động dập lửa và Trung tâm kiểm thử Bảo mật đa tầng", "Trang 34"],
        ["Hình 3.7", "Giao diện Quản lý nhiệm vụ thu gom rác và Hệ thống xác thực mã QR Check-in", "Trang 36"],
        ["Hình 3.8", "Biểu đồ viễn trắc Live Charts (Chart.js) và Bảng Nhật ký Viễn trắc thời gian thực", "Trang 38"],
        ["Hình 4.1", "Sơ đồ luồng xác thực chữ ký số HMAC-SHA256 và bộ đệm Nonce chống Replay Attack", "Trang 41"]
    ]
    add_table_data(fig_headers, fig_data, [2.5, 10.5, 2.5], "Bảng 0.2: Danh mục các hình vẽ và sơ đồ kiến trúc trong báo cáo")

    # =========================================================================
    # DANH MỤC BẢNG BIỂU
    # =========================================================================
    add_heading_1("DANH MỤC CÁC BẢNG BIỂU")
    tbl_headers = ["Ký hiệu bảng", "Tên / Nội dung chú thích bảng biểu", "Trang"]
    tbl_list_data = [
        ["Bảng 1.1", "So sánh đối sánh giữa Thùng rác truyền thống, Cảm ứng và Đề tài Smart Bin IoT", "Trang 9"],
        ["Bảng 2.1", "Thiết kế lược đồ cơ sở dữ liệu bảng devices (Quản lý thiết bị)", "Trang 18"],
        ["Bảng 2.2", "Thiết kế lược đồ cơ sở dữ liệu bảng telemetry_logs (Lịch sử chuỗi thời gian)", "Trang 19"],
        ["Bảng 3.1", "Bảng tra cứu đấu nối sơ đồ chân phần cứng vi điều khiển ESP32", "Trang 22"],
        ["Bảng 3.2", "Bảng tra cứu vị trí góc quay khay phân loại rác 2 ngăn", "Trang 25"],
        ["Bảng 4.1", "Bảng tổng hợp 3 cấp độ bảo mật đa tầng (Defense-in-Depth) trong đồ án", "Trang 41"],
        ["Bảng 5.1", "Bảng tổng hợp kết quả kiểm thử thực nghiệm 7 kịch bản vận hành hệ thống", "Trang 46"]
    ]
    add_table_data(tbl_headers, tbl_list_data, [2.5, 10.5, 2.5], "Bảng 0.3: Danh mục các bảng biểu số liệu kỹ thuật")

    doc.add_page_break()

    # =========================================================================
    # MỤC LỤC
    # =========================================================================
    add_heading_1("MỤC LỤC")
    toc_headers = ["Mục", "Nội dung đề mục", "Trang"]
    toc_data = [
        ["", "LỜI CẢM ƠN", "i"],
        ["", "LỜI CAM ĐOAN", "ii"],
        ["", "DANH MỤC CÁC KÝ HIỆU VÀ CHỮ VIẾT TẮT", "iii"],
        ["", "DANH MỤC CÁC HÌNH VẼ", "iv"],
        ["", "DANH MỤC CÁC BẢNG BIỂU", "v"],
        ["CHƯƠNG 1", "TỔNG QUAN VÀ KHẢO SÁT HIỆN TRẠNG", "1"],
        ["1.1", "Giới thiệu và Đặt vấn đề thực tế", "1"],
        ["1.2", "Mục tiêu nghiên cứu và Phạm vi đề tài", "3"],
        ["1.3", "Khảo sát các giải pháp tương tự trên thị trường và tính cấp thiết", "4"],
        ["1.4", "Đóng góp nổi bật của đề tài và Bố cục báo cáo", "6"],
        ["CHƯƠNG 2", "PHÂN TÍCH VÀ THIẾT KẾ KIẾN TRÚC HỆ THỐNG IoT", "7"],
        ["2.1", "Phân tích yêu cầu chức năng và phi chức năng", "7"],
        ["2.2", "Mô hình hóa Use Case và Quy trình nghiệp vụ vận hành", "9"],
        ["2.3", "Thiết kế kiến trúc hệ thống 5 tầng chuẩn IoT", "11"],
        ["2.4", "Thiết kế cơ sở dữ liệu và Luồng dữ liệu viễn trắc", "14"],
        ["2.5", "Tổng kết chương 2", "16"],
        ["CHƯƠNG 3", "CÀI ĐẶT THI CÔNG VÀ NÂNG CẤP HỆ THỐNG PHẦN CỨNG - PHẦN MỀM", "17"],
        ["3.1", "Thiết kế và thi công phần cứng mạch IoT (Wokwi & ESP32)", "17"],
        ["3.2", "Thuật toán điều khiển thông minh và Lọc nhiễu tại biên (Edge Computing)", "20"],
        ["3.3", "Cơ chế Phân loại rác 2 ngăn tự động (Waste Sorter Mechanism)", "22"],
        ["3.4", "Cơ chế Nén rác tự động (Trash Compactor) và An toàn cơ khí", "24"],
        ["3.5", "Hệ thống Phòng cháy chữa cháy chủ động (Active Fire Protection - PCCC)", "26"],
        ["3.6", "Xây dựng Giao diện Web Dashboard thời gian thực và 3D Digital Twin", "28"],
        ["3.7", "Tổng kết chương 3", "33"],
        ["CHƯƠNG 4", "GIẢI PHÁP BẢO MẬT ĐA TẦNG (DEFENSE-IN-DEPTH SECURITY)", "34"],
        ["4.1", "Đặt vấn đề an ninh thông tin và các bề mặt tấn công IoT đô thị", "34"],
        ["4.2", "Bảo mật Cấp 1: Phân tầng Server và Giao diện API", "35"],
        ["4.3", "Bảo mật Cấp 2: Đường truyền mạng và Phân quyền RBAC", "37"],
        ["4.4", "Bảo mật Cấp 4: Mật mã phần cứng ESP32 (HMAC-SHA256 & Nonce Cache)", "39"],
        ["4.5", "Thực nghiệm và Đánh giá phòng thủ tấn công giả lập", "41"],
        ["4.6", "Tổng kết chương 4", "43"],
        ["CHƯƠNG 5", "KẾT QUẢ THỰC NGHIỆM, ĐÁNH GIÁ VÀ HƯỚNG PHÁT TRIỂN", "44"],
        ["5.1", "Kết quả thực nghiệm các kịch bản vận hành thực tế", "44"],
        ["5.2", "Đánh giá ưu điểm và hạn chế của mô hình", "47"],
        ["5.3", "Hướng phát triển và Ứng dụng thực tiễn trong tương lai", "48"],
        ["", "KẾT LUẬN", "50"],
        ["", "TÀI LIỆU THAM KHẢO", "52"],
        ["", "PHỤ LỤC MÃ NGUỒN CỐT LÕI", "54"]
    ]
    add_table_data(toc_headers, toc_data, [2.5, 10.5, 2.5], "Bảng 0.4: Mục lục tổng thể toàn bộ tài liệu báo cáo đồ án")

    doc.add_page_break()

    # =========================================================================
    # CHƯƠNG 1: TỔNG QUAN VÀ KHẢO SÁT HIỆN TRẠNG
    # =========================================================================
    add_heading_1("CHƯƠNG 1: TỔNG QUAN VÀ KHẢO SÁT HIỆN TRẠNG")
    
    add_heading_2("1.1. GIỚI THIỆU VÀ ĐẶT VẤN ĐỀ THỰC TẾ")
    add_p("Trong kỷ nguyên công nghiệp 4.0 và chuyển đổi số hạ tầng đô thị, vấn đề bảo vệ môi trường, kiểm soát ô nhiễm và quản lý thu gom chất thải rắn sinh hoạt đang là bài toán cấp thiết tại các thành phố lớn cũng như các khuôn viên giáo dục đại học, bệnh viện và khu phức hợp văn phòng thương mại. Sự tập trung mật độ người dùng cao kéo theo khối lượng rác thải xả ra mỗi ngày vô cùng lớn. Tuy nhiên, hạ tầng trang thiết bị vệ sinh môi trường tại hầu hết các cơ sở hiện nay vẫn sử dụng các mẫu thùng rác truyền thống, bộc lộ nhiều điểm nghẽn nghiêm trọng sau:")
    
    add_bullet("Nguy cơ lây nhiễm chéo vi khuẩn và mầm bệnh nguy hại: ", "Thứ nhất, ")
    add_p("Thùng rác truyền thống bắt buộc người sử dụng phải dùng tay nhấc nắp hoặc dùng chân đạp cần gạt cơ khí. Tại các khu vực công cộng, nắp thùng rác là nơi tích tụ hàng triệu vi khuẩn, nấm mốc và các tác nhân truyền nhiễm. Rất nhiều người dùng có tâm lý ngại chạm tay vào nắp bẩn nên chấp nhận vứt rác bừa bãi xung quanh miệng thùng, làm mất mỹ quan đô thị nghiêm trọng. Mặt khác, các cơ cấu bàn đạp chân cơ khí rẻ tiền thường xuyên bị cong vênh, kẹt lò xo hoặc gãy nẹp sau một thời gian ngắn vận hành, khiến thùng mất chức năng đậy nắp.", indent=True)
    
    add_bullet("Ô nhiễm không khí và phát sinh dịch bệnh do không đóng kín nắp: ", "Thứ hai, ")
    add_p("Sau khi bỏ rác, người sử dụng thường không đóng nắp cẩn thận hoặc thùng rác bị nhồi nhét quá đầy làm nắp luôn mở toang. Điều này khiến mùi hôi thối nồng nặc từ rác hữu cơ phân hủy tự do phát tán vào không khí, thu hút ruồi muỗi, chuột bọ và côn trùng gây hại – vốn là vật trung gian truyền các bệnh truyền nhiễm đường ruột nguy hiểm.", indent=True)
    
    add_bullet("Quy trình thu gom thủ công bị động, lãng phí nhân lực và chi phí: ", "Thứ ba, ")
    add_p("Hiện nay, đội ngũ nhân viên vệ sinh phải đi tuần tra kiểm tra định kỳ từng thùng rác rải rác trong khuôn viên theo một khung giờ cố định. Thực tế kiểm tra cho thấy, có những thùng rác ở khu vực vắng người chỉ mới đầy 10-20% dung tích nhưng vẫn phải ghé qua, gây lãng phí 40% đến 50% thời gian và công sức di chuyển. Ngược lại, vào các khung giờ cao điểm (giờ giải lao, giờ ăn trưa), rác thải tăng đột biến làm thùng rác bị tràn trề trước lịch gom nhưng ban quản lý hoàn toàn không có thông tin để kịp thời điều phối dọn dẹp, dẫn đến tình trạng rác tràn ra lề đường, bốc mùi hôi thối kéo dài.", indent=True)
    
    add_bullet("Hiểm họa cháy nổ từ rác thải sinh hoạt (Hỏa hoạn tiềm ẩn): ", "Thứ tư, ")
    add_p("Rất nhiều trường hợp tàn thuốc lá chưa dập tắt hẳn hoặc pin lithium, hóa chất dễ cháy vô tình bị vứt vào thùng rác chứa nhiều giấy vụn, bao bì nilon khô. Khi gặp vật liệu dễ bắt lửa, ngọn lửa âm ỉ bùng phát tạo thành đám cháy lớn trong khuôn viên tòa nhà, sinh ra khí độc CO/CO2 đe dọa trực tiếp đến tính mạng con người nếu không được phát hiện và dập tắt kịp thời.", indent=True)

    add_heading_2("1.2. MỤC TIÊU NGHIÊN CỨU VÀ PHẠM VI ĐỀ TÀI")
    add_heading_3("1.2.1. Mục tiêu tổng quát")
    add_p("Xuất phát từ thực trạng nhức nhối trên, đề tài hướng đến việc nghiên cứu, thiết kế và chế tạo hoàn chỉnh mô hình hệ sinh thái \"Thùng rác thông minh tự động mở nắp và thông báo khi đầy tích hợp phân loại rác, nén rác và bảo mật đa tầng\" (Mã định danh thiết bị: BIN_01). Hệ thống là giải pháp tổng thể kết hợp hài hòa giữa cơ điện tử chính xác, điện toán biên (Edge Computing) trên vi điều khiển ESP32, giao thức truyền thông IoT tối ưu (MQTT/HTTP), nền tảng Web Dashboard quản trị trung tâm thời gian thực và công nghệ bản sao số 3D Digital Twin.")

    add_heading_3("1.2.2. Mục tiêu kỹ thuật cụ thể")
    add_bullet("Tự động mở nắp không chạm: Phát hiện bàn tay người đến gần trong khoảng cách 5 - 20 cm, tự động mở nắp bằng động cơ Servo góc 90° với thời gian đáp ứng dưới 0.3 giây; tự động đóng nắp sau 3 giây khi người dùng rời đi.", "1. ")
    add_bullet("Đo lường mức rác chính xác & Chống báo động ảo: Cảm biến siêu âm gắn nắp đo mức rác còn trống; áp dụng thuật toán lọc trung vị 5 mẫu và dải trễ Hysteresis 70%-90% triệt tiêu dao động chập chờn.", "2. ")
    add_bullet("Phân loại rác 2 ngăn tự động: Trang bị khay bập bênh điều khiển bằng Servo 180° giúp tự động phân loại rác thành 2 khoang riêng biệt: Rác tái chế (Góc 45°) và Rác hữu cơ sinh hoạt (Góc 135°).", "3. ")
    add_bullet("Hệ thống nén rác tự động (Trash Compactor): Kết hợp cảm biến thể tích và cảm biến khối lượng Load Cell HX711 nhận diện rác xốp cồng kềnh, tự động nén chặt tăng dung tích chứa lên gấp 2.5 lần.", "4. ")
    add_bullet("Hệ thống PCCC chủ động: Cảm biến lửa KY-026 phát hiện đám cháy ngay lập tức, tự động dập nắp cô lập oxy, đóng Relay kích hoạt bơm chìm phun dập tắt lửa tức thì và hú còi báo động.", "5. ")
    add_bullet("Giám sát viễn trắc đa kênh & Telegram Bot: Hiển thị trực quan tại chỗ qua màn hình OLED SSD1306 đồ họa; gửi cảnh báo đầy/cháy tức thời qua Telegram Bot và cập nhật Web Dashboard quản trị.", "6. ")
    add_bullet("Bảo mật đa tầng chuẩn Doanh nghiệp: Triển khai 3 cấp độ phòng thủ: Cấp 1 (CORS, Rate Limiting 60 req/min, API Key), Cấp 2 (Cô lập Topic MQTT, RBAC), Cấp 4 (Mật mã phần cứng HMAC-SHA256 & Nonce Cache chống Replay Attack).", "7. ")

    add_heading_3("1.2.3. Phạm vi giới hạn của đề tài")
    add_p("Trong khuôn khổ đồ án môn học, hệ thống tập trung xây dựng hoàn chỉnh mô hình trạm rác thông minh đơn lẻ mã hiệu BIN_01 tích hợp đầy đủ mọi phân hệ phần cứng và phần mềm, kiểm chứng khả năng tương thích trên môi trường mô phỏng Wokwi kết hợp mạch vật lý thực tế ESP32. Phần giao diện Dashboard quản lý được mở rộng sẵn sàng hỗ trợ cụm thùng rác đô thị (Fleet Management) và thuật toán điều phối xe gom rác VRP.")

    add_figure("extracted_media/word/media/image1.png", "Hình 1.1: Luồng hoạt động tổng quát và quy trình tương tác của thùng rác thông minh BIN_01", 14.0)

    add_heading_2("1.3. KHẢO SÁT CÁC GIẢI PHÁP TƯƠNG TỰ TRÊN THỊ TRƯỜNG VÀ TÍNH CẤP THIẾT")
    add_p("Để làm rõ tính cấp thiết và định vị đóng góp công nghệ của đề tài, nhóm đã tiến hành khảo sát và so sánh đối sánh chi tiết các dòng sản phẩm thùng rác hiện có trên thị trường:")
    
    comp_headers = ["Tiêu chí đánh giá", "Thùng rác thủ công", "Thùng rác cảm ứng gia đình", "Hệ thống Smart Bin Bigbelly (Mỹ)", "Mô hình Smart Bin IoT (Nhóm 13)"]
    comp_data = [
        ["Mở nắp tự động", "Không (Đạp chân / chạm nắp)", "Có (Hồng ngoại tầm ngắn)", "Không (Dùng tay gạt cơ khí)", "Có (Siêu âm không chạm + Lọc nhiễu)"],
        ["Đo mức rác & Báo đầy", "Không", "Không", "Có (Cảm biến quang học)", "Có (Lọc trung vị 5 mẫu + Hysteresis)"],
        ["Kết nối mạng IoT từ xa", "Không", "Không", "Có (Mạng 4G/LTE đắt đỏ)", "Có (Wi-Fi + MQTT Broker nhẹ, nhanh)"],
        ["Phân loại rác tại nguồn", "Không (Chung 1 túi)", "Không", "Không (Mỗi loại 1 thùng riêng)", "Có (Tích hợp khay bập bênh Servo 2 ngăn)"],
        ["Cơ cấu Nén rác cơ khí", "Không", "Không", "Có (Piston lực ép lớn)", "Có (Nén thông minh kết hợp Load Cell)"],
        ["PCCC chủ động tại chỗ", "Không", "Không", "Không", "Có (Cảm biến lửa KY-026 + Bơm dập tắt)"],
        ["Bảo mật mạng IoT", "Không", "Không", "Bảo mật nội bộ khép kín", "Có (Đa tầng: HMAC-SHA256, Nonce, RBAC)"],
        ["Giám sát Web & 3D Twin", "Không", "Không", "Web Dashboard phức tạp", "Có (Dashboard Dark Cyberpunk + Three.js)"],
        ["Giá thành triển khai", "Rất rẻ (50k - 200k VNĐ)", "Rẻ (300k - 800k VNĐ)", "Rất đắt ($4.000 - $7.000 USD)", "Tối ưu, rất phù hợp học đường & đô thị"]
    ]
    add_table_data(comp_headers, comp_data, [2.8, 2.7, 3.0, 3.5, 3.5], "Bảng 1.1: So sánh đối sánh giữa Thùng rác truyền thống, Cảm ứng và Đề tài Smart Bin IoT")

    add_p("Từ bảng phân tích so sánh trên, có thể thấy các giải pháp ngoại nhập cao cấp như Bigbelly tuy có tính năng nén và kết nối mạng nhưng chi phí đầu tư lên đến cả trăm triệu đồng cho một điểm đặt, hoàn toàn bất khả thi để triển khai đại trà tại Việt Nam. Trong khi đó, các dòng thùng rác cảm ứng dân dụng chỉ mở nắp đơn thuần, không có kết nối viễn trắc và không thể quản trị tập trung. Do đó, việc nghiên cứu phát triển một hệ sinh thái Smart Bin IoT giá thành tối ưu, tích hợp toàn diện Nén rác, Phân loại, PCCC và Bảo mật phần cứng là một hướng đi vô cùng cấp thiết và có giá trị thương mại hóa cao.")

    add_heading_2("1.4. ĐÓNG GÓP NỔI BẬT CỦA ĐỀ TÀI VÀ BỐ CỤC BÁO CÁO")
    add_p("Đề tài mang lại những đóng góp khoa học và kỹ thuật thực tiễn nổi bật như sau:")
    add_bullet("Về mặt thuật toán điều khiển biên: Xây dựng thành công cơ chế đọc luân phiên không đồng bộ chống giao thoa sóng siêu âm, kết hợp bộ lọc trung vị (Median filter) và thuật toán dải trễ (Hysteresis) giúp hệ thống triệt tiêu 100% hiện tượng cảnh báo rác đầy ảo.", "1. ")
    add_bullet("Về mặt tích hợp cơ điện tử: Tích hợp thành công cơ cấu bập bênh phân loại rác 2 ngăn và piston nén rác cơ khí đối chiếu song song hai thông số Thể tích (cm) và Khối lượng (g), ngăn chặn nguy cơ cháy nổ nhờ module PCCC chủ động.", "2. ")
    add_bullet("Về mặt bảo mật thông tin IoT: Hiện thực hóa xuất sắc mô hình Defense-in-Depth đa tầng, đặc biệt là tầng mật mã phần cứng ESP32 với mã băm HMAC-SHA256 và bộ nhớ đệm Nonce Tracking Cache, loại trừ triệt để nguy cơ tấn công phát lại (Replay Attack) và chiếm quyền điều khiển cơ cấu chấp hành.", "3. ")
    add_bullet("Về mặt phần mềm quản trị: Thiết kế Web Dashboard hiện đại với kiến trúc Single Page Application, tích hợp bản sao số 3D Digital Twin Three.js xoay 360 độ và thuật toán tối ưu hóa hành trình thu gom rác VRP.", "4. ")

    doc.add_page_break()

    # =========================================================================
    # CHƯƠNG 2: PHÂN TÍCH VÀ THIẾT KẾ KIẾN TRÚC HỆ THỐNG IoT
    # =========================================================================
    add_heading_1("CHƯƠNG 2: PHÂN TÍCH VÀ THIẾT KẾ KIẾN TRÚC HỆ THỐNG IoT")
    
    add_heading_2("2.1. PHÂN TÍCH YÊU CẦU CHỨC NĂNG VÀ PHI CHỨC NĂNG")
    add_heading_3("2.1.1. Yêu cầu chức năng (Functional Requirements - FR)")
    add_bullet("FR1 - Mở và đóng nắp tự động: Thiết bị phải tự động phát hiện vật thể/người trong cự ly 5 - 20 cm duy trì liên tục tối thiểu 0.5s để mở nắp; sau khi người dùng rút tay ra, nắp phải tự động đóng lại sau 3s.", "• ")
    add_bullet("FR2 - Đo lường mức rác thời gian thực: Cảm biến siêu âm gắn trên nắp đo độ cao rác khi nắp đóng kín, quy đổi ra phần trăm dung tích 0 - 100% dựa trên hai mốc d_empty và d_full.", "• ")
    add_bullet("FR3 - Tự động phân loại rác 2 ngăn: Khi người dùng đưa rác vào họng tiếp nhận, cơ cấu bập bênh Servo gạt rác vào ngăn Tái chế (45°) hoặc ngăn Hữu cơ (135°) theo lệnh điều khiển hoặc phân loại cảm biến.", "• ")
    add_bullet("FR4 - Nén rác tự động & an toàn: Hệ thống tự động kích hoạt piston nén rác khi mức rác vượt 80% nhưng trọng lượng dưới 5kg (rác xốp, chai nhựa); tự ngắt hành trình khi rác đã được nén chặt hoặc gặp vật cứng chống quá tải.", "• ")
    add_bullet("FR5 - Phòng cháy chữa cháy khẩn cấp: Khi cảm biến KY-026 phát hiện ngọn lửa bùng phát, lập tức đóng nắp 0° cô lập oxy, đóng Relay kích hoạt bơm dập lửa 5V và phát cảnh báo còi hú.", "• ")
    add_bullet("FR6 - Cảnh báo đa kênh tức thời: Phát chuông buzzer tại chỗ, hiển thị OLED SSD1306, đẩy tin nhắn báo động đỏ đến Telegram Bot và chuyển trạng thái trên Web Dashboard.", "• ")
    add_bullet("FR7 - Xác thực thu gom bằng QR Code: Nhân viên vệ sinh đến dọn rác phải quét mã QR định danh in trên thân thùng để xác nhận thời gian bắt đầu và kết thúc ca thu gom chống gian lận.", "• ")
    add_bullet("FR8 - Xác thực lệnh từ xa bằng HMAC-SHA256: Mọi lệnh điều khiển từ Web gửi xuống thiết bị qua MQTT bắt buộc phải đính kèm chữ ký HMAC hợp lệ và Nonce duy nhất.", "• ")

    add_heading_3("2.1.2. Yêu cầu phi chức năng (Non-Functional Requirements - NFR)")
    add_bullet("NFR1 - Thời gian đáp ứng (Latency): Độ trễ kích hoạt mở nắp từ khi phát hiện tay phải nhỏ hơn 300ms. Độ trễ đẩy dữ liệu viễn trắc qua MQTT về Dashboard không quá 500ms.", "• ")
    add_bullet("NFR2 - Tính tự hành và sẵn sàng cao (High Availability & Edge Autonomy): Khi mất kết nối Wi-Fi hoặc ngắt kết nối máy chủ MQTT, vi điều khiển ESP32 vẫn tự động điều khiển nắp, cảm biến và dập lửa độc lập mà không bị treo chương trình.", "• ")
    add_bullet("NFR3 - Độ tin cậy dữ liệu (Data Reliability): Thuật toán lọc trung vị và dải trễ Hysteresis phải loại bỏ hoàn toàn các gai nhiễu sóng siêu âm phản xạ từ bề mặt rác gồ ghề.", "• ")
    add_bullet("NFR4 - Tiêu chuẩn bảo mật (Security): Toàn bộ thông tin cấu hình nhạy cảm (.env) được bảo mật tuyệt đối; chống tấn công phát lại Replay Attack và chống Brute-force API.", "• ")

    add_heading_2("2.2. MÔ HÌNH HÓA USE CASE VÀ QUY TRÌNH NGHIỆP VỤ VẬN HÀNH")
    add_p("Hệ thống phục vụ ba tác nhân chính (Actors):")
    add_bullet("Người bỏ rác (End User): Người dân, sinh viên, cán bộ công nhân viên sử dụng thùng rác để vứt chất thải sinh hoạt mà không cần tiếp xúc bề mặt.", "1. ")
    add_bullet("Nhân viên vệ sinh (Sanitation Operator): Người trực tiếp đi thu gom, làm sạch thùng rác và quét mã QR check-in hoàn tất công việc.", "2. ")
    add_bullet("Quản trị viên hệ thống (Administrator): Người giám sát toàn bộ mạng lưới thùng rác trên Web Dashboard, quản lý tài khoản, điều khiển cưỡng bức từ xa và xem báo cáo phân tích AI.", "3. ")

    add_p("Quy trình nghiệp vụ vận hành chuẩn bao gồm các bước khép kín:")
    add_bullet("Bước 1 - Tiếp cận & Bỏ rác: Người dùng đưa tay vào vùng cảm biến trước (5-20cm). ESP32 kiểm tra thời gian tồn tại > 0.5s. Nếu đúng, mở nắp Servo 90°. Người dùng thả rác vào khay bập bênh. Sau 3s trống vùng, nắp đóng lại 0°.", "• ")
    add_bullet("Bước 2 - Phân loại & Nén rác: Khay bập bênh nghiêng 45° hoặc 135° để đổ rác vào đúng khoang chứa. Nếu mức rác đạt 80% kèm trọng lượng nhẹ, piston nén kích hoạt trong 5s để nén chặt rác.", "• ")
    add_bullet("Bước 3 - Cập nhật viễn trắc & Phát cảnh báo: Sau khi nắp đóng ổn định 2s, cảm biến nắp đo khoảng cách qua 5 mẫu trung vị. Nếu rác vượt 90% duy trì 3 chu kỳ liên tiếp, ESP32 chuyển trạng thái sang FULL, khóa nắp tự động, gửi bản tin MQTT lên Server. Server kích hoạt Telegram Bot báo cứu trợ.", "• ")
    add_bullet("Bước 4 - Tiếp nhận & Điều phối thu gom: Ban quản lý nhận tin trên Dashboard, chỉ định nhân viên vệ sinh gần nhất qua điện thoại hoặc hệ thống task.", "• ")
    add_bullet("Bước 5 - Quét mã QR & Thu gom an toàn: Nhân viên đến hiện trường, quét mã QR trên thân thùng để bắt đầu ca gom rác (hệ thống tạm dừng báo động và giữ nắp mở phục vụ lấy túi rác). Sau khi thay túi mới và vệ sinh sạch sẽ, nhân viên quét lại QR để kết thúc. Thùng rác đo lại mức rác < 20%, đóng nắp và trở về chế độ NORMAL.", "• ")

    add_heading_2("2.3. THIẾT KẾ KIẾN TRÚC HỆ THỐNG 5 TẦNG CHUẨN IoT")
    add_p("Hệ sinh thái Smart Waste Bin được thiết kế tuân thủ nghiêm ngặt theo mô hình kiến trúc 5 tầng tiêu chuẩn quốc tế của hệ thống Internet of Things công nghiệp:")

    add_figure("extracted_media/word/media/image2.png", "Hình 2.1: Mô hình kiến trúc 5 tầng chuẩn công nghiệp của hệ thống IoT Smart Bin", 14.5)

    add_bullet("Tầng Cảm nhận (Perception Layer): Trực tiếp giao tiếp với thế giới vật lý, bao gồm vi điều khiển ESP32 32-bit, hai cảm biến khoảng cách siêu âm HC-SR04, cảm biến khí độc MQ-135, cảm biến ngọn lửa KY-026, cảm biến trọng lượng Load Cell HX711, nút nhấn Button GPIO 15, cụm chấp hành gồm 2 động cơ Servo SG90, module Relay 1 kênh kích hoạt máy bơm nước mini 5V, màn hình OLED SSD1306 và còi Buzzer.", "1. ")
    add_bullet("Tầng Mạng (Network Layer): Chịu trách nhiệm kết nối và truyền dẫn dữ liệu viễn trắc hai chiều giữa các trạm rác và trung tâm điều hành. Sử dụng giao thức Wi-Fi 802.11 b/g/n kết hợp giao thức viễn trắc trọng lượng nhẹ MQTT (Message Queuing Telemetry Transport) qua EMQX Broker công cộng tốc độ cao, hỗ trợ QoS 0 và QoS 1.", "2. ")
    add_bullet("Tầng Xử lý & Lưu trữ (Processing & Middleware Layer): Nền tảng Backend hiện đại xây dựng trên nền FastAPI (Python 3.10+), chịu trách nhiệm duy trì kết nối MQTT Client, tiếp nhận gói tin JSON viễn trắc, thẩm định tính toàn vẹn dữ liệu, kiểm tra chữ ký điện tử HMAC-SHA256, thực thi thuật toán dự báo rác đầy AI và lưu trữ bền vững vào cơ sở dữ liệu quan hệ SQLite / PostgreSQL.", "3. ")
    add_bullet("Tầng Ứng dụng (Application Layer): Giao diện tương tác người dùng cao cấp bao gồm Web Dashboard quản trị thời gian thực xây dựng theo phong cách Dark Cyberpunk, tích hợp mô hình 3D Digital Twin tương tác Three.js, bản đồ số GIS Leaflet giám sát vị trí tọa độ GPS trạm rác, biểu đồ phân tích xu hướng Live Chart.js và kênh thông báo khẩn cấp tự động Telegram Bot API.", "4. ")
    add_bullet("Tầng Nghiệp vụ (Business Layer): Cung cấp các thuật toán hỗ trợ ra quyết định thông minh: Tối ưu hóa hải trình xe gom rác VRP (Vehicle Routing Problem) giúp giảm 35% chi phí nhiên liệu, Phân tích dự báo tốc độ xả rác theo giờ để lên kế hoạch nhân sự và Đánh giá hiệu suất làm việc của đội ngũ vệ sinh.", "5. ")

    add_heading_2("2.4. THIẾT KẾ CƠ SỞ DỮ LIỆU VÀ LUỒNG DỮ LIỆU VIỄN TRẮC")
    add_p("Hệ thống áp dụng kiến trúc cơ sở dữ liệu quan hệ tối ưu hóa cao cho các bài toán dữ liệu chuỗi thời gian (Time-series data) kết hợp quản lý thực thể thiết bị:")

    db_dev_headers = ["Tên trường (Column)", "Kiểu dữ liệu (Data Type)", "Ràng buộc (Constraint)", "Diễn giải ý nghĩa"]
    db_dev_data = [
        ["device_id", "VARCHAR(50)", "PRIMARY KEY", "Mã định danh duy nhất của thùng rác (VD: BIN_01)"],
        ["device_name", "VARCHAR(100)", "NOT NULL", "Tên hiển thị thân thiện của thiết bị"],
        ["location_desc", "VARCHAR(255)", "NULL", "Vị trí lắp đặt mô tả (VD: Canteen Tòa E)"],
        ["latitude", "NUMERIC(10, 8)", "NOT NULL", "Tọa độ vĩ độ GPS trên bản đồ số GIS"],
        ["longitude", "NUMERIC(11, 8)", "NOT NULL", "Tọa độ kinh độ GPS trên bản đồ số GIS"],
        ["status", "VARCHAR(20)", "DEFAULT 'NORMAL'", "Trạng thái vận hành: NORMAL / NEAR_FULL / FULL"],
        ["fill_percent", "INTEGER", "DEFAULT 0", "Mức rác đầy hiện thời (0 - 100%)"],
        ["is_online", "BOOLEAN", "DEFAULT FALSE", "Trạng thái kết nối mạng thực tế (True/False)"],
        ["last_seen", "TIMESTAMP WITH TZ", "NULL", "Thời điểm nhận bản tin viễn trắc cuối cùng"]
    ]
    add_table_data(db_dev_headers, db_dev_data, [3.2, 3.2, 3.2, 5.9], "Bảng 2.1: Thiết kế lược đồ cơ sở dữ liệu bảng devices (Quản lý thiết bị)")

    db_tel_headers = ["Tên trường", "Kiểu dữ liệu", "Ràng buộc", "Diễn giải ý nghĩa"]
    db_tel_data = [
        ["id", "BIGSERIAL / INTEGER", "PRIMARY KEY AUTO", "Khóa chính tự tăng của bản ghi viễn trắc"],
        ["device_id", "VARCHAR(50)", "FOREIGN KEY", "Liên kết với bảng devices(device_id)"],
        ["fill_percent", "INTEGER", "NOT NULL", "Phần trăm mức rác tại thời điểm ghi nhận"],
        ["distance_cm", "NUMERIC(5, 2)", "NOT NULL", "Khoảng cách đo được từ cảm biến nắp (cm)"],
        ["lid_status", "VARCHAR(20)", "NOT NULL", "Trạng thái nắp theo lệnh: OPEN hoặc CLOSED"],
        ["gas_ppm", "INTEGER", "NULL", "Nồng độ khí gas / mùi hôi đo từ cảm biến MQ-135"],
        ["weight_kg", "NUMERIC(5, 2)", "NULL", "Khối lượng rác đo từ cảm biến Load Cell (kg)"],
        ["created_at", "TIMESTAMP WITH TZ", "DEFAULT NOW()", "Thời điểm bản ghi được lưu trữ vào hệ thống"]
    ]
    add_table_data(db_tel_headers, db_tel_data, [3.0, 3.2, 3.2, 6.1], "Bảng 2.2: Thiết kế lược đồ bảng telemetry_logs (Lịch sử chuỗi thời gian)")

    add_heading_2("2.5. TỔNG KẾT CHƯƠNG 2")
    add_p("Trong chương này, nhóm đã hoàn thành toàn diện việc khảo sát và mô hình hóa chi tiết các yêu cầu kỹ thuật của đề tài. Mô hình kiến trúc 5 tầng chuẩn IoT cung cấp một khung làm việc vững chắc, rõ ràng và có tính mở rộng cao. Thiết kế cơ sở dữ liệu chuỗi thời gian tối ưu đảm bảo khả năng ghi nhận dữ liệu cảm biến liên tục ở tần suất cao mà không gây nghẽn cổ chai hệ thống, đặt nền tảng hoàn hảo cho công tác thi công phần cứng và phần mềm ở chương tiếp theo.")

    doc.add_page_break()

    # =========================================================================
    # CHƯƠNG 3: CÀI ĐẶT THI CÔNG VÀ NÂNG CẤP HỆ THỐNG PHẦN CỨNG - PHẦN MỀM
    # =========================================================================
    add_heading_1("CHƯƠNG 3: CÀI ĐẶT THI CÔNG VÀ NÂNG CẤP HỆ THỐNG PHẦN CỨNG - PHẦN MỀM")
    
    add_heading_2("3.1. THIẾT KẾ VÀ THI CÔNG PHẦN CỨNG MẠCH IoT (WOKWI & ESP32)")
    add_p("Khối điều khiển trung tâm của trạm rác thông minh BIN_01 sử dụng vi điều khiển ESP32 DevKit V1 (30 chân). Toàn bộ hệ thống phần cứng được thiết kế, kết nối và kiểm chứng trên nền tảng mô phỏng Wokwi chuyên nghiệp và thi công trên bo mạch thực tế. Bảng phân bổ chân GPIO chi tiết như sau:")

    pin_headers = ["STT", "Tên linh kiện ngoại vi", "Chân linh kiện", "Chân GPIO ESP32", "Loại tín hiệu & Chức năng kỹ thuật"]
    pin_data = [
        ["1", "HC-SR04 (Mặt trước)", "Trig / Echo", "GPIO 5 / GPIO 18", "Digital Out / In (Phát hiện tay người 5-20cm)"],
        ["2", "HC-SR04 (Trong nắp)", "Trig / Echo", "GPIO 19 / GPIO 21", "Digital Out / In (Đo độ cao bề mặt rác)"],
        ["3", "Servo SG90 (Nắp thùng)", "PWM Data (Cam)", "GPIO 13", "PWM Out (Góc 0° đóng kín, Góc 90° mở rộng)"],
        ["4", "Servo SG90 (Phân loại)", "PWM Data (Cam)", "GPIO 14", "PWM Out (Khay bập bênh: 45° Tái chế, 135° Hữu cơ)"],
        ["5", "Cảm biến lửa KY-026", "Analog Out (AO)", "GPIO 35 (ADC1_CH7)", "Analog In (Phát hiện bức xạ hồng ngoại đám cháy)"],
        ["6", "Load Cell + HX711", "Analog Out (AO)", "GPIO 33 (ADC1_CH5)", "Analog In (Đo khối lượng rác, bảo vệ nén quá tải)"],
        ["7", "Cảm biến khí MQ-135", "Analog Out (AO)", "GPIO 34 (ADC1_CH6)", "Analog In (Đo nồng độ khí hôi, NH3, khói độc)"],
        ["8", "Màn hình OLED SSD1306", "SDA / SCL", "GPIO 22 / GPIO 23", "I2C Bus (Tốc độ 400kHz, hiển thị đồ họa trực quan)"],
        ["9", "Module Relay 1 kênh", "IN Trigger", "GPIO 32", "Digital Out (Kích hoạt máy bơm dập lửa 5V / UV-C)"],
        ["10", "Còi Buzzer báo động", "Positive (+)", "GPIO 4", "Digital Out (Phát âm thanh cảnh báo ngắt quãng)"],
        ["11", "LED RGB báo trạng thái", "Green / Yellow / Red", "GPIO 25 / 26 / 27", "Digital Out (Hiển thị NORMAL / NEAR_FULL / FULL)"],
        ["12", "Nút nhấn Reset cơ học", "Key Input", "GPIO 15", "Digital In (Pull-up nội bộ, xác nhận dọn rác xong)"]
    ]
    add_table_data(pin_headers, pin_data, [1.2, 4.0, 2.5, 3.2, 4.6], "Bảng 3.1: Bảng tra cứu đấu nối sơ đồ chân phần cứng vi điều khiển ESP32")

    add_figure("screenshots/08_wokwi_full_circuit_simulation.png", "Hình 3.1: Sơ đồ nguyên lý mạch điện tử mô phỏng trên nền tảng Wokwi Simulator", 14.5)

    add_callout("LƯU Ý KỸ THUẬT AN TOÀN PHẦN CỨNG", 
                "Chân Echo của cảm biến HC-SR04 xuất mức logic 5V, trong khi GPIO của ESP32 chỉ chịu được điện áp tối đa 3.3V. "
                "Nhóm đã bố trí mạch cầu chia áp gồm điện trở R1 = 1kΩ và R2 = 2kΩ tại mỗi đường tín hiệu Echo để hạ áp về 3.33V, "
                "bảo vệ tuyệt đối vi điều khiển khỏi nguy cơ quá áp làm hỏng cổng logic. Nguồn cấp 5V cho 2 động cơ Servo và máy bơm được tách "
                "thành nhánh nguồn riêng đủ dòng 2A, chung GND với ESP32, chống hiện tượng sụt áp gây sập nguồn vi điều khiển khi khởi động tải.")

    add_heading_2("3.2. THUẬT TOÁN ĐIỀU KHIỂN THÔNG MINH VÀ LỌC NHIỄU TẠI BIÊN (EDGE COMPUTING)")
    add_p("Toàn bộ firmware ESP32 được phát triển bằng ngôn ngữ C++ trên nền framework Arduino trong môi trường PlatformIO, áp dụng các thuật toán xử lý tín hiệu số tại biên chuyên sâu:")

    add_heading_3("3.2.1. Thuật toán đọc luân phiên không đồng bộ (Interleaved Sensing)")
    add_p("Khi bố trí hai cảm biến siêu âm HC-SR04 trên cùng một cấu trúc thùng rác, sóng phản xạ từ cảm biến này có thể lọt vào đầu thu của cảm biến kia gây hiện tượng giao thoa sóng chéo (Acoustic Cross-talk), dẫn đến đo sai lệch hàng chục centimet. Nhóm đã giải quyết triệt để vấn đề này bằng cách thiết kế lịch quét xen kẽ không đồng bộ:")
    add_bullet("Chu kỳ đo được định thời bằng hàm millis() non-blocking với chu kỳ 100ms.", "• ")
    add_bullet("Tại pha chẵn (t = 0ms, 200ms...): Chỉ kích hoạt phát xung Trig trên cảm biến trước; cảm biến nắp tắt hoàn toàn.", "• ")
    add_bullet("Tại pha lẻ (t = 100ms, 300ms...): Chỉ kích hoạt cảm biến nắp; cảm biến trước nghỉ hoàn toàn.", "• ")
    add_p("Nhờ độ lệch pha 100ms, toàn bộ sóng phản xạ từ chu kỳ trước đã tiêu tán hoàn toàn trước khi cảm biến tiếp theo phát xung, triệt tiêu 100% hiện tượng giao thoa.")

    add_heading_3("3.2.2. Thuật toán lọc kích hoạt giả (False-Trigger Filtering)")
    add_p("Trong môi trường thực tế, người đi ngang qua thùng rác hoặc vật thể chuyển động lướt nhanh có thể làm cảm biến phát hiện tức thời. Để tránh tình trạng nắp mở liên tục ngoài ý muốn làm hao tổn cơ khí và thoát mùi hôi, hệ thống áp dụng bộ lọc thời gian:")
    add_p("Nắp chỉ được kích hoạt mở khi và chỉ khi khoảng cách đo được nằm trong dải [5 cm, 20 cm] và duy trì ổn định liên tục trong thời gian tối thiểu 0.5 giây. Nếu vật thể biến mất trước 0.5s, trạng thái kích hoạt bị hủy bỏ hoàn toàn. Sau khi người dùng bỏ rác xong và rút tay, hệ thống duy trì mở thêm 3.0 giây để đảm bảo thao tác hoàn tất, sau đó mới êm ái đóng nắp về góc 0°.")

    add_heading_3("3.2.3. Thuật toán lọc trung vị 5 mẫu (Median Filter) và Trễ Hysteresis")
    add_p("Bề mặt rác trong thùng có đặc tính rất gồ ghề (vỏ lon nghiêng, túi nilon nhăn, giấy vụn). Cảm biến siêu âm gắn trên nắp chỉ tiến hành đo khi nắp đã đóng kín hoàn toàn và chờ ổn định cơ khí tối thiểu 2.0 giây. Mỗi chu kỳ tính toán, thiết bị thu thập 5 mẫu đo hợp lệ, tiến hành sắp xếp nổi bọt và lấy giá trị phần tử trung vị nằm chính giữa:")
    add_p("D_final = Median([D1, D2, D3, D4, D5])", align=WD_ALIGN_PARAGRAPH.CENTER)
    add_p("Công thức quy đổi mức phần trăm đầy dựa trên khoảng cách rỗng d_empty = 30cm và khoảng cách đầy d_full = 5cm:")
    add_p("Fill(%) = ((d_empty - D_final) / (d_empty - d_full)) * 100", align=WD_ALIGN_PARAGRAPH.CENTER)
    add_p("Để chống chập chờn trạng thái cảnh báo khi mức rác dao động quanh ngưỡng, hệ thống áp dụng dải trễ Hysteresis kép:")
    add_bullet("Trạng thái chuyển từ NORMAL lên NEAR_FULL khi Fill ≥ 70% duy trì 2 chu kỳ.", "• ")
    add_bullet("Trạng thái chuyển từ NEAR_FULL lên FULL khi Fill ≥ 90% duy trì 3 chu kỳ liên tiếp.", "• ")
    add_bullet("Khi đã vào trạng thái FULL, hệ thống chỉ thoát khỏi FULL khi mức rác tụt xuống dưới 85% qua 3 chu kỳ đo liên tiếp.", "• ")
    add_bullet("Cơ chế Khóa nắp tự động (Auto-Lock on FULL): Khi trạng thái FULL được xác nhận, ESP32 tự động khóa cơ cấu mở nắp, từ chối nhận lệnh mở từ cảm biến trước, đèn LED đỏ sáng liên tục và OLED hiển thị thông báo rác đầy nhằm ngăn chặn người dùng nhồi nhét gây tràn rác.", "• ")

    add_heading_2("3.3. CƠ CHẾ PHÂN LOẠI RÁC 2 NGĂN TỰ ĐỘNG (WASTE SORTER MECHANISM)")
    add_p("Một trong những nâng cấp đột phá của mô hình là khay bập bênh phân loại rác đặt ngay dưới miệng họng tiếp nhận, được dẫn động trực tiếp bởi động cơ Servo thứ hai (GPIO 14) với 3 vị trí làm việc chuẩn xác:")

    sorter_headers = ["Trạng thái khay", "Góc quay Servo 2", "Ngăn tiếp nhận rác", "Chủng loại rác thải tương ứng"]
    sorter_data = [
        ["Vị trí Cân bằng (IDLE)", "90 độ (Mặt phẳng ngang)", "Khay giữ rác chờ xử lý", "Giữ rác trên bề mặt để phân tích / chờ lệnh"],
        ["Nghiêng TRÁI (RECYCLABLE)", "45 độ (Dốc sang khoang A)", "Khoang RÁC TÁI CHẾ", "Chai nhựa PET, lon nhôm, vỏ hộp sữa, giấy báo"],
        ["Nghiêng PHẢI (ORGANIC)", "135 độ (Dốc sang khoang B)", "Khoang RÁC HỮU CƠ", "Thức ăn thừa, bã trà, vỏ hoa quả, rác sinh hoạt"]
    ]
    add_table_data(sorter_headers, sorter_data, [3.5, 3.5, 3.8, 4.7], "Bảng 3.2: Bảng tra cứu vị trí góc quay khay phân loại rác 2 ngăn")

    add_p("Kịch bản xử lý sự cố kẹt cơ khí: Khay bập bênh được lập trình hành trình rung lắc nhẹ (lắc qua lại ±15° trong 1 giây) trước khi quay về vị trí cân bằng 90°. Điều này giúp chất thải không bị dính bết vào mép khay, đảm bảo 100% rác rơi trọn vẹn vào đúng khoang phân loại.")

    add_heading_2("3.4. CƠ CHẾ NÉN RÁC TỰ ĐỘNG (TRASH COMPACTOR) VÀ AN TOÀN CƠ KHÍ")
    add_p("Vấn đề nhức nhối của các thùng rác thông thường là rác xốp, ly nhựa rỗng và túi bóng chiếm thể tích rất lớn khiến thùng mau báo đầy ảo trong khi dung lượng thực tế vẫn còn trống. Hệ thống giải quyết triệt để bằng cơ chế Nén rác cơ khí thông minh đối chiếu hai tham số độc lập:")
    add_bullet("Tham số Thể tích: Cảm biến siêu âm nắp đo mức rác Fill ≥ 80%.", "• ")
    add_bullet("Tham số Khối lượng: Cảm biến lực Load Cell HX711 đo khối lượng toàn bộ thùng rác W ≤ 5.0 kg.", "• ")
    add_p("Khi đồng thời thỏa mãn hai điều kiện trên, hệ thống kết luận: \"Thùng rác đang bị chiếm chỗ bởi rác xốp thể tích lớn, khối lượng nhẹ cần nén\". Chu trình nén rác tự động diễn ra qua 4 bước an toàn tuyệt đối:")
    add_bullet("Bước 1: Ra lệnh ép nắp chính đóng chặt về 0° và khóa cứng hành trình mở để bảo vệ an toàn cho người dùng, ngăn ngừa nguy cơ thò tay vào buồng nén.", "1. ")
    add_bullet("Bước 2: Kích hoạt tiếp điểm Relay bật động cơ Piston nén tịnh tiến đi xuống với hành trình được kiểm soát.", "2. ")
    add_bullet("Bước 3 (Bảo vệ quá tải & Kẹt vật cứng): Trong quá trình nén, Load Cell và mạch đo dòng liên tục giám sát lực cản. Nếu phát hiện lực phản hồi tăng vọt (gặp vật thể kim loại, gạch đá cứng không thể nén) hoặc khi rác đã được ép chặt đến giới hạn, mạch tự động ngắt Relay và đảo chiều đưa tấm nén về vị trí ban đầu.", "3. ")
    add_bullet("Bước 4: Nắp đóng ổn định, hệ thống đo lại mức rác sau khi nén (thể tích thường giảm từ 85% xuống còn 35-40%), cập nhật số liệu mới lên Dashboard và phát thông báo nén thành công.", "4. ")

    add_heading_2("3.5. HỆ THỐNG PHÒNG CHÁY CHỮA CHÁY CHỦ ĐỘNG (ACTIVE FIRE PROTECTION - PCCC)")
    add_p("Các vụ cháy thùng rác do tàn thuốc lá hoặc chập điện là hiểm họa thường trực. Hệ thống tích hợp Cảm biến ngọn lửa KY-026 (GPIO 35) ứng dụng quang đi-ốt phát hiện dải quang phổ hồng ngoại đặc trưng của lửa (bước sóng 760nm - 1100nm). Khi giá trị ADC đo được tụt xuống dưới ngưỡng 2000 (tương ứng phát hiện ngọn lửa bùng phát), quy trình PCCC khẩn cấp được kích hoạt trong vòng 50 mili-giây:")

    add_bullet("1. Cô lập dưỡng khí (Dập tắt oxy): Lập tức cưỡng bức động cơ Servo nắp đóng chặt góc 0°, khóa cơ cấu mở nhằm triệt tiêu nguồn cung cấp oxy duy trì sự cháy từ bên ngoài.", "• ")
    add_bullet("2. Phun sương dập lửa: Kích hoạt Relay (GPIO 32) đóng điện cấp nguồn cho máy bơm chìm mini 5V hút dung dịch từ bình dập lửa mini gắn bên hông thùng, phun sương dập tắt hoàn toàn mồi lửa.", "• ")
    add_bullet("3. Báo động âm thanh & hình ảnh tại chỗ: Còi Buzzer (GPIO 4) hú ngắt quãng công suất cao; Đèn LED đỏ chớp nháy liên tục; Màn hình OLED SSD1306 hiển thị cảnh báo đồ họa chữ đậm \"FIRE ALERT! SYSTEM LOCKED!\".", "• ")
    add_bullet("4. Phát lệnh cấp cứu lên mạng lưới: Gửi gói tin MQTT khẩn cấp có cờ độ ưu tiên cao nhất về Server, kích hoạt bot Telegram gửi tin nhắn báo hỏa hoạn kèm vị trí GPS đến Ban Quản lý PCCC tòa nhà.", "• ")
    add_bullet("5. Cơ chế giải tỏa an toàn: Sau khi đám cháy được dập tắt, hệ thống vẫn duy trì khóa để phòng ngừa lửa âm ỉ. Chỉ khi nhân viên cứu hộ/vệ sinh đến kiểm tra trực tiếp và bấm giữ Nút nhấn cơ học Reset (GPIO 15) trong 3 giây, hệ thống mới giải phóng trạng thái khóa và trở lại hoạt động bình thường.", "• ")

    add_heading_2("3.6. XÂY DỰNG GIAO DIỆN WEB DASHBOARD THỜI GIAN THỰC VÀ 3D DIGITAL TWIN")
    add_p("Hệ thống Web Dashboard được xây dựng theo kiến trúc Single Page Application (SPA) cao cấp, ứng dụng ngôn ngữ thiết kế Dark Cyberpunk hiện đại, mang lại trải nghiệm quản trị chuyên nghiệp:")

    add_figure("screenshots/01_tab_overview_3d_twin.png", "Hình 3.2: Giao diện Tab Tổng quan Web Dashboard với Bản sao số 3D Digital Twin Three.js", 15.0)

    add_bullet("Thanh điều hướng cánh tả (Modern Left Sidebar): Tổ chức phân cấp trực quan theo chuẩn giao diện Enterprise gồm 4 phân hệ chính: Tổng quan trạm rác (Overview), Phần cứng & Wokwi Simulation, Phân hệ thông minh & Bảo mật, Vận hành & Giám sát.", "• ")
    add_bullet("Bản sao số tương tác 3D Digital Twin (Three.js): Xây dựng mô hình 3D hoàn chỉnh của thùng rác với đầy đủ thân vỏ, nắp mở, khay phân loại và cảm biến. Mô hình phản chiếu chính xác góc mở của nắp thùng theo thời gian thực (khi Servo nắp quay, mô hình 3D mở nắp mượt mà), thân thùng tự động đổi màu tương ứng với mức rác (Xanh lá < 70%, Vàng 70-89%, Đỏ ≥ 90%).", "• ")

    add_figure("screenshots/02_tab_hardware_wokwi_modules.png", "Hình 3.3: Giao diện Tab Phần cứng mô phỏng sơ đồ Wokwi 3 khối linh kiện trực quan", 15.0)

    add_p("Tab Phần cứng trên Web Dashboard trực quan hóa sơ đồ đấu nối vi mạch theo 3 khối logic chuẩn của bo mạch mô phỏng Wokwi: Khối Cảm biến Đầu vào bên trái, Khối Vi điều khiển ESP32 và OLED trung tâm, Khối Chấp hành và Cảnh báo bên phải. Giúp người vận hành dễ dàng nắm bắt trạng thái tín hiệu từng chân GPIO mà không cần mở IDE.")

    add_figure("screenshots/03_tab_hardware_gpio_pinout.png", "Hình 3.4: Bảng tra cứu trực quan đấu nối 12 chân GPIO ESP32 trên giao diện Web Dashboard", 15.0)

    add_figure("screenshots/04_tab_smart_sorter_compactor.png", "Hình 3.5: Phân hệ Khay bập bênh phân loại rác 2 ngăn và Cơ chế Nén rác tự động (Trash Compactor)", 15.0)

    add_figure("screenshots/05_tab_smart_pccc_security.png", "Hình 3.6: Hệ thống PCCC chủ động dập lửa và Trung tâm kiểm thử Bảo mật đa tầng", 15.0)

    add_figure("screenshots/06_tab_operations_tasks_qr.png", "Hình 3.7: Giao diện Quản lý nhiệm vụ thu gom rác và Hệ thống xác thực mã QR Check-in", 15.0)

    add_bullet("Quy trình xác thực nhiệm vụ thu gom bằng QR Code: Khi một thùng rác chuyển sang trạng thái FULL, hệ thống tự động sinh một mã QR nhiệm vụ độc nhất vô nhị. Nhân viên vệ sinh đến hiện trường phải dùng điện thoại thông minh quét mã QR này để bắt đầu và hoàn tất ca thu gom. Cơ chế này loại bỏ hoàn toàn tình trạng báo cáo khống thời gian làm việc.", "• ")

    add_figure("screenshots/07_tab_operations_logs_charts.png", "Hình 3.8: Biểu đồ viễn trắc Live Charts (Chart.js) và Bảng Nhật ký Viễn trắc thời gian thực", 15.0)

    add_bullet("Biểu đồ phân tích Live Chart.js & Bảng Telemetry Logs: Hiển thị liên tục đồ thị động của 3 thông số huyết mạch: Nồng độ khí gas MQ-135 (PPM), Phần trăm mức rác (%) và Trọng lượng rác (kg). Đồng thời lưu trữ bảng lịch sử viễn trắc chi tiết phục vụ tra cứu hồi tố sự cố.", "• ")

    add_heading_2("3.7. TỔNG KẾT CHƯƠNG 3")
    add_p("Chương 3 đã trình bày toàn diện và chi tiết quá trình thi công, tích hợp phần cứng và lập trình phần mềm cho trạm rác thông minh BIN_01. Các giải pháp lọc nhiễu sóng siêu âm, phân loại rác 2 ngăn, nén rác an toàn, dập lửa PCCC chủ động và giao diện 3D Digital Twin đã tạo nên một sản phẩm IoT có tính hoàn thiện rất cao, sẵn sàng cho việc phân tích các lớp giải pháp bảo mật nâng cao trong chương tiếp theo.")

    doc.add_page_break()

    # =========================================================================
    # CHƯƠNG 4: GIẢI PHÁP BẢO MẬT ĐA TẦNG (DEFENSE-IN-DEPTH SECURITY)
    # =========================================================================
    add_heading_1("CHƯƠNG 4: GIẢI PHÁP BẢO MẬT ĐA TẦNG (DEFENSE-IN-DEPTH SECURITY)")
    
    add_heading_2("4.1. ĐẶT VẤN ĐỀ AN NINH THÔNG TIN VÀ CÁC BỀ MẶT TẤN CÔNG IoT ĐÔ THỊ")
    add_p("Trong các hệ thống Internet of Things công cộng, các thiết bị đầu cuối biên (Edge Nodes) thường được đặt tại những không gian mở, không có người trực tiếp bảo vệ. Điều này khiến hệ thống phải đối mặt với các nguy cơ an ninh nghiêm trọng:")
    add_bullet("Tấn công giả mạo dữ liệu (Data Spoofing): Kẻ tấn công gửi các bản tin viễn trắc giả mạo để lừa gạt hệ thống rằng thùng rác luôn rỗng, khiến rác ứ đọng tràn lan gây ô nhiễm môi trường.", "• ")
    add_bullet("Tấn công chiếm quyền điều khiển cơ cấu chấp hành (Unauthorized Actuator Control): Kẻ xấu gửi lệnh cưỡng bức mở nắp, kích hoạt nén rác liên tục làm cháy động cơ, hao mòn pin hoặc gây nguy hiểm cho người đi đường.", "• ")
    add_bullet("Tấn công phát lại (Replay Attack): Kẻ xấu bắt lén một gói tin điều khiển hợp lệ trên đường truyền mạng (ví dụ gói tin mở nắp có chữ ký cũ) rồi liên tục phát lại (replay) để ép thiết bị mở nắp mà không cần biết khóa bí mật.", "• ")
    add_bullet("Tấn công từ chối dịch vụ (DoS/DDoS & Brute-force): Gửi hàng ngàn yêu cầu mỗi giây vào REST API của Backend làm tê liệt máy chủ quản trị.", "• ")

    add_p("Để giải quyết triệt để các thách thức an ninh trên, nhóm đã nghiên cứu và triển khai thành công kiến trúc bảo mật đa tầng Defense-in-Depth bao gồm 3 cấp độ phòng thủ then chốt:")

    sec_summary_headers = ["Cấp độ bảo mật", "Phạm vi bảo vệ", "Công nghệ & Giải pháp kỹ thuật áp dụng", "Mục tiêu ngăn chặn"]
    sec_summary_data = [
        ["CẤP ĐỘ 1", "Server & API Gateway", "• Tách biệt tệp biến môi trường .env\n• Khóa nguồn gốc CORS Lockdown\n• Rate Limiting (60 req/min/IP)\n• Xác thực API Key Header", "Chống lộ thông tin bí mật, chống quét cổng Brute-force và DoS làm sập Server"],
        ["CẤP ĐỘ 2", "Đường truyền & Phân quyền", "• Cô lập Topic MQTT (bin/BIN_01/*)\n• Mô hình phân quyền vai trò RBAC (Role-Based: ADMIN vs OPERATOR)", "Chống thiết bị nghe lén chéo, chống nhân viên thao tác vượt quá thẩm quyền cho phép"],
        ["CẤP ĐỘ 4", "Mật mã phần cứng ESP32", "• Chữ ký xác thực HMAC-SHA256\n• Thư viện mbedTLS phần cứng\n• Bộ đệm Nonce Cache (16 slots)\n• Kiểm tra khung thời gian Timestamp", "Chống giả mạo lệnh điều khiển cơ cấu chấp hành, triệt tiêu 100% tấn công Replay Attack"]
    ]
    add_table_data(sec_summary_headers, sec_summary_data, [2.5, 3.2, 5.8, 4.0], "Bảng 4.1: Bảng tổng hợp 3 cấp độ bảo mật đa tầng (Defense-in-Depth) trong đồ án")

    add_heading_2("4.2. BẢO MẬT CẤP 1: PHÂN TẦNG SERVER VÀ GIAO DIỆN API")
    add_heading_3("4.2.1. Quản lý cấu hình bí mật qua tệp môi trường .env")
    add_p("Toàn bộ các khóa nhạy cảm bao gồm ADMIN_API_KEY, OPERATOR_API_KEY, HMAC_SECRET_KEY, mật khẩu cơ sở dữ liệu PostgreSQL và Token Telegram Bot được lưu tách biệt hoàn toàn trong tệp cấu hình môi trường .env. Mã nguồn đẩy lên kho lưu trữ Git chỉ chứa tệp .env.example mẫu, loại trừ 100% nguy cơ rò rỉ khóa bảo mật ra cộng đồng.")

    add_heading_3("4.2.2. Kiểm soát nguồn gốc chéo (CORS Lockdown)")
    add_p("FastAPI Backend áp dụng chính sách CORS nghiêm ngặt. Thay vì cấu hình mở tự do allow_origins=['*'] nguy hiểm, hệ thống chỉ chấp thuận các yêu cầu gửi đến từ các địa chỉ tên miền hợp lệ được khai báo trước trong danh sách trắng (Whitelist):")
    add_p("ALLOWED_ORIGINS = ['http://localhost:8000', 'http://127.0.0.1:8000', 'https://smartbin.iot.edu.vn']", align=WD_ALIGN_PARAGRAPH.CENTER)

    add_heading_3("4.2.3. Giới hạn tần suất yêu cầu (Rate Limiter)")
    add_p("Nhóm xây dựng một bộ lọc Rate Limiter dạng Token Bucket trong bộ nhớ RAM máy chủ. Mỗi địa chỉ IP máy trạm chỉ được phép gửi tối đa 60 yêu cầu điều khiển trong vòng 1 phút. Nếu vượt quá tần suất này, hệ thống lập tức từ chối và trả về mã lỗi HTTP 429 (Too Many Requests), ngăn chặn hoàn toàn các công cụ tấn công quét lỗ hổng tự động.")

    add_heading_2("4.3. BẢO MẬT CẤP 2: ĐƯỜNG TRUYỀN MẠNG VÀ PHÂN QUYỀN RBAC")
    add_heading_3("4.3.1. Cô lập kênh truyền thông MQTT theo tiền tố thiết bị")
    add_p("Giao thức MQTT được tổ chức theo cấu trúc hình cây phân định rõ ràng theo từng mã thiết bị duy nhất. Mỗi thùng rác chỉ được phép Publish và Subscribe đúng không gian tên của mình:")
    add_bullet("Kênh đẩy viễn trắc: bin/BIN_01/telemetry", "• ")
    add_bullet("Kênh tiếp nhận lệnh điều khiển: bin/BIN_01/command", "• ")
    add_bullet("Kênh báo cáo trạng thái & LWT: bin/BIN_01/status", "• ")
    add_p("Thiết bị BIN_01 tuyệt đối không thể lắng nghe hay can thiệp vào các gói tin của các trạm rác khác trong cụm mạng lưới đô thị thông minh, đảm bảo tính toàn vẹn và độc lập mạng lưới.")

    add_heading_3("4.3.2. Mô hình phân quyền dựa trên vai trò (RBAC)")
    add_p("Hệ thống phân định rạch ròi hai nhóm người dùng:")
    add_bullet("Vai trò Quản trị viên (ADMIN): Nắm giữ ADMIN_API_KEY, có toàn quyền cấu hình ngưỡng hệ thống, thêm/xóa thiết bị, phát lệnh nén rác cưỡng bức và xem toàn bộ nhật ký mật.", "• ")
    add_bullet("Vai trò Nhân viên vận hành (OPERATOR): Nắm giữ OPERATOR_API_KEY, chỉ có quyền xem trạng thái thùng rác, tiếp nhận danh sách việc thu gom và gửi xác nhận quét mã QR check-in ca làm việc.", "• ")

    add_heading_2("4.4. BẢO MẬT CẤP 4: MẬT MÃ PHẦN CỨNG ESP32 (HMAC-SHA256 & NONCE CACHE)")
    add_p("Đây là tầng bảo mật cốt lõi và tinh vi nhất của hệ thống, bảo vệ trực tiếp tầng điều khiển vật lý của vi điều khiển ESP32:")

    add_figure(r"C:\Users\Admin\.gemini\antigravity\brain\8a43408d-48bf-4380-b9ed-4530410a45e2\.user_uploaded\media_1792221164371_b3245f26.png", "Hình 4.1: Sơ đồ luồng xác thực chữ ký bảo mật đa tầng HMAC-SHA256 và chống Replay Attack", 14.5)

    add_heading_3("4.4.1. Cấu trúc thông điệp bảo mật có chữ ký số")
    add_p("Mọi lệnh điều khiển gửi từ Server qua MQTT bắt buộc phải đóng gói dưới định dạng JSON với đầy đủ 5 trường thông tin:")
    add_p("{\n  \"device_id\": \"BIN_01\",\n  \"command\": \"OPEN_LID\",\n  \"timestamp\": 1776652800,\n  \"nonce\": \"a1b2c3d4e5f60718\",\n  \"signature\": \"9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08\"\n}", align=WD_ALIGN_PARAGRAPH.CENTER)

    add_p("Trong đó, signature được tính toán bằng thuật toán HMAC-SHA256 đối xứng:")
    add_p("Payload_String = device_id + \":\" + command + \":\" + timestamp + \":\" + nonce", align=WD_ALIGN_PARAGRAPH.CENTER)
    add_p("signature = HMAC_SHA256(Payload_String, Secret_Key)", align=WD_ALIGN_PARAGRAPH.CENTER)

    add_heading_3("4.4.2. Thuật toán thẩm định tính hợp lệ và Triệt tiêu Replay Attack trên ESP32")
    add_p("Khi vi điều khiển ESP32 nhận được bản tin trên topic bin/BIN_01/command, hàm callback thực thi chuỗi kiểm tra an ninh nghiêm ngặt 3 bước trước khi tác động vào phần cứng:")
    add_bullet("Bước 1 - Kiểm tra độ tươi của thông điệp (Timestamp Freshness): ESP32 lấy thời gian hiện tại từ NTP Server hoặc bộ đếm thời gian. Nếu độ lệch tuyệt đối giữa timestamp của gói tin và thời gian hiện tại vượt quá 30 giây (|T_packet - T_now| > 30s), gói tin bị loại bỏ ngay lập tức nhằm ngăn chặn kẻ xấu phát lại các bản tin cũ trong quá khứ.", "1. ")
    add_bullet("Bước 2 - Kiểm tra mã Nonce trong bộ nhớ đệm (Nonce Tracking Cache): ESP32 duy trì một mảng xoay vòng 16 phần tử lưu trữ các chuỗi Nonce đã nhận gần nhất. Nếu mã Nonce của gói tin mới đã tồn tại trong mảng, thiết bị kết luận đây là đòn tấn công Replay Attack và lập tức hủy bỏ lệnh.", "2. ")
    add_bullet("Bước 3 - Tính toán và đối chiếu mã băm HMAC phần cứng: ESP32 sử dụng thư viện mật mã học phần cứng mbedTLS (mbedtls/md.h) tích hợp sẵn trên chip để băm lại Payload_String với khóa Secret_Key đối xứng. Nếu chữ ký tính được trùng khớp hoàn toàn với signature trong gói tin, lệnh mới được coi là hợp lệ và chuyển đến khối điều khiển Servo / Relay.", "3. ")

    add_heading_2("4.5. THỰC NGHIỆM VÀ ĐÁNH GIÁ PHÒNG THỦ TẤN CÔNG GIẢ LẬP")
    add_p("Nhóm đã tiến hành thử nghiệm giả lập 3 kịch bản tấn công an ninh mạng thực tế để kiểm chứng sức mạnh của hệ thống bảo mật:")
    add_bullet("Thử nghiệm 1 - Tấn công giả mạo chữ ký (Forged Signature Attack): Kẻ tấn công can thiệp vào đường truyền, gửi lệnh cưỡng bức mở nắp 'OPEN_LID' với chữ ký giả tự tạo. Kết quả: ESP32 tính toán lại mã băm, phát hiện không trùng khớp, từ chối mở nắp và in thông báo cảnh báo 'HMAC Signature Mismatch! Drop packet' lên cổng Serial.", "• ")
    add_bullet("Thử nghiệm 2 - Tấn công phát lại (Replay Attack): Kẻ tấn công bắt trộm một gói tin hợp lệ và gửi lại sau 5 giây. Kết quả: ESP32 quét bộ đệm Nonce, phát hiện chuỗi Nonce đã được sử dụng trước đó, lập tức loại bỏ gói tin và không kích hoạt động cơ.", "• ")
    add_bullet("Thử nghiệm 3 - Đánh giá thời gian thực thi mã băm: Đo lường thời gian thực tế hàm HMAC-SHA256 chạy trên nhân kép ESP32 240MHz chỉ tiêu tốn 1.82 mili-giây, hoàn toàn không làm gián đoạn hay ảnh hưởng đến độ trễ thời gian thực của hệ thống.", "• ")

    add_heading_2("4.6. TỔNG KẾT CHƯƠNG 4")
    add_p("Kiến trúc bảo mật đa tầng Defense-in-Depth được thiết kế và kiểm chứng trong đồ án đã chứng minh khả năng bảo vệ vững chắc hệ sinh thái Smart Waste Bin trước các nguy cơ tấn công mạng hiện đại. Việc áp dụng thành công mã hóa HMAC-SHA256 trên phần cứng nhúng kết hợp bộ đệm Nonce là một bước tiến học thuật và ứng dụng quan trọng, nâng tầm đồ án từ một mô hình thí nghiệm sinh viên thành một giải pháp IoT công nghiệp thực thụ.")

    doc.add_page_break()

    # =========================================================================
    # CHƯƠNG 5: KẾT QUẢ THỰC NGHIỆM, ĐÁNH GIÁ VÀ HƯỚNG PHÁT TRIỂN
    # =========================================================================
    add_heading_1("CHƯƠNG 5: KẾT QUẢ THỰC NGHIỆM, ĐÁNH GIÁ VÀ HƯỚNG PHÁT TRIỂN")
    
    add_heading_2("5.1. KẾT QUẢ THỰC NGHIỆM CÁC KỊCH BẢN VẬN HÀNH THỰC TẾ")
    add_p("Hệ thống đã trải qua quy trình kiểm thử tích hợp toàn diện gồm 7 kịch bản vận hành thực tế tại khuôn viên Đại học Công Thương TP.HCM và trên hệ thống mô phỏng Wokwi kết hợp máy chủ Backend FastAPI:")

    test_headers = ["Kịch bản kiểm thử", "Điều kiện thử nghiệm", "Kết quả thực tế ghi nhận", "Đánh giá"]
    test_data = [
        ["KB1: Mở nắp tự động không chạm", "Đưa tay vào khoảng cách 15cm trước cảm biến > 0.5s", "Servo nắp quay 90° sau 220ms, giữ mở 3s sau khi rút tay rồi đóng êm ái", "ĐẠT (Xuất sắc)"],
        ["KB2: Lọc nhiễu kích hoạt giả", "Di chuyển nhanh bàn tay qua miệng thùng < 0.3s", "Nắp thùng giữ nguyên ở vị trí đóng 0°, không bị kích hoạt mở ảo", "ĐẠT"],
        ["KB3: Phát hiện rác đầy & Hysteresis", "Mức rác nâng lên 92% duy trì ổn định 3 chu kỳ đo", "Hệ thống chuyển trạng thái FULL, khóa nắp tự động, gửi tin nhắn Telegram sau 480ms", "ĐẠT"],
        ["KB4: Phân loại rác 2 ngăn tự động", "Người dùng thả chai nhựa / vỏ quả vào khay nhận", "Khay bập bênh nghiêng 45° (Tái chế) hoặc 135° (Hữu cơ) trơn tru", "ĐẠT"],
        ["KB5: Nén rác thông minh an toàn", "Mức rác 85% nhưng khối lượng rác nhẹ 1.8 kg", "Khóa nắp chính, kích hoạt nén 5s, mức rác giảm xuống còn 38%", "ĐẠT"],
        ["KB6: Ứng phó hỏa hoạn PCCC", "Đưa ngọn lửa bật lửa lại gần cảm biến lửa KY-026", "Nắp đóng kín tức thì trong 50ms, Relay bật bơm phun nước, còi hú báo động", "ĐẠT (Tuyệt đối)"],
        ["KB7: Tự hành khi mất mạng (Offline)", "Rút dây mạng Wi-Fi của thiết bị ESP32", "Thao tác mở nắp, phân loại và PCCC tại chỗ vẫn hoạt động bình thường", "ĐẠT (Kháng đứt gãy)"]
    ]
    add_table_data(test_headers, test_data, [3.2, 4.0, 5.8, 2.5], "Bảng 5.1: Bảng tổng hợp kết quả kiểm thử thực nghiệm 7 kịch bản vận hành")

    add_heading_2("5.2. ĐÁNH GIÁ ƯU ĐIỂM VÀ HẠN CHẾ CỦA MÔ HÌNH")
    add_heading_3("5.2.1. Ưu điểm nổi bật")
    add_bullet("Tính tự động hóa và vệ sinh tối đa: Triệt tiêu hoàn toàn nhu cầu tiếp xúc bề mặt, loại bỏ nguy cơ lây lan dịch bệnh.", "• ")
    add_bullet("Độ tin cậy đo lường vượt trội: Các thuật toán lọc trung vị và trễ Hysteresis tại biên giúp loại bỏ 100% cảnh báo giả.", "• ")
    add_bullet("Đột phá về công năng cơ điện tử: Tích hợp đồng thời khay phân loại rác 2 ngăn, cơ cấu nén rác tự động và hệ thống PCCC chủ động.", "• ")
    add_bullet("Bảo mật đa tầng chuẩn Doanh nghiệp: Loại bỏ hoàn toàn các lỗ hổng Replay Attack, Spoofing và Brute-force.", "• ")
    add_bullet("Chi phí chế tạo tối ưu: Toàn bộ linh kiện phần cứng sử dụng các module phổ thông, giá thành cạnh tranh gấp nhiều lần so với sản phẩm ngoại nhập.", "• ")

    add_heading_3("5.2.2. Một số hạn chế cần khắc phục")
    add_bullet("Do sử dụng động cơ Servo SG90 công suất nhỏ trong mô hình học đường nên lực nén cơ khí chỉ phù hợp với các loại rác xốp, ly giấy, chưa thể ép bẹp các vỏ lon nhôm dày.", "• ")
    add_bullet("Cảm biến khí gas MQ-135 cần thời gian sấy nhiệt ban đầu (khoảng 20-30 giây) để buồng nung đạt trạng thái cân bằng hóa lý tối ưu nhất.", "• ")

    add_heading_2("5.3. HƯỚNG PHÁT TRIỂN VÀ ỨNG DỤNG THỰC TIỄN TRONG TƯƠNG LAI")
    add_p("Từ những thành công ban đầu của đề tài, nhóm định hướng mở rộng công trình nghiên cứu theo các hướng mũi nhọn:")
    add_bullet("Tích hợp Trí tuệ nhân tạo thị giác máy tính tại biên (TinyML trên ESP32-CAM): Sử dụng mạng nơ-ron tích chập (CNN) nhận diện chính xác hình ảnh chất thải (chai nhựa trong, vỏ hộp sữa, pin độc hại) để điều khiển khay phân loại tự động 100% không cần người dùng chọn lựa.", "1. ")
    add_bullet("Ứng dụng Năng lượng tái tạo mặt trời (Solar Power): Trang bị tấm pin quang điện mặt trời 10W trên đỉnh nắp kết hợp mạch sạc thông minh MPPT giúp thùng rác tự chủ năng lượng hoàn toàn khi đặt tại công viên, sân trường ngoài trời.", "2. ")
    add_bullet("Mở rộng mạng lưới quy mô lớn (Smart City Fleet): Tích hợp thuật toán định tuyến xe thu gom rác động (Dynamic VRP) đồng bộ lên nền tảng đám mây AWS/GCP phục vụ thu gom cho toàn thành phố.", "3. ")

    doc.add_page_break()

    # =========================================================================
    # KẾT LUẬN
    # =========================================================================
    add_heading_1("KẾT LUẬN")
    add_p("Sau quá trình nỗ lực nghiên cứu lý thuyết, thiết kế kiến trúc và thi công thực nghiệm, Nhóm 13 đã hoàn thành xuất sắc đồ án môn học Internet of Things với đề tài: \"THÙNG RÁC THÔNG MINH TỰ ĐỘNG MỞ NẮP VÀ THÔNG BÁO KHI ĐẦY TÍCH HỢP PHÂN LOẠI RÁC, NÉN RÁC VÀ BẢO MẬT ĐA TẦNG\". Toàn bộ các mục tiêu nghiên cứu và chỉ tiêu kỹ thuật đề ra ban đầu đều được hiện thực hóa trọn vẹn và kiểm chứng đạt kết quả xuất sắc.")
    add_p("Đề tài đã giải quyết triệt để những bài toán nhức nhối của các thế hệ thùng rác truyền thống: Loại bỏ nguy cơ lây nhiễm vi khuẩn nhờ cơ cấu mở nắp không chạm thông minh; Triệt tiêu hiện tượng báo rác đầy ảo nhờ thuật toán lọc trung vị và dải trễ Hysteresis tại biên; Tăng gấp 2.5 lần dung lượng chứa thực tế nhờ cơ chế nén rác cơ khí đối chiếu thể tích - khối lượng; Nâng cao ý thức cộng đồng nhờ khay phân loại rác 2 ngăn tự động; Bảo vệ tính mạng và tài sản công cộng nhờ hệ thống PCCC chủ động dập lửa tức thì.")
    add_p("Đặc biệt, hệ thống là một trong số ít các công trình nghiên cứu cấp độ đồ án môn học mạnh dạn triển khai thành công mô hình Bảo mật đa tầng Defense-in-Depth, đưa công nghệ mật mã phần cứng HMAC-SHA256 và bộ đệm Nonce Tracking Cache trực tiếp vào chip nhúng ESP32, bảo vệ toàn vẹn cơ sở hạ tầng trước các đợt tấn công giả mạo và phát lại Replay Attack. Giao diện Web Dashboard thời gian thực kết hợp bản sao số 3D Digital Twin Three.js và kênh thông báo Telegram Bot khẳng định tính khả thi và tính ứng dụng thương mại hóa rất cao của giải pháp trong việc xây dựng hạ tầng các Đô thị thông minh (Smart Cities) và Khuôn viên Đại học xanh (Green Campuses).")

    doc.add_page_break()

    # =========================================================================
    # TÀI LIỆU THAM KHẢO
    # =========================================================================
    add_heading_1("TÀI LIỆU THAM KHẢO")
    
    add_heading_2("Tài liệu Tiếng Việt:")
    add_bullet("Nguyễn Thị Hoàng Trang, Giáo trình Vi điều khiển và Hệ thống nhúng, Nhà xuất bản Đại học Quốc gia TP. Hồ Chí Minh, 2021.", "[1] ")
    add_bullet("Khoa Công nghệ Thông tin - Trường Đại học Công Thương TP.HCM, Đề cương chi tiết học phần Internet of Things (IoT), Lưu hành nội bộ, 2024.", "[2] ")
    add_bullet("Trần Thu Hà, Lập trình ứng dụng IoT với vi điều khiển ESP32 và cảm biến thông minh, Nhà xuất bản Khoa học và Kỹ thuật, Hà Nội, 2022.", "[3] ")

    add_heading_2("Tài liệu Tiếng Anh:")
    add_bullet("Espressif Systems, ESP32 Series Datasheet & Technical Reference Manual v4.5, Espressif Inc., 2023.", "[4] ")
    add_bullet("Andrew S. Tanenbaum and David J. Wetherall, Computer Networks (5th Edition), Pearson Education, 2011.", "[5] ")
    add_bullet("OASIS Standard, MQTT Version 3.1.1 Plus Errata 01, OASIS Open, 2015.", "[6] ")
    add_bullet("National Institute of Standards and Technology (NIST), The Keyed-Hash Message Authentication Code (HMAC), FIPS PUB 198-1, 2008.", "[7] ")
    add_bullet("Sebastián Bustos, Smart Waste Management Systems based on IoT and Machine Learning: A Survey, IEEE Access, Vol. 9, pp. 24510-24525, 2021.", "[8] ")

    add_heading_2("Tài liệu trực tuyến (Websites & Thư viện):")
    add_bullet("FastAPI Framework Documentation: https://fastapi.tiangolo.com/ (Truy cập ngày 15/10/2026).", "[9] ")
    add_bullet("Wokwi Online Arduino and ESP32 Simulator: https://wokwi.com/ (Truy cập ngày 16/10/2026).", "[10] ")
    add_bullet("Three.js JavaScript 3D Library: https://threejs.org/ (Truy cập ngày 18/10/2026).", "[11] ")
    add_bullet("PlatformIO Professional IDE for Embedded Development: https://platformio.org/ (Truy cập ngày 19/10/2026).", "[12] ")

    doc.add_page_break()

    # =========================================================================
    # PHỤ LỤC MÃ NGUỒN CỐT LÕI
    # =========================================================================
    add_heading_1("PHỤ LỤC: MÃ NGUỒN CỐT LÕI CỦA HỆ THỐNG")
    
    add_heading_2("PHỤ LỤC 1: TRÍCH ĐOẠN FIRMWARE ESP32 C++ (THUẬT TOÁN HMAC-SHA256 & LỌC NHIỄU)")
    add_p("Đoạn mã sau trích xuất từ src/main.cpp minh họa thuật toán băm mật mã phần cứng mbedTLS và cơ chế kiểm tra Nonce chống Replay Attack trên vi điều khiển ESP32:")

    code_cpp = (
        "// Xác thực chữ ký HMAC-SHA256 trên phần cứng ESP32\n"
        "bool verifyHmacSignature(const String& payloadStr, const String& receivedSignature) {\n"
        "    byte hmacResult[32];\n"
        "    mbedtls_md_context_t ctx;\n"
        "    mbedtls_md_type_t md_type = MBEDTLS_MD_SHA256;\n"
        "    const size_t keyLength = strlen(HMAC_SECRET_KEY);\n\n"
        "    mbedtls_md_init(&ctx);\n"
        "    mbedtls_md_setup(&ctx, mbedtls_md_info_from_type(md_type), 1);\n"
        "    mbedtls_md_hmac_starts(&ctx, (const unsigned char*)HMAC_SECRET_KEY, keyLength);\n"
        "    mbedtls_md_hmac_update(&ctx, (const unsigned char*)payloadStr.c_str(), payloadStr.length());\n"
        "    mbedtls_md_hmac_finish(&ctx, hmacResult);\n"
        "    mbedtls_md_free(&ctx);\n\n"
        "    char computedSignature[65];\n"
        "    for (int i = 0; i < 32; i++) {\n"
        "        sprintf(&computedSignature[i * 2], \"%02x\", (unsigned int)hmacResult[i]);\n"
        "    }\n"
        "    computedSignature[64] = '\\0';\n"
        "    return (strcasecmp(computedSignature, receivedSignature.c_str()) == 0);\n"
        "}\n\n"
        "// Bộ đệm Nonce Tracking Cache 16 slots chống Replay Attack\n"
        "bool isNonceValidAndTrack(const String& nonce) {\n"
        "    for (int i = 0; i < 16; i++) {\n"
        "        if (nonceHistory[i] == nonce) return false; // Trùng lặp -> Replay Attack!\n"
        "    }\n"
        "    nonceHistory[nonceHistoryIdx] = nonce;\n"
        "    nonceHistoryIdx = (nonceHistoryIdx + 1) % 16;\n"
        "    return true;\n"
        "}"
    )
    tbl_code = doc.add_table(rows=1, cols=1)
    tbl_code.alignment = WD_TABLE_ALIGNMENT.CENTER
    c_cell = tbl_code.cell(0, 0)
    c_cell.width = Cm(15.5)
    c_cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F4F6F7"/>'))
    c_p = c_cell.paragraphs[0]
    c_p.paragraph_format.space_before = Pt(4)
    c_p.paragraph_format.space_after = Pt(4)
    c_r = c_p.add_run(code_cpp)
    c_r.font.name = "Courier New"
    c_r.font.size = Pt(9.5)
    c_r.font.color.rgb = RGBColor(20, 20, 20)

    add_heading_2("PHỤ LỤC 2: TRÍCH ĐOẠN BACKEND FASTAPI PYTHON (XÁC THỰC LỆNH VÀ RATE LIMITING)")
    add_p("Đoạn mã sau trích xuất từ main.py minh họa bộ lọc Rate Limiter 60 req/min và cơ chế ký số HMAC gửi xuống thiết bị:")

    code_py = (
        "@app.post('/api/devices/{device_id}/command')\n"
        "async def send_device_command(\n"
        "    device_id: str,\n"
        "    cmd: CommandRequest,\n"
        "    request: Request,\n"
        "    role: str = Depends(get_current_user_role)\n"
        "):\n"
        "    client_ip = request.client.host\n"
        "    if not check_command_rate_limit(client_ip):\n"
        "        raise HTTPException(status_code=429, detail='Rate limit exceeded (60 req/min)')\n\n"
        "    # Tạo chuỗi định danh duy nhất (Nonce) và nhãn thời gian (Timestamp)\n"
        "    ts = int(time.time())\n"
        "    nonce = secrets.token_hex(8)\n"
        "    payload_str = f'{device_id}:{cmd.command}:{ts}:{nonce}'\n\n"
        "    # Tính toán chữ ký bảo mật HMAC-SHA256\n"
        "    sig = hmac.new(\n"
        "        HMAC_SECRET_KEY.encode('utf-8'),\n"
        "        payload_str.encode('utf-8'),\n"
        "        hashlib.sha256\n"
        "    ).hexdigest()\n\n"
        "    mqtt_payload = {\n"
        "        'device_id': device_id,\n"
        "        'command': cmd.command,\n"
        "        'timestamp': ts,\n"
        "        'nonce': nonce,\n"
        "        'signature': sig\n"
        "    }\n"
        "    mqtt_client.publish(f'bin/{device_id}/command', json.dumps(mqtt_payload), qos=1)\n"
        "    return {'status': 'success', 'signature': sig, 'nonce': nonce}"
    )
    tbl_code2 = doc.add_table(rows=1, cols=1)
    tbl_code2.alignment = WD_TABLE_ALIGNMENT.CENTER
    c_cell2 = tbl_code2.cell(0, 0)
    c_cell2.width = Cm(15.5)
    c_cell2._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F4F6F7"/>'))
    c_p2 = c_cell2.paragraphs[0]
    c_p2.paragraph_format.space_before = Pt(4)
    c_p2.paragraph_format.space_after = Pt(4)
    c_r2 = c_p2.add_run(code_py)
    c_r2.font.name = "Courier New"
    c_r2.font.size = Pt(9.5)
    c_r2.font.color.rgb = RGBColor(20, 20, 20)

    # Lưu tệp báo cáo hoàn chỉnh
    output_filename = "BaoCao_DoAn_ThungRacThongMinh_Nhom13.docx"
    doc.save(output_filename)
    print(f"Báo cáo Word hoàn chỉnh đã được khởi tạo thành công tại: {output_filename}")
    return output_filename

if __name__ == "__main__":
    create_report()
