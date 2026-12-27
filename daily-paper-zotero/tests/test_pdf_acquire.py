"""Offline tests for source discovery and single-request PDF transfer."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pdf_acquire

DOI = "10.1007/s00423-026-04353-3"


class DiscoveryTests(unittest.TestCase):
    def test_openalex_oa_locations_match_doi(self):
        raw = json.dumps({"doi": "https://doi.org/" + DOI,
                          "best_oa_location": {"is_oa": True, "pdf_url": "https://archive.test/one.pdf"},
                          "locations": [{"is_oa": True, "pdf_url": "https://archive.test/one.pdf"},
                                        {"is_oa": False, "pdf_url": "https://publisher.test/locked.pdf"}]}).encode()
        self.assertEqual(pdf_acquire.openalex_pdf_urls(raw, DOI), ["https://archive.test/one.pdf"])
        with self.assertRaisesRegex(ValueError, "mismatch"):
            pdf_acquire.openalex_pdf_urls(raw, "10.5555/other")

    def test_pmc_s3_list_uses_actual_versioned_pdf_key(self):
        raw = b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Contents><Key>PMC13717413.1/PMC13717413.1.xml</Key></Contents><Contents><Key>PMC13717413.1/PMC13717413.1.pdf</Key></Contents></ListBucketResult>'
        self.assertEqual(pdf_acquire.pmc_pdf_url(raw, "PMC13717413"),
                         "https://pmc-oa-opendata.s3.amazonaws.com/PMC13717413.1/PMC13717413.1.pdf")

    def test_springer_follows_download_button_not_guessed_name(self):
        page = "https://link.springer.com/article/" + DOI
        raw = ('<a href="/content/pdf/' + DOI + '_reference.pdf">Download PDF</a>'
               '<a href="/content/pdf/' + DOI + '.pdf">Citation</a>').encode()
        self.assertEqual(pdf_acquire.springer_pdf_urls(raw, page, DOI),
                         ["https://link.springer.com/content/pdf/" + DOI + "_reference.pdf"])


class _Response(io.BytesIO):
    def __init__(self, body, status, headers):
        super().__init__(body)
        self.status = status
        self.headers = headers

    def geturl(self):
        return "https://archive.test/paper.pdf"


class FetchTests(unittest.TestCase):
    def test_powershell_access_denial_preserves_http_status(self):
        class Failed:
            returncode = 1
            stderr = b"The remote server returned an error: (403) Forbidden."

        with tempfile.TemporaryDirectory() as temp:
            with patch.object(pdf_acquire.subprocess, "run", return_value=Failed()):
                with self.assertRaises(pdf_acquire.urllib.error.HTTPError) as caught:
                    pdf_acquire._powershell_get("https://archive.test/paper.pdf",
                                                Path(temp) / "paper.pdf.download", 0, 30)
        self.assertEqual(caught.exception.code, 403)

    def test_powershell_range_resume_preserves_exact_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "paper.pdf"
            Path(temp, "paper.pdf.part").write_bytes(b"%PDF-abc")

            def one_get(_url, chunk, offset, _timeout):
                self.assertEqual(offset, 8)
                chunk.write_bytes(b"def%%EOF")
                return 206, "bytes 8-15/16"

            with patch.object(pdf_acquire, "_powershell_get", side_effect=one_get):
                result = pdf_acquire.fetch_once("https://archive.test/paper.pdf", target,
                                                transport="powershell")
            self.assertEqual(target.read_bytes(), b"%PDF-abcdef%%EOF")
            self.assertEqual(result["transport"], "powershell")

    def test_range_resume_must_match_offset_and_total(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "paper.pdf"
            part = Path(temp) / "paper.pdf.part"
            part.write_bytes(b"%PDF-abc")
            response = _Response(b"def%%EOF", 206, {"Content-Range": "bytes 8-15/16"})
            with patch.object(pdf_acquire, "open_public", return_value=response) as opener:
                result = pdf_acquire.fetch_once("https://archive.test/paper.pdf", target, transport="urllib")
            self.assertEqual(opener.call_args.kwargs["headers"]["Range"], "bytes=8-")
            self.assertEqual(target.read_bytes(), b"%PDF-abcdef%%EOF")
            self.assertEqual(result["resumed_from"], 8)

    def test_html_is_never_promoted_to_pdf(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "paper.pdf"
            response = _Response(b"<html>challenge%%EOF", 200, {"Content-Length": "20"})
            with patch.object(pdf_acquire, "open_public", return_value=response):
                with self.assertRaisesRegex(ValueError, "not a PDF"):
                    pdf_acquire.fetch_once("https://archive.test/paper.pdf", target, transport="urllib")
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
