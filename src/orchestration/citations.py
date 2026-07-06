import re

from src.contracts.chunk import Chunk

_CITATION_PATTERN = re.compile(r"\[(\d+)\]")


def build_context_block(chunks: list[Chunk]) -> str:
    """Render retrieved chunks as a numbered context block.

    The numbers are the only handle the model has for citing — it must answer
    using `[n]` markers that map 1:1 to this list, which `resolve_citations`
    then turns back into concrete source locations.
    """
    sections = []
    for index, chunk in enumerate(chunks, start=1):
        sections.append(f"[{index}] (source: {_describe(chunk)})\n{chunk.text}")
    return "\n\n".join(sections)


def resolve_citations(answer_text: str, chunks: list[Chunk]) -> list[Chunk]:
    """Map `[n]` markers in the answer back to the chunks that produced them.

    Returns the cited chunks in first-mention order, deduplicated. Out-of-range
    markers (model hallucinated a number) are silently dropped — they cannot
    resolve to a real source location, so they must not ship as citations.
    """
    seen: set[int] = set()
    resolved: list[Chunk] = []
    for match in _CITATION_PATTERN.finditer(answer_text):
        index = int(match.group(1))
        if index < 1 or index > len(chunks) or index in seen:
            continue
        seen.add(index)
        resolved.append(chunks[index - 1])
    return resolved


def _describe(chunk: Chunk) -> str:
    p = chunk.provenance
    if p.page is not None:
        return f"{p.title}, page {p.page}"
    if p.slide is not None:
        return f"{p.title}, slide {p.slide}"
    if p.sheet is not None:
        return f"{p.title}, sheet '{p.sheet}' {p.cell_range or ''}".strip()
    if p.url is not None:
        return f"{p.title} ({p.url})"
    return p.title
