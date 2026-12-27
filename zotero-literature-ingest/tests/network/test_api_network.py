import pytest
import requests
from api_network import ScholarlySession

@pytest.fixture
def send(monkeypatch):
    seen = {}
    def fake(self, method, url, **kwargs):
        seen.update(kwargs); seen['trust_env'] = self.trust_env
        return seen
    monkeypatch.setattr(requests.Session, 'request', fake)
    monkeypatch.delenv('FTI_DOWNLOAD_PROXY', raising=False)
    monkeypatch.delenv('REQUESTS_CA_BUNDLE', raising=False)
    monkeypatch.delenv('CURL_CA_BUNDLE', raising=False)
    monkeypatch.setattr(requests.utils, 'get_environ_proxies', lambda _: {})
    return seen

def test_direct_without_netrc(send):
    got = ScholarlySession(['api.crossref.org']).get('https://api.crossref.org/works', allow_redirects=False)
    assert got['proxies'] == {} and got['trust_env'] is False and got['verify'] is True

def test_environment_proxy(send, monkeypatch):
    monkeypatch.setattr(requests.utils, 'get_environ_proxies', lambda _: {'https':'http://127.0.0.1:8123'})
    got = ScholarlySession(['api.crossref.org']).get('https://api.crossref.org/works', allow_redirects=False)
    assert got['proxies'] == {'https':'http://127.0.0.1:8123'}

def test_explicit_existing_proxy(send, monkeypatch):
    monkeypatch.setenv('FTI_DOWNLOAD_PROXY','http://127.0.0.1:8123')
    assert ScholarlySession(['api.crossref.org']).get('https://api.crossref.org/works', allow_redirects=False)['proxies']

@pytest.mark.parametrize('url', ['http://api.crossref.org/works','https://127.0.0.1/works', 'https://evil.example/works','https://user:secret@api.crossref.org/works','https://api.crossref.org:8443/works'])
def test_refuse_other_targets(send, url):
    with pytest.raises(requests.exceptions.InvalidURL):
        ScholarlySession(['api.crossref.org']).get(url, allow_redirects=False)

def test_no_write(send):
    with pytest.raises(requests.exceptions.InvalidURL):
        ScholarlySession(['api.crossref.org']).post('https://api.crossref.org/works')

def test_no_redirect(send):
    with pytest.raises(requests.exceptions.InvalidURL):
        ScholarlySession(['api.crossref.org']).get('https://api.crossref.org/works',allow_redirects=True)

def test_no_tls_bypass(send):
    with pytest.raises(requests.exceptions.SSLError):
        ScholarlySession(['api.crossref.org']).get('https://api.crossref.org/works',verify=False,allow_redirects=False)

def test_bad_ca(send, monkeypatch):
    monkeypatch.setenv('REQUESTS_CA_BUNDLE','/nonexistent/ca.pem')
    with pytest.raises(requests.exceptions.SSLError):
        ScholarlySession(['api.crossref.org']).get('https://api.crossref.org/works',allow_redirects=False)
