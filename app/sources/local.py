import shutil
from pathlib import Path

from app.sources.base import SourceFile


class LocalSource:
    """Источник на локальной папке. id файла = путь относительно базовой папки ("" = сама папка)."""

    def __init__(self, base: str | Path):
        self.base = Path(base).resolve()
        self.base.mkdir(parents=True, exist_ok=True)

    def _path(self, rel: str) -> Path:
        p = (self.base / rel).resolve()
        if p != self.base and self.base not in p.parents:
            raise ValueError("Путь вне рабочей папки")
        return p

    def _rel(self, p: Path) -> str:
        return p.relative_to(self.base).as_posix() if p != self.base else ""

    @staticmethod
    def _free_name(directory: Path, name: str) -> Path:
        target = directory / name
        n = 1
        while target.exists():
            target = directory / f"{Path(name).stem} ({n}){Path(name).suffix}"
            n += 1
        return target

    def list(self, folder_id: str = "") -> list[SourceFile]:
        items = []
        for p in sorted(self._path(folder_id).iterdir()):
            st = p.stat()
            items.append(SourceFile(self._rel(p), p.name, p.is_dir(), None if p.is_dir() else st.st_size))
        return items

    def download(self, file_id: str) -> bytes:
        return self._path(file_id).read_bytes()

    def upload(self, folder_id: str, name: str, data: bytes, mime: str = "application/octet-stream") -> str:
        target = self._free_name(self._path(folder_id), Path(name).name)
        target.write_bytes(data)
        return self._rel(target)

    def trash(self, file_id: str) -> None:
        bin_dir = self._path("") / ".trash"
        bin_dir.mkdir(exist_ok=True)
        src = self._path(file_id)
        shutil.move(str(src), str(self._free_name(bin_dir, src.name)))

    def move(self, file_id: str, new_folder_id: str, name: str | None = None) -> str:
        src = self._path(file_id)
        target = self._free_name(self._path(new_folder_id), Path(name or src.name).name)
        shutil.move(str(src), str(target))
        return self._rel(target)

    def create_folder(self, name: str, parent_id: str = "") -> str:
        p = self._path(parent_id) / Path(name).name
        p.mkdir(exist_ok=True)
        return self._rel(p)
