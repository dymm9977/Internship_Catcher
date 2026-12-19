"""Read-only client for the local browser service."""
from datetime import datetime
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
import httpx
from ..errors import LoginRequired, VerificationRequired
from ..models import NoteCandidate, RawNote

class XiaohongshuClient:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip('/')

    def request(self, method, endpoint, **kwargs):
        import time
        for attempt in range(3):
            try:
                response = httpx.request(method, self.base_url + endpoint, timeout=100, trust_env=False, **kwargs)
                if response.status_code in (502, 503, 504) and attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                if response.status_code == 401:
                    raise LoginRequired("小红书登录已失效，请先扫码登录。")
                if response.status_code in (403, 409, 429):
                    raise VerificationRequired("小红书限制访问，请暂停采集并在普通浏览器按平台提示处理。")
                response.raise_for_status()
                value = response.json()
                if value.get('success') is False or value.get('error'):
                    raise RuntimeError(str(value.get('error') or value.get('message')))
                return value.get('data', value)
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)

    def check_login(self, *, refresh=False):
        suffix = '?refresh=1' if refresh else ''
        return bool(self.request('GET', '/api/v1/login/status' + suffix).get('is_logged_in'))

    def login_qr(self):
        value = self.request('GET', '/api/v1/login/qrcode')
        return value.get('img', '')

    def search(self, keyword):
        value = self.request('POST', '/api/v1/feeds/search', json={'keyword': keyword, 'filters': {'sort_by': '最新', 'note_type': '图文'}})
        result = []
        for item in value.get('feeds', []):
            if not item.get('id') or item.get('modelType', 'note') != 'note':
                continue
            token = item.get('xsecToken', '')
            url = 'https://www.xiaohongshu.com/explore/' + item['id'] + '?' + urlencode({'xsec_token': token, 'xsec_source': 'pc_search'})
            result.append(NoteCandidate(note_id=item['id'], xsec_token=token,
                title=item.get('noteCard', {}).get('displayTitle', ''), source_url=url))
        return result

    def detail(self, candidate):
        value = self.request('POST', '/api/v1/feeds/detail', json={'feed_id': candidate.note_id, 'xsec_token': candidate.xsec_token})
        for _ in range(4):
            if 'desc' in value or 'noteId' in value:
                break
            value = value.get('note', value.get('data', value))
        if 'desc' not in value and 'noteId' not in value:
            raise RuntimeError('详情响应缺少笔记正文')
        ts = value.get('time')
        published = datetime.fromtimestamp(ts / 1000 if ts > 1e11 else ts, ZoneInfo('Asia/Shanghai')) if ts else None
        images = []
        for image in value.get('imageList', []):
            url = image.get('urlDefault') or image.get('url')
            if not url and image.get('infoList'):
                url = image['infoList'][0].get('url')
            if url:
                images.append(url)
        return RawNote(note_id=candidate.note_id, title=value.get('title', candidate.title),
            text=value.get('desc', ''), source_url=candidate.source_url, published_at=published, image_urls=images)
