"""Local OCR service (Tesseract / RapidOCR + PyMuPDF) for scanned bank statement PDFs.

All OCR processing executes strictly locally on the host machine.
Financial documents are never uploaded to external services, and extracted
transaction details are never written to application logs.
"""

from dataclasses import dataclass, field, replace
from decimal import Decimal
import logging
import os
from pathlib import Path
import re
import shutil
import statistics
from typing import Any, Literal

from PIL import Image, ImageEnhance, ImageOps

from app.services.extraction.base_parser import (
    OCREngineUnavailableError,
    OCRProcessingError,
    RawTransactionRow,
    ValidationWarning,
)
from app.services.extraction.header_utils import (
    HEADER_ALIASES,
    is_valid_header_mapping,
    normalize_header_text,
)
from app.services.extraction.normalizer import parse_decimal_amount, parse_transaction_date
from app.services.extraction.reconciliation import find_stated_closing, reconcile
from app.services.extraction.statement_period import (
    YEARLESS_PREFIX_RE,
    apply_statement_period,
    is_yearless_date,
)

logger = logging.getLogger(__name__)

OCREngineName = Literal["auto", "tesseract", "rapidocr"]

_WINDOWS_TESSERACT_CANDIDATES = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)

_OPENING_BALANCE_RE = re.compile(
    r"\b(previous\s*balance|opening\s*balance|balance\s*brought\s*forward|balance\s*b\s*/\s*f|beginning\s*balance|starting\s*balance|balance\s*forward)\b",
    re.IGNORECASE,
)
_CLOSING_BALANCE_RE = re.compile(
    r"\b(closing\s*balance|ending\s*balance|balance\s*carried\s*forward|balance\s*c\s*/\s*f)\b",
    re.IGNORECASE,
)
_FOOTER_SKIP_RE = re.compile(
    r"(page\s+\d+\s+of\s+\d+|continued\s+on\s+next|total\s+(withdrawals|deposits|debits|credits)|end\s+of\s+statement|statement\s+summary|generated\s+on|account\s+summary)",
    re.IGNORECASE,
)
_REF_TOKEN_RE = re.compile(r"^[A-Za-z0-9\-/]{2,20}$")
_DATE_LIKE_RE = re.compile(
    r"^\s*(\d{4}[-/\.]\d{1,2}[-/\.]\d{1,2}|\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}|\d{1,2}[-\s][A-Za-z]{3}[-\s]\d{2,4})\s*$"
)
_MONTH_NAME_DATE_RE = re.compile(
    r"\d{1,2}[-\s]+[A-Za-z]{3,9}[-\s]+\d{2,4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}"
)
_HEADER_DATE_LINE_RE = re.compile(r"^\s*(\d{4}[-/\.]\d{1,2}[-/\.]\d{1,2}|\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4})\b")


@dataclass(frozen=True, slots=True)
class OCRConfig:
    """Runtime configuration for local PDF OCR extraction."""

    enabled: bool = True
    engine: OCREngineName = "auto"
    dpi: int = 300
    language: str = "eng"
    min_text_chars: int = 25
    low_confidence_threshold: int = 70
    tesseract_cmd: str | None = None


@dataclass(slots=True)
class OCRWord:
    """Single OCR-detected token with pixel bounding box and 0..100 confidence."""

    text: str
    left: float
    top: float
    width: float
    height: float
    confidence: float

    @property
    def right(self) -> float:
        return self.left + self.width

    @property
    def bottom(self) -> float:
        return self.top + self.height

    @property
    def x_center(self) -> float:
        return self.left + self.width / 2.0

    @property
    def y_center(self) -> float:
        return self.top + self.height / 2.0


@dataclass(slots=True)
class ColumnLayout:
    """Detected horizontal column geometry derived from an OCR table header row."""

    columns: dict[str, tuple[float, float, float]]  # field -> (left, center, right)
    ordered_fields: list[str]
    header_y: float
    median_height: float
    right_anchors: dict[str, float] = field(default_factory=dict)

    def bounds(self) -> dict[str, tuple[float, float]]:
        """Compute non-overlapping [x_min, x_max) column intervals."""
        intervals: dict[str, tuple[float, float]] = {}
        ordered = self.ordered_fields
        for idx, name in enumerate(ordered):
            _, center, _ = self.columns[name]
            if idx == 0:
                x_min = float("-inf")
            else:
                prev_center = self.columns[ordered[idx - 1]][1]
                x_min = (prev_center + center) / 2.0

            if idx == len(ordered) - 1:
                x_max = float("inf")
            else:
                next_center = self.columns[ordered[idx + 1]][1]
                x_max = (center + next_center) / 2.0
            intervals[name] = (x_min, x_max)
        return intervals


@dataclass(slots=True)
class OCRTableResult:
    """Structured rows and metadata reconstructed from one or more OCR pages."""

    rows: list[RawTransactionRow]
    warnings: list[ValidationWarning]
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None
    low_confidence_rows: int = 0
    engine_used: str = ""
    average_confidence: float | None = None
    stated_closing: Decimal | None = None
    conflicting_closing: bool = False
    all_lines: list[str] = field(default_factory=list)


def resolve_tesseract_path(explicit_cmd: str | None = None) -> str | None:
    """Locate a local Tesseract executable without modifying system state."""
    if explicit_cmd:
        candidate = Path(explicit_cmd)
        if candidate.is_file():
            return str(candidate)
        # An explicit path that does not resolve must not silently use another binary.
        return shutil.which(explicit_cmd)

    found_on_path = shutil.which("tesseract")
    if found_on_path:
        return found_on_path

    for win_path in _WINDOWS_TESSERACT_CANDIDATES:
        if Path(win_path).is_file():
            return win_path

    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        user_path = Path(local_app) / "Programs" / "Tesseract-OCR" / "tesseract.exe"
        if user_path.is_file():
            return str(user_path)

    return None


def _rapidocr_available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except ImportError:
        return False


def _tesseract_available(explicit_cmd: str | None = None) -> str | None:
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return None
    return resolve_tesseract_path(explicit_cmd)


def resolve_ocr_engine(config: OCRConfig) -> tuple[Literal["tesseract", "rapidocr"], str | None]:
    """Select an available local OCR engine or raise an actionable error."""
    if not config.enabled:
        raise OCREngineUnavailableError(
            "Scanned PDF detected, but local OCR is disabled (set OCR_ENABLED=true)."
        )

    tesseract_path = _tesseract_available(config.tesseract_cmd)
    has_rapidocr = _rapidocr_available()

    if config.engine == "tesseract":
        if tesseract_path:
            return "tesseract", tesseract_path
        raise OCREngineUnavailableError(
            "Scanned PDF detected, but Tesseract OCR is not installed. "
            "Install it locally (Windows: 'winget install UB-Mannheim.TesseractOCR', "
            "Linux: 'apt install tesseract-ocr') or set TESSERACT_CMD in .env."
        )

    if config.engine == "rapidocr":
        if has_rapidocr:
            return "rapidocr", None
        raise OCREngineUnavailableError(
            "Scanned PDF detected, but RapidOCR is not installed. "
            "Install 'rapidocr-onnxruntime' in the backend virtual environment."
        )

    # Auto mode: prefer Tesseract when installed locally, else local RapidOCR (ONNX)
    if tesseract_path:
        return "tesseract", tesseract_path
    if has_rapidocr:
        return "rapidocr", None

    raise OCREngineUnavailableError(
        "Scanned PDF detected, but no local OCR engine is installed. "
        "Install Tesseract OCR (Windows: 'winget install UB-Mannheim.TesseractOCR', "
        "Linux: 'apt install tesseract-ocr') or install 'rapidocr-onnxruntime' locally."
    )


def render_pdf_page_to_image(pdf_path: Path, page_index: int, dpi: int = 300) -> Image.Image:
    """Render a single PDF page to an RGB Pillow image using PyMuPDF."""
    try:
        import pymupdf
    except ImportError as exc:
        raise OCREngineUnavailableError(
            "PyMuPDF (pymupdf) is required to render scanned PDF pages for OCR."
        ) from exc

    doc = pymupdf.open(str(pdf_path))
    try:
        page = doc.load_page(page_index)
        zoom = dpi / 72.0
        matrix = pymupdf.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    finally:
        doc.close()
    return image


def preprocess_for_tesseract(image: Image.Image) -> Image.Image:
    """Apply gentle grayscale/contrast enhancement without eroding decimal points or minus signs."""
    gray = ImageOps.grayscale(image)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = ImageEnhance.Contrast(gray).enhance(1.4)
    gray = ImageEnhance.Sharpness(gray).enhance(1.2)
    return gray


def _run_tesseract(
    image: Image.Image,
    tesseract_path: str,
    language: str,
) -> list[OCRWord]:
    import pytesseract
    from pytesseract import Output

    pytesseract.pytesseract.tesseract_cmd = tesseract_path
    prepared = preprocess_for_tesseract(image)
    data = pytesseract.image_to_data(
        prepared,
        lang=language,
        config="--psm 6",
        output_type=Output.DICT,
    )

    words: list[OCRWord] = []
    count = len(data.get("text", []))
    for idx in range(count):
        text = str(data["text"][idx]).strip()
        if not text:
            continue
        raw_conf = data["conf"][idx]
        try:
            conf = float(raw_conf)
        except (TypeError, ValueError):
            conf = -1.0
        if conf < 0:
            continue
        words.append(
            OCRWord(
                text=text,
                left=float(data["left"][idx]),
                top=float(data["top"][idx]),
                width=float(data["width"][idx]),
                height=float(data["height"][idx]),
                confidence=conf,
            )
        )
    return words


_rapidocr_singleton: Any = None


def _get_rapidocr_instance() -> Any:
    global _rapidocr_singleton
    if _rapidocr_singleton is None:
        from rapidocr_onnxruntime import RapidOCR

        _rapidocr_singleton = RapidOCR()
    return _rapidocr_singleton


def _run_rapidocr(image: Image.Image) -> list[OCRWord]:
    import numpy as np

    engine = _get_rapidocr_instance()
    np_img = np.array(image)
    result, _elapsed = engine(np_img)
    if not result:
        return []

    words: list[OCRWord] = []
    for item in result:
        if len(item) < 3:
            continue
        quad, text, score = item[0], str(item[1]).strip(), item[2]
        if not text:
            continue
        xs = [float(pt[0]) for pt in quad]
        ys = [float(pt[1]) for pt in quad]
        left = min(xs)
        top = min(ys)
        width = max(xs) - left
        height = max(ys) - top
        conf = max(0.0, min(100.0, float(score) * 100.0))

        # Split lines that begin with a date followed by extra text only if separated clearly by wide text
        cleaned = _clean_token_text(text)
        if not cleaned:
            continue
        words.append(
            OCRWord(
                text=cleaned,
                left=left,
                top=top,
                width=width,
                height=height,
                confidence=conf,
            )
        )
    return words


def _clean_token_text(text: str) -> str:
    """Normalize harmless OCR punctuation artifacts without altering digits."""
    cleaned = text.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
    cleaned = cleaned.strip("|¦[]")
    return re.sub(r"\s+", " ", cleaned).strip()


def _clean_amount_token(text: str) -> str:
    """Clean minor OCR noise inside a monetary token while refusing to invent digits."""
    cleaned = _clean_token_text(text)
    cleaned = cleaned.replace(" ", "")
    # Common trailing punctuation artifact
    cleaned = cleaned.rstrip(".,;:") if cleaned.endswith((".,", ";", ":")) else cleaned
    return cleaned


def _join_amount_words(words: list[OCRWord]) -> tuple[str, bool]:
    """Join the OCR words of one money cell. Returns (text, is_ambiguous).

    Symbols, signs and DR/CR may be separate words. Two pieces containing digits are
    joined only when they are adjacent, split at a separator and end in two decimals.
    """
    joined = ""
    ambiguous = False
    previous: OCRWord | None = None
    for word in words:
        text = _clean_token_text(word.text)
        # Digits separated by a space inside one box may be two different numbers.
        ambiguous = ambiguous or bool(re.search(r"[0-9]\s+[0-9]", text))
        if previous and re.search(r"[0-9]", joined) and re.search(r"[0-9]", text):
            combined = joined + text
            ambiguous = ambiguous or not (
                word.left - previous.right <= max(word.height, previous.height) * 0.5
                and (joined[-1] in ",." or text[0] in ",.")
                and re.search(r"[0-9]\.[0-9]{2}(?![0-9])", combined)
                and _looks_like_money(combined)
            )
        joined += text
        previous = word
    if ambiguous:
        return " ".join(_clean_token_text(w.text) for w in words), True
    return _clean_amount_token(joined), False


def _looks_like_money(text: str) -> bool:
    value, _, _ = parse_decimal_amount(_clean_token_text(text))
    return value is not None and value.is_finite()


def _looks_like_date(text: str) -> bool:
    cleaned = _clean_token_text(text)
    if not _DATE_LIKE_RE.match(cleaned):
        return False
    return any(
        parse_transaction_date(cleaned, day_first=order) is not None for order in (True, False)
    )


def _is_row_date(text: str) -> bool:
    """A transaction date, with or without a year."""
    return _looks_like_date(text) or is_yearless_date(_clean_token_text(text))


def _split_date_column(col_words: dict[str, list[OCRWord]]) -> None:
    """Move description words that fell inside the date column into the description."""
    words = col_words.get("date", [])
    # Longest date first, so "02 January 2026" is never cut before its year.
    for end in range(len(words), 0, -1):
        text = " ".join(w.text for w in words[:end])
        if _is_row_date(text) or (
            _MONTH_NAME_DATE_RE.fullmatch(text) and parse_transaction_date(text) is not None
        ):
            col_words["date"] = words[:end]
            col_words.setdefault("description", [])[:0] = words[end:]
            return


def group_words_into_lines(words: list[OCRWord]) -> list[list[OCRWord]]:
    """Group OCR tokens into visual table rows by vertical center proximity."""
    if not words:
        return []

    heights = [w.height for w in words if w.height > 2]
    median_h = statistics.median(heights) if heights else 16.0
    y_tolerance = max(6.0, median_h * 0.62)

    sorted_words = sorted(words, key=lambda w: (w.y_center, w.left))
    lines: list[list[OCRWord]] = []
    line_centers: list[float] = []

    for word in sorted_words:
        best_idx = -1
        best_dist = float("inf")
        # Check recent lines first (since sorted by y_center)
        for idx in range(len(lines) - 1, max(-1, len(lines) - 8), -1):
            dist = abs(word.y_center - line_centers[idx])
            if dist <= y_tolerance and dist < best_dist:
                best_dist = dist
                best_idx = idx
        if best_idx >= 0:
            lines[best_idx].append(word)
            # Update running average y_center for the row
            line_centers[best_idx] = sum(w.y_center for w in lines[best_idx]) / len(lines[best_idx])
        else:
            lines.append([word])
            line_centers.append(word.y_center)

    # Sort tokens left-to-right within each line and sort lines top-to-bottom
    paired = sorted(zip(line_centers, lines, strict=True), key=lambda pair: pair[0])
    result_lines: list[list[OCRWord]] = []
    for _cy, line in paired:
        ordered = sorted(line, key=lambda w: w.left)
        result_lines.append(_merge_split_date_tokens(ordered))
    return result_lines


def _merge_split_date_tokens(line: list[OCRWord]) -> list[OCRWord]:
    """Rejoin date tokens split mid-date by OCR (e.g. '2026-' + '02-02' -> '2026-02-02')."""
    if len(line) < 2:
        return line

    merged: list[OCRWord] = []
    idx = 0
    while idx < len(line):
        curr = line[idx]
        if idx + 1 < len(line):
            nxt = line[idx + 1]
            gap = nxt.left - curr.right
            max_gap = max(curr.height, nxt.height) * 0.5
            if gap <= max_gap:
                candidate = None
                if curr.text.rstrip().endswith(("-", "/", ".")):
                    candidate = f"{curr.text.strip()}{nxt.text.strip()}"
                elif re.fullmatch(r"\d{4}", curr.text.strip()) and re.fullmatch(
                    r"\d{1,2}[-/\.]\d{1,2}", nxt.text.strip()
                ):
                    sep = "-" if "-" in nxt.text else ("/" if "/" in nxt.text else ".")
                    candidate = f"{curr.text.strip()}{sep}{nxt.text.strip()}"
                elif re.fullmatch(r"\d{4}", curr.text.strip()) and nxt.text.strip().startswith(
                    ("-", "/", ".")
                ):
                    candidate = f"{curr.text.strip()}{nxt.text.strip()}"
                if candidate and _looks_like_date(candidate):
                    left = min(curr.left, nxt.left)
                    top = min(curr.top, nxt.top)
                    right = max(curr.right, nxt.right)
                    bottom = max(curr.bottom, nxt.bottom)
                    merged.append(
                        OCRWord(
                            text=candidate,
                            left=left,
                            top=top,
                            width=right - left,
                            height=bottom - top,
                            confidence=min(curr.confidence, nxt.confidence),
                        )
                    )
                    idx += 2
                    continue
        merged.append(curr)
        idx += 1
    return merged


def _match_header_field(cell_text: str) -> str | None:
    norm = normalize_header_text(cell_text)
    if not norm:
        return None
    for field_name, aliases in HEADER_ALIASES.items():
        if field_name in {"currency", "type", "amount"}:
            continue
        for alias in aliases:
            if norm == alias:
                return field_name
    for field_name, aliases in HEADER_ALIASES.items():
        if field_name in {"currency", "type", "amount"}:
            continue
        for alias in aliases:
            if len(alias) >= 4 and re.search(rf"\b{re.escape(alias)}\b", norm):
                return field_name
    # Also handle "amount" if no debit/credit column matches
    for alias in HEADER_ALIASES["amount"]:
        if norm == alias:
            return "amount"
    return None


def detect_ocr_column_layout(line: list[OCRWord]) -> ColumnLayout | None:
    """Detect a bank statement header row and capture pixel bounds for each column."""
    if len(line) < 3:
        return None

    # First try matching individual OCR boxes directly
    matched: dict[str, tuple[float, float, float]] = {}
    used: set[int] = set()

    for idx, word in enumerate(line):
        field_name = _match_header_field(word.text)
        if field_name and field_name not in matched:
            matched[field_name] = (word.left, word.x_center, word.right)
            used.add(idx)

    # Also try adjacent pairs (e.g. "Transaction" + "Date" or "Closing" + "Balance")
    for idx in range(len(line) - 1):
        if idx in used or (idx + 1) in used:
            continue
        gap = line[idx + 1].left - line[idx].right
        if gap > max(line[idx].height, line[idx + 1].height) * 2.5:
            continue
        combined = f"{line[idx].text} {line[idx + 1].text}"
        field_name = _match_header_field(combined)
        if field_name and field_name not in matched:
            left = line[idx].left
            right = line[idx + 1].right
            matched[field_name] = (left, (left + right) / 2.0, right)
            used.add(idx)
            used.add(idx + 1)

    if not is_valid_header_mapping({k: idx for idx, k in enumerate(matched.keys())}):
        return None

    ordered_fields = sorted(matched.keys(), key=lambda name: matched[name][1])
    header_y = sum(w.y_center for w in line) / len(line)
    median_h = statistics.median([w.height for w in line if w.height > 2] or [16.0])
    return ColumnLayout(
        columns=matched,
        ordered_fields=ordered_fields,
        header_y=header_y,
        median_height=median_h,
    )


def _calibrate_numeric_anchors(
    lines: list[list[OCRWord]],
    layout: ColumnLayout,
    start_line_idx: int,
) -> dict[str, float]:
    """Refine right-aligned column anchors for debit/credit/balance/reference using body rows.

    Handles bank statements where header labels are centered while numbers are right-aligned
    and accounts for minor camera skew.
    """
    bounds = layout.bounds()
    anchors: dict[str, float] = {
        name: layout.columns[name][2] for name in layout.ordered_fields
    }
    numeric_cols = [c for c in ("debit", "credit", "balance", "amount") if c in bounds]
    if not numeric_cols:
        return anchors

    samples: dict[str, list[float]] = {c: [] for c in numeric_cols}
    for line in lines[start_line_idx:]:
        joined = " ".join(w.text for w in line)
        if _FOOTER_SKIP_RE.search(joined):
            break
        if detect_ocr_column_layout(line) is not None:
            continue
        for word in line:
            if _looks_like_money(word.text):
                # Prefer nearest right edge among numeric columns within reasonable band
                for col in numeric_cols:
                    x_min, x_max = bounds[col]
                    if x_min <= word.x_center < x_max:
                        samples[col].append(word.right)
                        break

    for col in numeric_cols:
        if samples[col]:
            anchors[col] = statistics.median(samples[col])
    return anchors


def _assign_word_to_column(word: OCRWord, layout: ColumnLayout) -> str:
    """Assign an OCR token to its best matching column using header intervals and numeric anchors."""
    bounds = layout.bounds()
    # Check money tokens against refined right-edge anchors first when right-aligned
    if _looks_like_money(word.text):
        numeric_cols = [c for c in ("debit", "credit", "balance", "amount") if c in layout.columns]
        if numeric_cols:
            # Find column whose header interval OR right-edge anchor is closest
            best_col = None
            best_dist = float("inf")
            for col in numeric_cols:
                anchor = layout.right_anchors.get(col, layout.columns[col][2])
                dist = abs(word.right - anchor)
                if dist < best_dist:
                    best_dist = dist
                    best_col = col
            if best_col is not None:
                # Guard against reference numbers near the Ref column being misclassified as Withdrawals
                if "reference" in layout.columns and best_col == "debit":
                    ref_center = layout.columns["reference"][1]
                    debit_left = layout.columns["debit"][0]
                    # Pure integers without decimal point near Ref column belong to Ref
                    cleaned = _clean_amount_token(word.text)
                    if "." not in cleaned and "," not in cleaned and word.x_center < (ref_center + debit_left) / 2.0 + 18:
                        return "reference"
                # Ensure word is not way left of the earliest numeric column (e.g. inside Description)
                first_num_col = numeric_cols[0]
                first_num_min = bounds[first_num_col][0]
                if word.x_center >= first_num_min - 25:
                    return best_col

    # Default interval assignment by x_center
    for name in layout.ordered_fields:
        x_min, x_max = bounds[name]
        if x_min <= word.x_center < x_max:
            return name
    return layout.ordered_fields[-1]


def _estimate_row_confidence(
    words: list[OCRWord],
    col_words: dict[str, list[OCRWord]],
) -> float:
    """Compute conservative confidence using the minimum across critical date/amount tokens.

    Using the minimum ensures a single low-confidence digit (e.g. an uncertain debit amount)
    always flags the row for manual review instead of being masked by high-confidence neighbors.
    """
    critical: list[float] = []
    for key in ("date", "debit", "credit", "amount", "balance"):
        for w in col_words.get(key, []):
            critical.append(w.confidence)
    if critical:
        return min(critical)
    if words:
        return min(w.confidence for w in words)
    return 0.0


def _split_date_and_remainder(word: OCRWord) -> tuple[str, str]:
    """Handle OCR boxes where a date and the start of description are merged."""
    m = _HEADER_DATE_LINE_RE.match(word.text) or YEARLESS_PREFIX_RE.match(word.text)
    if not m or not _is_row_date(m.group(1)):
        return "", word.text
    date_part = m.group(1)
    rest = word.text[m.end():].strip()
    return date_part, rest


def reconstruct_statement_from_words(
    pages_words: list[tuple[int, list[OCRWord]]],
    *,
    low_confidence_threshold: int = 70,
    engine_used: str = "",
) -> OCRTableResult:
    """Reconstruct bank statement rows across one or more OCR-processed pages."""
    active_layout: ColumnLayout | None = None
    rows: list[RawTransactionRow] = []
    warnings: list[ValidationWarning] = []
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None
    low_conf_rows = 0
    row_counter = 0
    all_confidences: list[float] = []
    prev_y_center: float | None = None
    prev_page: int | None = None
    all_lines: list[str] = []

    for page_num, words in pages_words:
        lines = group_words_into_lines(words)
        if not lines:
            continue

        for line_idx, line in enumerate(lines):
            joined = " ".join(w.text for w in line)
            if not joined.strip():
                continue
            all_lines.append(joined)

            # Detect or refresh repeated header rows across pages
            detected_layout = detect_ocr_column_layout(line)
            if detected_layout is not None:
                detected_layout.right_anchors = _calibrate_numeric_anchors(
                    lines,
                    detected_layout,
                    line_idx + 1,
                )
                active_layout = detected_layout
                prev_y_center = None
                prev_page = page_num
                continue

            if active_layout is None:
                continue

            if _FOOTER_SKIP_RE.search(joined):
                # Skip footer/summary lines and do not treat them as continuation descriptions
                continue

            col_words: dict[str, list[OCRWord]] = {f: [] for f in active_layout.ordered_fields}
            for word in line:
                col_name = _assign_word_to_column(word, active_layout)
                col_words.setdefault(col_name, []).append(word)

            # Support merged "DATE DESCRIPTION" box in the first column
            if "date" in col_words and col_words["date"]:
                first_date_word = col_words["date"][0]
                date_part, remainder = _split_date_and_remainder(first_date_word)
                if date_part and remainder:
                    col_words["date"][0] = OCRWord(
                        text=date_part,
                        left=first_date_word.left,
                        top=first_date_word.top,
                        width=first_date_word.width * 0.4,
                        height=first_date_word.height,
                        confidence=first_date_word.confidence,
                    )
                    col_words.setdefault("description", []).insert(
                        0,
                        OCRWord(
                            text=remainder,
                            left=first_date_word.left + first_date_word.width * 0.4,
                            top=first_date_word.top,
                            width=first_date_word.width * 0.6,
                            height=first_date_word.height,
                            confidence=first_date_word.confidence,
                        ),
                    )

            _split_date_column(col_words)
            raw_date = " ".join(w.text for w in col_words.get("date", [])).strip()
            raw_desc = " ".join(w.text for w in col_words.get("description", [])).strip()
            raw_ref = " ".join(w.text for w in col_words.get("reference", [])).strip()
            cells = {
                name: _join_amount_words(col_words.get(name, []))
                for name in ("debit", "credit", "amount", "balance")
            }
            raw_debit, raw_credit, raw_amount, raw_balance = (text for text, _ in cells.values())
            unclear_amounts = [
                f"{name} '{text}'"
                for name, (text, ambiguous) in cells.items()
                if ambiguous and name != "balance"
            ]
            unclear_balance = cells["balance"][1]

            # If a non-money token landed inside reference/description, guard cleanly
            if raw_ref and not _REF_TOKEN_RE.match(raw_ref.replace(" ", "")):
                raw_desc = f"{raw_desc} {raw_ref}".strip()
                raw_ref = ""

            has_valid_date = bool(raw_date and _is_row_date(raw_date))
            has_money = bool(raw_debit or raw_credit or raw_amount)
            has_balance = bool(raw_balance)
            desc_and_joined = f"{raw_desc} {joined}"

            # Opening / Previous balance row — record separately, NEVER emit as a transaction
            if _OPENING_BALANCE_RE.search(desc_and_joined):
                if any(ambiguous for _, ambiguous in cells.values()):
                    warnings.append(
                        ValidationWarning(
                            code="ocr_ambiguous_balance",
                            message="Opening balance could not be read safely; left empty.",
                        )
                    )
                    continue
                bal_val, bal_marker, _ = parse_decimal_amount(raw_balance or raw_credit or raw_amount)
                if bal_val is not None and not bal_val.is_nan():
                    opening_balance = -abs(bal_val) if bal_marker == "debit" else bal_val
                continue

            # Explicit closing balance summary row — capture, NEVER emit as a transaction
            if _CLOSING_BALANCE_RE.search(desc_and_joined) and not has_money:
                if unclear_balance:
                    closing_balance = None
                    warnings.append(
                        ValidationWarning(
                            code="ocr_ambiguous_balance",
                            message="Closing balance could not be read safely; left empty.",
                        )
                    )
                    continue
                bal_val, bal_marker, _ = parse_decimal_amount(raw_balance)
                if bal_val is not None and not bal_val.is_nan():
                    closing_balance = -abs(bal_val) if bal_marker == "debit" else bal_val
                continue

            line_y = sum(w.y_center for w in line) / len(line)

            # Multi-line description continuation (no date, no money, no balance, close to prior row)
            if (
                not has_valid_date
                and not has_money
                and not has_balance
                and raw_desc
                and rows
                and prev_page == page_num
                and prev_y_center is not None
                and (line_y - prev_y_center) <= active_layout.median_height * 2.4
            ):
                prior = rows[-1]
                prior.raw_description = f"{prior.raw_description} {raw_desc}".strip()
                prev_y_center = line_y
                continue

            # Skip stray non-transaction header/metadata lines without date or money
            if not has_valid_date and not has_money:
                continue

            # Clean non-monetary noise from debit/credit/balance cells
            if not unclear_amounts and raw_debit and not _looks_like_money(raw_debit):
                warnings.append(
                    ValidationWarning(
                        row_number=row_counter + 1,
                        code="ocr_uncertain_amount",
                        message="OCR read an uncertain debit value; please review this row.",
                    )
                )
            if not unclear_amounts and raw_credit and not _looks_like_money(raw_credit):
                warnings.append(
                    ValidationWarning(
                        row_number=row_counter + 1,
                        code="ocr_uncertain_amount",
                        message="OCR read an uncertain credit value; please review this row.",
                    )
                )

            row_counter += 1
            if unclear_balance:
                raw_balance = ""
                closing_balance = None  # do not report an earlier row's balance as closing
                warnings.append(
                    ValidationWarning(
                        row_number=row_counter,
                        code="ocr_ambiguous_balance",
                        message="Balance could not be read safely; left empty.",
                    )
                )
            row_conf = _estimate_row_confidence(line, col_words)
            all_confidences.append(row_conf)

            if row_conf < low_confidence_threshold:
                low_conf_rows += 1
                warnings.append(
                    ValidationWarning(
                        row_number=row_counter,
                        code="low_ocr_confidence",
                        message=(
                            f"Low OCR confidence ({row_conf:.0f}%) on page {page_num}; "
                            "manual review recommended."
                        ),
                    )
                )

            rows.append(
                RawTransactionRow(
                    row_number=row_counter,
                    raw_date=raw_date or None,
                    raw_description=raw_desc or None,
                    raw_reference=raw_ref or None,
                    raw_debit=raw_debit or None,
                    raw_credit=raw_credit or None,
                    raw_amount=raw_amount or None,
                    raw_balance=raw_balance or None,
                    source_page=page_num,
                    ocr_confidence=round(row_conf, 2),
                    amount_issue=(
                        f"Could not read one amount from {', '.join(unclear_amounts)}."
                        if unclear_amounts
                        else None
                    ),
                )
            )
            prev_y_center = line_y
            prev_page = page_num

            if raw_balance:
                bal_val, bal_marker, _ = parse_decimal_amount(raw_balance)
                if bal_val is not None and not bal_val.is_nan():
                    closing_balance = -abs(bal_val) if bal_marker == "debit" else bal_val

    warnings.extend(apply_statement_period(rows, all_lines))
    stated_closing, conflicting_closing = find_stated_closing(all_lines)
    if stated_closing is not None:
        closing_balance = stated_closing
    elif conflicting_closing:
        closing_balance = None

    avg_conf = (sum(all_confidences) / len(all_confidences)) if all_confidences else None
    return OCRTableResult(
        rows=rows,
        warnings=warnings,
        opening_balance=opening_balance,
        closing_balance=closing_balance,
        low_confidence_rows=low_conf_rows,
        engine_used=engine_used,
        average_confidence=round(avg_conf, 2) if avg_conf is not None else None,
        stated_closing=stated_closing,
        conflicting_closing=conflicting_closing,
        all_lines=all_lines,
    )


def extract_ocr_words_for_pages(
    pdf_path: Path,
    page_indices: list[int],
    config: OCRConfig,
) -> tuple[list[tuple[int, list[OCRWord]]], str]:
    """Render target PDF pages via PyMuPDF and extract OCR word boxes locally."""
    engine_name, tesseract_path = resolve_ocr_engine(config)
    pages_words: list[tuple[int, list[OCRWord]]] = []

    for page_idx in page_indices:
        try:
            image = render_pdf_page_to_image(pdf_path, page_idx, dpi=config.dpi)
            if engine_name == "tesseract" and tesseract_path:
                words = _run_tesseract(image, tesseract_path, config.language)
            else:
                words = _run_rapidocr(image)
        except OCREngineUnavailableError:
            raise
        except Exception as exc:
            logger.warning("Local OCR failed on page %d: %s", page_idx + 1, type(exc).__name__)
            raise OCRProcessingError(
                f"Local OCR failed while reading page {page_idx + 1}."
            ) from exc

        pages_words.append((page_idx + 1, words))

    return pages_words, engine_name


def extract_transactions_with_ocr(
    pdf_path: Path,
    page_indices: list[int],
    config: OCRConfig | None = None,
) -> OCRTableResult:
    """End-to-end local OCR pipeline for scanned PDF pages."""
    effective_config = config or OCRConfig()

    def run(run_config: OCRConfig) -> OCRTableResult:
        pages_words, engine_name = extract_ocr_words_for_pages(pdf_path, page_indices, run_config)
        return reconstruct_statement_from_words(
            pages_words,
            low_confidence_threshold=run_config.low_confidence_threshold,
            engine_used=engine_name,
        )

    def check(candidate: OCRTableResult):
        return reconcile(
            candidate.rows,
            candidate.opening_balance,
            candidate.stated_closing,
            candidate.conflicting_closing,
        )

    result = run(effective_config)
    outcome = check(result)
    # Accept the first engine outright only when it is proven complete and fully readable.
    proven = (
        outcome.reconciled
        and result.stated_closing is not None
        and outcome.usable_rows == len(result.rows)
    )
    if (
        not proven
        and effective_config.engine == "auto"
        and result.engine_used == "tesseract"
        and _rapidocr_available()
    ):
        try:
            other = run(replace(effective_config, engine="rapidocr"))
        except (OCREngineUnavailableError, OCRProcessingError):
            if not result.rows:
                raise
        else:
            other_outcome = check(other)

            def rank(candidate: OCRTableResult, checked) -> tuple:
                return (
                    bool(candidate.rows),
                    checked.reconciled is True,
                    checked.usable_rows,
                    -checked.mismatches,
                )

            # Ties keep the first engine.
            if rank(other, other_outcome) > rank(result, outcome):
                result, outcome = other, other_outcome

    if not result.rows:
        raise OCRProcessingError(
            "Local OCR completed, but no recognizable bank statement header or transaction rows could be reconstructed."
        )
    if outcome.reconciled is None:
        result.warnings.append(
            ValidationWarning(
                code="ocr_reconciliation_unavailable",
                message="Balances needed to check this statement were not found; please review it.",
            )
        )
    elif not outcome.reconciled:
        result.warnings.append(
            ValidationWarning(
                code="ocr_reconciliation_failed",
                message="Transactions do not add up to the statement balances; please review it.",
            )
        )
    return result
