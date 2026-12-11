/** SEL-01 draft transport only; never grants engineering approval. */
export type RecordKey = 'sections' | 'materials' | 'records';
export type Readiness = 'discovered' | 'reference-only' | 'geometry-verified' | 'engineering-reviewed' | 'approved-for-scope' | 'superseded' | 'withdrawn';
export interface CatalogManifest {
  schema_revision: 1;
  core_commit: string;
  catalog_id: string;
  catalog_version: string;
  record_key: RecordKey;
  record_count: number;
  payload_sha256: string;
  status: Readiness;
}
export interface CatalogSnapshot { manifest: CatalogManifest; records: ReadonlyArray<Record<string, unknown>>; payload_sha256: string }
export class CatalogIntegrityError extends Error { constructor(message: string) { super(message); this.name = 'CatalogIntegrityError'; } }
const required = ['schema_revision','core_commit','catalog_id','catalog_version','record_key','record_count','payload_sha256','status'];
const keys = ['sections','materials','records'];
const statuses = ['discovered','reference-only','geometry-verified','engineering-reviewed','approved-for-scope','superseded','withdrawn'];

/** Detect duplicate JSON keys before JSON.parse: JS otherwise silently overwrites them. */
export function strictParse(source: string): unknown {
  let i = 0;
  const fail = (reason: string): never => { throw new CatalogIntegrityError(reason); };
  const ws = (): void => { while (i < source.length && /[ \t\r\n]/.test(source[i])) i++; };
  const parseString = (): string => {
    ws(); if (source[i] !== '"') fail('string expected');
    const start = i++;
    while (i < source.length) {
      const c = source[i++];
      if (c === '\\') { if (i === source.length) fail('bad escape'); i++; }
      else if (c === '"') {
        let value: unknown;
        try { value = JSON.parse(source.slice(start,i)); } catch { fail('invalid JSON string'); }
        if (typeof value !== 'string') fail('invalid JSON string');
        return value as string;
      } else if (c.charCodeAt(0) < 0x20) fail('control character');
    }
    return fail('unterminated string');
  };
  const value = (depth: number): void => {
    if (depth > 100) fail('nesting limit'); ws(); const c = source[i];
    if (c === '"') { parseString(); return; }
    if (c === '{') {
      i++; ws(); const seen = new Set<string>(); if (source[i] === '}') { i++; return; }
      while (true) {
        const key = parseString(); if (seen.has(key)) fail('duplicate JSON key'); seen.add(key);
        ws(); if (source[i++] !== ':') fail('colon expected'); value(depth+1); ws();
        const sep = source[i++]; if (sep === '}') return; if (sep !== ',') fail('object separator');
      }
    }
    if (c === '[') {
      i++; ws(); if (source[i] === ']') { i++; return; }
      while (true) { value(depth+1); ws(); const sep = source[i++]; if (sep === ']') return; if (sep !== ',') fail('array separator'); }
    }
    const match = /^(?:true|false|null|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?)/.exec(source.slice(i));
    if (!match) return fail('JSON token');
    if (!['true','false','null'].includes(match[0])) {
      const numeric=Number(match[0]);
      if (!Number.isFinite(numeric)) fail('nonfinite number');
      if (!/[.eE]/.test(match[0]) && !Number.isSafeInteger(numeric)) fail('unsafe JSON integer');
    }
    i += match[0].length;
  };
  value(0); ws(); if (i !== source.length) fail('trailing data');
  try { return JSON.parse(source); } catch { return fail('invalid JSON'); }
}

export async function verifyCatalog(
  payload: Uint8Array, manifest: CatalogManifest, expectedCoreCommit: string,
  expectedCatalogId: string, maxBytes=5000000, maxRecords=100000,
): Promise<CatalogSnapshot> {
  if (!manifest || typeof manifest !== 'object' || Array.isArray(manifest) ||
      Object.keys(manifest).sort().join('|') !== [...required].sort().join('|'))
    throw new CatalogIntegrityError('invalid manifest fields');
  if (manifest.schema_revision !== 1 || !/^[0-9a-f]{40}$/.test(manifest.core_commit) ||
      manifest.core_commit !== expectedCoreCommit || manifest.catalog_id !== expectedCatalogId ||
      !manifest.catalog_id || typeof manifest.catalog_version !== 'string' || !manifest.catalog_version.trim() ||
      !keys.includes(manifest.record_key) || !/^[0-9a-f]{64}$/.test(manifest.payload_sha256) ||
      !statuses.includes(manifest.status) || !Number.isSafeInteger(manifest.record_count) ||
      manifest.record_count < 1 || manifest.record_count > maxRecords)
    throw new CatalogIntegrityError('invalid or unpinned manifest metadata');
  if (!(payload instanceof Uint8Array) || !payload.byteLength || payload.byteLength > maxBytes)
    throw new CatalogIntegrityError('invalid byte count');
  const digest = [...new Uint8Array(await crypto.subtle.digest('SHA-256', new Uint8Array(payload)))].map(v=>v.toString(16).padStart(2,'0')).join('');
  if (digest !== manifest.payload_sha256) throw new CatalogIntegrityError('SHA-256 mismatch');
  let decoded: string;
  try { decoded = new TextDecoder('utf-8',{fatal:true, ignoreBOM:true}).decode(payload); }
  catch { throw new CatalogIntegrityError('invalid UTF-8'); }
  const doc = strictParse(decoded);
  if (!doc || typeof doc !== 'object' || Array.isArray(doc)) throw new CatalogIntegrityError('invalid catalog envelope');
  const records = (doc as Record<string,unknown>)[manifest.record_key];
  if (!Array.isArray(records) || records.length !== manifest.record_count) throw new CatalogIntegrityError('record count mismatch');
  const ids = new Set<string>();
  for (const record of records) {
    if (!record || typeof record !== 'object' || Array.isArray(record) || typeof record.id !== 'string' ||
        !record.id.trim() || ids.has(record.id)) throw new CatalogIntegrityError('invalid or duplicate record id');
    ids.add(record.id);
  }
  return {manifest: {...manifest}, records, payload_sha256: digest};
}
export function requireEngineeringScope(snapshot: CatalogSnapshot): void {
  if (snapshot.manifest.status !== 'approved-for-scope') throw new CatalogIntegrityError('catalog is not approved for requested scope');
}
