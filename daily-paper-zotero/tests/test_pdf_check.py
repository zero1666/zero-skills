import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_pdf import check_pdf

class PDFHeaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'fixture.pdf'

    def test_pdf_header_is_not_full_validation(self):
        self.path.write_bytes(b'%PDF-1.7\nSynthetic header fixture, not a complete PDF.')
        r = check_pdf(self.path)
        self.assertTrue(r['file_readable']); self.assertTrue(r['pdf_header_valid'])
        self.assertEqual(r['scope'], 'local_file_bytes_and_header_only')

    def test_html_named_pdf_is_rejected(self):
        self.path.write_bytes(b'<html>Access denied</html>')
        self.assertFalse(check_pdf(self.path)['pdf_header_valid'])

    def test_missing_file(self):
        self.assertFalse(check_pdf(self.path)['file_readable'])

    def test_directory_is_not_file(self):
        self.assertFalse(check_pdf(Path(self.tmp.name))['file_readable'])

    def test_empty_file(self):
        self.path.write_bytes(b'')
        self.assertFalse(check_pdf(self.path)['pdf_header_valid'])

if __name__ == '__main__': unittest.main()
