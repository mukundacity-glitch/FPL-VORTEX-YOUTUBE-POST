"""Pure narration boundary: strip presentation syntax and reject leaked cues.

Never rewrite spoken statistics, names, contractions or signed numeric values.
The original pasted script remains privately stored; this is a derived speech view.
"""
import html
import re

CUE_LABEL=r'(?:animation(?: style| instructions?| directions?| cues?)?|visuals?(?: instructions?| directions?)?|graphics?(?: layout| instructions?)?|player card layout|layout|camera(?: movement)?|transitions?|on[- ]screen(?: text)?|sound effects?|sfx|music|b[- ]?roll|production(?: settings| notes?)?|editor(?: notes?)?|render(?: instructions?)?|timestamps?|timing|duration|voice settings|narration settings)'
TIME=r'\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?'
TIME_RANGE=TIME+r'(?:\s*(?:-|–|—|to|→)\s*'+TIME+r')?'
EMOJI=r'[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]'
ACTION=r'(?:cut to|fade (?:in|out|to)|zoom (?:in|out|on)|pan (?:to|across)|(?:show|display|reveal|animate|highlight|overlay|insert|pop up|slide in)\s+(?:(?:the|a|an|my|our|each|all|next|top five|top 5|full|large|premium)\s+)*(?:player cards?|hero cards?|cards?|team logos?|club logos?|logos?|crests?|charts?|tables?|graphs?|boards?|pitch|heatmaps?|fixtures?|fixture tiles?|text|numbers?|stats|graphics|images?|portraits?|rankings?))'
INLINE_CUE=re.compile(r'\[\s*(?:'+CUE_LABEL+r'\s*[:–—-][^\]\n]+|'+ACTION+r'[^\]\n]*|'+TIME_RANGE+r'[^\]\n]*|pause|beat)\s*\]|\(\s*'+CUE_LABEL+r'\s*:[^)\n]+\)',re.I)
CUE_START=re.compile(r'^\s*(?:'+CUE_LABEL+r'\s*(?:[:–—-]|$)|'+TIME_RANGE+r'(?:\s|$)|'+ACTION+r'\b)',re.I)

def decorative_prefix(text):
    text=re.sub(r'^\s*(?:>\s*)?(?:#{1,6}\s*)?(?:(?:[-+•▪◦‣–—]|\d{1,2}[.)])\s+)?','',text)
    return re.sub(r'^(?:'+EMOJI+r'|\s)+','',text).strip('*_ ').strip()

def clean_spoken(text):
    text=html.unescape(text).replace('\r\n','\n').replace('\r','\n')
    text=re.sub(r'<!--.*?-->','',text,flags=re.S)
    text=re.sub(r'!\[[^\]]*\]\([^)]*\)','',text)
    text=re.sub(r'\[([^\]]+)\]\((?:https?://)[^)]*\)',r'\1',text)
    text=re.sub(r'(?i)<br\s*/?>','\n',text)
    text=re.sub(r'(?i)</?(?:b|strong|i|em|u|p)>','',text)
    lines=[]
    for line in text.split('\n'):
        if re.fullmatch(r'\s*(?:[-–—*_]{2,}|~~~+|`{3,}(?:\w+)?)\s*',line):
            continue
        line=re.sub(r'^\s*(?:>\s*)?(?:#{1,6}\s+)?(?:(?:[-+•▪◦‣–—]|\d{1,2}[.)])\s+)','',line)
        line=re.sub(r'^\s*(?:>\s*|#{1,6}\s+)+','',line)
        line=re.sub(EMOJI,'',line)
        line=re.sub(r'(?<=\d)\s*\*\s*(?=\d)',' times ',line)
        line=line.replace('*','').replace('`','')
        line=re.sub(r'(?<!\w)_{1,2}(?=\S)|(?<=\S)_{1,2}(?!\w)','',line)
        line=re.sub(r'[ \t]+[–—-]+[ \t]+',', ',line)
        line=re.sub(r'(?<=\w)—(?=\w)',', ',line)
        line=re.sub(r'\s+,',',',line)
        lines.append(line.rstrip())
    return '\n'.join(lines).strip()

def require_speech_only(text):
    """Stop ambiguous production markup before any network speech request."""
    if not isinstance(text,str) or not text.strip():
        raise ValueError('Spoken narration is empty')
    if re.search(r'(?i)(?<!\w)'+CUE_LABEL+r'\s*:',text):
        raise ValueError('Inline production label remains in spoken narration')
    if INLINE_CUE.search(text) or re.search(r'[\x60*]|(?:https?://)|<[^>\n]+>|(?m:^\s*\|.*\|)',text):
        raise ValueError('Production markup remains in spoken narration')
    for line in text.splitlines():
        candidate=decorative_prefix(line)
        if CUE_START.match(candidate) or re.match(r'(?i)^(?:narration|voice[- ]?over|spoken text|script)\s*:',candidate):
            raise ValueError('Production direction remains in spoken narration')
    return text
