"""Parser factory registry for selecting statement parsers by file type."""

from app.services.extraction.base_parser import BaseStatementParser, ExtractionError
from app.services.extraction.csv_parser import CSVStatementParser
from app.services.extraction.excel_parser import ExcelStatementParser
from app.services.extraction.pdf_parser import PDFStatementParser

_PARSER_REGISTRY: dict[str, type[BaseStatementParser]] = {
    "csv": CSVStatementParser,
    "xlsx": ExcelStatementParser,
    "xls": ExcelStatementParser,
    "pdf": PDFStatementParser,
}


def get_parser(file_type: str, **kwargs: object) -> BaseStatementParser:
    """Return a parser instance for the normalized file type (e.g. 'pdf', 'csv', 'xlsx', 'xls')."""
    normalized = file_type.lower().lstrip(".")
    parser_cls = _PARSER_REGISTRY.get(normalized)
    if parser_cls is None:
        raise ExtractionError(f"No parser registered for file type '{normalized}'.")
    if normalized == "pdf" and kwargs:
        return parser_cls(**kwargs)  # type: ignore[arg-type]
    return parser_cls()


def supported_file_types() -> tuple[str, ...]:
    """Return supported statement file types."""
    return tuple(sorted(_PARSER_REGISTRY.keys()))
