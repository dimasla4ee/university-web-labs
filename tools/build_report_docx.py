#!/usr/bin/env python3
"""Собирает отчёты по лабораторным работам 1-6 в один файл DOCX."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
LABS_DIR = ROOT / "labs"
RESOURCES = LABS_DIR / "resources"
OUTPUT = LABS_DIR / "Отчёт по лабораторным работам 1-6.docx"
TMP_IMAGES = Path("/tmp/report-images")

FONT = "Times New Roman"
MAX_IMAGE_WIDTH_CM = 13.5
MAX_IMAGE_HEIGHT_CM = 17.0

IMAGE_RE = re.compile(r"^!\[\[(.+?)\]\]$")
CAPTION_RE = re.compile(r"^Рисунок\s+\d+\s*[—–-]")
CAPTION_FULL_RE = re.compile(r"^Рисунок\s+(\d+)\s*([—–-])\s*(.*)$")
FIGURE_REF_RE = re.compile(r"(Рисун|рисун)(ок|ке|ку|ком|ках|ков)\s+(\d+)")
NUMBERED_RE = re.compile(r"^\d+\.\s+")

INTRO_TITLE = "ОБЩАЯ ХАРАКТЕРИСТИКА РАБОТЫ"
INTRO_TEXT = [
    "Настоящий документ объединяет отчёты по шести лабораторным работам, выполненным "
    "в рамках последовательного создания учебного веб-приложения — сайта кинотеатра «Восток». "
    "Работы связаны между собой: интерфейс, собранный в первой и второй работах, обращается "
    "к серверному приложению из третьей и четвёртой, защищённому в пятой и развёрнутому "
    "в контейнерах в шестой.",
    "Приложение построено на HTML5 и CSS3 без сторонних библиотек оформления, клиентская логика "
    "написана на чистом JavaScript с модулями ES, серверная часть — на FastAPI с драйвером asyncpg, "
    "хранилище данных — PostgreSQL 17. Аутентификация выполнена на bcrypt и JWT, развёртывание — "
    "на Docker Compose, Docker и nginx под управлением Alt Linux.",
]
INTRO_ITEMS = [
    "Лабораторная работа 1 — адаптивный интерфейс по методологии БЭМ: сетки grid и flexbox, "
    "подход mobile first, тёмная тема на функции light-dark(), анимации, доступность и семантика.",
    "Лабораторная работа 2 — клиентское программирование: архитектура модулей, валидация формы "
    "покупки билетов, корзина заказов, сохранение состояния в localStorage, устранение утечек памяти.",
    "Лабораторная работа 3 — защищённое серверное приложение: развёртывание и тюнинг PostgreSQL "
    "в Alt Linux, транзакции при создании заказа, валидация данных моделью Pydantic, журналирование.",
    "Лабораторная работа 4 — REST API и асинхронный обмен: проектирование маршрутов по спецификации, "
    "пагинация и фильтрация, CRUD-интерфейс на клиенте, скелетоны и тосты при отказах, настройка CORS.",
    "Лабораторная работа 5 — безопасность: хэширование паролей bcrypt, токены JWT, ролевая модель "
    "admin, manager и user, защита маршрутов на сервере и скрытие действий на клиенте.",
    "Лабораторная работа 6 — контейнеризация производственного уровня: многоэтапная сборка образа, "
    "оркестрация через Docker Compose, nginx как обратный прокси и щит от веб-атак, деплой на Alt Linux.",
]


def lab_files() -> list[Path]:
    files = [f for f in sorted(LABS_DIR.glob("*.md")) if re.match(r"^\d+\s", f.name)]
    if len(files) != 6:
        sys.exit(f"Ожидалось 6 отчётов, найдено {len(files)}: {[f.name for f in files]}")
    return sorted(files, key=lambda p: int(p.name.split()[0]))


def strip_comments(text: str) -> str:
    parts = text.split("%%")
    if len(parts) % 2 == 0:
        print("  предупреждение: нечётное число разделителей комментариев", file=sys.stderr)
    kept = [part for index, part in enumerate(parts) if index % 2 == 0]
    return "".join(kept)


def renumber_figures(lines: list[str], start: int) -> tuple[list[str], int]:
    captions = [CAPTION_FULL_RE.match(line.strip()) for line in lines]
    old_numbers = [int(m.group(1)) for m in captions if m]
    mapping = {old: start + offset for offset, old in enumerate(old_numbers)}

    def replace_ref(match: re.Match) -> str:
        prefix, case, number = match.group(1), match.group(2), int(match.group(3))
        new_number = mapping.get(number)
        if new_number is None:
            return match.group(0)
        return f"{prefix}{case} {new_number}"

    result: list[str] = []
    for line in lines:
        stripped = line.strip()
        caption = CAPTION_FULL_RE.match(stripped)
        if caption:
            new_number = mapping[int(caption.group(1))]
            result.append(f"Рисунок {new_number} {caption.group(2)} {caption.group(3)}")
            continue
        result.append(FIGURE_REF_RE.sub(replace_ref, line))
    return result, start + len(old_numbers)


def set_run_font(run, size: int, bold: bool = False, color=None) -> None:
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = False
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), FONT)


def configure_styles(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(14)
    normal.font.italic = False
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    pf = normal.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.space_after = Pt(0)
    pf.first_line_indent = Cm(1.25)
    pf.left_indent = Cm(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    specs = {
        "Heading 1": (16, WD_ALIGN_PARAGRAPH.LEFT, Cm(0), 0, 10),
        "Heading 2": (14, WD_ALIGN_PARAGRAPH.LEFT, Cm(1.25), 8, 6),
    }
    for name, (size, align, indent, before, after) in specs.items():
        style = doc.styles[name]
        style.font.name = FONT
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.italic = False
        style.font.color.rgb = RGBColor(0, 0, 0)
        rpr = style.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rfonts.set(qn(attr), FONT)
        spf = style.paragraph_format
        spf.alignment = align
        spf.first_line_indent = indent
        spf.left_indent = Cm(0)
        spf.space_before = Pt(before)
        spf.space_after = Pt(after)
        spf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        spf.keep_with_next = True


def setup_page(doc: Document) -> None:
    for section in doc.sections:
        section.page_width = Cm(21)
        section.page_height = Cm(29.7)
        section.left_margin = Cm(3)
        section.right_margin = Cm(1.5)
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.different_first_page_header_footer = True
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer.paragraph_format.first_line_indent = Cm(0)
        add_field(footer, "PAGE")


def add_field(paragraph, instruction: str, placeholder: str = "") -> None:
    def add_run_with(*children) -> None:
        run = paragraph.add_run()
        set_run_font(run, 12)
        for child in children:
            run._r.append(child)

    def field_char(char_type: str) -> OxmlElement:
        element = OxmlElement("w:fldChar")
        element.set(qn("w:fldCharType"), char_type)
        return element

    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} "

    add_run_with(field_char("begin"), instr, field_char("separate"))
    if placeholder:
        text = OxmlElement("w:t")
        text.text = placeholder
        add_run_with(text)
    add_run_with(field_char("end"))


def add_toc(doc: Document) -> None:
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.first_line_indent = Cm(0)
    title.paragraph_format.space_after = Pt(12)
    set_run_font(title.add_run("СОДЕРЖАНИЕ"), 16, bold=True)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.first_line_indent = Cm(0)
    add_field(paragraph, r'TOC \o "1-2" \h \z \u', "Нажмите F9, чтобы построить содержание")


def add_title_page(doc: Document) -> None:
    for _ in range(3):
        doc.add_paragraph()

    line = doc.add_paragraph()
    line.alignment = WD_ALIGN_PARAGRAPH.CENTER
    line.paragraph_format.first_line_indent = Cm(0)
    set_run_font(line.add_run("УЧЕБНЫЙ ПРОЕКТ"), 12)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.first_line_indent = Cm(0)
    title.paragraph_format.space_before = Pt(12)
    set_run_font(title.add_run("ОТЧЁТ ПО ЛАБОРАТОРНЫМ РАБОТАМ"), 24, bold=True)

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.first_line_indent = Cm(0)
    set_run_font(subtitle.add_run("№ 1–6. Веб-приложение «Кинотеатр Восток»"), 16)

    for _ in range(6):
        doc.add_paragraph()

    for label in ("Выполнил:", "Группа:", "Проверил:"):
        row = doc.add_paragraph()
        row.paragraph_format.first_line_indent = Cm(0)
        row.paragraph_format.left_indent = Cm(6)
        row.paragraph_format.space_after = Pt(12)
        set_run_font(row.add_run(f"{label} ____________________________"), 14)

    for _ in range(4):
        doc.add_paragraph()

    year = doc.add_paragraph()
    year.alignment = WD_ALIGN_PARAGRAPH.CENTER
    year.paragraph_format.first_line_indent = Cm(0)
    set_run_font(year.add_run("2026"), 14)


def add_intro(doc: Document) -> None:
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    doc.add_heading(INTRO_TITLE, level=1)
    for text in INTRO_TEXT:
        add_body(doc, text)
    for item in INTRO_ITEMS:
        add_bullet(doc, item)


def image_width(path: Path):
    with Image.open(path) as image:
        width_px, height_px = image.size
        dpi_value = image.info.get("dpi", (96, 96))[0] or 96
    dpi_value = min(max(float(dpi_value), 72.0), 300.0)
    width_cm = width_px / dpi_value * 2.54
    height_cm = height_px / dpi_value * 2.54
    scale = min(
        1.0,
        MAX_IMAGE_WIDTH_CM / width_cm if width_cm else 1.0,
        MAX_IMAGE_HEIGHT_CM / height_cm if height_cm else 1.0,
    )
    return Cm(max(width_cm * scale, 5.0))


def prepare_image(name: str) -> Path | None:
    path = RESOURCES / name
    if not path.exists():
        return None
    if path.suffix.lower() in {".webp", ".bmp", ".tif", ".tiff"}:
        TMP_IMAGES.mkdir(parents=True, exist_ok=True)
        converted = TMP_IMAGES / (path.stem + ".png")
        with Image.open(path) as image:
            image.convert("RGB").save(converted, "PNG")
        return converted
    return path


def add_missing_placeholder(doc: Document, name: str) -> None:
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(6)
    set_run_font(
        paragraph.add_run(f"место для скриншота: {name}"),
        11,
        color=RGBColor(0x90, 0x90, 0x90),
    )


def add_image(doc: Document, name: str) -> bool:
    path = prepare_image(name)
    if path is None:
        add_missing_placeholder(doc, name)
        return False
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(4)
    paragraph.paragraph_format.keep_with_next = True
    paragraph.add_run().add_picture(str(path), width=image_width(path))
    return True


def add_caption(doc: Document, text: str) -> None:
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.space_after = Pt(10)
    set_run_font(paragraph.add_run(text), 12)


def add_body(doc: Document, text: str) -> None:
    paragraph = doc.add_paragraph()
    set_run_font(paragraph.add_run(text), 14)


def add_bullet(doc: Document, text: str) -> None:
    paragraph = doc.add_paragraph()
    set_run_font(paragraph.add_run(f"— {text}"), 14)


def add_numbered(doc: Document, text: str) -> None:
    paragraph = doc.add_paragraph()
    set_run_font(paragraph.add_run(text), 14)


def render_lab(doc: Document, path: Path, number: int, lines: list[str], stats: dict) -> None:
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    title = path.stem.split(" ", 1)[1]
    doc.add_heading(f"{number} {title}", level=1)

    subsection = 0
    for raw in lines:
        stripped = raw.strip()
        if not stripped:
            continue

        image_match = IMAGE_RE.match(stripped)
        if image_match:
            name = image_match.group(1).strip()
            if add_image(doc, name):
                stats["images"] += 1
            else:
                stats["placeholders"] += 1
                stats["missing"].append(name)
            continue

        if CAPTION_RE.match(stripped):
            add_caption(doc, stripped)
            continue

        if stripped.startswith("### "):
            subsection += 1
            doc.add_heading(f"{number}.{subsection} {stripped[4:].strip()}", level=2)
            continue
        if stripped.startswith("## "):
            heading = stripped[3:].strip()
            if heading.lower() == "ход работы":
                continue
            doc.add_heading(heading.capitalize(), level=2)
            continue
        if stripped.startswith("# "):
            continue

        if stripped.startswith(("- ", "* ")):
            add_bullet(doc, stripped[2:].strip())
            continue
        if NUMBERED_RE.match(stripped):
            add_numbered(doc, stripped)
            continue

        add_body(doc, stripped)


def main() -> None:
    doc = Document()
    doc.core_properties.title = "Отчёт по лабораторным работам 1-6"
    doc.core_properties.subject = "Веб-приложение «Кинотеатр Восток»"
    doc.core_properties.author = ""

    configure_styles(doc)
    setup_page(doc)
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    doc.settings.element.append(update_fields)

    add_title_page(doc)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    add_toc(doc)
    add_intro(doc)

    stats = {"images": 0, "placeholders": 0, "missing": []}
    figure_counter = 1

    for number, path in enumerate(lab_files(), start=1):
        text = strip_comments(path.read_text(encoding="utf-8"))
        lines = [line.rstrip() for line in text.splitlines()]
        lines, figure_counter = renumber_figures(lines, figure_counter)
        render_lab(doc, path, number, lines, stats)

    doc.save(OUTPUT)

    size_mb = OUTPUT.stat().st_size / 1024 / 1024
    print(f"Файл: {OUTPUT.relative_to(ROOT)}")
    print(f"Размер: {size_mb:.1f} МБ")
    print(f"Вставлено рисунков: {stats['images']}")
    print(f"Заглушек: {stats['placeholders']}")
    print(f"Последний номер рисунка: {figure_counter - 1}")


if __name__ == "__main__":
    main()
