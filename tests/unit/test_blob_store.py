import gzip
import hashlib
from pathlib import Path

import pytest

from smart_crawler.storage.blobs import BlobStore


def test_put_returns_sha256_and_round_trips(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    data = b"<html>hello</html>"
    digest = store.put(data)
    assert digest == hashlib.sha256(data).hexdigest()
    assert store.get(digest) == data


def test_put_is_idempotent(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    first = store.put(b"same bytes")
    second = store.put(b"same bytes")
    assert first == second
    assert len([p for p in tmp_path.rglob("*") if p.is_file()]) == 1


def test_blob_is_gzip_on_disk(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    digest = store.put(b"compress me")
    path = store.path_for(digest)
    assert path == tmp_path / digest[:2] / digest[2:4] / f"{digest}.gz"
    assert gzip.decompress(path.read_bytes()) == b"compress me"


def test_get_missing_raises_key_error(tmp_path: Path) -> None:
    with pytest.raises(KeyError):
        BlobStore(tmp_path).get("0" * 64)


def test_corrupted_blob_raises_value_error(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    digest = store.put(b"original")
    store.path_for(digest).write_bytes(gzip.compress(b"tampered"))
    with pytest.raises(ValueError):
        store.get(digest)
