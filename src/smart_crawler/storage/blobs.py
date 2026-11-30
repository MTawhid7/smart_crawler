"""Content-addressed blob store: raw bytes stored once, under their SHA-256."""

from __future__ import annotations

import gzip
import hashlib
import os
import re
import secrets
from pathlib import Path

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class BlobStore:
    """Stores gzip-compressed blobs at root/ab/cd/<sha256>.gz."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def path_for(self, sha256: str) -> Path:
        if not _SHA256.match(sha256):
            raise ValueError(f"not a SHA-256 hex digest: {sha256!r}")
        return self._root / sha256[:2] / sha256[2:4] / f"{sha256}.gz"

    def put(self, data: bytes) -> str:
        """Store data and return its SHA-256. Atomic and idempotent."""
        digest = hashlib.sha256(data).hexdigest()
        path = self.path_for(digest)
        if path.exists():
            return digest
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
        with open(tmp, "wb") as handle:
            handle.write(gzip.compress(data, mtime=0))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        return digest

    def get(self, sha256: str) -> bytes:
        """Return the blob's bytes; KeyError if absent, ValueError if corrupted."""
        path = self.path_for(sha256)
        if not path.exists():
            raise KeyError(sha256)
        data = gzip.decompress(path.read_bytes())
        if hashlib.sha256(data).hexdigest() != sha256:
            raise ValueError(f"blob {sha256} is corrupted: its content has a different hash")
        return data
