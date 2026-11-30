"""Exercise the real Requests proxy merge for classroom report submissions."""
import json
from urllib.parse import urlsplit

import pytest
import requests

from util import report_submission


@pytest.mark.parametrize('server_url', [
    'http://172.20.10.2:8000',
    'http://192.168.1.42:8000',
    'http://127.0.0.1:8000',
    'http://localhost:8000',
    'http://[::1]:8000',
    'http://labdrop.local:8000',
    'http://172.20.10.2:8000/test',
])
def test_lan_upload_bypasses_proxy_for_discovery_and_pdf(tmp_path, monkeypatch, server_url):
    config = tmp_path / 'client_config.json'
    config.write_text(json.dumps({'server_url': server_url}))
    pdf = tmp_path / 'report.pdf'
    pdf.write_bytes(b'%PDF-1.4\nsynthetic report\n%%EOF')
    student = {'class_id': '测试班级', 'student_id': 'LABDROP-TEST',
               'name': '测试学生', 'email': 'test@example.com'}
    ca_bundle = str(tmp_path / 'classroom-ca.pem')
    monkeypatch.setenv('REQUESTS_CA_BUNDLE', ca_bundle)
    monkeypatch.setattr(requests.sessions, 'get_environ_proxies',
                        lambda *args, **kwargs: {'http': 'http://bad-proxy:7890', 'all': 'http://bad-proxy:7890'})
    calls = []

    def send(adapter, request, **kwargs):
        calls.append((request, kwargs))
        response = requests.Response()
        response.url = request.url
        if kwargs.get('proxies'):
            response.status_code = 502
            response._content = b'Proxy cannot reach the classroom server'
        elif request.method == 'GET':
            response.status_code = 200
            response._content = json.dumps({'active_course_run_id': 'labdrop-test',
                                           'submission_email_supported': True}).encode()
        else:
            response.status_code = 201
            response._content = json.dumps({'submission_id': 'test-report', 'version': 1,
                                           'student_email': student['email']}).encode()
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', send)
    with requests.Session() as session:
        session.proxies = {'http': 'http://session-proxy:7890'}
        original_proxies = dict(session.proxies)
        receipt = report_submission.submit_pdf_report(pdf, student, 1, config_path=config, session=session)
        assert session.trust_env is True
        assert session.proxies == original_proxies
    assert receipt['submission_id'] == 'test-report'
    assert [request.url for request, _ in calls] == [
        server_url + '/api/v1/server-info', server_url + '/api/v1/submissions']
    assert all(not options['proxies'] and options['verify'] == ca_bundle for _, options in calls)
    assert b'LABDROP-TEST' in calls[1][0].body
    assert calls[1][0].headers['Idempotency-Key'].startswith('report-')


def test_public_server_keeps_configured_proxy_and_reports_502(tmp_path, monkeypatch):
    config = tmp_path / 'client_config.json'
    config.write_text(json.dumps({'server_url': 'https://lab.example.edu'}))
    pdf = tmp_path / 'report.pdf'
    pdf.write_bytes(b'%PDF-1.4\n%%EOF')
    monkeypatch.setattr(requests.sessions, 'get_environ_proxies',
                        lambda *args, **kwargs: {'https': 'http://proxy:7890'})

    def send(adapter, request, **kwargs):
        assert urlsplit(request.url).hostname == 'lab.example.edu'
        assert kwargs['proxies']['https'] == 'http://proxy:7890'
        response = requests.Response()
        response.status_code = 502
        response._content = b'Gateway unavailable'
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, 'send', send)
    with pytest.raises(report_submission.ReportSubmissionError, match='HTTP 502'):
        report_submission.submit_pdf_report(pdf, {'class_id': 'c', 'student_id': 's',
                                               'name': 'Student', 'email': 's@example.com'},
                                            1, config_path=config)
