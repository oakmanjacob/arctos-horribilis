from __future__ import annotations

import csv
import dataclasses
import io
import zipfile
from collections.abc import Mapping, Sequence

DEFAULT_UPLOAD_CHUNK_SIZE = 20_000


@dataclasses.dataclass(frozen=True)
class UploadFile:
    file_name: str
    content: str
    row_count: int


def chunk_rows(
    rows: Sequence[dict],
    chunk_size: int = DEFAULT_UPLOAD_CHUNK_SIZE,
) -> list[list[dict]]:
    if isinstance(chunk_size, bool) or chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer")
    if not rows:
        return []
    return [list(rows[i : i + chunk_size]) for i in range(0, len(rows), chunk_size)]


def rows_to_csv(
    rows: Sequence[Mapping[str, object]],
    fieldnames: Sequence[str] | None = None,
) -> str:
    if not rows and not fieldnames:
        return ""
    resolved_fieldnames = (
        list(fieldnames) if fieldnames is not None else list(rows[0].keys())
    )
    out = io.StringIO()
    writer = csv.DictWriter(
        out,
        fieldnames=resolved_fieldnames,
        quoting=csv.QUOTE_MINIMAL,
    )
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def build_upload_files(
    rows: Sequence[dict],
    base_name: str,
    chunk_size: int = DEFAULT_UPLOAD_CHUNK_SIZE,
) -> list[UploadFile]:
    """Split rows into CSV file payloads of at most ``chunk_size`` records each."""
    chunks = chunk_rows(rows, chunk_size=chunk_size)
    if not chunks:
        return []
    if len(chunks) == 1:
        return [
            UploadFile(
                file_name=f"{base_name}.csv",
                content=rows_to_csv(chunks[0]),
                row_count=len(chunks[0]),
            )
        ]
    width = len(str(len(chunks)))
    return [
        UploadFile(
            file_name=f"{base_name}_part{idx:0{width}d}.csv",
            content=rows_to_csv(chunk),
            row_count=len(chunk),
        )
        for idx, chunk in enumerate(chunks, start=1)
    ]


def build_zip_archive(files: Sequence[UploadFile]) -> bytes:
    """Package chunked CSV payloads into an in-memory ZIP archive."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for upload_file in files:
            zf.writestr(upload_file.file_name, upload_file.content.encode("utf-8"))
    return buf.getvalue()
