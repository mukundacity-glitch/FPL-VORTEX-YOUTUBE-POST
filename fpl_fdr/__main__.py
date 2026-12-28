"""Command-line entry point; sanitized failure summaries never include secret values."""
import argparse
import json
import sys
import traceback
from pathlib import Path

from .pipeline import run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=Path('fdr-output'))
    parser.add_argument('--cache',type=Path,default=Path('.fdr-cache'))
    parser.add_argument('--snapshot',type=Path,help='Read-only saved official/verified-archive replay, without odds requests')
    parser.add_argument('--config',type=Path)
    parser.add_argument('--publish',action='store_true',help='Upload verified files to the dedicated FPL-FDR Drive folder')
    parser.add_argument('--defer-delivery', action='store_true', help='Preserve Drive evidence/state reads but stage presentation files for the combined pack')
    args = parser.parse_args()
    if args.defer_delivery and not args.publish:
        parser.error('--defer-delivery requires --publish')
    try:
        result = run(args.output,args.cache,snapshot=args.snapshot,publish=args.publish,defer_delivery=args.defer_delivery,config_path=args.config)
        print(json.dumps(result,indent=2))
        return 0
    except Exception as error:
        args.output.mkdir(parents=True,exist_ok=True)
        # Exception strings from Google/provider libraries can contain request URLs or tokens.
        message = {'status':'failed','error_type':type(error).__name__,'stage':'FPL-FDR build or delivery','last_good_exports':'check annual folder manifest; delivery may have partly replaced files'}
        # Report source locations only, never exception text or local variables.
        message['locations'] = [
            {'file': Path(frame.filename).name, 'line': frame.lineno, 'function': frame.name}
            for frame in traceback.extract_tb(error.__traceback__)[-8:]
        ]
        (args.output/'failure.json').write_text(json.dumps(message,indent=2))
        print(json.dumps(message),file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
