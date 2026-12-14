#!/usr/bin/env python3
"""Build a DOCX lab report from a template and a JSON report plan."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.shared import Cm, Pt

PLACEHOLDER_RE = re.compile(r"\{\{[A-Z0-9_]+\}\}")


def replace_paragraph_text(paragraph: Any, replacements: dict[str, str]) -> None:
    original = paragraph.text
    updated = original
    for key, value in replacements.items():
        updated = updated.replace(f"{{{{{key}}}}}", str(value))
    if updated == original:
        return
    if paragraph.runs:
        paragraph.runs[0].text = updated
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(updated)


def replace_placeholders(doc: Document, replacements: dict[str, str]) -> None:
    for paragraph in doc.paragraphs:
        replace_paragraph_text(paragraph, replacements)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    replace_paragraph_text(paragraph, replacements)
    for section in doc.sections:
        for container in (section.header, section.footer):
            for paragraph in container.paragraphs:
                replace_paragraph_text(paragraph, replacements)


def find_marker(doc: Document, marker: str) -> Any | None:
    for paragraph in doc.paragraphs:
        if marker in paragraph.text:
            return paragraph
    return None


def remove_marker_paragraph(marker: Any) -> None:
    element = marker._element
    element.getparent().remove(element)


def paragraph_before(doc: Document, marker: Any | None, text: str, style: str | None = None) -> Any:
    if marker is None:
        paragraph = doc.add_paragraph(style=style)
    else:
        paragraph = marker.insert_paragraph_before(style=style)
    paragraph.add_run(str(text))
    return paragraph


def table_before(doc: Document, marker: Any | None, table_spec: dict[str, Any]) -> None:
    title = str(table_spec.get("title", "")).strip()
    headers = [str(value) for value in table_spec.get("headers", [])]
    rows = table_spec.get("rows", [])
    if title:
        paragraph_before(doc, marker, title, "Caption")
    if not headers:
        headers = [f"列{index + 1}" for index in range(max((len(row) for row in rows), default=0))]
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = table_spec.get("style", "Table Grid")
    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = ""
        run = cell.paragraphs[0].add_run(header)
        run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for index in range(len(headers)):
            cells[index].text = str(row[index]) if index < len(row) else ""
    if marker is not None:
        marker._p.addprevious(table._tbl)
    paragraph_before(doc, marker, "", None)


def figure_before(doc: Document, marker: Any | None, figure: dict[str, Any], base_dir: Path) -> None:
    figure_path = Path(figure["path"])
    if not figure_path.is_absolute():
        figure_path = (base_dir / figure_path).resolve()
    if not figure_path.exists():
        raise FileNotFoundError(f"Figure not found: {figure_path}")
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    width_cm = float(figure.get("width_cm", 14.0))
    run.add_picture(str(figure_path), width=Cm(width_cm))
    if marker is not None:
        marker._p.addprevious(paragraph._p)
    caption = str(figure.get("caption", "")).strip()
    if caption:
        paragraph_before(doc, marker, caption, "Caption")


def add_section(doc: Document, marker: Any | None, section: dict[str, Any], base_dir: Path) -> None:
    title = str(section.get("title", "")).strip()
    if not title:
        raise ValueError("Every section requires a title.")
    if section.get("page_break_before"):
        page_break = doc.add_paragraph()
        page_break.add_run().add_break(WD_BREAK.PAGE)
        if marker is not None:
            marker._p.addprevious(page_break._p)
    heading = paragraph_before(doc, marker, title, "Heading 1")
    heading.paragraph_format.space_before = Pt(12)
    heading.paragraph_format.space_after = Pt(6)

    for paragraph_text in section.get("paragraphs", []):
        paragraph_before(doc, marker, paragraph_text, None)
    for bullet in section.get("bullets", []):
        paragraph_before(doc, marker, bullet, "List Bullet")
    for table_spec in section.get("tables", []):
        table_before(doc, marker, table_spec)
    for figure in section.get("figures", []):
        figure_before(doc, marker, figure, base_dir)


def unresolved_placeholders(doc: Document) -> list[str]:
    text_parts = [paragraph.text for paragraph in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                text_parts.extend(paragraph.text for paragraph in cell.paragraphs)
    return sorted({match for text in text_parts for match in PLACEHOLDER_RE.findall(text)})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-unresolved", action="store_true")
    args = parser.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    metadata = plan.get("metadata", {})
    replacements = {
        "TITLE": metadata.get("title", "实验报告"),
        "STUDENT_NAME": metadata.get("student_name", ""),
        "STUDENT_ID": metadata.get("student_id", ""),
        "COURSE": metadata.get("course", ""),
        "GROUP": metadata.get("group", ""),
        "DATE": metadata.get("date", ""),
        "INSTRUCTOR": metadata.get("instructor", ""),
        "ABSTRACT": plan.get("abstract", ""),
        "KEYWORDS": plan.get("keywords", ""),
    }

    doc = Document(args.template)
    replace_placeholders(doc, replacements)
    marker = find_marker(doc, "{{CONTENT}}")
    base_dir = args.plan.resolve().parent
    for section in plan.get("sections", []):
        add_section(doc, marker, section, base_dir)
    if marker is not None:
        remove_marker_paragraph(marker)

    unresolved = unresolved_placeholders(doc)
    if unresolved and not args.allow_unresolved:
        raise SystemExit("Unresolved placeholders: " + ", ".join(unresolved))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(args.output)
    print(str(args.output.resolve()))


if __name__ == "__main__":
    main()
