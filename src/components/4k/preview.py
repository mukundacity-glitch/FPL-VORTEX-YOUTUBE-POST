"""Render four topic-2 PNG previews, never a video or publish operation."""
import argparse
import json
from pathlib import Path
from components import BroadcastFrame4K, EdgeComparisonChart4K, RiskAndCardChart4K, BenchTierChart4K


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--payload', type=Path, required=True)
    p.add_argument('--design-root', type=Path, required=True)
    p.add_argument('--config', type=Path, default=Path(__file__).with_name('template.json'))
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--allow-upscale', action='store_true')
    a = p.parse_args()
    payload = json.loads(a.payload.read_text())
    config = json.loads(a.config.read_text())
    frame = BroadcastFrame4K(payload, config, Path(__file__).resolve().parents[3], a.design_root, a.allow_upscale)
    a.output.mkdir(parents=True, exist_ok=True)
    blank, _ = frame.base('FINAL THOUGHTS', 'Gameweek plan  |  Private graphics preview')
    charts = {'broadcast-frame': blank, 'edge-comparison': EdgeComparisonChart4K(payload).render(frame),
              'risk-and-card': RiskAndCardChart4K(payload).render(frame), 'bench-tier': BenchTierChart4K(payload).render(frame)}
    for name, image in charts.items():
        if image.size != (3840, 2160):
            raise ValueError('Unexpected preview dimensions')
        image.save(a.output / (name+'.png'))
    (a.output / 'preview-receipt.json').write_text(json.dumps({'width':3840,'height':2160,'fps_target':60,
        'native_template':frame.native_template,'source_template':str(frame.template),'gameweek':payload['meta']['gameweek'],
        'market_coverage':payload.get('market_coverage'),'payload_status':payload.get('status'),'publishing':False}, indent=2)+'\n')

if __name__ == '__main__': main()
