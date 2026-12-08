"""Safe, optional notebook navigation after a successful report receipt."""
from html import escape
import json
import re
from urllib.parse import urljoin, urlsplit, parse_qs


def open_assessment_after_upload(response, *, trusted_origin, display_html, open_browser, remote_kernel=False):
    result={'opened':False,'fallback_url':None,'assessment_available':False}
    if response.status_code not in (200,201):return result
    try:
        data=response.json(); raw=data.get('assessment_url','')
        base=urlsplit(trusted_origin); url=urlsplit(urljoin(trusted_origin,raw))
        query=parse_qs(url.query,keep_blank_values=True)
        if (base.scheme not in ('http','https') or (url.scheme,url.netloc)!=(base.scheme,base.netloc)
            or url.username or url.password or '\\' in raw or url.fragment or url.path not in ('/quiz','/test/quiz')
            or set(query)!={'course_run_id','experiment_id'} or any(len(v)!=1 or not re.fullmatch(r'[A-Za-z0-9_-]+',v[0]) for v in query.values())):
            return result
        login_token=data.get('assessment_login_token')
        if login_token is not None and (not isinstance(login_token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{32,128}',login_token)):
            return result
        target=url.geturl()
        if login_token:
            # Fragments are not sent to the HTTP server or included in referrers.
            target+='#login_token='+login_token
        result.update(fallback_url=target,assessment_available=bool(data.get('assessment_available')))
        display_html('<p><a href="'+escape(target,quote=True)+'" target="_blank" rel="noopener">进入在线答题（自动登录）</a></p>')
        if remote_kernel and result['assessment_available']:
            display_html('<script>window.open('+json.dumps(target).replace('<','\\u003c')+',"_blank","noopener");</script>')
        elif result['assessment_available']:
            try:result['opened']=bool(open_browser(target))
            except OSError:pass
    except (ValueError,TypeError,AttributeError):pass
    return result
