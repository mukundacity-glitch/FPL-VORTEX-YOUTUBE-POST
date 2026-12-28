"""Evidence-led X posts, with a separately labelled copy-safe character count."""
import re


def x_length(text):
    # twitter-text's single-weight Unicode ranges; no URLs or emoji in these posts.
    return sum(1 if (ord(c) <= 0x10FF or 0x2000 <= ord(c) <= 0x200D
                     or 0x2010 <= ord(c) <= 0x201F or 0x2032 <= ord(c) <= 0x2037)
               else 2 for c in text)


def validate(text):
    lines = text.splitlines()
    if not 277 <= len(text) <= 280 or x_length(text) > 280:
        raise ValueError('Post must be 277–280 characters and fit X weighted length')
    if (len(lines) != 9 or lines[1] or not re.fullmatch(r'GW\d+: [A-Z0-9 /&-]+', lines[0])
            or any(not line.startswith('▸ ') for line in lines[4:7])
            or len(re.findall(r'(?<!\w)#\w+', text)) != 3
            or not re.fullmatch(r'#FPL #\w+ #FPLGW\d+', lines[-1])):
        raise ValueError('Post structure differs from the approved format')


def compose(gw, title, topic, facts, move, trap, plan):
    """Fit whole editorial sentences; never truncate claims or pad with whitespace."""
    hooks = ('Read this before the deadline.', 'Your next move needs evidence.',
             'Check the evidence before you move.', 'Make the next transfer count.',
             'A sharper decision starts here.', 'Before you lock that transfer.',
             'Save this for your deadline check.', 'Put the numbers in context.',
             'One decision can shape your week.', 'Start your deadline check here.',
             'Your next transfer deserves more than last week\'s points.',
             'Save the evidence and revisit it before your next deadline.',
             'A useful shortlist starts with the numbers behind the points.',
             'You have limited transfers. Give each one a clear purpose.',
             'Before your next move, ask what the evidence actually supports.',
             'A strong plan leaves room for the next piece of team news.',
             'Keep this board handy while you weigh your deadline decisions.',
             'Check these numbers against your own squad.',
             'Use the evidence to review your next transfer.',
             'Your next move needs a fixture and minutes check.',
             'Put these numbers beside your current squad.',
             'Check the trade-off before you spend a transfer.')
    follows = ('Follow for sharp weekly edges.', 'Follow for weekly FPL analysis.',
               'Follow for measured FPL moves.', 'Follow for clear weekly calls.',
               'Follow for weekly transfer insight.', 'Follow for more FPL insight.',
               'Follow for the next deadline.', 'Follow for evidence-led FPL.',
               'Follow for weekly squad planning.', 'Follow for smarter FPL planning.',
               'Follow for the weekly evidence behind better FPL decisions.',
               'Follow for practical weekly FPL analysis and transfer planning.',
               'Follow for clear FPL analysis before every gameweek deadline.',
               'Follow for measured weekly FPL insight you can use in your squad.',
               'Follow for weekly numbers, transfer context and deadline checks.')
    follows += ('Follow for weekly FPL numbers and context.',
                'Follow for FPL insight before each deadline.',
                'Follow for weekly transfer and captain checks.',
                'Follow for clear numbers and practical FPL calls.')
    offset = sum(map(ord, title))
    hooks = hooks[offset % len(hooks):] + hooks[:offset % len(hooks)]
    follows = follows[offset % len(follows):] + follows[:offset % len(follows)]
    for fact in facts:
        for hook in hooks:
            for follow in follows:
                for verb in ('Plan', 'Next', 'Ahead', 'Next up', 'Your plan',
                             'Next step', 'Next move', 'Plan ahead', 'Looking ahead'):
                    text = (f'GW{gw}: {title}\n\n{hook}\n{fact}\n'
                            f'▸ {move}\n▸ {trap}\n▸ {verb}: {plan}\n'
                            f'{follow}\n#FPL #{topic} #FPLGW{gw}')
                    if 277 <= len(text) <= 280 and x_length(text) <= 280:
                        validate(text)
                        return text
    raise ValueError('Evidence and editorial copy do not fit the post budget: ' + title)


def document(post):
    validate(post)
    return f'{post}\nCharacter count: {len(post)}\n'
