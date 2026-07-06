import io
from pathlib import Path

import pdfplumber

from src.contracts.chunk import Chunk, Provenance, SourceType
from src.ingestion.chunker import chunk_text
from src.ingestion.image_captioner import VertexImageCaptioner


def _page_as_png(page, resolution: int = 150) -> bytes:
    buf = io.BytesIO()
    page.to_image(resolution=resolution).original.save(buf, format="PNG")
    return buf.getvalue()


def parse_pdf(
    path: str | Path,
    doc_id: str,
    title: str | None = None,
    author: str | None = None,
    description: str | None = None,
    captioner: VertexImageCaptioner | None = None,
) -> list[Chunk]:
    """Parse a PDF into text + image chunks.

    Text is extracted per page. Pages that contain embedded images are also
    rendered as a full-page PNG and sent to the image captioner so charts,
    diagrams, and screenshot-only pages are not silently dropped.
    """
    path = Path(path)
    title = title or path.stem
    chunks: list[Chunk] = []

    with pdfplumber.open(path) as pdf:
        for page_index, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""

            # Extract tables separately — extract_text() drops or garbles tabular
            # data. Each table is serialised as labelled rows so the LLM can read
            # column values even when the PDF has no embedded text layer for them.
            tables = page.extract_tables() or []
            table_segments: list[str] = []
            for table in tables:
                if not table:
                    continue
                # Treat first row as header if it looks like one (non-empty strings)
                header = [str(c).strip() if c else "" for c in table[0]]
                has_header = any(h and not h.replace(".", "").replace(",", "").isdigit() for h in header)
                rows = table[1:] if has_header else table
                lines: list[str] = []
                for row in rows:
                    if not any(cell for cell in row):
                        continue
                    if has_header:
                        pairs = " | ".join(
                            f"{header[i]}: {str(cell).strip()}"
                            for i, cell in enumerate(row)
                            if i < len(header) and cell and str(cell).strip()
                        )
                        if pairs:
                            lines.append(pairs)
                    else:
                        lines.append(" | ".join(str(c).strip() for c in row if c and str(c).strip()))
                if lines:
                    table_segments.append("\n".join(lines))

            page_text = text
            if table_segments:
                page_text = (text + "\n\n[TABLE DATA]\n" + "\n\n".join(table_segments)).strip()

            provenance = Provenance(
                doc_id=doc_id,
                source_type=SourceType.PDF,
                title=title,
                author=author,
                description=description,
                page=page_index,
                bbox=[0.0, 0.0, float(page.width), float(page.height)],
            )

            if page_text.strip():
                chunks.extend(chunk_text(page_text, provenance))

            # Caption any page that carries embedded images (charts, diagrams,
            # scanned pages). Rendering the full page rather than individual
            # image streams captures overlaid text, axes, and legends together.
            if page.images:
                captioner = captioner or VertexImageCaptioner()
                try:
                    png = _page_as_png(page)
                    caption = captioner.caption(png, "image/png")
                    if caption.strip():
                        chunks.extend(
                            chunk_text(f"[Page visual] {caption}", provenance, section="image")
                        )
                except Exception:
                    pass  # never fail ingestion because of a single image

    return chunks
