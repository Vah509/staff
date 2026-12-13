"""Единый интерфейс источников файлов: локальная папка, Google Диск и т.д."""
from dataclasses import dataclass
from typing import Protocol


@dataclass
class SourceFile:
    id: str
    name: str
    is_folder: bool = False
    size: int | None = None
    mime: str | None = None
    modified: str | None = None


class Source(Protocol):
    def list(self, folder_id: str) -> list[SourceFile]: ...

    def download(self, file_id: str) -> bytes: ...

    def upload(self, folder_id: str, name: str, data: bytes, mime: str = "application/octet-stream") -> str: ...

    def trash(self, file_id: str) -> None: ...
    def move(self, file_id: str, new_folder_id: str, name: str | None = None) -> str: ...

    def create_folder(self, name: str, parent_id: str) -> str: ...


def ensure_folder(source: Source, parent_id: str, name: str) -> str:
    """Возвращает id подпапки, создаёт её, если нет (повторный вызов безопасен)."""
    for f in source.list(parent_id):
        if f.is_folder and f.name == name:
            return f.id
    return source.create_folder(name, parent_id)
