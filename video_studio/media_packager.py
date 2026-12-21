"""Studio-only assembly of already rendered, narrated scene MP4s. No uploads."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import tempfile
from pathlib import Path

OPENING = 'opening.mp4'
BACKGROUND = 'Background_music.mp3'
OUTRO = 'outro.mp3'
POPUP = 'popup.mp4'
# Existing approved Day 1 restore script identifies 1.png as logo.png source.
LOGO = '1.png'
MUSIC_GAIN = .03
TRANSITION_SECONDS = .5
TRANSITION_TEMPO = 1.25
OUTRO_SECONDS = 6
POPUP_INTERVAL = 120
PALETTE = {'navy': '#070D1F', 'panel': '#0B1B3A', 'gold': '#F5C542',
           'cyan': '#22D3EE', 'white': '#FFFFFF', 'muted': '#8796A8'}
FDR_PALETTE = {'green': '#47df81', 'cyan': '#61d9f1', 'grey': '#d8dee9', 'red': '#da265c'}


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True)


def probe(path):
    return json.loads(run('ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)).stdout)


def stream(info, kind):
    return next((s for s in info['streams'] if s.get('codec_type') == kind), None)


def duration(info):
    value = float(info['format']['duration'])
    if not math.isfinite(value) or value <= 0:
        raise ValueError('Invalid media duration')
    return value


def asset_paths(root):
    paths = {name: Path(root) / name for name in (OPENING, BACKGROUND, OUTRO, POPUP, LOGO)}
    for name, path in paths.items():
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f'Missing Studio media: {name}')
        info = probe(path)
        kind = 'audio' if name.endswith('.mp3') else 'video'
        if not stream(info, kind):
            raise ValueError(f'Invalid Studio media stream: {name}')
        if name != LOGO:
            duration(info)
    return paths


def popup_starts(opening, body, popup, interval=POPUP_INTERVAL):
    """Absolute video clock; only complete popups in the narrated body."""
    if any(not math.isfinite(x) or x <= 0 for x in (body, popup, interval)) or not math.isfinite(opening) or opening < 0:
        raise ValueError('Invalid popup timeline')
    if popup >= interval:
        raise ValueError('Popup clip must be shorter than the interval')
    first = max(1, math.ceil(opening / interval))
    last = math.floor((opening + body - popup + 1e-8) / interval)
    return [i * interval - opening for i in range(first, last + 1)]


def encode(output, inputs, filters, seconds, fps):
    run('ffmpeg', '-nostdin', '-v', 'error', '-y', '-filter_complex_threads', '1', *inputs,
        '-filter_complex', filters, '-map', '[v]', '-map', '[a]', '-t', f'{seconds:.8f}',
        '-r', str(fps), '-c:v', 'libx264', '-preset', 'fast', '-crf', '18', '-pix_fmt', 'yuv420p',
        '-threads', '2', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2',
        '-map_metadata', '-1', '-movflags', '+faststart', str(output))


def fit(w, h, fps):
    return (f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,'
            f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x070D1F,setsar=1,fps={fps},format=yuv420p')


def normalize(source, output, w, h, fps, *, require_audio):
    info = probe(source)
    if not stream(info, 'video') or (require_audio and not stream(info, 'audio')):
        raise ValueError('Scene must contain video and narration audio')
    seconds = math.ceil(duration(info) * fps) / fps
    inputs = ['-i', str(source)]
    ai = 0
    if not stream(info, 'audio'):
        inputs += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo']
        ai = 1
    filters = (f'[0:v]{fit(w,h,fps)},tpad=stop_mode=clone:stop_duration={seconds},trim=duration={seconds},setpts=PTS-STARTPTS[v];'
               f'[{ai}:a]aresample=48000,asetpts=PTS-STARTPTS,apad,atrim=duration={seconds}[a]')
    encode(output, inputs, filters, seconds, fps)
    return seconds


def logo_clip(logo, music, output, w, h, fps, seconds, *, transition):
    # Accelerate only the transition soundtrack, never the user's narration.
    tempo = TRANSITION_TEMPO if transition else 1
    fade = min(.2 if transition else 1, seconds / 3)
    inputs = ['-f', 'lavfi', '-i', f'color=c=0x070D1F:s={w}x{h}:r={fps}',
              '-loop', '1', '-framerate', str(fps), '-i', str(logo), '-stream_loop', '-1', '-i', str(music)]
    visual_fade = min(.12 if transition else .5, seconds / 3)
    filters = (f'[1:v]scale={int(w*.68)}:{int(h*.55)}:force_original_aspect_ratio=decrease,format=rgba,'
               f'fade=t=in:d={visual_fade}:alpha=1,fade=t=out:st={seconds-visual_fade}:d={visual_fade}:alpha=1[logo];'
               f'[0:v][logo]overlay=(W-w)/2:(H-h)/2:shortest=1,format=yuv420p[v];'
               f'[2:a]aresample=48000,atempo={tempo},volume=0.65,atrim=duration={seconds},'
               f'afade=t=in:d={fade},afade=t=out:st={seconds-fade}:d={fade},asetpts=PTS-STARTPTS[a]')
    encode(output, inputs, filters, seconds, fps)


def concatenate(clips, output, fps):
    # Re-encode from decoded timestamps; avoid AAC priming gaps at joins.
    inputs = [part for clip in clips for part in ('-threads', '2', '-i', str(clip))]
    filters = ''.join(f'[{i}:v:0][{i}:a:0]' for i in range(len(clips))) + f'concat=n={len(clips)}:v=1:a=1[v][a]'
    seconds = sum(duration(probe(clip)) for clip in clips)
    encode(output, inputs, filters, seconds, fps)
    return duration(probe(output))


def decorate_body(body, music, popup, output, w, h, fps, opening_seconds, *, interval=POPUP_INTERVAL):
    seconds = duration(probe(body))
    popup_seconds = duration(probe(popup))
    starts = popup_starts(opening_seconds, seconds, popup_seconds, interval)
    inputs = ['-i', str(body), '-stream_loop', '-1', '-i', str(music)]
    filters = ['[0:a]aresample=48000,asetpts=PTS-STARTPTS[voice]',
               f'[1:a]aresample=48000,volume={MUSIC_GAIN},atrim=duration={seconds},asetpts=PTS-STARTPTS[bed]',
               '[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.98:latency=1[a]']
    if starts:
        inputs += ['-i', str(popup)]
        # Preserve the supplied clip; use native alpha if present. Do not guess a chroma key.
        filters.append(f'[2:v]scale={int(w*.32)}:{int(h*.18)}:force_original_aspect_ratio=decrease,format=rgba,fps={fps},trim=duration={popup_seconds},setpts=PTS-STARTPTS[pop]')
        labels = [f'p{i}' for i in range(len(starts))]
        if len(labels)>1:
            filters.append('[pop]split='+str(len(labels))+''.join(f'[{label}]' for label in labels))
        else:
            labels = ['pop']
        previous = '0:v'
        for i, (label, start) in enumerate(zip(labels, starts)):
            filters.append(f'[{label}]setpts=PTS+{start}/TB[shift{i}]')
            dest = 'v' if i == len(starts)-1 else f'ov{i}'
            filters.append(f'[{previous}][shift{i}]overlay=x=(W-w)/2:y=H-h-H*0.04:eof_action=pass:repeatlast=0:enable=\'gte(t,{start})*lt(t,{start+popup_seconds})\'[{dest}]')
            previous = dest
    else:
        filters.append('[0:v]null[v]')
    encode(output, inputs, ';'.join(filters), seconds, fps)
    return [opening_seconds + start for start in starts]


def assemble(root, scenes, output, *, w=3840, h=2160, fps=30, interval=POPUP_INTERVAL):
    """Preserve scene order; call after actual scene rendering/narration."""
    scenes = [Path(p) for p in scenes]
    output = Path(output)
    if not scenes or output.exists() or not output.parent.is_dir():
        raise ValueError('Supply ordered scenes and a new output path')
    if min(w, h, fps) <= 0 or w % 2 or h % 2:
        raise ValueError('Invalid video profile')
    assets = asset_paths(root)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        work = Path(temp)
        opener, transition, outro = (work / n for n in ('opening.mp4', 'transition.mp4', 'outro.mp4'))
        normalize(assets[OPENING], opener, w, h, fps, require_audio=False)
        opening_seconds = duration(probe(opener))
        logo_clip(assets[LOGO], assets[OUTRO], outro, w, h, fps, OUTRO_SECONDS, transition=False)
        if len(scenes)>1:
            logo_clip(assets[LOGO], assets[BACKGROUND], transition, w, h, fps, TRANSITION_SECONDS, transition=True)
        clips = []
        for i, scene in enumerate(scenes):
            normalized = work / f'scene-{i}.mp4'
            normalize(scene, normalized, w, h, fps, require_audio=True)
            if i:
                clips.append(transition)
            clips.append(normalized)
        body, decorated, final = (work / n for n in ('body.mp4', 'decorated.mp4', 'final.mp4'))
        concatenate(clips, body, fps)
        occurrences = decorate_body(body, assets[BACKGROUND], assets[POPUP], decorated, w, h, fps, opening_seconds, interval=interval)
        concatenate([opener, decorated, outro], final, fps)
        info = probe(final)
        video = stream(info, 'video')
        if (video['width'], video['height']) != (w,h) or not stream(info, 'audio'):
            raise RuntimeError('Final media profile mismatch')
        run('ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(final), '-f', 'null', '-')
        final.replace(output)
    return {'width':w, 'height':h, 'fps':fps, 'popup_starts_seconds':occurrences,
            'duration_seconds':duration(info), 'status':'assembled_not_published'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--profile', choices=('draft', 'final'), default='final')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('scenes', nargs='+', type=Path)
    args = parser.parse_args()
    w,h,fps = (854,480,10) if args.profile=='draft' else (3840,2160,30)
    print(json.dumps(assemble(args.root,args.scenes,args.output,w=w,h=h,fps=fps)))


if __name__ == '__main__':
    main()
