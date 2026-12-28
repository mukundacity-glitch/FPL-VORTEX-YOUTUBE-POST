"""Numbered Drive exports for the combined FDR and notebook workflow."""
import json
import shutil
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from .config import load
from .display_windows import STEMS

NAME = "FDR-XG -DEFCON-DATA"


def publish(drive, files):
    """Validate the entire batch before replacing any stable Drive file."""
    with TemporaryDirectory() as temp:
        staged = []
        for name, source in files.items():
            if not source.is_file() or not source.stat().st_size:
                raise ValueError(f"Missing output {name}")
            if name.endswith(".png"):
                with Image.open(source) as image:
                    image.verify()
            if name.endswith(".txt") and not source.read_text().strip():
                raise ValueError(f"Empty caption {name}")
            path = Path(temp)/name
            shutil.copyfile(source, path)
            staged.append(path)
        receipts = [drive.upload(drive.root, path) for path in staged]
        print(f"Drive verified {len(receipts)} files: {', '.join(files)}", flush=True)
        return receipts


def fdr(drive, output, season, state, summary):
    files = {NAME+".html": output/"FPL-FDR.html", NAME+".xlsx": output/"FPL-FDR.xlsx"}
    held = []
    for i, stem in enumerate(STEMS, 1):
        label = f"{i}."+stem.split("-",1)[1]
        if stem == "05-market-intelligence" and summary["market_board_covered"] < summary["market_board_scheduled"]:
            held.extend([label+".png", label+".txt"])
            continue
        files[label+".png"] = output/(stem+".png")
        files[label+".txt"] = output/(stem+"-caption.txt")
    receipts = publish(drive, files)
    internal = drive.folder(drive.folder(drive.root, "FORECAST-EVIDENCE"), "INTERNAL")
    with TemporaryDirectory() as temp:
        path = Path(temp)/f"state-{season}.json"
        shutil.copyfile(state, path)
        result = dict(files=receipts, internal_state=drive.upload(internal, path),
                      folder_id=drive.root, withheld_files=held)
        path = Path(temp)/"combined-fdr-publication.json"
        path.write_text(json.dumps(result, indent=2))
        drive.upload(internal, path)
        (output/"publication.json").write_bytes(path.read_bytes())
    summary.update(status="delivered", drive_folder_id=drive.root, withheld_files=held)
    (output/"run_summary.json").write_text(json.dumps(summary, indent=2))


def notebook_files(root):
    from xg_reports.run import REPORTS, validate_report
    files = {}
    for i, report in enumerate(REPORTS, len(STEMS)+1):
        validate_report(root/report, (2160,3840))
        for ext in (".png",".txt"):
            files[f"{i}.{report.replace('_','-')}{ext}"] = root/report/("1"+ext)
    return files


def build(fdr_root, reports_root, output):
    """Stage all nineteen numbered pairs and both complete documents before upload."""
    from xg_reports.run import REPORTS, validate_report
    from .pack_content import COPY, fdr_facts, report_facts, analysis_facts, metadata
    from .posts import compose, document
    from .pack_html import build as build_html
    from .pack_workbook import build as build_workbook

    payload = metadata(fdr_root/'forecasts.json')
    summary = metadata(fdr_root/'run_summary.json')
    gw = payload['preview_gw']
    if type(gw) is not int or not 1 <= gw <= 38:
        raise ValueError('No upcoming official deadline for the complete pack')
    if summary['market_board_covered'] != summary['market_board_scheduled']:
        raise ValueError('Market report incomplete; previous complete pack retained')
    target_meta = metadata(reports_root/'GW_TARGETS'/'metadata.json')
    target_status = metadata(reports_root/'GW_TARGETS'/'status.json')
    if (not target_status.get('current') or target_status.get('analyses') != 3
            or target_meta['gameweek'] != gw or target_meta['season'] != payload['season']):
        raise ValueError('Analysis boards and FDR disagree on the upcoming edition')
    boards = []

    def add(slug, label, image, facts, sources=()):
        number = len(boards)+1
        title, topic, move, trap, plan = COPY[number-1]
        post = compose(gw, title, topic, facts, move, trap, plan)
        boards.append(dict(number=number, slug=slug, label=label, image=image,
                           filename=f'{number}.{slug.split("-", 1)[1] if number <= 8 else slug}.png',
                           post=post, sources=list(sources), gw=gw))

    for index, stem in enumerate(STEMS):
        add(stem, stem.split('-', 1)[1].replace('-', ' ').title(),
            fdr_root/(stem+'.png'), fdr_facts(payload, index), [fdr_root/'forecasts.json'])
    for report in REPORTS:
        folder = reports_root/report
        validate_report(folder, (2160, 3840))
        meta = metadata(folder/'1.metadata.json')
        if (meta.get('target_gameweek') != gw
                or meta['season'].replace('–', '-') != payload['season']):
            raise ValueError('Notebook report and FDR edition mismatch: '+report)
        paths = [folder/'1.metadata.json', folder/'status.json']
        if report in ('GAME_STATE', 'OPPONENT_EXPLOIT'):
            paths.append(folder/'1.data.json')
        if (folder/'1.layout.json').is_file():
            paths.append(folder/'1.layout.json')
        if report in ('xG', 'DEFCON', 'OWNERSHIP', 'NEXT6_XPTS'):
            paths.append(folder/'player_comparison.csv')
        add(report.replace('_', '-'), report.replace('_', ' '), folder/'1.png', report_facts(report, meta), paths)
    for index, label in enumerate(('Team targets', 'Player targets', 'Model comparison'), 1):
        folder = reports_root/'GW_TARGETS'
        add(label.lower().replace(' ', '-'), label, folder/f'Analysis {index}.png',
            analysis_facts(target_meta, index),
            [folder/'metadata.json', folder/'status.json', folder/f'Analysis {index}.layout.json'])
    if len(boards) != 19:
        raise ValueError('Unexpected complete pack inventory')
    # Check every source, including CSVs, before touching the destination directory.
    for board in boards:
        with Image.open(board['image']) as picture:
            if board['number'] > 8 and picture.size != (2160, 3840):
                raise ValueError('Analysis image resolution mismatch')
            picture.verify()
        for path in board['sources']:
            if not path.is_file() or not path.stat().st_size:
                raise ValueError('Missing report data: '+path.name)
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    for board in boards:
        name = board['filename']
        shutil.copyfile(board['image'], output/name)
        files[name] = output/name
        name = name[:-4]+'.txt'
        (output/name).write_text(document(board['post']), encoding='utf-8')
        files[name] = output/name
    html_name, excel_name = NAME+'.html', NAME+'.xlsx'
    (output/html_name).write_text(build_html((fdr_root/'FPL-FDR.html').read_text(), boards), encoding='utf-8')
    build_workbook(fdr_root/'FPL-FDR.xlsx', output/excel_name, boards)
    files.update({html_name: output/html_name, excel_name: output/excel_name})
    manifest = {'status': 'ready', 'season': payload['season'], 'gameweek': gw,
                'reports': [{'number': b['number'], 'title': b['label'], 'image': b['filename'],
                             'post': b['filename'][:-4]+'.txt', 'characters': len(b['post'])} for b in boards],
                'files': list(files), 'as_of_utc': payload['as_of_utc']}
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return files, manifest


def deliver(drive, files, manifest, state, output):
    """Stable names update the same Drive IDs; completion receipt is written last."""
    internal = drive.folder(drive.folder(drive.root, 'FORECAST-EVIDENCE'), 'INTERNAL')
    # Preflight ALL identities before any presentation write, including ambiguity.
    for name in files:
        existing = drive.find(drive.root, name)
        if existing and existing['mimeType'].startswith('application/vnd.google-apps.'):
            raise ValueError('Cannot replace a native Drive object: '+name)
    with TemporaryDirectory() as temp:
        path = Path(temp)/'combined-pack-publication.json'
        pending = {**manifest, 'status': 'uploading', 'folder_id': drive.root}
        path.write_text(json.dumps(pending, indent=2)+'\n')
        drive.upload(internal, path)
        receipts = publish(drive, files)
        state_copy = Path(temp)/f"state-{manifest['season']}.json"
        shutil.copyfile(state, state_copy)
        drive.upload(internal, state_copy)
        final = {**pending, 'status': 'delivered', 'files': receipts}
        path.write_text(json.dumps(final, indent=2)+'\n')
        drive.upload(internal, path)
        (output/'publication.json').write_bytes(path.read_bytes())
    return final


def main():
    parser = argparse.ArgumentParser(description='Build the full offline analytics pack; Drive writes require --publish.',
        epilog='Example: python -m fpl_fdr.combined --fdr-output fdr-output --reports xg-output --output combined-output')
    parser.add_argument('--fdr-output', required=True, type=Path)
    parser.add_argument('--reports', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--publish', action='store_true', help='Replace stable files in the configured Drive output folder')
    args = parser.parse_args()
    files, manifest = build(args.fdr_output, args.reports, args.output)
    if args.publish:
        from .drive import Drive
        cfg = load()
        result = deliver(Drive({**cfg['source'], **cfg['drive']}), files, manifest,
                         args.fdr_output/'state.json', args.output)
        print(json.dumps({'status': result['status'], 'files': len(files), 'folder_id': result['folder_id']}))
    else:
        print(json.dumps({'status': 'ready', 'files': len(files), 'reports': len(manifest['reports'])}))


if __name__ == '__main__':
    main()
