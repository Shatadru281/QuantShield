"""Portable source identity for measured artifacts (independent of Git checkout)."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path


@lru_cache(maxsize=1)
def source_sha256() -> str:
    root = Path(__file__).resolve().parent
    digest = sha256()
    for path in sorted(root.rglob('*.py')):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b'\0')
        digest.update(path.read_text(encoding='utf-8-sig').replace('\r\n', '\n').encode())
        digest.update(b'\0')
    return digest.hexdigest()
