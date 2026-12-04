"""Scoped, idempotent Google Drive delivery using existing OAuth grants."""
from __future__ import annotations

import io
import json
import mimetypes
import os
import time
from pathlib import Path


class Drive:
    """Manage only FPL-FDR files; never overwrite another application's outputs."""

    marker = {'fplVortexManaged': 'fpl-fdr-v1'}

    def __init__(self, config: dict):
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        import requests
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry
        info = json.loads(os.environ['GOOGLE_DRIVE_OAUTH_JSON']) if os.getenv('GOOGLE_DRIVE_OAUTH_JSON') else {
            'client_id': os.getenv('GOOGLE_OAUTH_CLIENT_ID'), 'client_secret': os.getenv('GOOGLE_OAUTH_CLIENT_SECRET'),
            'refresh_token': os.getenv('GOOGLE_OAUTH_REFRESH_TOKEN'), 'token_uri': 'https://oauth2.googleapis.com/token'}
        if not all(info.get(k) for k in ('client_id','client_secret','refresh_token')):
            raise RuntimeError('Google Drive OAuth is missing')
        self.config, self.last = config, 0.
        credentials = Credentials.from_authorized_user_info(info, scopes=['https://www.googleapis.com/auth/drive'])
        try:
            session = requests.Session()
            session.mount('https://',HTTPAdapter(max_retries=Retry(total=config['attempts']-1,backoff_factor=config['backoff_seconds'],status_forcelist=[429,500,502,503,504],allowed_methods=['GET','POST'],respect_retry_after_header=True)))
            credentials.refresh(Request(session=session))
            self.files = build('drive', 'v3', credentials=credentials, cache_discovery=False).files()
        except Exception:
            raise RuntimeError('Google Drive authorization failed; check the configured OAuth grant') from None
        configured = os.getenv('FPL_FDR_FOLDER_ID')
        if configured:
            metadata = self.execute(self.files.get(fileId=configured, fields='id,mimeType,trashed'))
            if metadata.get('trashed') or metadata.get('mimeType') != 'application/vnd.google-apps.folder':
                raise ValueError('FPL_FDR_FOLDER_ID is not an active folder')
            self.root = configured
        else:
            self.root = self.folder('root', 'FPL-FDR')

    def execute(self, request):
        """Google client retries transient statuses; sanitized errors cannot expose OAuth values."""
        time.sleep(max(0., self.config['request_interval_seconds'] - (time.monotonic() - self.last)))
        self.last = time.monotonic()
        try:
            return request.execute(num_retries=self.config['attempts'] - 1)
        except Exception as error:
            status = getattr(getattr(error, 'resp', None), 'status', 'unknown')
            raise RuntimeError(f'Google Drive request failed (HTTP {status})') from None

    def find(self, parent: str, name: str) -> dict | None:
        """Exact filename+parent identity; ambiguity never causes duplicate creation."""
        escaped = name.replace('\\','\\\\').replace("'", "\\'")
        result = self.execute(self.files.list(q=f"'{parent}' in parents and name = '{escaped}' and trashed = false", fields='nextPageToken,files(id,name,mimeType,appProperties,md5Checksum)', pageSize=100))
        if len(result.get('files', [])) > 1 or result.get('nextPageToken'):
            raise ValueError('Ambiguous FPL-FDR Drive destination')
        return next(iter(result.get('files', [])), None)

    def folder(self, parent: str, name: str) -> str:
        """Reuse an existing exact folder; create a marked folder when absent."""
        old = self.find(parent, name)
        if old:
            if old['mimeType'] != 'application/vnd.google-apps.folder':
                raise ValueError('Expected a Drive folder')
            return old['id']
        return self.execute(self.files.create(body={'name':name,'mimeType':'application/vnd.google-apps.folder','parents':[parent],'appProperties':self.marker}, fields='id'))['id']

    def read_state(self, season: str) -> dict:
        """Restore only the marked state file for the detected official season."""
        parent = self.folder(self.root, season)
        old = self.find(parent, 'state.json')
        if not old:
            return {}
        if old.get('appProperties') != self.marker:
            raise ValueError('Unmanaged FPL-FDR state file')
        data = json.loads(self.execute(self.files.get_media(fileId=old['id'])))
        if data.get('season') != season:
            raise ValueError('Drive state belongs to another season')
        return data

    def upload(self, parent: str, path: Path) -> dict:
        """One file per stable name and parent, with a checksum readback."""
        import hashlib
        from googleapiclient.http import MediaFileUpload
        old = self.find(parent, path.name)
        if old and old.get('appProperties') != self.marker:
            raise ValueError(f'Refusing to replace unmanaged file: {path.name}')
        mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        media = MediaFileUpload(str(path), mimetype=mime, resumable=False)
        if old:
            result = self.execute(self.files.update(fileId=old['id'],media_body=media,fields='id,md5Checksum,webViewLink'))
        else:
            result = self.execute(self.files.create(body={'name':path.name,'parents':[parent],'appProperties':self.marker},media_body=media,fields='id,md5Checksum,webViewLink'))
        digest = hashlib.md5(path.read_bytes()).hexdigest()
        check = self.execute(self.files.get(fileId=result['id'],fields='id,name,md5Checksum,webViewLink'))
        if check.get('md5Checksum') != digest:
            raise RuntimeError('Drive checksum verification failed')
        return check

    def publish(self, output: Path, season: str, gw: int, stamp: str, state_path: Path) -> dict:
        """Dated exports are complete before the latest state pointer advances."""
        season_folder = self.folder(self.root, season)
        gw_folder = self.folder(season_folder, f'GW{gw:02d}')
        target = self.folder(gw_folder, stamp)
        receipts = [self.upload(target, path) for path in sorted(output.iterdir()) if path.is_file() and path != state_path and path.name != 'drive_receipt.json']
        self.upload(season_folder, state_path)
        result = {'folder_id':target, 'files':receipts}
        (output/'drive_receipt.json').write_text(json.dumps(result,indent=2))
        self.upload(target, output/'drive_receipt.json')
        return result
