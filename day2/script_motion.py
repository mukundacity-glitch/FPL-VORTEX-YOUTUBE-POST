"""Day 2-only logo idents and small, transparent broadcast reminders."""
from __future__ import annotations

import math
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from day2.script_presentation import artwork, footer_artwork
from day2.script_theme import gradient_background, INK, VIOLET
from video_studio.media_packager import duration, encode, probe

TRANSITION_SECONDS = 1.2
SOCIAL_SECONDS = 6.
CTA_SECONDS = 5.
SOCIAL_INTERVAL = 120.
ENGAGEMENT_INTERVAL = 150.
SUBSCRIBE_INTERVAL = 240.
CTA_CLICK_SECONDS = 2.1
THUMB_SECONDS = .8
BELL_SECONDS = 2.1
# Measured PCM transient peaks align the actual sounds with the icon actions.
SOUND_CUES = {
    'engagement': [('thumb_thock.wav', THUMB_SECONDS, .042125, .35),
                   ('bell_ting.wav', BELL_SECONDS, .07297916666666666, .23)],
    'subscribe': [('popup_cue.wav', CTA_CLICK_SECONDS, .26638541666666665, .12)],
}
WELCOME = 'Welcome to F P L Vortex.'
ASSETS = Path(__file__).with_name('assets')
# Coordinates on the 1920x1080 design canvas. Player panels end at y=926.
SOCIAL_BOX = (784, 976, 1884, 1072)
CTA_BOX = (1454, 932, 1884, 974)


def ease(value):
    return 1 - (1 - min(1., max(0., value))) ** 3


def visibility(t, seconds):
    return min(ease(t / .28), ease((seconds - t) / .28))


def pitch_background(size):
    w, h = size
    frame = gradient_background(size)
    draw = ImageDraw.Draw(frame)
    # Quiet football-pitch geometry, kept behind the logo and below full brightness.
    draw.rounded_rectangle((w*.09,h*.12,w*.91,h*.88),radius=int(h*.025),outline='#45C9BB',width=max(1,int(h*.002)))
    draw.line((w*.5,h*.12,w*.5,h*.88),fill='#45C9BB',width=max(1,int(h*.002)))
    draw.ellipse((w*.5-h*.17,h*.33,w*.5+h*.17,h*.67),outline='#45C9BB',width=max(1,int(h*.002)))
    draw.rectangle((w*.09,h*.32,w*.19,h*.68),outline='#45C9BB',width=max(1,int(h*.002)))
    draw.rectangle((w*.81,h*.32,w*.91,h*.68),outline='#45C9BB',width=max(1,int(h*.002)))
    return frame


def logo_frame(logo, size, t, seconds):
    """Opening only: scale settle, alpha reveal and a masked light sweep."""
    w,h=size
    frame=pitch_background(size)
    scale = .90 + .10 * ease(t / .65)
    mark = ImageOps.contain(logo, (round(w*.70*scale),round(h*.52*scale)),Image.Resampling.LANCZOS)
    if .45 < t < 1.35:
        mask = Image.new('L',mark.size)
        md = ImageDraw.Draw(mask)
        centre = int(((t-.45)/.9*1.4-.2)*mark.width)
        band = max(1,int(mark.width*.065))
        for dx in range(-band,band+1):
            md.line((centre+dx,0,centre+dx,mark.height),fill=round(55*(1-abs(dx)/band)))
        gleam=Image.new('RGBA',mark.size,'white')
        gleam.putalpha(ImageChops.multiply(mask,mark.getchannel('A')))
        mark=Image.alpha_composite(mark,gleam)
    mark.putalpha(mark.getchannel('A').point(lambda a:round(a*visibility(t,seconds))))
    frame.alpha_composite(mark,((w-mark.width)//2,(h-mark.height)//2))
    return frame


def transition_frame(logo, size, t, seconds):
    """One right-to-left pass with a brief centre hold; never a repeating flash."""
    w,h=size
    frame=pitch_background(size)
    mark=ImageOps.contain(logo,(round(w*.70),round(h*.52)),Image.Resampling.LANCZOS)
    centre=(w-mark.width)/2
    progress=min(1.,max(0.,t/seconds))
    if progress<.30:
        x=w+(centre-w)*ease(progress/.30)
    elif progress<.55:
        x=centre
    else:
        x=centre+(-mark.width-centre)*((progress-.55)/.45)**2
    frame.alpha_composite(mark,(round(x),(h-mark.height)//2))
    return frame


def thank_you_frame(logo, font, size, t, seconds=6.):
    w,h=size
    frame=pitch_background(size)
    overlay=Image.new('RGBA',size)
    mark=ImageOps.contain(logo,(round(w*.66),round(h*.40)),Image.Resampling.LANCZOS)
    overlay.alpha_composite(mark,((w-mark.width)//2,round(h*.14)+(round(h*.40)-mark.height)//2))
    draw=ImageDraw.Draw(overlay)
    font_size=round(h*.085)
    while True:
        face=ImageFont.truetype(str(font),font_size)
        if draw.textlength('THANK YOU FOR WATCHING',font=face)<=w*.90:break
        font_size-=1
    draw.text((w//2,round(h*.70)),'THANK YOU FOR WATCHING',font=face,fill=INK,anchor='mm')
    overlay.putalpha(overlay.getchannel('A').point(lambda a:round(a*visibility(t,seconds))))
    return Image.alpha_composite(frame,overlay)


def thank_you_clip(root, work, font, w, h, fps):
    from video_studio.media_packager import OUTRO, OUTRO_SECONDS
    seconds=OUTRO_SECONDS
    logo=artwork(Path(root)/'1.png')
    silent=Path(work)/'thank-you-silent.mp4';output=Path(work)/'thank-you.mp4'
    write_animation((thank_you_frame(logo,font,(w,h),i/fps,seconds) for i in range(round(seconds*fps))),silent,(w,h),fps)
    filters=(f'[0:v]null[v];[1:a]aresample=48000,volume=.30,atrim=duration={seconds},'
             f'afade=t=in:d=0.2,afade=t=out:st={seconds-.6}:d=0.6,apad,alimiter=limit=.98:latency=1[a]')
    encode(output,['-i',str(silent),'-stream_loop','-1','-i',str(Path(root)/OUTRO)],filters,seconds,fps)
    return output


def write_animation(frames, output, size, fps, *, alpha=False):
    """Pipe bounded individual frames; never retain a 4K sequence in memory."""
    w,h=size
    codec=['-c:v','qtrle','-pix_fmt','argb'] if alpha else ['-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p']
    with tempfile.TemporaryFile() as errors:
        process=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pixel_format','rgba',
            '-video_size',f'{w}x{h}','-framerate',str(fps),'-i','pipe:0','-an',*codec,'-threads','2',str(output)],
            stdin=subprocess.PIPE,stderr=errors)
        try:
            for frame in frames:
                process.stdin.write(frame.convert('RGBA').tobytes())
            process.stdin.close()
            code=process.wait()
            if code:
                errors.seek(0)
                raise RuntimeError('Animation encoding failed: '+errors.read().decode()[-1500:])
        except BaseException:
            if process.poll() is None:
                process.kill()
            process.wait()
            raise


def logo_ident(root, work, name, w, h, fps, *, narration=None):
    seconds=TRANSITION_SECONDS if narration is None else max(3.2,math.ceil((duration(probe(narration))+.7)*fps)/fps)
    logo=artwork(Path(root)/'1.png')
    silent=Path(work)/f'{name}-silent.mp4'
    output=Path(work)/f'{name}.mp4'
    draw_frame=logo_frame if narration is not None else transition_frame
    write_animation((draw_frame(logo,(w,h),i/fps,seconds) for i in range(math.ceil(seconds*fps))),silent,(w,h),fps)
    inputs=['-i',str(silent),'-stream_loop','-1','-i',str(ASSETS/'football_transition.wav')]
    bed=(f'[1:a]aresample=48000,volume={.10 if narration else .30},atrim=duration={seconds},'
         f'afade=t=in:d=0.04,afade=t=out:st={seconds-.25}:d=0.25,asetpts=PTS-STARTPTS[bed];')
    if narration:
        inputs+=['-i',str(narration)]
        audio='[2:a]aresample=48000,adelay=350:all=1,apad[voice];[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=.98:latency=1[a]'
    else:
        audio='[bed]anull[a]'
    encode(output,inputs,'[0:v]null[v];'+bed+audio,seconds,fps)
    return output


def popup_frame(kind, root, font, size, t):
    if kind not in ('social','engagement','subscribe'):
        raise ValueError('Unknown reminder kind')
    seconds=SOCIAL_SECONDS if kind=='social' else CTA_SECONDS
    canvas=Image.new('RGBA',size)
    if kind=='social':
        mark=ImageOps.contain(footer_artwork(root),size,Image.Resampling.LANCZOS)
        canvas.alpha_composite(mark,((size[0]-mark.width)//2,(size[1]-mark.height)//2))
    else:
        # Draw at design resolution then scale, including at the small draft profile.
        design=Image.new('RGBA',(860,84));d=ImageDraw.Draw(design)
        d.rounded_rectangle((1,1,858,82),radius=18,fill=INK,outline=VIOLET,width=2)
        if kind=='engagement':
            # Icons only: a clean activation and a separately timed bell ring.
            liked=t>=THUMB_SECONDS
            color='#77d9aa' if liked else 'white'
            d.rounded_rectangle((196,32,210,65),radius=3,fill=color)
            d.polygon([(217,64),(217,32),(228,22),(233,8),(242,8),(246,16),(243,33),(268,33),(273,39),(266,64)],fill=color)
            if THUMB_SECONDS<=t<THUMB_SECONDS+.35:
                r=round(31+35*(t-THUMB_SECONDS));d.ellipse((235-r,42-r,235+r,42+r),outline='#77d9aa',width=2)
            bell=Image.new('RGBA',(100,84));bd=ImageDraw.Draw(bell)
            gold='#f4ce81' if t>=BELL_SECONDS else 'white'
            bd.ellipse((27,14,73,61),fill=gold)
            bd.rectangle((26,37,74,58),fill=gold)
            bd.polygon([(26,52),(18,64),(82,64),(74,52)],fill=gold)
            bd.ellipse((43,65,57,76),fill=gold);bd.ellipse((45,7,55,19),fill=gold)
            if BELL_SECONDS<=t<BELL_SECONDS+.9:
                bell=bell.rotate(12*math.sin((t-BELL_SECONDS)*28),resample=Image.Resampling.BICUBIC)
            design.alpha_composite(bell,(550,0))
        else:
            clicked=t>=CTA_CLICK_SECONDS
            face=ImageFont.truetype(str(font),43)
            d.rounded_rectangle((170,12,822,71),radius=12,fill='#006A4B' if clicked else '#9636F2')
            d.text((496,42),'SUBSCRIBED' if clicked else 'SUBSCRIBE',font=face,fill='white',anchor='mm')
            if .9<t<2.65:
                x=790-round(160*ease((t-.9)/1.2));y=62-round(12*ease((t-.9)/1.2))
                if CTA_CLICK_SECONDS<=t<CTA_CLICK_SECONDS+.3:
                    r=round(12+65*(t-CTA_CLICK_SECONDS));d.ellipse((x-r,y-r,x+r,y+r),outline='#f4ce81',width=3)
                d.polygon([(x,y),(x+5,y+33),(x+13,y+24),(x+23,y+25)],fill='white',outline='#070D1F',width=2)
        canvas=design.resize(size,Image.Resampling.LANCZOS)
    alpha=visibility(t,seconds)
    canvas.putalpha(canvas.getchannel('A').point(lambda a:round(a*alpha)))
    # A short right-edge entrance/exit remains entirely within the reserved lane.
    shift=round((1-alpha)*size[0]*.10)
    shifted=Image.new('RGBA',size);shifted.alpha_composite(canvas,(shift,0))
    return shifted


def popup_clip(kind, root, font, work, w, h, fps):
    box=SOCIAL_BOX if kind=='social' else CTA_BOX
    size=(max(2,round((box[2]-box[0])*w/1920)),max(2,round((box[3]-box[1])*h/1080)))
    seconds=SOCIAL_SECONDS if kind=='social' else CTA_SECONDS
    output=Path(work)/f'{kind}-popup.mov'
    write_animation((popup_frame(kind,root,font,size,i/fps) for i in range(round(seconds*fps))),output,size,fps,alpha=True)
    return output
