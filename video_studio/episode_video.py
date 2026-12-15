"""Create a private-workspace narrated MP4 from the saved Studio episode.

Drafts use measured speech duration and native rendered PNG stages. Final
delivery requires separate content, timing, kit and audio review evidence.
No script, audio, PNG or video is written to a public Actions artifact.
"""
import argparse
import asyncio
import hashlib
import html
import unicodedata
import json
import math
import os
from pathlib import Path
import re
import subprocess

from video_studio.episode_boards import BoardRenderer, scene_panels, TITLES, FIELDS, OPTIONAL_FIELDS, ranked_rows
from video_studio.media_packager import assemble, probe, stream, duration, run
from video_studio.narration_settings import narration_contract
from video_studio.voice_runtime import prepare_voice_review
from video_studio.speech_text import require_speech_only
from video_studio.speech_sync import ranked_focus_stages
from video_studio.release_contract import require_release,review_identity,digest_json


def renderer_revision():
    """Bind draft delivery to Studio production code, not unrelated repo commits."""
    root=Path(__file__).resolve().parent
    return digest_json({p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in sorted(root.glob('*.py')) if not p.name.startswith('test_')})


def verify_scene_coverage(episode, plans):
    """Reject a nominally complete episode containing placeholder/missing rows."""
    if tuple(episode['script_order'])!=tuple(TITLES) or [p['section'] for p in plans]!=list(TITLES):
        raise ValueError('Locked twelve chapter coverage incomplete')
    for plan in plans:
        for panel in plan['panels']:
            if panel['type']=='unavailable':
                raise ValueError('Required verified scene evidence missing')
            if panel['type']=='report' and panel['source'] in FIELDS:
                rows=ranked_rows(panel['data'])
                if len(rows)!=16 or any(
                    (not isinstance(row.get(field),(int,float)) or isinstance(row.get(field),bool)
                    or not math.isfinite(row[field]))
                    for row in rows for field,_,_ in FIELDS[panel['source']]
                    if not (field in OPTIONAL_FIELDS.get(panel['source'],set()) and row.get(field) is None)):
                    raise ValueError('Ranked board lacks sixteen complete verified rows')


def boundary_audit(spoken, cues):
    """Compare Ryan's returned word boundaries to the actual normalized input.

    This detects dropped/reordered speech input, not human listening approval.
    No text is exposed in receipts or logs.
    """
    def normalize(text):
        return ''.join(ch for ch in unicodedata.normalize('NFKC',html.unescape(text)).casefold()
                       if ch.isalnum())
    expected=normalize(spoken)
    actual=normalize(' '.join(c['text'] for c in cues))
    starts=[c['start'] for c in cues]
    ordered=all(a<=b for a,b in zip(starts,starts[1:]))
    return {'normalized_input_characters':len(expected),'boundary_characters':len(actual),
            'exact_normalized_text_match':bool(expected) and expected==actual,
            'ordered_boundaries':ordered}


async def speech(text, settings, target):
    require_speech_only(text)
    import edge_tts
    if settings['voice']!='en-GB-RyanNeural':
        raise ValueError('Unapproved narrator')
    config=narration_contract()['transport']
    # Exact user wording; this is a draft voice path, not a claim of the
    # private WC/FH notebook's full pronunciation and pause parity.
    for attempt in range(config['max_attempts']):
        await asyncio.sleep(config['min_gap_seconds'] if not attempt else min(60,3*2**attempt))
        cues=[]
        pending=target.with_suffix('.partial')
        try:
            async def receive():
                client=edge_tts.Communicate(text,settings['voice'],
                    rate=settings['rate'],pitch=settings['pitch'],volume=settings['volume'],
                    boundary='WordBoundary',proxy=os.environ.get('HTTPS_PROXY'))
                with pending.open('wb') as output:
                    async for chunk in client.stream():
                        if chunk['type']=='audio':
                            output.write(chunk['data'])
                        elif chunk['type']=='WordBoundary':
                            cues.append({'start':chunk['offset']/1e7,'duration':chunk['duration']/1e7,'text':chunk['text']})
            await asyncio.wait_for(receive(),timeout=config['request_timeout_seconds'])
            if not cues or not pending.stat().st_size or not stream(probe(pending),'audio'):
                raise ValueError('Speech or word timing missing')
            pending.replace(target)
            return cues
        except Exception:
            pending.unlink(missing_ok=True)
            if attempt+1==config['max_attempts']:
                raise RuntimeError('Ryan speech generation failed; no alternate voice used') from None


def clock(value):
    parts=[float(x) for x in value.split(':')]
    if len(parts) not in (2,3) or any(not math.isfinite(x) or x<0 for x in parts) or any(x>=60 for x in parts[1:]):
        raise ValueError('Invalid timestamp')
    return sum(x*60**i for i,x in enumerate(reversed(parts)))


def requested_window(directions):
    raw=directions.get('timing','').strip()
    if not raw:return None
    token=r'\d{1,3}:\d{2}(?::\d{2})?(?:\.\d+)?'
    match=re.fullmatch(r'\s*('+token+r')\s*(?:-|–|—|to|→)\s*('+token+r')\s*',raw,re.I)
    if not match:return None
    a,b=map(clock,match.groups())
    if b<=a:raise ValueError('Nonpositive scene timestamp range')
    return a,b


def intervals(seconds,count,fps):
    # Every panel gets at least one frame; never trim narration to fit.
    frames=max(count,math.ceil(seconds*fps))
    edges=[round(i*frames/count) for i in range(count+1)]
    return [(edges[i+1]-edges[i])/fps for i in range(count)]


def stage_times(seconds,fps,animate):
    frames=round(seconds*fps)
    if frames<1:raise ValueError('Panel has no frames')
    if not animate:return [(1.,frames/fps)]
    # Sample the reveal over the first 80% and hold the completed board.
    moving=math.floor(frames*.8)
    if not moving:return [(1.,frames/fps)]
    n=min(48,moving)
    edges=[round(i*moving/n) for i in range(n+1)]
    return [(i/n,(edges[i+1]-edges[i])/fps) for i in range(n)]+[(1.,(frames-moving)/fps)]


def encode_scene(renderer, section, panels, audio, directory, seconds, *, cues=None, roster=None, sync_audit=None):
    directory.mkdir(parents=True,exist_ok=False)
    fps=renderer.profile['fps']
    lengths=intervals(seconds,len(panels),fps)
    manifest=[];n=0;offset=0.
    for panel,length in zip(panels,lengths):
        if cues is not None and panel['type']=='report' and panel.get('source') in FIELDS:
            stages,focus=ranked_focus_stages(ranked_rows(panel['data']),cues,roster or {},start=offset,seconds=length,fps=fps)
            if sync_audit is not None:sync_audit.append({'source':panel['source'],**focus})
            visual_stages=[({**panel,'active_rank':rank},1.,hold) for rank,hold in stages]
        else:
            visual_stages=[(panel,p,hold) for p,hold in stage_times(length,fps,panel['type'] in ('intro_player','player','report','shot_heatmap','next6_fixtures','transfer_market'))]
        for visual,progress,hold in visual_stages:
            if hold<=0:continue
            frame=directory/f'frame-{n:05d}.png';n+=1
            renderer.render(section,visual,progress).save(frame,format='PNG')
            manifest.extend([f"file '{frame.name}'",f'duration {hold:.9f}'])
        offset+=length
    manifest.append(f"file '{frame.name}'")
    listing=directory/'frames.txt';listing.write_text('\n'.join(manifest)+'\n')
    result=directory/'scene.mp4'
    length=sum(lengths)
    run('ffmpeg','-nostdin','-v','error','-y','-f','concat','-safe','1','-i',str(listing),
        '-i',str(audio),'-map','0:v:0','-map','1:a:0','-vf',f'fps={fps},setsar=1,format=yuv420p',
        '-af','aresample=48000,apad','-t',f'{length:.9f}','-c:v','libx264','-preset','fast',
        '-crf','18','-threads','2','-c:a','aac','-ar','48000','-ac','2','-b:a','192k',
        '-movflags','+faststart',str(result))
    info=probe(result);v=stream(info,'video')
    if (v['width'],v['height'])!=(renderer.w,renderer.h) or not stream(info,'audio'):
        raise ValueError('Rendered scene media mismatch')
    if duration(info)+1/fps<duration(probe(audio)):
        raise ValueError('Narration truncated')
    # Only the completed scene remains; avoid thousands of stored PNGs.
    for path in directory.glob('frame-*.png'):path.unlink()
    listing.unlink()
    return result


def prepare_all_speech(episode,bindings,plans,*,final=False):
    """Validate every chapter's narration before requesting any audio."""
    prepared={}
    for plan in plans:
        section=plan['section']
        ids=[panel['row']['player_id'] for panel in plan['panels'] if panel['type'] in ('player','intro_player')]
        item=episode['sections'][section]
        prepared[section]=prepare_voice_review(item['script'],bindings['speech_roster'],ids,draft=not final)
        require_speech_only(prepared[section][0])
    return prepared


def render_episode(episode,bindings,work,design,media_root,*,speak=speech,approval=None):
    final=episode['render_profile']['name']=='final'
    if final:require_release(episode,bindings,approval)
    work=Path(work)
    work.mkdir(parents=True,exist_ok=False)
    renderer=BoardRenderer(episode,bindings,design,Path(media_root)/'1.png')
    plans=scene_panels(episode,bindings)
    verify_scene_coverage(episode,plans)
    prepared_speech=prepare_all_speech(episode,bindings,plans,final=final)
    print('Studio narration preflight completed for all twelve chapters.',flush=True)
    clips=[];audit=[];body_clock=0.
    for i,plan in enumerate(plans):
        section=plan['section'];item=episode['sections'][section]
        audio=work/f'voice-{i:02d}.mp3'
        spoken, voice_review=prepared_speech[section]
        if not voice_review['validation_passed']:
            print(f"::warning::Studio draft scene {i+1}: pronunciation review required ({voice_review['unresolved_count']} unresolved tokens); not approved for final release.",flush=True)
        cues=asyncio.run(speak(spoken,item['narration'],audio))
        measured=duration(probe(audio))
        if not cues or any(c['start']<0 or c['start']>measured+.25 for c in cues):
            raise ValueError('Speech timing outside audio')
        comparison=boundary_audit(spoken,cues)
        if not comparison['ordered_boundaries']:
            raise ValueError('Narration word boundaries out of order')
        if not comparison['exact_normalized_text_match']:
            if final:raise ValueError('Ryan word boundaries do not reproduce normalized speech input')
            print(f'::warning::Studio scene {i+1}: Ryan text boundary comparison requires listening review.',flush=True)
        desired=requested_window(item['directions'])
        seconds=max(measured,.1)
        if desired is not None:
            seconds=max(seconds,desired[1]-desired[0])
        if i==len(plans)-1:seconds=max(seconds,measured+6)
        sync=[]
        clip=encode_scene(renderer,section,plan['panels'],audio,work/f'scene-{i:02d}',seconds,
            cues=cues,roster=bindings['speech_roster'],sync_audit=sync)
        actual=duration(probe(clip))
        audit.append({'section':section,'speech_seconds':measured,'scene_seconds':actual,
                      'word_boundary_count':len(cues),'requested_window':desired,
                      'source_narration_sha256':hashlib.sha256(item['script'].encode('utf-8')).hexdigest(),
                      'tts_input_sha256':hashlib.sha256(spoken.encode('utf-8')).hexdigest(),
                      'tts_boundaries_sha256':digest_json(cues),
                      'audio_sha256':hashlib.sha256(audio.read_bytes()).hexdigest(),
                      'voice_review':voice_review,'boundary_audit':comparison,'ranked_focus_audit':sync,
                      'body_start':body_clock,'panel_count':len(plan['panels']),
                      'unresolved_directions':list(item['unresolved'])})
        clips.append(clip);body_clock+=actual+.5
        print(f'Studio rendered scene {i+1}/{len(plans)} with measured Ryan audio.',flush=True)
    result=work/'studio.mp4'
    p=episode['render_profile']
    report=assemble(media_root,clips,result,w=p['width'],h=p['height'],fps=p['fps'])
    with result.open('rb') as handle:
        digest=hashlib.file_digest(handle,'sha256').hexdigest()
    report.update({'sha256':digest,
        'scenes':audit,'identity':review_identity(episode,bindings),
        'renderer_revision':renderer_revision(),
        'status':'final_rendered_not_published' if final else 'draft_rendered_not_published'})
    (work/'render-receipt.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    return report


def safe_failure_summary(exc):
    """Report only trusted source locations and error category, not input values."""
    locations = []
    tb = exc.__traceback__
    while tb is not None:
        frame = tb.tb_frame
        module = frame.f_globals.get('__name__', '')
        if module == '__main__' or module.startswith('video_studio.'):
            locations.append(f'{Path(frame.f_code.co_filename).name}:{tb.tb_lineno}')
        tb = tb.tb_next
    categories = (ValueError, KeyError, OSError, RuntimeError,
                  subprocess.SubprocessError, TypeError, StopIteration)
    category = next((kind.__name__ for kind in categories if isinstance(exc, kind)), 'Exception')
    return f'Studio diagnostic: {category}; source locations: ' + (' -> '.join(locations) or 'unavailable')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('episode','bindings','work','design','media-root'):
        p.add_argument('--'+name,type=Path,required=True)
    args=p.parse_args()
    try:
        episode=json.loads(args.episode.read_bytes());bindings=json.loads(args.bindings.read_bytes())
        approval=json.loads(os.environ.get('STUDIO_RELEASE_APPROVAL') or 'null')
        if episode['render_profile']['name']=='final':
            require_release(episode,bindings,approval)
        report=render_episode(episode,bindings,args.work,args.design,args.media_root,approval=approval)
    except (ValueError,KeyError,OSError,RuntimeError,subprocess.SubprocessError,TypeError,StopIteration) as exc:
        # Public Actions logs must never include saved narration, private inputs,
        # credential values, subprocess arguments, or raw exception messages.
        print(safe_failure_summary(exc), flush=True)
        raise SystemExit('Studio render failed or production blocked. No upload attempted.') from None
    print(f"Native {episode['render_profile']['name']} MP4 assembled and decoded successfully: {len(report['scenes'])} narrated scenes.")
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as summary:
            summary.write('\n## Studio media receipt (automated checks only)\n\n')
            summary.write('| Chapter | Panels | Audio seconds | Boundary match | Pronunciation | Unresolved cues |\n')
            summary.write('|---|---:|---:|---|---|---:|\n')
            for scene in report['scenes']:
                summary.write(f"| {TITLES[scene['section']]} | {scene['panel_count']} | {scene['speech_seconds']:.1f} | "
                    f"{'Match' if scene['boundary_audit']['exact_normalized_text_match'] else 'Review'} | "
                    f"{'Pass' if scene['voice_review']['validation_passed'] else 'Review'} | {len(scene['unresolved_directions'])} |\n")
            summary.write('\nThis receipt is not independent visual or listening approval.\n')
    print('No unpublished media was uploaded to public Actions artifacts.')


if __name__=='__main__':main()
