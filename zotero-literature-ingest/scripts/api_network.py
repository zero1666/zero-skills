"""Fixed-host scholarly API transport with explicit system/static proxy support.
No automatic netrc credentials, browser cookies, redirects, or TLS bypass.
"""
from __future__ import annotations
import os
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit
import requests


class ScholarlySession(requests.Session):
    def __init__(self, allowed_hosts: Iterable[str]):
        super().__init__()
        self.trust_env = False
        self.allowed_hosts = frozenset(allowed_hosts)

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        try:
            target = urlsplit(url)
            permitted = (method.upper() == 'GET' and target.scheme == 'https'
                         and target.hostname in self.allowed_hosts
                         and target.port in (None, 443)
                         and not target.username and not target.password)
        except ValueError:
            permitted = False
        if not permitted:
            raise requests.exceptions.InvalidURL('Only allowlisted HTTPS scholarly GET endpoints are accepted')
        if kwargs.get('allow_redirects', False):
            raise requests.exceptions.InvalidURL('Scholarly API redirects are not enabled')
        selected = os.environ.get('FTI_DOWNLOAD_PROXY', '').strip()
        if not selected:
            selected = requests.utils.select_proxy(url, requests.utils.get_environ_proxies(url))
        if selected:
            try:
                proxy = urlsplit(selected)
                valid = proxy.scheme in ('http', 'https') and proxy.hostname and proxy.port != 0
            except ValueError:
                valid = False
            if not valid:
                raise requests.exceptions.InvalidURL('Configured proxy must be a static HTTP/HTTPS proxy')
        kwargs['proxies'] = {'https': selected} if selected else {}
        ca = os.environ.get('REQUESTS_CA_BUNDLE') or os.environ.get('CURL_CA_BUNDLE')
        if ca and not Path(ca).is_file():
            raise requests.exceptions.SSLError('Configured CA bundle is not a readable file')
        if kwargs.get('verify') is False:
            raise requests.exceptions.SSLError('TLS verification must not be disabled')
        kwargs['verify'] = ca or True
        kwargs['allow_redirects'] = False
        return super().request(method, url, **kwargs)
