"""潜力：共用同一套镜头数据，排版为 Markdown 与白底单栏 HTML。"""
from html import escape
import re

FIELDS = ('场景','站位锁','服装/资产锁','画面内容','光影','色调','光圈/景深','台词','内心 OS','人声','音效','节奏','方言')
COLOR = ('palette','saturation','film_stock','grain','halation')
CSS = '''*{box-sizing:border-box;letter-spacing:0}
body{margin:0;background:#fff;color:#1c1c1c;font:16px/1.53 "Microsoft YaHei","PingFang SC",system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:862px;margin:auto;padding:30px 36px 90px}
header{font-weight:500;line-height:1.45}span{display:inline-block;max-width:100%;vertical-align:top}
h1{font-size:26px;line-height:1.45;margin:29px 0 0;font-weight:700}
h2{font-size:21px;line-height:1.53;margin:32px 0 25px;font-weight:650}
p{margin:0 0 2px;orphans:2;widows:2}strong{font-weight:700}section{break-inside:avoid}h1,h2{break-after:avoid}
@media(max-width:690px){main{padding:20px 6.8% 60px}body{font-size:15px;line-height:1.48}h1{font-size:24px;margin-top:28px}h2{font-size:20px;margin:30px 0 24px}}
@media(max-width:470px){main{padding:16px 17px 52px}h1{font-size:21px}h2{font-size:18px;line-height:1.55;margin:25px 0 19px}}
@media print{main{padding:0;max-width:none}body{font-size:10.5pt}h1{font-size:17pt}h2{font-size:14pt;margin:16pt 0 11pt}@page{size:A4;margin:17mm}}'''


def groups(value, separator=' | '):
    parts = clean(value).split(separator)
    tail = ' |' if separator == ' | ' else ''
    return separator[-1].join('<span>'+escape(s)+(tail if i < len(parts)-1 else '')+'</span>'
                             for i, s in enumerate(parts))


def required(o, key):
    value = o.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'工作版缺少 {key}')
    return value.strip()


def integer(n, key):
    if type(n) is not int or n < 1:
        raise ValueError(f'工作版 {key} 要用正整数')
    return n


def clean(value):
    return ' '.join(value.strip().splitlines())


def md(value):
    return re.sub(r'([\\`*\[\]~])',r'\\\1',escape(clean(value),quote=False))


def join(parts):
    # Distinct events can intentionally repeat a word, movement or cue.
    return '；'.join(s.rstrip('。；') for s in parts if s) or '无'


def effect_text(event, key):
    value = event.get(key)
    if value is None:
        return ''
    if not isinstance(value, str):
        raise ValueError(f'{key} 须为文字')
    value = value.strip().rstrip('；。')
    empty = ('无', '无打斗') if key == 'fight' else ('无', '无音效', '静音', '无声', '无台词')
    return '' if value in empty else value


def paragraph(s):
    return s if s.endswith(('。','？','！','”','）')) or s=='无' else s+'。'


def state_text(p, code):
    position = required(p['states'],code)
    pair = p.get('pair')
    if not pair or code != pair['state']:
        return position
    return '；'.join([position] + [required(pair,k) for k in ('hands','prop','gaze','motion')])


def rows(p, w, clip, shot, slate, outfits, start, stop):
    events = [p['events'][eid] for eid,_ in shot['beats']]
    cast = p['cast']
    people = [f'{who}{cast[who]["look"]}，穿{outfits[who]}' for who in clip['cast']]
    actions, dialogue, inner, voices, sfx, fights = [], [], [], [], [], []
    for event in events:
        actions.append(event['action'])
        for who,item in event.get('change',{}).items():
            outfits[who] = item
            actions.append(f'{who}此后穿着{item}')
        if p['audio']!='静音':
            sfx.append(effect_text(event, 'sound'))
        fight = effect_text(event, 'fight')
        if fight:
            fights.append(fight)
        line = event.get('line')
        if not line:
            continue
        who, kind = line['who'], line['kind']
        prefix = '后配，' if p['audio']=='后配' else ''
        if kind=='OS':
            inner.append(f'{who}（{prefix}闭唇，嘴不动，旁人听不见）：“{line["text"]}”')
        else:
            source = kind+'，画内人不做口型' if kind in ('画外','旁白') else '仅本人开口'
            dialogue.append(f'{who}（{prefix}{line["how"]}，{source}）：“{line["text"]}”')
        voice = cast[who]['voice']+'，' if p['voice_lock'] and who in cast else ''
        voices.append(f'{who}：{voice}{line["how"]}'+('，'+line['reading'] if line.get('reading') else ''))
    if p.get('pair') and stop == 30 and events[-1]['out'] == p['pair']['state']:
        actions.append('结束位置：'+state_text(p,events[-1]['out']))
    if fights:
        actions.append('打斗：'+join(fights))
    sound = paragraph(join(sfx))
    if p['audio']=='原生' and sound!='无':
        sound += '（48 kHz 原生音画目标，待验）'
    if p['audio']=='后配' and sound!='无':
        sound = '后期拟音：'+sound
    tone = (required(w,'tone'), '，'.join(f'{k}={required(w,k)}' for k in COLOR)+'。')
    score = integer(slate.get('score'),'score')
    if score > 10:
        raise ValueError('节奏强度不能超过 10 分')
    pulse = required(slate,'pulse').rstrip('。')
    return [f'{w["place"]}，{w["time"]}', paragraph(state_text(p,events[0]['in'])),
            paragraph(join(people+[p['assets']])),paragraph(join(actions)),
            paragraph(slate.get('light') or p['light']),tone,
            paragraph(f'f/{shot["f"]:g}，{shot["depth"]}，{shot["frame"]}'),
            join(dialogue), join(inner), join(voices), sound,
            f'{score} 分，{pulse}，{start:g}–{stop:g} 秒。',slate.get('dialect') or '无']


def documents(p):
    w = p.get('work')
    if not isinstance(w,dict):
        raise ValueError('导出前请按示例补齐 work 与每条 slates 版式字段')
    ep,sc = (integer(w.get(k),k) for k in ('episode','scene'))
    code = f'{ep:02d}-{sc:02d}'
    place,_,zone = (required(w,k) for k in ('place','time','zone'))
    title = f'【工作版】 第{ep:02d}集　{code}　{place}'
    generic = w.get('generic',False)
    if type(generic) is not bool or (generic and len(p['tracks'])!=1):
        raise ValueError('通用工作版须指定单一排时轨，generic 为布尔值')
    docs = {}
    for track,clips in p['tracks'].items():
        dest = '通用' if generic else track
        container = '分段短镜' if len(clips)>1 else clips[0].get('container') or ('连续长镜' if len(clips[0]['shots'])==1 else '通用短镜')
        if track == 'Seedance 2.5' and p.get('pair'):
            container = '60 秒全片｜A、B 各独立生成 30 秒'
        meta = f'【潜力 3.0】模式：{p["mode"]} | 画幅：{p["ratio"]} | 介质：{p["medium"]} | 目标轨：{dest} | 音色开关：{"开" if p["voice_lock"] else "关"} | 容器：{container}'
        plain = [md(meta),'','# '+md(title),'']
        page = [f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>潜力 · {escape(p["title"])} · {escape(dest)}</title><style>{CSS}</style></head><body><main><header>{groups(meta)}</header><h1>{groups(title,"　")}</h1>']
        outfits = {who:person['wardrobe'] for who,person in p['cast'].items()}
        offset = last = 0
        for clip in clips:
            t = 0
            slates = clip.get('slates')
            if not isinstance(slates,list) or len(slates)!=len(clip['shots']):
                raise ValueError(f'{dest}：每镜须有一份 slates 镜头版式资料')
            for shot,slate in zip(clip['shots'],slates):
                num = integer(slate.get('number',last+1),'number')
                if num<=last:
                    raise ValueError('同一场内镜号必须递增且不重复')
                last = num
                name,angle,motion,kind = (required(slate,k) for k in ('name','angle','motion','kind'))
                heading = ' | '.join([f'{code}-{num:02d}　{name}',zone,shot['size'],f'{shot["mm"]:g}mm f/{shot["f"]:g}',angle,motion,kind])
                end = shot['beats'][-1][1]
                data = rows(p,w,clip,shot,slate,outfits,offset+t,offset+end)
                t = end
                plain.extend(['## '+md(heading),''])
                page.append(f'<section><h2>{groups(heading)}</h2>')
                lines=[]
                for label,field in zip(FIELDS,data):
                    unit = field if isinstance(field,tuple) else (field,)
                    lines.append(f'**{label}**　'+'  \n'.join(md(i) for i in unit))
                    page.append(f'<p><strong>{label}</strong>　'+'<br>'.join(escape(clean(i)) for i in unit)+'</p>')
                plain.extend(['  \n'.join(lines),''])
                page.append('</section>')
            offset += clip['seconds']
        page.append('</main></body></html>')
        stem = f'{code}_工作版_{dest}'
        docs[stem+'.md'] = '\n'.join(plain).rstrip()
        docs[stem+'.html'] = '\n'.join(page)
    return docs
