#!/usr/bin/env python3
"""Create the styled Word template bundled with this skill."""

from __future__ import annotations

import argparse
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


def set_east_asia_font(style: object, name: str) -> None:
    style.font.name = name
    style._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def add_page_number(paragraph: object) -> None:
    run = paragraph.add_run("第 ")
    field_begin = OxmlElement("w:fldChar")
    field_begin.set(qn("w:fldCharType"), "begin")
    instruction = OxmlElement("w:instrText")
    instruction.set(qn("xml:space"), "preserve")
    instruction.text = "PAGE"
    field_end = OxmlElement("w:fldChar")
    field_end.set(qn("w:fldCharType"), "end")
    run._r.extend([field_begin, instruction, field_end])
    paragraph.add_run(" 页")


def add_info_row(table: object, label: str, placeholder: str) -> None:
    cells = table.add_row().cells
    cells[0].text = label
    cells[1].text = placeholder
    cells[0].paragraphs[0].runs[0].bold = True
    for cell in cells:
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.2)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.4)
    section.header_distance = Cm(1.2)
    section.footer_distance = Cm(1.2)

    styles = doc.styles
    normal = styles["Normal"]
    set_east_asia_font(normal, "宋体")
    normal.font.size = Pt(12)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(4)

    title = styles["Title"]
    set_east_asia_font(title, "黑体")
    title.font.size = Pt(24)
    title.font.bold = True
    title.font.color.rgb = RGBColor(31, 56, 100)

    for style_name, size in (("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 12)):
        style = styles[style_name]
        set_east_asia_font(style, "黑体")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor(31, 56, 100)
        style.paragraph_format.space_before = Pt(10)
        style.paragraph_format.space_after = Pt(4)

    caption = styles["Caption"]
    set_east_asia_font(caption, "宋体")
    caption.font.size = Pt(9)
    caption.font.color.rgb = RGBColor(80, 80, 80)
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_before = Pt(2)
    caption.paragraph_format.space_after = Pt(8)

    cover = doc.add_paragraph(style="Title")
    cover.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cover.paragraph_format.space_before = Pt(90)
    cover.add_run("{{TITLE}}")
    doc.add_paragraph("")

    info = doc.add_table(rows=1, cols=2)
    info.style = "Table Grid"
    info.alignment = WD_TABLE_ALIGNMENT.CENTER
    info.rows[0]._tr.getparent().remove(info.rows[0]._tr)
    add_info_row(info, "姓名", "{{STUDENT_NAME}}")
    add_info_row(info, "学号", "{{STUDENT_ID}}")
    add_info_row(info, "课程", "{{COURSE}}")
    add_info_row(info, "组别", "{{GROUP}}")
    add_info_row(info, "日期", "{{DATE}}")
    add_info_row(info, "指导教师", "{{INSTRUCTOR}}")
    for row in info.rows:
        row.cells[0].width = Cm(4.0)
        row.cells[1].width = Cm(9.0)

    doc.add_page_break()
    doc.add_heading("摘要", level=1)
    abstract = doc.add_paragraph("{{ABSTRACT}}")
    abstract.paragraph_format.first_line_indent = Pt(24)
    keywords = doc.add_paragraph()
    keywords.add_run("关键词：").bold = True
    keywords.add_run("{{KEYWORDS}}")
    doc.add_paragraph("{{CONTENT}}")

    header = section.header.paragraphs[0]
    header.text = "实验报告"
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    header.runs[0].font.size = Pt(9)
    header.runs[0].font.color.rgb = RGBColor(120, 120, 120)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number(footer)
    for run in footer.runs:
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(100, 100, 100)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(args.output)
    print(str(args.output.resolve()))


if __name__ == "__main__":
    main()
