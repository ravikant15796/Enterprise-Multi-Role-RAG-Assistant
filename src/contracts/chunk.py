from enum import Enum

from pydantic import BaseModel


class SourceType(str, Enum):
    PDF = "pdf"
    PPTX = "pptx"
    XLSX = "xlsx"


class Provenance(BaseModel):
    doc_id: str
    source_type: SourceType
    title: str
    author: str | None = None
    description: str | None = None
    page: int | None = None
    slide: int | None = None
    sheet: str | None = None
    cell_range: str | None = None
    bbox: list[float] | None = None
    url: str | None = None


class Chunk(BaseModel):
    chunk_id: str
    text: str
    provenance: Provenance
