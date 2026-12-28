"""Scoped, idempotent Google Drive delivery using existing OAuth grants."""
from __future__ import annotations

import io
import json
import mimetypes
import os
import time
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


class Drive:
    """Manage only FPL-FDR files; never overwrite another application's outputs."""

    marker = {'fplVortexManaged': 'fpl-fdr-v1'}

    def __init__(self, config: dict, now: datetime | None = None):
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
        self.year = str((now or datetime.now(timezone.utc)).astimezone(ZoneInfo(config["timezone"])).year)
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
            self.root = self.folder('root', config['root_name'])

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
        evidence = self.find(self.root, 'FORECAST-EVIDENCE')
        internal = self.find(evidence['id'], 'INTERNAL') if evidence else None
        if internal:
            saved = self.find(internal['id'], f'state-{season}.json')
            if saved:
                data = json.loads(self.execute(self.files.get_media(fileId=saved['id'])))
                if data.get('season') != season:
                    raise ValueError('FPL-FDR internal state season mismatch')
                return data
        # Migration fallback: the previous annual folder contains the legacy state.
        for year in (self.year, str(int(self.year)-1)):
            folder = self.find(self.root, year)
            if not folder:
                continue
            old = self.find(folder['id'], 'state.json')
            if not old:
                continue
            data = json.loads(self.execute(self.files.get_media(fileId=old['id'])))
            if data.get('season') == season:
                return data
        return {}

    def evidence_files(self, parent: str) -> list[dict]:
        """Paginate only the already resolved FPL-FDR season evidence folder."""
        rows, token, seen = [], None, set()
        while True:
            result = self.execute(self.files.list(
                q=f"'{parent}' in parents and trashed = false",
                fields='nextPageToken,files(id,name,mimeType,createdTime,modifiedTime,md5Checksum,size,appProperties)',
                pageSize=1000, pageToken=token))
            rows.extend(result.get('files',[]))
            token = result.get('nextPageToken')
            if not token:
                return rows
            if token in seen:
                raise ValueError('Repeated Drive evidence pagination token')
            seen.add(token)

    def evidence_bytes(self, metadata: dict) -> bytes:
        """Read an original snapshot with a bounded declared compressed size."""
        from .history import MAX_ARCHIVE_BYTES
        if not 0 < int(metadata.get('size',0)) <= MAX_ARCHIVE_BYTES:
            raise ValueError('Invalid Drive forecast archive size')
        data = self.execute(self.files.get_media(fileId=metadata['id']))
        if len(data) != int(metadata['size']):
            raise ValueError('Drive forecast archive size mismatch')
        return data


    def upload(self, parent: str, path: Path) -> dict:
        """One file per stable name and parent, with a checksum readback."""
        import hashlib
        from googleapiclient.http import MediaFileUpload
        old = self.find(parent, path.name)
        # This dedicated annual folder is explicitly authorised for replacement.
        # Exact-name files created by the connector are adopted on first update.
        mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        media = MediaFileUpload(str(path), mimetype=mime, resumable=False)
        if old:
            result = self.execute(self.files.update(fileId=old['id'],body={'appProperties':self.marker},media_body=media,fields='id,md5Checksum,webViewLink'))
        else:
            result = self.execute(self.files.create(body={'name':path.name,'parents':[parent],'appProperties':self.marker},media_body=media,fields='id,md5Checksum,webViewLink'))
        digest = hashlib.md5(path.read_bytes()).hexdigest()
        check = self.execute(self.files.get(fileId=result['id'],fields='id,name,md5Checksum,webViewLink'))
        if check.get('md5Checksum') != digest:
            raise RuntimeError('Drive checksum verification failed')
        return check

    def publish(self, output: Path, season: str, state_path: Path, *, summary_report=None) -> dict:
        """Replace stable names in FPL-FDR/YYYY, then trash obsolete managed pages.

        A failed upload does not remove previous pages. Drive is not a transaction:
        the manifest is the last commit marker; readers can verify checksums.
        """
        target = self.folder(self.root, self.year)
        previous = self.find(target, 'publication.json')
        prior = json.loads(self.execute(self.files.get_media(fileId=previous['id']))) if previous else {'files':[]}
        excluded = {'drive_receipt.json','publication.json','manifest.json','state.json','failure.json'}
        if summary_report is not None:
            excluded.add('run_summary.json')
        paths = [p for p in sorted(output.iterdir()) if p.is_file() and p.name not in excluded]
        receipts = [self.upload(target, path) for path in paths]
        receipts.append(self.upload(target, state_path))
        if (output/'manifest.json').exists():
            receipts.append(self.upload(target, output/'manifest.json'))
        if summary_report is not None:
            final_summary = {**summary_report, 'status':'delivered', 'drive_folder_id':target}
            (output/'run_summary.json').write_text(json.dumps(final_summary,indent=2))
            receipts.append(self.upload(target,output/'run_summary.json'))
        names = {p['name'] for p in receipts}
        for obsolete in prior.get('files',[]):
            if obsolete['name'] not in names:
                current = self.find(target, obsolete['name'])
                if current and current['id'] == obsolete['id']:
                    self.execute(self.files.update(fileId=current['id'],body={'trashed':True},fields='id,trashed'))
        result = {'folder_id':target, 'year':self.year, 'season':season, 'files':receipts}
        (output/'publication.json').write_text(json.dumps(result,indent=2))
        try:
            self.upload(target, output/'publication.json')
        except Exception:
            if summary_report is not None:
                (output/'run_summary.json').write_text(json.dumps(summary_report,indent=2))
            raise
        if summary_report is not None:
            summary_report.update(final_summary)
        return result

    def publish_planning(self, output: Path, season: str, state_path: Path, *, summary_report: dict, stems=None, combined_caption=False) -> dict:
        """Annual folder contains approved PNG/HTML/TXT and the linked Excel workbook; preserve engine state separately."""
        import tempfile
        from .planning import VIEWS
        target = self.folder(self.root, self.year)
        internal = self.folder(self.folder(self.root, 'FORECAST-EVIDENCE'), 'INTERNAL')
        legacy = self.find(target, 'publication.json')
        prior = json.loads(self.execute(self.files.get_media(fileId=legacy['id']))) if legacy else {'files': []}
        selected_stems = tuple(stems) if stems is not None else tuple(slug for slug, *_ in VIEWS)
        if stems is not None:
            internal_prior = self.find(internal, f'publication-{self.year}.json')
            if internal_prior:
                published = json.loads(self.execute(self.files.get_media(fileId=internal_prior['id'])))
                if published.get('folder_id') != target:
                    raise ValueError('Prior FPL-FDR presentation folder identity mismatch')
                prior = {'files': prior.get('files', []) + published.get('files', []) + published.get('cleanup_pending', [])}
        suffixes = ('.png', '-caption.txt') if combined_caption else ('.png', '.html', '-caption.txt', '-hashtags.txt')
        allowed = {f'{slug}{suffix}' for slug in selected_stems for suffix in suffixes}
        if combined_caption:
            from .dashboard import DASHBOARD_NAME
            allowed.update({DASHBOARD_NAME, "FPL-FDR.xlsx"})
        # Keep prior market files in place without claiming they were refreshed.
        held = set()
        if combined_caption and summary_report.get('market_board_covered', 0) < summary_report.get('market_board_scheduled', 0):
            from .market_board import SLUG
            held = {SLUG + suffix for suffix in suffixes}
            summary_report['withheld_files'] = sorted(held)
        if not all((output / name).is_file() and (output / name).stat().st_size for name in allowed):
            raise ValueError('Incomplete FPL-FDR presentation set')
        obsolete = list({(item['id'],item['name']):item for item in prior.get('files', [])}.values())
        if legacy:
            obsolete.append({'id':legacy['id'], 'name':'publication.json'})
        obsolete = [item for item in obsolete if item['name'] not in allowed]
        # Verify every new display file and the engine handoff before moving any old file.
        receipts = [self.upload(target, output / name) for name in sorted(allowed - held)]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / f'state-{season}.json'
            path.write_bytes(state_path.read_bytes())
            state_receipt = self.upload(internal, path)
            result = {'folder_id':target, 'year':self.year, 'season':season, 'files':receipts,
                      'delivery_contract':'elite-dashboard-v4' if combined_caption else 'original-boards-v2' if stems is not None else 'planning-v1', 'internal_state':state_receipt}
            if combined_caption:
                if held:
                    result['withheld_files'] = sorted(held)
                result['cleanup_pending'] = obsolete
            path = Path(temp) / f'publication-{self.year}.json'
            path.write_text(json.dumps(result, indent=2))
            self.upload(internal, path)
        # Only move files from the prior verified managed publication. Preserve bytes and IDs.
        for item in obsolete:
            name = item['name']
            if name in allowed:
                continue
            current = self.find(target, name)
            if current and current['id'] == item['id']:
                self.execute(self.files.update(fileId=current['id'],
                    addParents=internal, removeParents=target,
                    body={'name':f'legacy-{self.year}-{current["id"]}-{name}'}, fields='id,parents,name'))
        if combined_caption and obsolete:
            result['cleanup_pending'] = []
            with tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / f'publication-{self.year}.json'
                path.write_text(json.dumps(result, indent=2))
                self.upload(internal, path)
        final = {**summary_report, 'status':'delivered', 'drive_folder_id':target}
        (output/'run_summary.json').write_text(json.dumps(final, indent=2))
        (output/'publication.json').write_text(json.dumps(result, indent=2))
        summary_report.update(final)
        return result
