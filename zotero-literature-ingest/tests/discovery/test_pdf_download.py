import json
import hashlib
from pathlib import Path
import pytest
import pdf_download as p

DOI = '10.1234/example'
URL = 'https://publisher.example/paper.pdf'


def test_budget_shared_with_native_and_unknown_blocks(tmp_path):
    ledger = tmp_path/'ledger.json'
    a = p.reserve(ledger, DOI, 'zotero_native', 'add_by_identifier')
    with pytest.raises(ValueError, match='unresolved'):
        p.reserve(ledger, DOI, 'local', URL)
    p.complete(ledger, DOI, a, 'failed', 'No attachment after confirmed failure')
    for _ in range(2):
        a = p.reserve(ledger, DOI, 'local', URL)
        p.complete(ledger, DOI, a, 'failed', 'Timeout')
    with pytest.raises(ValueError, match='budget'):
        p.reserve(ledger, DOI, 'local', URL)


def test_denied_host_blocks_retry_not_independent_oa_repository(tmp_path):
    ledger = tmp_path/'ledger.json'
    a = p.reserve(ledger, DOI, 'local', URL)
    p.complete(ledger, DOI, a, 'access_denied', 'HTTP 403')
    with pytest.raises(ValueError, match='blocked'):
        p.reserve(ledger, DOI, 'local', URL)
    assert p.reserve(ledger, DOI, 'local', 'https://repository.example/paper.pdf') == 2


class Response:
    def __init__(self, status, headers, chunks):
        self.status_code = status; self.headers = headers; self.chunks = chunks
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def iter_content(self, size):
        for c in self.chunks:
            if isinstance(c, Exception): raise c
            yield c


class Session:
    def __init__(self, response): self.response = response; self.calls = []
    def get(self, url, **kwargs): self.calls.append((url, kwargs)); return self.response
    def close(self): pass


def partial(dest, data, url=URL, etag='"version-1"'):
    dest.with_suffix('.pdf.part').write_bytes(data)
    p.save_json(dest.with_suffix('.pdf.part.json'), {'url':url, 'doi':DOI, 'etag':etag, 'total':16,
                                                   'sha256':hashlib.sha256(data).hexdigest()})


def test_resume_binds_url_and_strong_etag(tmp_path):
    dest = tmp_path/'paper.pdf'; partial(dest, b'%PDF-abc')
    s = Session(Response(206, {'Content-Range':'bytes 8-15/16', 'ETag':'"version-1"'}, [b'def%%EOF']))
    p.transfer(URL, DOI, dest, session=s)
    assert s.calls[0][1]['headers']['If-Range'] == '"version-1"'
    assert dest.with_suffix('.pdf.part').read_bytes() == b'%PDF-abcdef%%EOF'


def test_new_url_does_not_append_old_bytes(tmp_path):
    dest = tmp_path/'paper.pdf'; partial(dest, b'old', url='https://other.example/paper.pdf')
    s = Session(Response(200, {'Content-Length':'11'}, [b'%PDF-%%EOF\n']))
    p.transfer(URL, DOI, dest, session=s)
    assert 'Range' not in s.calls[0][1]['headers']
    assert dest.with_suffix('.pdf.part').read_bytes() == b'%PDF-%%EOF\n'


def test_changed_validator_never_appends(tmp_path):
    dest = tmp_path/'paper.pdf'; partial(dest, b'%PDF-abc')
    s = Session(Response(206, {'Content-Range':'bytes 8-15/16','ETag':'"version-2"'}, [b'def%%EOF']))
    with pytest.raises(ValueError, match='validator'):
        p.transfer(URL, DOI, dest, session=s)
    assert dest.with_suffix('.pdf.part').read_bytes() == b'%PDF-abc'


def test_truncated_pdf_not_promoted(tmp_path):
    dest = tmp_path/'paper.pdf'
    s = Session(Response(200, {'Content-Length':'100'}, [b'%PDF-truncated']))
    with pytest.raises(ValueError, match='Incomplete'):
        p.transfer(URL, DOI, dest, session=s)
    assert not dest.exists()


def test_redirect_is_not_hidden_request(tmp_path):
    s = Session(Response(302, {'Location':'https://cdn.example/paper.pdf'}, []))
    with pytest.raises(p.HttpFailure) as e:
        p.transfer(URL, DOI, tmp_path/'paper.pdf', session=s)
    assert e.value.status == 302
    assert len(s.calls) == 1


def make_pdf(path, text):
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
    writer=PdfWriter(); page=writer.add_blank_page(width=600,height=800)
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),
                           NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
    stream=DecodedStreamObject(); stream.set_data(f'BT /F1 12 Tf 50 700 Td ({text}) Tj ET'.encode())
    page[NameObject('/Contents')]=writer._add_object(stream)
    writer.write(path)


def test_pdf_identity_prefix_is_not_exact_match(tmp_path):
    path=tmp_path/'paper.pdf'; make_pdf(path,DOI+'2')
    assert p.verify_pdf(path,DOI)['doi_matched'] is False
    make_pdf(path, 'Article DOI: '+DOI)
    result=p.verify_pdf(path,DOI)
    assert result['doi_matched'] and result['pages']==result['text_pages']==1
    assert result['zotero_saved'] is False


def test_html_and_unreadable_body_not_success(tmp_path):
    path=tmp_path/'paper.pdf'; path.write_text('<html>Verification required</html>')
    with pytest.raises(ValueError, match='Not a PDF'):
        p.verify_pdf(path,DOI)
    make_pdf(path,'')
    assert p.verify_pdf(path,DOI)['text_pages']==0


def test_server_200_restarts_resume_without_duplicate_bytes(tmp_path):
    dest=tmp_path/'paper.pdf'; partial(dest,b'old')
    s=Session(Response(200,{'Content-Length':'3'},[b'new']))
    result=p.transfer(URL,DOI,dest,session=s)
    assert result['resumed_from']==0
    assert dest.with_suffix('.pdf.part').read_bytes()==b'new'


def test_auto_changes_source_after_failure_and_stops_on_success(tmp_path,monkeypatch,capsys):
    ledger=tmp_path/'ledger.json'; locations=tmp_path/'locations.json'
    urls=[URL,'https://repository.example/paper.pdf','https://third.example/paper.pdf']
    p.save_json(locations,{'doi':DOI,'candidates':[{'url':u,'access_confirmed':True,'version_hint':'publishedVersion'} for u in urls]})
    calls=[]
    def fake_download(ledger,doi,url,dest):
        calls.append(url); a=p.reserve(ledger,doi,'local',url)
        outcome='failed' if len(calls)==1 else 'success'
        p.complete(ledger,doi,a,outcome,'Mock transfer result')
        return {'outcome':outcome,'zotero_saved':False}
    monkeypatch.setattr(p,'download_once',fake_download)
    assert p.main(['auto','--ledger',str(ledger),'--doi',DOI,'--locations',str(locations),'--output',str(tmp_path/'p.pdf')])==0
    assert calls==urls[:2]


def test_unconfirmed_and_submitted_locations_are_not_auto_downloaded(tmp_path):
    path=tmp_path/'locations.json'
    p.save_json(path,{'doi':DOI,'candidates':[
        {'url':URL,'access_confirmed':False,'version_hint':'publishedVersion'},
        {'url':URL,'access_confirmed':True,'version_hint':'submittedVersion'}]})
    assert p.location_candidates(path,DOI)==[]
