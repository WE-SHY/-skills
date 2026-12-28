"""Compare with an independent dialogue/cue source and produce a local review."""
from itertools import zip_longest
from pathlib import Path
import json


def quote_spans(raw):
    pairs = {'“':'”', '「':'」', '『':'』', '‘':'’', '"':'"'}
    stack, result = [], []
    for i, c in enumerate(raw):
        if stack and c == stack[-1]:
            stack.pop()
            if not stack:
                if not raw[start:i].strip():
                    raise ValueError('原文含空引号，请改用核准清单')
                result.append({'text':raw[start:i]})
        elif c in pairs:
            if not stack:
                start = i+1
            stack.append(pairs[c])
        elif c in ('”','」','』'):
            raise ValueError('原文引号没有正确配对，请改用核准清单')
    if stack or not result:
        raise ValueError('引号未闭合或无可识别引号，请用 JSON 核准清单登记原话')
    return result


def check_cues(p, cues):
    if not isinstance(cues, list):
        raise ValueError('cues 须为数组')
    for item in cues:
        if not isinstance(item,dict) or item.get('kind') not in ('打斗','音效'):
            raise ValueError('cues 每项须指定 kind 为打斗或音效')
        if 'sections' in p:
            n,i = item.get('section'),item.get('shot')
            start = p.get('first',1)
            if (type(n) is not int or type(i) is not int or not start <= n < start+len(p['sections'])
                    or not 1 <= i <= len(p['sections'][n-start]['shots'])
                    or set(item) != {'section','shot','kind'}):
                raise ValueError(f'复核清单镜号或字段错误：{item}')
            unit = p['sections'][n-start]['shots'][i-1]
            label = f'分镜{n} 镜号{i}'
        else:
            label = item.get('event')
            if set(item) != {'event','kind'} or label not in p['events']:
                raise ValueError(f'复核清单事件或字段错误：{item}')
            unit = p['events'][label]
        field = {'打斗':'fight','音效':'sound'}[item['kind']]
        if (unit.get(field) or '').strip().rstrip('。；') in ('','无','无打斗','无音效','静音','无声','无台词'):
            raise ValueError(f'{label} 缺少核准清单中的{item["kind"]}')


def check_source(p, path, unique_pairs):
    if path is None:
        return '未提供独立原文。请回看原文，工程内登记的台词可能有遗漏。'
    raw = Path(path).read_text(encoding='utf-8-sig')
    structured = path.suffix.lower() == '.json'
    if structured:
        data = json.loads(raw, object_pairs_hook=unique_pairs)
        if not isinstance(data,dict) or set(data)-{'source_lines','cues'} or not isinstance(data.get('source_lines'), list):
            raise ValueError('独立核准清单须含 source_lines 数组，可附 cues 数组')
        expected = data['source_lines']
        for s in expected:
            if (not isinstance(s,dict) or set(s) != {'who','kind','text'} or
                    not all(isinstance(v,str) and v.strip() for v in s.values())):
                raise ValueError('核准清单每句需有 who、kind、text')
        cues = data.get('cues', [])
        check_cues(p, cues)
    else:
        expected = quote_spans(raw)
    if 'sections' in p:
        actual = p['source_lines']
    else:
        actual = [p['events'][eid]['line'] for eid in p['order'] if p['events'][eid].get('line')]

    def tokens(lines):
        for s in lines:
            for ch in s['text']:
                yield (ch, s['who'], s['kind']) if structured else (ch,)

    for idx, (a,b) in enumerate(zip_longest(tokens(expected), tokens(actual)), 1):
        if a != b:
            def show(t):
                return '／'.join(t) if t else '已结束'
            raise ValueError(f'原话第 {idx} 个字符处不符，原文「{show(a)}」，工程「{show(b)}」。请核对漏句、顺序、标点或声源')
    if structured:
        return f'核准清单的 {len(expected)} 段文字、逐字声源和 {len(cues)} 项末注位置已核对。'
    return f'已按顺序核对 {len(expected)} 处外层引号内的全文和标点。说话人、无引号内容与物件题字需人工核对。'


def report(p, result, source_message, snapshot, extra=()):
    rows = ['# 分镜复核', '', source_message, '']
    notes = []
    if 'sections' in p:
        count = sum(len(sec['shots']) for sec in p['sections'])
        total = sum(r['seconds'] for r in result)
        rows.append(f'共 {len(result)} 段、{count} 镜，剪辑时长 {total:.1f} 秒。')
        for section,row in zip(p['sections'],result):
            label = f'分镜{row["number"]}'
            notes.extend(label+' '+msg for msg in row['review'])
            for num,shot in enumerate(section['shots'],1):
                for k, name in (('hold_reason','留镜'), ('equal_reason','同拍'), ('cue_reason','末注')):
                    if shot.get(k):
                        notes.append(f'{label} 镜号{num} {name}依据为{shot[k]}')
    else:
        rows.append(f'共 {len(result)} 条平台轨，{len(p["order"])} 个事件，每轨 {p["seconds"]} 秒。')
        for name, clips in result.items():
            for n,clip in enumerate(clips,1):
                notes.extend(f'{name} 第{n}条 {s}' for s in clip['notes'] if s.startswith('试读提醒'))
    if snapshot:
        last = snapshot['timeline'][-1]
        rows += ['', f'本场登记了 {len(last["changes"])} 次状态变化。']
        for change in last['changes']:
            rows.append(f'- {change["at"]}　{change["key"]}　{change["before"]} → {change["after"]}')
    else:
        rows += ['', '未启用场记快照。']
    rows += ['', '## 需要复看', '']
    rows.extend('- '+s for s in notes + list(extra))
    rows += ['- 对照原文逐个确认情节、原话、知情顺序和揭晓时点。逐镜核对打斗与声音。',
             '- 检查手别、道具、衣装、轴线和主光。结构化场记只能比较已填的状态。',
             '- 实读对白，再看留镜是否有新变化。时间计算无法验证实际发音、口型或成片。']
    return '\n'.join(rows)
