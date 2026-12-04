"""Filesystem storage for original uploaded PDF files."""

from __future__ import annotations

import uuid
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
STORAGE_DIR = BACKEND_DIR / "storage"
_PAPERS_DIRECTORY_NAME = "papers"


class StorageError(Exception):
    """Raised when a PDF storage operation cannot be completed safely."""

    def __init__(
        self,
        message: str,
        *,
        write_error: OSError | None = None,
        cleanup_error: OSError | None = None,
    ) -> None:
        super().__init__(message)
        self.write_error = write_error
        self.cleanup_error = cleanup_error


def _resolved_papers_directory(storage_root: Path) -> tuple[Path, Path]:
    """Create and validate the papers directory beneath the configured root."""
    try:
        root = Path(storage_root).resolve()
        papers = root / _PAPERS_DIRECTORY_NAME
        if papers.is_symlink():
            raise StorageError("The papers storage directory cannot be a symbolic link.")
        papers.mkdir(parents=True, exist_ok=True)
        resolved_papers = papers.resolve(strict=True)
        if not resolved_papers.is_relative_to(root):
            raise StorageError("The papers storage directory escapes the storage root.")
        if papers.is_symlink():
            raise StorageError("The papers storage directory cannot be a symbolic link.")
        return root, resolved_papers
    except StorageError:
        raise
    except OSError as error:
        raise StorageError("Could not prepare the PDF storage directory.") from error


def _path_for_key(storage_key: str, papers_directory: Path) -> Path:
    """Validate a canonical storage key and resolve its file path safely."""
    if not isinstance(storage_key, str):
        raise StorageError("The storage key must be a string.")

    parts = storage_key.split("/")
    if len(parts) != 2 or parts[0] != _PAPERS_DIRECTORY_NAME or not parts[1].endswith(".pdf"):
        raise StorageError("The storage key is not a canonical papers UUID PDF key.")

    uuid_text = parts[1][:-4]
    try:
        parsed_uuid = uuid.UUID(uuid_text)
    except (ValueError, AttributeError) as error:
        raise StorageError("The storage key is not a canonical papers UUID PDF key.") from error
    if str(parsed_uuid) != uuid_text:
        raise StorageError("The storage key is not a canonical papers UUID PDF key.")

    candidate = papers_directory / f"{uuid_text}.pdf"
    try:
        if candidate.is_symlink():
            raise StorageError("A stored PDF path cannot be a symbolic link.")
        resolved_candidate = candidate.resolve(strict=False)
        if not resolved_candidate.is_relative_to(papers_directory):
            raise StorageError("The PDF path escapes the papers storage directory.")
    except OSError as error:
        raise StorageError("Could not validate the PDF storage path.") from error
    return candidate


def store_pdf(pdf_bytes: bytes, storage_root: Path = STORAGE_DIR) -> str:
    """Store PDF bytes and return a portable key such as ``papers/<uuid>.pdf``."""
    if not isinstance(pdf_bytes, bytes):
        raise StorageError("PDF contents must be bytes.")

    _, papers_directory = _resolved_papers_directory(storage_root)
    storage_key = f"papers/{uuid.uuid4()}.pdf"
    path = _path_for_key(storage_key, papers_directory)
    created = False
    try:
        stored_file = path.open("xb")
        created = True
        with stored_file:
            stored_file.write(pdf_bytes)
    except OSError as error:
        cleanup_error = None
        if created:
            try:
                path.unlink(missing_ok=True)
            except OSError as caught_cleanup_error:
                cleanup_error = caught_cleanup_error
        if cleanup_error is not None:
            raise StorageError(
                "Could not store the PDF, and its partial file could not be removed.",
                write_error=error,
                cleanup_error=cleanup_error,
            ) from error
        raise StorageError(
            "Could not store the PDF.", write_error=error
        ) from error
    return storage_key


def delete_pdf(storage_key: str, storage_root: Path = STORAGE_DIR) -> None:
    """Delete a stored PDF by its canonical relative storage key."""
    _, papers_directory = _resolved_papers_directory(storage_root)
    path = _path_for_key(storage_key, papers_directory)
    try:
        path.unlink(missing_ok=True)
    except OSError as error:
        raise StorageError("Could not delete the stored PDF.") from error
