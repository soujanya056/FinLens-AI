"""Pure-Python synthetic fixture generators (no real financial data ever)."""

from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import openpyxl


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_synthetic_table_pdf(pages: list[list[list[str]]]) -> bytes:
    """Build a valid multi-page PDF 1.4 with vector grid tables readable by pdfplumber.

    Each element of `pages` is a list of rows; each row is a list of cell strings.
    """
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pages_placeholder_id = add_obj(b"")  # filled after page objects are created
    page_ids: list[int] = []

    col_widths = [80, 210, 75, 75, 85]
    x_start = 35
    row_height = 24
    page_height = 792
    y_top = 740

    for page_rows in pages:
        commands: list[str] = ["0.7 w", "0 0 0 RG", "0 0 0 rg"]
        num_rows = len(page_rows)
        total_width = sum(col_widths)
        y_bottom = y_top - num_rows * row_height

        # Horizontal grid lines
        for r_idx in range(num_rows + 1):
            y = y_top - r_idx * row_height
            commands.append(f"{x_start} {y} m {x_start + total_width} {y} l S")

        # Vertical grid lines
        x = x_start
        for w in col_widths:
            commands.append(f"{x} {y_top} m {x} {y_bottom} l S")
            x += w
        commands.append(f"{x} {y_top} m {x} {y_bottom} l S")

        # Cell text
        for r_idx, row in enumerate(page_rows):
            text_y = y_top - r_idx * row_height - 16
            x = x_start
            for c_idx, cell in enumerate(row[: len(col_widths)]):
                escaped = _pdf_escape(cell)
                commands.append(
                    f"BT /F1 9 Tf {x + 4} {text_y} Td ({escaped}) Tj ET"
                )
                x += col_widths[c_idx]

        stream = "\n".join(commands).encode("latin-1")
        content_id = add_obj(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_placeholder_id} 0 R "
            f"/MediaBox [0 0 612 {page_height}] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_placeholder_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    )
    catalog_id = add_obj(
        f"<< /Type /Catalog /Pages {pages_placeholder_id} 0 R >>".encode("ascii")
    )

    buffer = BytesIO()
    buffer.write(b"%PDF-1.4\n")
    offsets: list[int] = []
    for idx, body in enumerate(objects, start=1):
        offsets.append(buffer.tell())
        buffer.write(f"{idx} 0 obj\n".encode("ascii"))
        buffer.write(body)
        buffer.write(b"\nendobj\n")

    xref_pos = buffer.tell()
    buffer.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buffer.write(b"0000000000 65535 f \n")
    for offset in offsets:
        buffer.write(f"{offset:010d} 00000 n \n".encode("ascii"))

    buffer.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return buffer.getvalue()


def build_synthetic_image_only_pdf() -> bytes:
    """Build a minimal valid PDF containing an embedded 1x1 image and zero text."""
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    img_data = b"\xff\xff\xff"
    img_id = add_obj(
        f"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 "
        f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Length {len(img_data)} >>\n"
        f"stream\n".encode("ascii")
        + img_data
        + b"\nendstream"
    )
    content = b"q 200 0 0 200 100 400 cm /Im0 Do Q"
    content_id = add_obj(
        f"<< /Length {len(content)} >>\nstream\n".encode("ascii")
        + content
        + b"\nendstream"
    )
    pages_id = add_obj(b"")
    page_id = add_obj(
        f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
        f"/Resources << /XObject << /Im0 {img_id} 0 R >> >> "
        f"/Contents {content_id} 0 R >>".encode("ascii")
    )
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{page_id} 0 R] /Count 1 >>".encode("ascii")
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii"))

    buffer = BytesIO()
    buffer.write(b"%PDF-1.4\n")
    offsets: list[int] = []
    for idx, body in enumerate(objects, start=1):
        offsets.append(buffer.tell())
        buffer.write(f"{idx} 0 obj\n".encode("ascii"))
        buffer.write(body)
        buffer.write(b"\nendobj\n")

    xref_pos = buffer.tell()
    buffer.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets:
        buffer.write(f"{offset:010d} 00000 n \n".encode("ascii"))
    buffer.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return buffer.getvalue()


def build_synthetic_xlsx(path: Path) -> Path:
    """Create a multi-sheet synthetic XLSX workbook preserving dates and numeric amounts."""
    workbook = openpyxl.Workbook()

    cover = workbook.active
    cover.title = "Summary"
    cover.append(["Synthetic Bank Export"])
    cover.append(["Account Holder", "DEMO USER"])

    tx_sheet = workbook.create_sheet(title="Transactions")
    tx_sheet.append(["Account", "SYNTH-0001"])
    tx_sheet.append([])
    tx_sheet.append(["Transaction Date", "Particulars", "Ref No", "Withdrawal", "Deposit", "Closing Balance"])
    tx_sheet.append([date(2026, 1, 10), "GROCERY MART", "REF-101", 450.75, None, 19549.25])
    tx_sheet.append([date(2026, 1, 12), "SALARY CREDIT", "REF-102", None, 25000.00, 44549.25])
    tx_sheet.append([None, None, None, None, None, None])
    tx_sheet.append([date(2026, 1, 14), "ELECTRICITY BILL", "REF-103", Decimal("1200.50"), None, Decimal("43348.75")])

    workbook.save(path)
    workbook.close()
    return path
