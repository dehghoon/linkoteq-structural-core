"""SEL-01 draft shared Core catalog transport validator.

This never confers engineering approval. Verified exact bytes and reference status
are distinct from units, engineering checks, licensing and human acceptance.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import re
from typing import Any

_SHA = re.compile(r"^[0-9a-f]{64}$")
_COMMIT = re.compile(r"^[0-9a-f]{40}$")
_KEYS = {"sections", "materials", "records"}
_STATUSES = {"discovered", "reference-only", "geometry-verified", "engineering-reviewed", "approved-for-scope", "superseded", "withdrawn"}

class CatalogIntegrityError(ValueError):
    """Fail-closed catalog transport or identity validation."""

@dataclass(frozen=True)
class CatalogSnapshot:
    manifest: dict[str, Any]
    records: tuple[dict[str, Any], ...]
    payload_sha256: str


def _pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in items:
        if key in result:
            raise CatalogIntegrityError("duplicate JSON key")
        result[key] = value
    return result


def _finite_float(raw: str) -> float:
    value = float(raw)
    if not math.isfinite(value):
        raise CatalogIntegrityError("nonfinite JSON number")
    return value


def _reject_constant(raw: str) -> None:
    raise CatalogIntegrityError("nonfinite JSON constant")

def _safe_int(raw: str) -> int:
    value = int(raw)
    if abs(value) > 9007199254740991:
        raise CatalogIntegrityError("unsafe JSON integer")
    return value


def _load_json(raw: bytes) -> Any:
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_float=_finite_float, parse_int=_safe_int, parse_constant=_reject_constant)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise CatalogIntegrityError("invalid strict JSON: " + str(exc)) from exc


def verify_catalog(payload: bytes, manifest: dict[str, Any], *,
                   expected_core_commit: str, expected_catalog_id: str,
                   max_bytes: int = 5_000_000,
                   max_records: int = 100_000) -> CatalogSnapshot:
    """Verify trusted manifest pin and exact JSON record transport, no promotion.

    Caller must obtain manifest from an authenticated, reviewed source. This
    API accepts already decompressed bytes; compressed artifact check is separate.
    """
    if not isinstance(manifest, dict) or set(manifest) != {
        "schema_revision", "core_commit", "catalog_id", "catalog_version",
        "record_key", "record_count", "payload_sha256", "status"
    }:
        raise CatalogIntegrityError("invalid manifest fields")
    if (type(manifest["schema_revision"]) is not int or manifest["schema_revision"] != 1
        or not isinstance(manifest["core_commit"], str)
        or not _COMMIT.fullmatch(manifest["core_commit"])
        or manifest["core_commit"] != expected_core_commit
        or not isinstance(manifest["catalog_id"], str)
        or manifest["catalog_id"] != expected_catalog_id
        or not manifest["catalog_id"]
        or not isinstance(manifest["catalog_version"], str)
        or not manifest["catalog_version"].strip()
        or not isinstance(manifest["record_key"], str)
        or manifest["record_key"] not in _KEYS
        or not isinstance(manifest["payload_sha256"], str)
        or not _SHA.fullmatch(manifest["payload_sha256"])
        or not isinstance(manifest["status"], str)
        or manifest["status"] not in _STATUSES):
        raise CatalogIntegrityError("invalid or unpinned manifest metadata")
    count = manifest["record_count"]
    if type(count) is not int or not 0 < count <= max_records:
        raise CatalogIntegrityError("invalid record count")
    if (type(payload) is not bytes or type(max_bytes) is not int
        or not 0 < len(payload) <= max_bytes):
        raise CatalogIntegrityError("invalid byte count")
    digest = hashlib.sha256(payload).hexdigest()
    if digest != manifest["payload_sha256"]:
        raise CatalogIntegrityError("SHA-256 mismatch")
    doc = _load_json(payload)
    if not isinstance(doc, dict) or not isinstance(doc.get(manifest["record_key"]), list):
        raise CatalogIntegrityError("invalid catalog envelope")
    records = doc[manifest["record_key"]]
    if len(records) != count:
        raise CatalogIntegrityError("record count mismatch")
    ids: set[str] = set()
    for record in records:
        if (not isinstance(record, dict) or not isinstance(record.get("id"), str)
            or not record["id"].strip() or record["id"] in ids):
            raise CatalogIntegrityError("invalid or duplicate record id")
        ids.add(record["id"])
    return CatalogSnapshot(dict(manifest), tuple(records), digest)


def require_engineering_scope(snapshot: CatalogSnapshot) -> None:
    """Gate transport status; *does not* validate properties, units or design."""
    if snapshot.manifest["status"] != "approved-for-scope":
        raise CatalogIntegrityError("catalog is not approved for the requested scope")


def verify_legacy_cisc_bundle(directory: str | __import__('pathlib').Path, *,
                              expected_normalized_sha256: str) -> dict[str, Any]:
    """Legacy CISC transport integrity. No per-record engineering audit.

    Validates existing manifest compressed and normalized hashes and count.
    Does not change/replace the legacy SST13 release.
    """
    import base64
    import lzma
    from pathlib import Path
    root = Path(directory)
    if not isinstance(expected_normalized_sha256, str) or not _SHA.fullmatch(expected_normalized_sha256):
        raise CatalogIntegrityError('trusted expected normalized hash is required')
    try:
        manifest = _load_json((root / 'manifest.json').read_bytes())
        parts = sorted(root.glob('*.xzpart'))
        if not parts or not isinstance(manifest, dict) or manifest.get('compression') != 'xz' or manifest.get('encoding') != 'base64':
            raise CatalogIntegrityError('unsupported legacy CISC bundle')
        if not all(isinstance(manifest.get(k), str) and _SHA.fullmatch(manifest[k]) for k in ('xz_sha256','normalized_json_sha256')):
            raise CatalogIntegrityError('missing legacy CISC digest')
        if len(parts) > 512 or sum(p.stat().st_size for p in parts) > 10_000_000:
            raise CatalogIntegrityError('legacy CISC compressed input limit exceeded')
        if manifest['normalized_json_sha256'] != expected_normalized_sha256:
            raise CatalogIntegrityError('legacy CISC digest differs from trusted pin')
        encoded = b''.join(part.read_bytes().strip() for part in parts)
        compressed = base64.b64decode(encoded, validate=True)
        if hashlib.sha256(compressed).hexdigest() != manifest['xz_sha256']:
            raise CatalogIntegrityError('compressed CISC hash mismatch')
        decompress = lzma.LZMADecompressor(memlimit=32_000_000)
        decoded = decompress.decompress(compressed, max_length=5_000_001)
        if not decompress.eof or decompress.unused_data or len(decoded) > 5_000_000 or hashlib.sha256(decoded).hexdigest() != manifest['normalized_json_sha256']:
            raise CatalogIntegrityError('normalized CISC hash mismatch')
        doc = _load_json(decoded)
        if not isinstance(doc, dict) or not isinstance(doc.get('sections'), list):
            raise CatalogIntegrityError('CISC sections missing')
        if len(doc['sections']) != manifest.get('record_count') or type(manifest.get('record_count')) is not int:
            raise CatalogIntegrityError('legacy CISC record count mismatch')
        ids = set()
        for item in doc['sections']:
            if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not item['id'].strip() or item['id'] in ids:
                raise CatalogIntegrityError('duplicate CISC section id')
            ids.add(item['id'])
        return doc
    except (OSError, ValueError, UnicodeError, EOFError, lzma.LZMAError) as exc:
        if isinstance(exc, CatalogIntegrityError):
            raise
        raise CatalogIntegrityError('invalid legacy CISC bundle: ' + str(exc)) from exc
