import hashlib
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from src.contracts.chunk import Chunk, Provenance, SourceType

ROWS_PER_CHUNK = 25


def _chunk_id(doc_id: str, sheet_title: str, cell_range: str) -> str:
    key = f"{doc_id}:{sheet_title}:{cell_range}"
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def _row_to_text(headers: list[str], row: tuple) -> str:
    cells = []
    for header, value in zip(headers, row):
        if value is None:
            continue
        label = header if header else ""
        cells.append(f"{label}: {value}" if label else str(value))
    return "; ".join(cells)


def parse_xlsx(
    path: str | Path,
    doc_id: str,
    title: str | None = None,
    author: str | None = None,
    description: str | None = None,
) -> list[Chunk]:
    """Parse an XLSX into chunks carrying sheet name + cell-range provenance.

    Each chunk covers a contiguous block of data rows (under the header row),
    rendered as `Column: value` pairs so the model sees labeled data, while the
    citation resolves back to the exact `sheet!A2:F26`-style range.
    """
    path = Path(path)
    title = title or path.stem
    chunks: list[Chunk] = []

    workbook = load_workbook(path, read_only=True, data_only=True)
    for sheet in workbook.worksheets:
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            continue

        headers = [str(h) if h is not None else "" for h in rows[0]]
        data_rows = rows[1:]
        if not data_rows:
            continue

        max_col = len(headers)
        last_col_letter = get_column_letter(max_col) if max_col else "A"

        # Build a header line that names the document, sheet, and all columns so
        # the embedding has semantic context even for purely numeric rows.
        col_summary = ", ".join(h for h in headers if h)
        context_header = f'Document: "{title}" | Sheet: "{sheet.title}" | Columns: {col_summary}\n\n'

        for block_start in range(0, len(data_rows), ROWS_PER_CHUNK):
            block = data_rows[block_start : block_start + ROWS_PER_CHUNK]
            first_row_num = block_start + 2  # +1 for header, +1 for 1-based rows
            last_row_num = first_row_num + len(block) - 1
            cell_range = f"A{first_row_num}:{last_col_letter}{last_row_num}"

            rows_text = "\n".join(_row_to_text(headers, row) for row in block if any(v is not None for v in row))
            if not rows_text.strip():
                continue
            text = context_header + rows_text

            provenance = Provenance(
                doc_id=doc_id,
                source_type=SourceType.XLSX,
                title=title,
                author=author,
                description=description,
                sheet=sheet.title,
                cell_range=cell_range,
            )
            chunks.append(
                Chunk(
                    chunk_id=_chunk_id(doc_id, sheet.title, cell_range),
                    text=text,
                    provenance=provenance,
                )
            )

    return chunks
