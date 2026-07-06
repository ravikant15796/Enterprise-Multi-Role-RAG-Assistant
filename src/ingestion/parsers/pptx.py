from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from src.contracts.chunk import Chunk, Provenance, SourceType
from src.ingestion.chunker import chunk_text
from src.ingestion.image_captioner import VertexImageCaptioner


def _text_frame_text(shape) -> str:
    return shape.text_frame.text.strip() if shape.has_text_frame else ""


def _table_text(shape) -> str:
    """Render a table shape as pipe-delimited rows."""
    rows = []
    for row in shape.table.rows:
        cells = [cell.text.strip() for cell in row.cells]
        line = " | ".join(c for c in cells if c)
        if line:
            rows.append(line)
    return "\n".join(rows)


def _chart_text(shape) -> str:
    """Extract chart title and all series values as readable text."""
    parts = []
    chart = shape.chart
    try:
        if chart.has_title:
            parts.append(f"Chart: {chart.chart_title.text_frame.text.strip()}")
    except Exception:
        pass
    for series in chart.series:
        try:
            name = series.name or "Values"
            values = [str(v) for v in series.values if v is not None]
            if values:
                parts.append(f"{name}: {', '.join(values)}")
        except Exception:
            continue
    return "\n".join(parts)


def _slide_text(slide) -> str:
    """Collect all readable text from a slide: text frames, tables, and charts."""
    parts = []
    for shape in slide.shapes:
        if shape.has_text_frame:
            t = _text_frame_text(shape)
            if t:
                parts.append(t)
        if shape.has_table:
            t = _table_text(shape)
            if t:
                parts.append(f"[Table]\n{t}")
        if shape.has_chart:
            t = _chart_text(shape)
            if t:
                parts.append(t)
    return "\n".join(parts)


def _speaker_notes(slide) -> str:
    if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
        return slide.notes_slide.notes_text_frame.text.strip()
    return ""


def _shape_images(shape):
    """Yield (image_bytes, mime_type) for picture shapes, recursing into groups."""
    if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
        yield shape.image.blob, shape.image.content_type
    elif shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        for child in shape.shapes:
            yield from _shape_images(child)


def _slide_images(slide):
    for shape in slide.shapes:
        yield from _shape_images(shape)


def parse_pptx(
    path: str | Path,
    doc_id: str,
    title: str | None = None,
    author: str | None = None,
    description: str | None = None,
    captioner: VertexImageCaptioner | None = None,
) -> list[Chunk]:
    """Parse a PPTX into chunks carrying slide-number provenance.

    Four content types are extracted per slide and chunked independently:
    - Body text (text frames)
    - Tables (rendered as pipe-delimited rows)
    - Chart data (title + series values)
    - Embedded pictures (captioned via Gemini multimodal)

    Keeping them as separate chunks ensures citations always resolve to one
    specific piece of content, never a blend.
    """
    path = Path(path)
    title = title or path.stem
    chunks: list[Chunk] = []

    presentation = Presentation(str(path))
    for slide_index, slide in enumerate(presentation.slides, start=1):
        provenance = Provenance(
            doc_id=doc_id,
            source_type=SourceType.PPTX,
            title=title,
            author=author,
            description=description,
            slide=slide_index,
        )

        body = _slide_text(slide)
        if body.strip():
            chunks.extend(chunk_text(body, provenance, section="body"))

        notes = _speaker_notes(slide)
        if notes.strip():
            chunks.extend(chunk_text(f"Speaker notes: {notes}", provenance, section="notes"))

        for image_index, (image_bytes, mime_type) in enumerate(_slide_images(slide), start=1):
            captioner = captioner or VertexImageCaptioner()
            try:
                caption = captioner.caption(image_bytes, mime_type)
                if caption.strip():
                    chunks.extend(
                        chunk_text(f"[Image] {caption}", provenance, section=f"image-{image_index}")
                    )
            except Exception:
                pass

    return chunks
