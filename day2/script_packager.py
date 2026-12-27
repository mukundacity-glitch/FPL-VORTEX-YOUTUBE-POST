"""Script-route timing and assembly; shared Day 1/automatic defaults are untouched."""
import math
import tempfile
from pathlib import Path

from day2.script_motion import (ASSETS, CTA_BOX, CTA_INTERVAL, CTA_SECONDS, CTA_CLICK_SECONDS, CUE_CLICK_SECONDS,
    SOCIAL_BOX, SOCIAL_SECONDS, popup_clip)
from video_studio.media_packager import (BACKGROUND, OUTRO, OUTRO_SECONDS, MUSIC_GAIN,
    concatenate, duration, encode, logo_clip, normalize, popup_starts, probe, run, stream)


def reminders(opening, sections, transition):
    """Absolute 150s CTA clock and four complete, section-aware social appearances."""
    if not sections or any(not math.isfinite(s) or s<=0 for s in sections) or not math.isfinite(transition) or transition<=0:
        raise ValueError('Invalid script timeline')
    body=sum(sections)+max(0,len(sections)-1)*transition
    ctas=[{'kind':'cta','start':s,'seconds':CTA_SECONDS} for s in popup_starts(opening,body,CTA_SECONDS,CTA_INTERVAL)]
    # Avoid a transition beneath a reminder, keeping starts close to the 150s clock.
    spans=[];cursor=0.
    for seconds in sections:
        spans.append((cursor,cursor+seconds));cursor+=seconds+transition
    for event in ctas:
        for start,end in spans[:-1]:
            if event['start']<end+transition and event['start']+CTA_SECONDS>end:
                event['start']=end+transition
    ctas=[e for e in ctas if e['start']+CTA_SECONDS<=body]
    chosen=[]
    targets=[round(i*(len(spans)-1)/3) for i in range(4)]
    for index in dict.fromkeys(targets+list(range(len(spans)))):
        a,b=spans[index]
        # Search only inside this section and leave the section's first beat clear.
        start=a+min(6.,max(.5,(b-a-SOCIAL_SECONDS)/3))
        while start+SOCIAL_SECONDS<=b-.1:
            conflicts=[e for e in ctas if start<e['start']+e['seconds']+1 and start+SOCIAL_SECONDS+1>e['start']]
            if not conflicts:
                chosen.append({'kind':'social','start':start,'seconds':SOCIAL_SECONDS});break
            start=max(e['start']+e['seconds']+1 for e in conflicts)
        if len(chosen)==4:
            break
    # If short chapter cards leave fewer than four usable sections, fill another
    # safe slot in a long section rather than silently dropping a requested cue.
    if len(chosen)<4:
        for a,b in spans:
            start=a+1.
            while len(chosen)<4 and start+SOCIAL_SECONDS<=b-.1:
                conflicts=[e for e in ctas+chosen if start<e['start']+e['seconds']+2 and start+SOCIAL_SECONDS+2>e['start']]
                if conflicts:
                    start=max(e['start']+e['seconds']+2 for e in conflicts)
                else:
                    chosen.append({'kind':'social','start':start,'seconds':SOCIAL_SECONDS})
                    start+=SOCIAL_SECONDS+2
            if len(chosen)==4:break
    return sorted(ctas+chosen,key=lambda e:e['start'])


def decorate(body, output, root, font, work, w, h, fps, events):
    """Transparent overlays in reserved lanes; narration is never retimed or ducked."""
    seconds=duration(probe(body))
    inputs=['-i',str(body),'-stream_loop','-1','-i',str(Path(root)/BACKGROUND)]
    filters=['[0:a]aresample=48000,asetpts=PTS-STARTPTS[voice]',
        f'[1:a]aresample=48000,volume={MUSIC_GAIN},atrim=duration={seconds},asetpts=PTS-STARTPTS[bed]']
    audio=['voice','bed'];previous='0:v'
    # Reuse a single short clip per kind; split copies rather than opening many files.
    for kind,box in (('social',SOCIAL_BOX),('cta',CTA_BOX)):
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
    if events:
        ai=sum(1 for p in inputs if p=='-i');inputs+=['-i',str(ASSETS/'popup_cue.wav')]
        labels=[f'cue{i}' for i in range(len(events))]
        filters.append(f'[{ai}:a]aresample=48000,volume=.055,afade=t=out:st=0.55:d=0.25,asplit={len(labels)}'+''.join(f'[{s}]' for s in labels))
        for i,event in enumerate(events):
            # The subscribe cue lands on the mouse click. Social cues mark entry.
            when=event['start']+(CTA_CLICK_SECONDS-CUE_CLICK_SECONDS if event['kind']=='cta' else 0.)
            filters.append(f'[{labels[i]}]adelay={round(when*1000)}:all=1[delay{i}]');audio.append(f'delay{i}')
    filters.append(f'[{previous}]null[v]')
    filters.append(''.join(f'[{s}]' for s in audio)+f'amix=inputs={len(audio)}:duration=first:normalize=0,alimiter=limit=.98:latency=1[a]')
    encode(output,inputs,';'.join(filters),seconds,fps)


def assemble_script(root, scenes, output, *, opening, transition, font, w, h, fps):
    root=Path(root);output=Path(output)
    if not scenes or output.exists() or not output.parent.is_dir():
        raise ValueError('Supply ordered scenes and a new output path')
    if min(w,h,fps)<=0 or w%2 or h%2:
        raise ValueError('Invalid script video profile')
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        work=Path(temp)
        opener=work/'opening.mp4';bridge=work/'transition.mp4';outro=work/'outro.mp4'
        opening_seconds=normalize(opening,opener,w,h,fps,require_audio=True)
        transition_seconds=normalize(transition,bridge,w,h,fps,require_audio=True)
        logo_clip(root/'1.png',root/OUTRO,outro,w,h,fps,OUTRO_SECONDS,transition=False)
        clips=[];section_durations=[]
        for i,scene in enumerate(scenes):
            normalized=work/f'section-{i}.mp4'
            section_durations.append(normalize(scene,normalized,w,h,fps,require_audio=True))
            if i:clips.append(bridge)
            clips.append(normalized)
        body=work/'body.mp4';decorated=work/'decorated.mp4';final=work/'final.mp4'
        concatenate(clips,body,fps)
        events=reminders(opening_seconds,section_durations,transition_seconds)
        decorate(body,decorated,root,font,work,w,h,fps,events)
        concatenate([opener,decorated,outro],final,fps)
        info=probe(final);video=stream(info,'video')
        if (video['width'],video['height'])!=(w,h) or not stream(info,'audio'):
            raise RuntimeError('Final script media profile mismatch')
        run('ffmpeg','-nostdin','-v','error','-xerror','-i',str(final),'-f','null','-')
        final.replace(output)
    return {'duration_seconds':duration(info),'width':w,'height':h,'fps':fps,
        'reminders':[dict(e,start=e['start']+opening_seconds) for e in events], 'status':'assembled_not_published'}
