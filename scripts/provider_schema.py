"""The public GitHub provider schema is data, never a provider invocation."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SHA256 = "85f5eeb018214e5253adf1d48e4508044ae8324cc83243b77a593c6134ca4d73"


def load_schema(path=None):
    raw = (Path(path) if path is not None else ROOT / '.cache/github-schema.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != SCHEMA_SHA256:
        raise ValueError('Pinned provider schema checksum mismatch')
    return json.loads(raw)
