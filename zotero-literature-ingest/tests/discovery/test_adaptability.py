import copy
import pytest
import discovery as d
from test_discovery import CR, Client, plan, decisions_for
import fulltext_locations as f


def test_crossref_earliest_actual_publication():
    row = copy.deepcopy(CR)
    row['published-online'] = {'date-parts': [[2023, 12, 1]]}
    row['published-print'] = {'date-parts': [[2024, 5, 2]]}
    assert d.parse_crossref(row)['date'] == '2023-12-01'


def test_exact_window_rejects_outside_candidate(tmp_path):
    p = dict(plan(), start_date='2024-05-03', end_date='2024-05-09')
    result = d.search(p, tmp_path/'search', Client())
    assert result['papers'][0]['date_scope'] == 'out_of_range'
    decisions = decisions_for(result)
    d.save(tmp_path/'decisions.json', decisions)
    with pytest.raises(ValueError, match='date'):
        d.select(tmp_path/'search/search_results.json', tmp_path/'decisions.json', tmp_path/'selected')


def test_partial_window_is_invalid():
    with pytest.raises(ValueError):
        d.plan_check(dict(plan(), start_date='2024-05-03'))


def test_epmc_search_identity_and_date_params():
    class EPMC:
        def get(self, url, params=None, xml=False):
            assert 'FIRST_PDATE:[2024-05-01 TO 2024-05-09]' in params['query']
            return {'hitCount': 1, 'resultList': {'result': [{'source': 'MED', 'id': '123',
                'doi': '10.1234/example', 'title': 'Example', 'firstPublicationDate': '2024-05-02',
                'pmcid': 'PMC123', 'abstractText': 'Abstract'}]}}
    rows, total, _ = d.fetch_source(EPMC(), 'europepmc', 'pancreatic cancer', 2024, 2024, 5,
                                   start_date='2024-05-01', end_date='2024-05-09')
    assert rows[0]['doi'] == '10.1234/example'
    assert rows[0]['pmcid'] == 'PMC123'
    assert total == 1


def test_pmc_versions_are_not_ranked_by_highest_number():
    class PMC:
        def get(self, url, params=None, xml=False):
            if 'ebi.ac.uk' in url:
                return {'resultList': {'result': [{'doi': '10.1234/x', 'pmcid': 'PMC123'}]}}
            if xml:
                return '<ListBucketResult>' + ''.join('<Contents><Key>PMC123.'+str(v)+'/PMC123.'+str(v)+'.'+ext+'</Key></Contents>' for v in [1,2] for ext in ['json','pdf']) + '</ListBucketResult>'
            v = 1 if '.1/' in url else 2
            return {'doi': '10.1234/x', 'pmcid': 'PMC123', 'version': v, 'is_manuscript': v==2,
                    'pdf_url': 's3://pmc-oa-opendata/PMC123.'+str(v)+'/PMC123.'+str(v)+'.pdf'}
    rows, errors = f.pmc_locations(PMC(), '10.1234/x')
    assert not errors
    assert [r['pmc_version'] for r in rows] == [1,2]
    assert rows[0]['version_hint'] == 'publishedVersion'
    assert rows[1]['version_hint'] == 'acceptedVersion'
    assert not f.partition_by_hosts(rows, ['ecva.net'])['supported']


def test_publisher_link_identity_and_actual_suffix():
    page = 'https://publisher.example/article/10.1234/x'
    raw = '<a href="/content/pdf/10.1234/x_reference.pdf">Download PDF</a>'
    rows = f.publisher_locations(raw, page, '10.1234/x')
    assert rows[0]['url'].endswith('_reference.pdf')
    assert rows[0]['access_confirmed'] is False
    with pytest.raises(ValueError, match='mismatch'):
        f.publisher_locations('<meta name="citation_doi" content="10.1234/wrong">'+raw, page, '10.1234/x')


def test_resolve_cli_enables_pmc(monkeypatch, tmp_path):
    observed = {}
    def resolve(*args, **kwargs):
        observed.update(kwargs)
        return {}
    monkeypatch.setattr(d, 'resolve', resolve)
    assert d.main(['resolve','--input',str(tmp_path/'input.json'),'--out',str(tmp_path/'out')]) == 0
    assert observed['use_pmc'] is True


def test_resolve_pmc_integration(monkeypatch, tmp_path):
    d.save(tmp_path/'input.json', {'papers': [{'record_id':'P1', 'zotero_item':{'DOI':'10.1234/x'}}]})
    c = d.candidate('https://pmc-oa-opendata.s3.amazonaws.com/PMC123.1/PMC123.1.pdf',
                    'pmc_cloud', 'https://example.org/metadata', True, 'publishedVersion')
    monkeypatch.setattr(f, 'pmc_locations', lambda client, doi: ([c], []))
    d.resolve(tmp_path/'input.json', tmp_path/'out', Client(), use_unpaywall=False,
              use_openalex=False, use_pmc=True)
    result = d.load(tmp_path/'out/resolved_input.json')
    assert result['papers'][0]['candidates'][0]['provider'] == 'pmc_cloud'


def test_unknown_day_cannot_pass_exact_window(tmp_path):
    p = dict(plan(), start_date='2024-05-01', end_date='2024-05-09')
    assert d.date_scope({'date':'2024-05'}, p) == 'unknown'
    row = {'date':'2024-05-02','source_observations':[{'date':'2023-12-01'}]}
    assert d.date_scope(row, p) == 'out_of_range'


def test_publisher_external_link_is_not_implicitly_approved():
    rows = f.publisher_locations('<meta name="citation_doi" content="10.1234/x">'
          '<meta name="citation_pdf_url" content="https://other.example/paper.pdf">',
          'https://publisher.example/article', '10.1234/x')
    assert rows == []
