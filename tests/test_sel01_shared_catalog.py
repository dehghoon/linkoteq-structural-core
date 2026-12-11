import base64
import hashlib
import json
import lzma
import tempfile
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parents[1] / 'packages' / 'python'))
from linkoteq_shared_catalog import verify_catalog, verify_legacy_cisc_bundle, require_engineering_scope, CatalogIntegrityError

COMMIT = 'a'*40
DATA = b'{"sections":[{"id":"S1","name":"W"},{"id":"S2","name":"L"}]}'
def manifest(data=DATA, status='reference-only'):
    return dict(schema_revision=1,core_commit=COMMIT,catalog_id='CISC',catalog_version='test-1',
                record_key='sections',record_count=2,payload_sha256=hashlib.sha256(data).hexdigest(),status=status)

class CatalogTests(unittest.TestCase):
    def test_valid(self): self.assertEqual(len(verify_catalog(DATA,manifest(),expected_core_commit=COMMIT,expected_catalog_id='CISC').records),2)
    def test_approved_gate(self):
        with self.assertRaises(CatalogIntegrityError): require_engineering_scope(verify_catalog(DATA,manifest(),expected_core_commit=COMMIT,expected_catalog_id='CISC'))
        require_engineering_scope(verify_catalog(DATA,manifest(status='approved-for-scope'),expected_core_commit=COMMIT,expected_catalog_id='CISC'))
    def test_sha(self):
        with self.assertRaises(CatalogIntegrityError): verify_catalog(DATA+b' ', manifest(),expected_core_commit=COMMIT,expected_catalog_id='CISC')
    def test_wrong_core(self):
        with self.assertRaises(CatalogIntegrityError): verify_catalog(DATA,manifest(),expected_core_commit='b'*40,expected_catalog_id='CISC')
    def test_duplicate(self):
        data=b'{"sections":[{"id":"X"},{"id":"X"}]}'
        with self.assertRaises(CatalogIntegrityError): verify_catalog(data,manifest(data),expected_core_commit=COMMIT,expected_catalog_id='CISC')
    def test_duplicate_key(self):
        data=b'{"sections":[{"id":"X","id":"Y"},{"id":"Z"}]}'
        with self.assertRaises(CatalogIntegrityError): verify_catalog(data,manifest(data),expected_core_commit=COMMIT,expected_catalog_id='CISC')
    def test_nonfinite(self):
        data=b'{"sections":[{"id":"X","n":1e309},{"id":"Z"}]}'
        with self.assertRaises(CatalogIntegrityError): verify_catalog(data,manifest(data),expected_core_commit=COMMIT,expected_catalog_id='CISC')
    def test_count(self):
        m=manifest();m['record_count']=3
        with self.assertRaises(CatalogIntegrityError): verify_catalog(DATA,m,expected_core_commit=COMMIT,expected_catalog_id='CISC')
    def test_utf8(self):
        data=b'\xff'+DATA
        with self.assertRaises(CatalogIntegrityError): verify_catalog(data,manifest(data),expected_core_commit=COMMIT,expected_catalog_id='CISC')
    def test_bad_id(self):
        data=b'{"sections":[{"id":""},{"id":"Z"}]}'
        with self.assertRaises(CatalogIntegrityError): verify_catalog(data,manifest(data),expected_core_commit=COMMIT,expected_catalog_id='CISC')
    def test_unsafe_integer(self):
        data=b'{"sections":[{"id":"X","n":9007199254740993},{"id":"Z"}]}'
        with self.assertRaises(CatalogIntegrityError): verify_catalog(data,manifest(data),expected_core_commit=COMMIT,expected_catalog_id='CISC')
    def test_legacy_cisc_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);comp=lzma.compress(DATA)
            (root/'001.xzpart').write_bytes(base64.b64encode(comp));
            legacy=dict(compression='xz',encoding='base64',xz_sha256=hashlib.sha256(comp).hexdigest(),
                        normalized_json_sha256=hashlib.sha256(DATA).hexdigest(), record_count=2)
            (root/'manifest.json').write_text(json.dumps(legacy))
            self.assertEqual(len(verify_legacy_cisc_bundle(root, expected_normalized_sha256=legacy['normalized_json_sha256'])['sections']),2)
            (root/'001.xzpart').write_text('AAAA')
            with self.assertRaises(CatalogIntegrityError): verify_legacy_cisc_bundle(root, expected_normalized_sha256=legacy['normalized_json_sha256'])

if __name__=='__main__': unittest.main()
