"""Script-route timing and assembly; shared Day 1/automatic defaults are untouched."""
import math
from fractions import Fraction
import tempfile
from pathlib import Path

from day2.script_motion import (ASSETS, CTA_BOX, CTA_SECONDS, SOCIAL_BOX, SOCIAL_SECONDS,
    SOCIAL_INTERVAL, ENGAGEMENT_INTERVAL, SUBSCRIBE_INTERVAL, SOUND_CUES, popup_clip, thank_you_clip)
from video_studio.media_packager import (BACKGROUND, MUSIC_GAIN, concatenate, duration,
    encode, normalize, popup_starts, probe, run, stream)


def chapter_timeline(sections, transition, chapters=None):
    """Coalesce title/player sub-sections and insert one bridge per major chapter."""
    if not sections or any(not math.isfinite(s) or s<=0 for s in sections) or not math.isfinite(transition) or transition<=0:
        raise ValueError('Invalid script timeline')
    chapters=['body']*len(sections) if chapters is None else list(chapters)
    if len(chapters)!=len(sections) or any(not isinstance(c,str) or not c for c in chapters):
        raise ValueError('Invalid script chapters')
    spans=[];bridges=[];cursor=0.
    for i,seconds in enumerate(sections):
        if i and chapters[i]!=chapters[i-1]:
            bridges.append(cursor);cursor+=transition
            spans.append([cursor,cursor+seconds])
        elif spans:
            spans[-1][1]+=seconds
        else:
            spans.append([cursor,cursor+seconds])
        cursor+=seconds
    return spans,bridges,cursor


def reminders(opening, sections, transition, chapters=None):
    """Actual programme clock: footer120s, thumbs/bell150s, subscribe240s; no early cues."""
    spans,_,body=chapter_timeline(sections,transition,chapters)
    events=[]
    # Subscribe retains priority if both icon reminders share the same time/lane.
    for kind,interval,seconds in (('social',SOCIAL_INTERVAL,SOCIAL_SECONDS),
                                 ('subscribe',SUBSCRIBE_INTERVAL,CTA_SECONDS),
                                 ('engagement',ENGAGEMENT_INTERVAL,CTA_SECONDS)):
        for due in popup_starts(opening,body,seconds,interval):
            occupied=[e for e in events if kind!='social' and e['kind']!='social']
            for a,b in spans:
                start=max(due,a)
                while start+seconds<=b+1e-8:
                    conflicts=[e for e in occupied if start<e['start']+e['seconds']+.35 and start+seconds+.35>e['start']]
                    if conflicts:
                        start=max(e['start']+e['seconds']+.35 for e in conflicts)
                    else:
                        events.append(dict(kind=kind,start=start,seconds=seconds));break
                else:
                    continue
                break
    return sorted(events,key=lambda e:e['start'])


def decorate(body, output, root, font, work, w, h, fps, events):
    """Transparent overlays in reserved lanes; narration is never retimed or ducked."""
    seconds=duration(probe(body))
    inputs=['-i',str(body),'-stream_loop','-1','-i',str(Path(root)/BACKGROUND)]
    filters=['[0:a]aresample=48000,asetpts=PTS-STARTPTS[voice]',
        f'[1:a]aresample=48000,volume={MUSIC_GAIN},atrim=duration={seconds},asetpts=PTS-STARTPTS[bed]']
    audio=['voice','bed'];previous='0:v'
    # Reuse a single short clip per kind; split copies rather than opening many files.
    for kind,box in (('social',SOCIAL_BOX),('engagement',CTA_BOX),('subscribe',CTA_BOX)):
        occurrences=[e for e in events if e['kind']==kind]
        if not occurrences:continue
        clip=popup_clip(kind,root,font,work,w,h,fps)
        vi=sum(1 for p in inputs if p=='-i')
        inputs+=['-i',str(clip)]
        labels=[f'{kind}{i}' for i in range(len(occurrences))]
        filters.append(f'[{vi}:v]split={len(labels)}'+''.join(f'[{s}]' for s in labels))
        for i,event in enumerate(occurrences):
            start=event['start'];dest=f'ov{kind}{i}'
            filters.append(f'[{labels[i]}]setpts=PTS+{start}/TB[shift{kind}{i}]')
            filters.append(f'[{previous}][shift{kind}{i}]overlay=x={round(box[0]*w/1920)}:y={round(box[1]*h/1080)}:'
                f'eof_action=pass:repeatlast=0:enable=\'gte(t,{start})*lt(t,{start+event["seconds"]})\'[{dest}]')
            previous=dest
    for kind,cues in SOUND_CUES.items():
        occurrences=[e for e in events if e['kind']==kind]
        if not occurrences:continue
        for cue_index,(filename,action,peak,gain) in enumerate(cues):
            ai=sum(1 for p in inputs if p=='-i');inputs+=['-i',str(ASSETS/filename)]
            labels=[f'{kind}cue{cue_index}_{i}' for i in range(len(occurrences))]
            filters.append(f'[{ai}:a]aresample=48000,volume={gain},asplit={len(labels)}'+''.join(f'[{s}]' for s in labels))
            for i,event in enumerate(occurrences):
                when=event['start']+action-peak
                dest=f'{labels[i]}delay'
                filters.append(f'[{labels[i]}]adelay={round(when*1000)}:all=1[{dest}]');audio.append(dest)
    filters.append(f'[{previous}]null[v]')
    filters.append(''.join(f'[{s}]' for s in audio)+f'amix=inputs={len(audio)}:duration=first:normalize=0,alimiter=limit=.98:latency=1[a]')
    encode(output,inputs,';'.join(filters),seconds,fps)


def assemble_script(root, scenes, output, *, opening, transition, font, w, h, fps, chapters=None):
    root=Path(root);output=Path(output)
    if not scenes or output.exists() or not output.parent.is_dir():
        raise ValueError('Supply ordered scenes and a new output path')
    if min(w,h,fps)<=0 or w%2 or h%2:
        raise ValueError('Invalid script video profile')
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        work=Path(temp)
        opener=work/'opening.mp4';bridge=work/'transition.mp4'
        opening_seconds=normalize(opening,opener,w,h,fps,require_audio=True)
        transition_seconds=normalize(transition,bridge,w,h,fps,require_audio=True)
        outro=thank_you_clip(root,work,font,w,h,fps)
        chapters=['body']*len(scenes) if chapters is None else list(chapters)
        if len(chapters)!=len(scenes):raise ValueError('Invalid script chapters')
        clips=[];section_durations=[]
        for i,scene in enumerate(scenes):
            normalized=work/f'section-{i}.mp4'
            normalize(scene,normalized,w,h,fps,require_audio=True)
            section_durations.append(duration(probe(normalized)))
            if i and chapters[i]!=chapters[i-1]:clips.append(bridge)
            clips.append(normalized)
        body=work/'body.mp4';decorated=work/'decorated.mp4';final=work/'final.mp4'
        concatenate(clips,body,fps)
        events=reminders(opening_seconds,section_durations,transition_seconds,chapters)
        _,bridges,_=chapter_timeline(section_durations,transition_seconds,chapters)
        decorate(body,decorated,root,font,work,w,h,fps,events)
        concatenate([opener,decorated,outro],final,fps)
        info=probe(final);video=stream(info,'video')
        if (video['width'],video['height'])!=(w,h) or not stream(info,'audio'):
            raise RuntimeError('Final script media profile mismatch')
        if (w,h)==(3840,2160) and (Fraction(video['r_frame_rate'])!=30 or video.get('sample_aspect_ratio')!='1:1'):
            raise RuntimeError('Final Day 2 delivery must be native UHD 16:9 at 30fps')
        run('ffmpeg','-nostdin','-v','error','-xerror','-i',str(final),'-f','null','-')
        final.replace(output)
    return {'duration_seconds':duration(info),'width':w,'height':h,'fps':fps,
        'chapter_transitions_seconds':[opening_seconds+t for t in bridges],
        'reminders':[dict(e,start=e['start']+opening_seconds) for e in events], 'status':'assembled_not_published'}
