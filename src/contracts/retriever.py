from typing import Protocol

from src.contracts.chunk import Chunk


class Retriever(Protocol):
    def search(self, query: str, k: int, filters: dict | None = None) -> list[Chunk]: ...
