"""Orange Livebox internet on/off for one device.

Username is always ``admin``. The password is the box admin password.
Block and allow use the scheduler override the Livebox web UI already has:
``Disable`` keeps the device off the internet, ``Enable`` turns it back on.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

LIVEBOX_USERNAME = 'admin'


class LiveboxError(Exception):
    pass


def canonical_mac(mac) -> str:
    raw = str(mac or '').replace('-', ':').strip().upper()
    parts = [part for part in raw.split(':') if part]
    if len(parts) != 6:
        return ''
    try:
        return ':'.join(f'{int(part, 16):02X}' for part in parts)
    except ValueError:
        return ''


def _public_message(payload, password: str) -> str:
    text = ''
    if isinstance(payload, dict):
        errors = payload.get('errors')
        if isinstance(errors, list) and errors:
            item = errors[0]
            if isinstance(item, dict):
                text = str(item.get('description') or item.get('info') or '')
            else:
                text = str(item)
        elif isinstance(payload.get('error'), str):
            text = payload['error']
    secret = str(password or '')
    if secret:
        text = text.replace(secret, '')
    text = ' '.join(text.split())
    if not text or len(text) > 180:
        return 'Livebox refused the request.'
    return text


class LiveboxClient:
    def __init__(self, host: str, password: str, opener=None, timeout: float = 4.0):
        self.host = (host or '192.168.1.1').strip() or '192.168.1.1'
        self.password = str(password or '')
        self.timeout = timeout
        self._opener = opener or urllib.request.urlopen
        self.context_id = ''

    def ws_url(self) -> str:
        host = self.host
        if '://' in host:
            return host.rstrip('/') + '/ws'
        return f'http://{host}/ws'

    def set_internet(self, mac: str, blocked: bool) -> None:
        mac = canonical_mac(mac)
        if not mac:
            raise LiveboxError('Device has no MAC.')
        if not self.password.strip():
            raise LiveboxError('Set the Livebox admin password in Settings.')
        if not self.context_id:
            self.login()
        try:
            info = self.get_schedule(mac)
        except LiveboxError:
            info = {}
        override = 'Disable' if blocked else 'Enable'
        if not isinstance(info, dict):
            info = {}
        schedule = info.get('schedule')
        info.update({
            'ID': mac,
            'enable': True,
            'base': info.get('base') or 'Weekly',
            'def': info.get('def') or 'Enable',
            'override': override,
            'value': override,
            'schedule': schedule if isinstance(schedule, list) else [],
        })
        self._call(
            'Scheduler',
            'addSchedule',
            {'type': 'ToD', 'info': info},
            retry_auth=True,
        )

    def login(self) -> None:
        data = self._call(
            'sah.Device.Information',
            'createContext',
            {
                'applicationName': 'webui',
                'username': LIVEBOX_USERNAME,
                'password': self.password,
            },
            auth=False,
        )
        self.context_id = str((data or {}).get('contextID') or (data or {}).get('contextId') or '')
        if not self.context_id:
            raise LiveboxError('Livebox login failed.')

    def get_schedule(self, mac: str) -> dict:
        data = self._call(
            'Scheduler',
            'getSchedule',
            {'type': 'ToD', 'ID': mac},
            retry_auth=True,
        )
        if not isinstance(data, dict):
            return {}
        info = data.get('scheduleInfo')
        if isinstance(info, dict):
            return dict(info)
        if data.get('ID'):
            return dict(data)
        return {}

    def _call(self, service: str, method: str, parameters: dict, *, auth: bool = True, retry_auth: bool = False) -> dict:
        try:
            return self._call_once(service, method, parameters, auth=auth)
        except LiveboxError:
            if not retry_auth:
                raise
            self.context_id = ''
            self.login()
            return self._call_once(service, method, parameters, auth=True)

    def _call_once(self, service: str, method: str, parameters: dict, *, auth: bool) -> dict:
        body = json.dumps({
            'service': service,
            'method': method,
            'parameters': parameters,
        }).encode('utf-8')
        headers = {
            'Content-Type': 'application/x-sah-ws-4-call+json',
            'Accept': 'text/javascript, application/json',
        }
        if auth and self.context_id:
            headers['Authorization'] = f'X-Sah {self.context_id}'
            headers['X-Context'] = self.context_id
            headers['Cookie'] = f'sah/contextId={self.context_id}'
        req = urllib.request.Request(self.ws_url(), data=body, headers=headers, method='POST')
        try:
            try:
                resp = self._opener(req, timeout=self.timeout)
            except TypeError:
                resp = self._opener(req)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise LiveboxError('Livebox login failed.') from None
            raise LiveboxError('Livebox refused the request.') from None
        except urllib.error.URLError:
            raise LiveboxError('Livebox did not answer.') from None
        try:
            raw = resp.read()
        finally:
            close = getattr(resp, 'close', None)
            if close:
                close()
        try:
            payload = json.loads(raw.decode('utf-8'))
        except (UnicodeError, json.JSONDecodeError, AttributeError):
            raise LiveboxError('Livebox returned an unexpected reply.') from None
        if not isinstance(payload, dict):
            raise LiveboxError('Livebox returned an unexpected reply.')
        status = payload.get('status')
        if status not in (0, True, None, '0'):
            raise LiveboxError(_public_message(payload, self.password))
        result = payload.get('result')
        if isinstance(result, dict) and result.get('status') in (False, 1, '1'):
            raise LiveboxError(_public_message(result, self.password))
        data = payload.get('data')
        if data is None and isinstance(result, dict):
            data = result.get('data')
        return data if isinstance(data, dict) else {}
