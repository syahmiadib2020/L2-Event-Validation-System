"""Run with: python -m unittest discover -s tests -v"""

import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import pymupdf

import app as web
from backend import database as db

ROOT = Path(__file__).resolve().parents[1]
SUFFIXES = ['Active_Control', 'SWA_Indicator', 'Is_Crash', 'Airbag_Deploy']


class WebTests(unittest.TestCase):
    def setUp(self):
        self.original_db = db.DB_PATH
        self.original_hash = hashlib.sha256(Path(self.original_db).read_bytes()).hexdigest()
        self.temporary = tempfile.TemporaryDirectory(dir=ROOT / 'tests')
        db.DB_PATH = str(Path(self.temporary.name) / 'test.db')
        db.init_db()
        self.analyst = db.save_analyst('Test Analyst', 'TEST01')
        self.client = web.app.test_client()
        web.app.config['TESTING'] = True
        web.analyses.clear()
        self.client.get('/')
        with self.client.session_transaction() as session:
            self.headers = {'X-CSRF-Token': session['csrf_token']}

    def tearDown(self):
        db.DB_PATH = self.original_db
        self.temporary.cleanup()
        self.assertEqual(hashlib.sha256(Path(self.original_db).read_bytes()).hexdigest(), self.original_hash)

    def upload(self, prefix='SWA_01', **details):
        data = {'analyst_id': str(self.analyst), **details}
        data['signals'] = [(io.BytesIO((ROOT / 'sample_files' / f'{prefix}_{suffix}.csv').read_bytes()),
                            f'{prefix}_{suffix}.csv') for suffix in SUFFIXES]
        return self.client.post('/api/analyses', data=data, headers=self.headers)

    def test_pages_and_assets(self):
        for url in ['/', '/analysis', '/event-history', '/reports', '/static/css/style.css',
                    '/static/js/common.js', '/static/js/timeline.js', '/static/js/analysis.js',
                    '/static/js/history.js', '/static/js/reports.js']:
            with self.subTest(url=url):
                with self.client.get(url) as response:
                    self.assertEqual(response.status_code, 200)

    def test_all_sample_results_and_pdf_exports(self):
        baseline = json.loads((ROOT / 'tests' / 'baseline-results.json').read_text(encoding='utf-8'))
        for prefix, expected in baseline.items():
            with self.subTest(sample=prefix):
                response = self.upload(prefix)
                self.assertEqual(response.status_code, 201, response.json)
                actual = response.json['result']
                actual.pop('analysis_date')
                actual.pop('user_name')
                self.assertEqual(actual, expected)
                token = response.json['token']
                self.assertEqual(self.client.get(f'/api/analyses/{token}/report').status_code, 200)
                pdf = self.client.get(f'/api/analyses/{token}/pdf')
                self.assertEqual(pdf.status_code, 200)
                with pymupdf.open(stream=pdf.data, filetype='pdf') as document:
                    self.assertGreater(len(document), 0)

    def test_save_search_edit_report_and_delete(self):
        response = self.upload(event_id='<script>alert(1)</script>', vehicle_van='VAN01',
                               safer_email_time='2026-06-10T20:35:55', cdc_utc_time='2026-06-10T18:35:46')
        token = response.json['token']
        saved = self.client.post(f'/api/analyses/{token}/save', headers=self.headers)
        record_id = saved.json['id']
        duplicate = self.client.post(f'/api/analyses/{token}/save', headers=self.headers)
        self.assertEqual(duplicate.json['id'], record_id)
        self.assertEqual(len(db.get_all_events()), 1)
        records = self.client.get('/api/events?search=VAN01').json
        self.assertEqual(len(records), 1)
        self.assertNotIn('result_json', records[0])
        report = self.client.get(f'/api/events/{record_id}/report')
        self.assertNotIn(b'<script>alert(1)</script>', report.data)
        self.assertIn(b'&lt;script&gt;', report.data)
        updated = self.client.patch(f'/api/events/{record_id}', json={
            'event_id': 'EDITED', 'van_number': 'VAN02', 'notes': 'Reviewed',
            'onenote_link': 'example.com/notes', 'safer_email_time': '2026-06-10T20:36:00',
        }, headers=self.headers)
        self.assertEqual(updated.status_code, 200)
        record = db.get_event_by_id(record_id)
        self.assertEqual(record['onenote_link'], 'https://example.com/notes')
        payload = json.loads(record['result_json'])
        self.assertEqual(payload['event_id'], 'EDITED')
        self.assertEqual(payload['utc_gap_seconds'], 14)
        pdf = self.client.get(f'/api/events/{record_id}/pdf')
        self.assertEqual(pdf.status_code, 200)
        with pymupdf.open(stream=pdf.data, filetype='pdf') as document:
            self.assertIn('EDITED', ''.join(page.get_text() for page in document))
        self.assertEqual(self.client.get('/reports').status_code, 200)
        self.assertEqual(self.client.get('/').status_code, 200)
        deleted = self.client.post('/api/events/delete', json={'ids': [record_id]}, headers=self.headers)
        self.assertEqual(deleted.json['deleted'], 1)
        self.assertEqual(self.client.get(f'/api/events/{record_id}/report').status_code, 404)

    def test_session_ownership_csrf_and_discard(self):
        token = self.upload().json['token']
        other = web.app.test_client()
        other.get('/')
        self.assertEqual(other.get(f'/api/analyses/{token}/pdf').status_code, 404)
        self.assertEqual(self.client.post(f'/api/analyses/{token}/save').status_code, 403)
        self.assertEqual(self.client.delete(f'/api/analyses/{token}', headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get(f'/api/analyses/{token}/report').status_code, 404)

    def test_analysts(self):
        response = self.client.post('/api/analysts', json={'name': 'New Analyst', 'employee_id': 'TEST02'}, headers=self.headers)
        self.assertEqual(response.status_code, 201)
        response = self.client.post('/api/analysts', json={'name': 'Duplicate', 'employee_id': 'TEST02'}, headers=self.headers)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(len(db.get_all_analysts()), 2)

    def test_invalid_uploads_and_requests(self):
        self.assertEqual(self.upload(safer_email_time='not-a-date').status_code, 400)
        self.assertEqual(self.client.post('/api/analyses', data={'analyst_id': self.analyst}, headers=self.headers).status_code, 400)
        repeated = (ROOT / 'sample_files' / 'SWA_01_Active_Control.csv').read_bytes()
        response = self.client.post('/api/analyses', data={
            'analyst_id': str(self.analyst),
            'signals': [(io.BytesIO(repeated), f'duplicate_{n}.csv') for n in range(4)],
        }, headers=self.headers)
        self.assertEqual(response.status_code, 400)
        self.assertIn('Duplicate', response.json['error'])
        self.assertEqual(self.client.post('/api/events/delete', json={'ids': ['1']}, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post('/api/analysts', json=[], headers=self.headers).status_code, 400)
        response = self.upload(dashboard=(io.BytesIO(b'invalid'), 'invalid.pdf'))
        self.assertEqual(response.status_code, 400)

    def test_dashboard_pdf_with_graph(self):
        document = pymupdf.open()
        page = document.new_page()
        page.insert_text((30, 80), 'Any Signal')
        page.insert_text((30, 200), 'Hoo active based on')
        page.insert_text((30, 400), 'Active Control Nominal State, Warning')
        pdf_bytes = document.tobytes()
        document.close()
        response = self.upload(dashboard=(io.BytesIO(pdf_bytes), 'dashboard.pdf'))
        self.assertEqual(response.status_code, 201, response.json)
        self.assertTrue(response.json['result']['dashboard_images'])
        token = response.json['token']
        pdf = self.client.get(f'/api/analyses/{token}/pdf')
        self.assertEqual(pdf.status_code, 200)
        with pymupdf.open(stream=pdf.data, filetype='pdf') as document:
            self.assertTrue(any(page.get_images() for page in document))
        record_id = self.client.post(f'/api/analyses/{token}/save', headers=self.headers).json['id']
        self.assertEqual(self.client.get(f'/api/events/{record_id}/pdf').status_code, 200)

    def test_inspect_samples_patch_save_and_csv_export(self):
        # Inspect signal files
        inspect_resp = self.client.post('/api/inspect-files', data={
            'signals': [
                (io.BytesIO((ROOT / 'sample_files' / 'SWA_01_Active_Control.csv').read_bytes()), 'SWA_01_Active_Control.csv'),
                (io.BytesIO(b'bad,header\n1,2\n'), 'unknown.csv'),
            ],
        }, headers=self.headers)
        self.assertEqual(inspect_resp.status_code, 200)
        inspected = inspect_resp.json['files']
        self.assertTrue(inspected[0]['ok'])
        self.assertEqual(inspected[0]['slot'], 'active_control')
        self.assertFalse(inspected[1]['ok'])

        # Sample listing and sample analysis
        samples = self.client.get('/api/samples').json['samples']
        self.assertIn('SWA_01', samples)
        bad_sample = self.client.post('/api/analyses/sample', json={
            'prefix': '../secret', 'analyst_id': self.analyst,
        }, headers=self.headers)
        self.assertEqual(bad_sample.status_code, 400)

        sample_run = self.client.post('/api/analyses/sample', json={
            'prefix': 'SWA_01', 'analyst_id': self.analyst, 'event_id': 'EVT-01', 'vehicle_van': 'VAN-01',
        }, headers=self.headers)
        self.assertEqual(sample_run.status_code, 201)
        token = sample_run.json['token']

        # Non-destructive metadata patch
        patched = self.client.patch(f'/api/analyses/{token}', json={
            'event_id': '=EVT-PATCHED', 'vehicle_van': 'VAN-99',
            'safer_email_time': '2026-06-10T20:35:55', 'cdc_utc_time': '2026-06-10T18:35:46',
        }, headers=self.headers)
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json['result']['event_id'], '=EVT-PATCHED')
        self.assertEqual(patched.json['result']['utc_gap_seconds'], 9)

        # Save with inline notes and OneNote link
        saved = self.client.post(f'/api/analyses/{token}/save', json={
            'notes': 'Inline review note', 'onenote_link': 'onenote.example/page',
        }, headers=self.headers)
        self.assertEqual(saved.status_code, 200)
        record_id = saved.json['id']

        detail = self.client.get(f'/api/events/{record_id}').json
        self.assertEqual(detail['notes'], 'Inline review note')
        self.assertEqual(detail['onenote_link'], 'https://onenote.example/page')
        self.assertEqual(detail['cdc_utc_time'], '2026-06-10T18:35:46')

        # Edit CDC UTC time and verify recalculated gap
        edit_cdc = self.client.patch(f'/api/events/{record_id}', json={
            'cdc_utc_time': '2026-06-10T18:35:50',
        }, headers=self.headers)
        self.assertEqual(edit_cdc.status_code, 200)
        payload = json.loads(db.get_event_by_id(record_id)['result_json'])
        self.assertEqual(payload['utc_gap_seconds'], 5)

        # CSV export sanitizes leading formula characters
        csv_resp = self.client.get('/api/events/export.csv?search=VAN-99')
        self.assertEqual(csv_resp.status_code, 200)
        csv_text = csv_resp.data.decode('utf-8')
        self.assertIn("'=EVT-PATCHED", csv_text)
        self.assertIn('Inline review note', csv_text)


if __name__ == '__main__':
    unittest.main()
