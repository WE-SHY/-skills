"""即梦分段稿与可选的 45 秒直出：先逐镜计时，再合计，不推算均值。"""
from decimal import Decimal, InvalidOperation
import html
from pathlib import Path
import re


MUTE = re.compile(r'^(?:全程|全片|本段|本场)?(?:纯静音|静音|无声)(?=\s*[。；，、：,;:]|$)')
LABEL = re.compile(r'(?:台词|对白|旁白|画外音?|内心\s*OS|OS|打斗|音效|SFX|镜号\s*\d+|分镜\s*\d+|场景)\s*[:：]'
                   r'|【(?:打斗|音效|台词|对白|旁白|OS|SFX)】', re.I)
HAN = re.compile(r'[〇\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]')
OPEN_MOUTH = re.compile(r'(?:张开?嘴|张口|开口(?:说|问|喊|回答|道|叫|念|发声)|(?:双唇|嘴唇|唇瓣)(?:微微?|轻轻?|缓缓)?(?:开合|动|启|张开|翕动)|对口型(?:说|念))')
NEGATED = re.compile(r'(?:没有|并未|未曾|不曾|不再|从未|不|没|未|无需|禁止|避免)(?:再|曾|去|要|有)?(?:微微|轻轻)?$')
DIRECT_SECONDS = Decimal('45.0')
PACES = {k: Decimal(v) for k,v in (
    ('常规','4.5'), ('动作','4.5'), ('反转','4.5'), ('对白','4.5'),
    ('情感','6'), ('悬疑','7'), ('大场面','8'))}


def pace_for(obj, fallback):
    pace = obj.get('pace', fallback)
    require(isinstance(pace,str) and pace in PACES, 'pace 限 ' + '、'.join(PACES))
    return pace


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fields(obj, allowed, label):
    require(isinstance(obj, dict), f'{label} 须为对象')
    extra = set(obj).difference(allowed.split())
    if extra:
        raise ValueError(f'{label} 有未识别或放错位置的字段：{", ".join(sorted(extra))}。'
                         '台词、打斗和音效分别放在对应镜号的 line、fight 和 sound 中')


def field(obj, key):
    value = obj.get(key)
    require(isinstance(value, str) and value.strip() and value.splitlines() == [value],
            f'{key} 须为一行非空文字')
    return value


def seconds(value, label, zero=False):
    require(type(value) in (int, float), f'{label} 须为数字')
    d = Decimal(str(value))
    try:
        valid = d.is_finite() and (d >= 0 if zero else d > 0) and d == d.quantize(Decimal('0.1'))
    except InvalidOperation:
        valid = False
    require(valid,
            f'{label} 须按 0.1 秒填写，不能为负或缺时长')
    return d


def direction(obj, key):
    value = field(obj, key).strip()
    require(not re.search(r'[“”"]|(?:说|问|喊|答|道|吼)\s*[:：]?\s*[‘「『\']', value) and not LABEL.search(value),
            f'{key} 中不要嵌入台词或另加标签；用对应字段，画面内必要的物件题字可用「」')
    return value


def mouth_moves(value, who='', others=()):
    # A different named subject in this clause may be moving their mouth.
    for m in OPEN_MOUTH.finditer(value):
        prefix = value[:m.start()]
        if NEGATED.search(prefix):
            continue
        clause = re.split(r'[，。；、,;！？」\n]', prefix)[-1].strip()
        if who and who not in clause:
            if any(name and clause.endswith(name) for name in others if name != who):
                continue
            if re.search(re.escape(who)+r'[^，。；]{0,8}(?:紧闭|闭口|闭唇|抿住|不动)', prefix) and re.search(
                    r'(?:的|而|却见|旁边|对面|身旁)[\u3400-\u9fff]{2,4}$', clause):
                continue
        return True
    return False


def spoken_units(line, part):
    count = len(HAN.findall(part))
    other = re.findall(r'[^\W_]+', HAN.sub(' ', part))
    require(count or other, '原话片段须有实际发音，不能单放标点')
    if other:
        require('units' in line and 'reading' in line, '数字或外语请按本片段实际读法填写 units 和 reading')
    units = line.get('units', count)
    require(type(units) is int and units > 0, 'units 须为正整数')
    require(units >= count + len(other), '不能用 units 缩减原话中的汉字数或漏算数字、外语')
    if units != count or 'reading' in line:
        reading = field(line, 'reading')
        if other:
            require(re.search(r'[^\W_]', reading), 'reading 须给出实际读法')
            require(units >= len(HAN.findall(reading)), 'units 不能少于读法中的发音汉字数')
    return units


def notes(rows, effects):
    for label, parts in effects.items():
        if parts:
            rows.append(label + '：' + '；'.join(parts) + '。')


class Dialogue:
    def __init__(self, source):
        require(isinstance(source, list), 'source_lines 须按原文顺序逐句登记')
        for n, src in enumerate(source, 1):
            fields(src, 'who kind text', f'source_lines 第 {n} 句')
            direction(src, 'who')
            require(field(src, 'kind') in ('对白', '画外', 'OS', '旁白'), f'第 {n} 句声源限对白、画外、OS 或旁白')
            whole = field(src, 'text').strip()
            require((whole[0], whole[-1]) not in [('“', '”'), ('"', '"'), ('「', '」'), ('『', '』')],
                    f'第 {n} 句不要重复登记整句外层引号，保留原句内部的引用')
        self.source = source
        self.index = self.offset = 0

    def take(self, line, duration, one_take, action, pace='常规'):
        require(isinstance(line, dict), '一个镜号只可有一位发声者，换人请拆镜')
        require(not {'who', 'kind', 'text'} & set(line), '说话人与原话取自 source_lines；跨镜用 part')
        fields(line, 'id part how read alone off units reading', 'line')
        n = line.get('id')
        require(type(n) is int and n == self.index + 1 and n <= len(self.source),
                f'原话漏句、重复或调序，应从第 {self.index + 1} 句的未用部分开始')
        src = self.source[self.index]
        who, kind, whole = src['who'], src['kind'], src['text']
        part = field(line, 'part') if 'part' in line else whole[self.offset:]
        require(part and whole.startswith(part, self.offset), f'第 {n} 句片段与原文不连续，检查标点、漏字与重复')
        end = self.offset + len(part)
        if end < len(whole):
            rest = whole[end:]
            require(not re.match(r'\s*[,，。．.、；;:：?!？！…⋯）)】”’」』]', rest)
                    and not part.rstrip().endswith(('（', '(', '【', '“', '‘', '「', '『')),
                    f'第 {n} 句断在标点前后，请把标点与对应原话放在一起')
            require(not re.fullmatch(r'[A-Za-z0-9０-９]{2}', part[-1] + rest[0]),
                    f'第 {n} 句不要切断英文单词或连续数字')
        off = line.get('off', False)
        require(type(off) is bool and (not off or kind == '对白'), 'off 只给切出画面的原对白使用')
        units = spoken_units(line, part)
        read = seconds(line.get('read'), '试读秒数 read')
        alone = seconds(line.get('alone', 0), '独占动作秒数 alone', True)
        require(read + alone <= duration, f'第 {n} 句需要 {read + alone:.1f} 秒，本镜只有 {duration:.1f} 秒，请挪切点或顺延')
        require(read <= Decimal('3.8') or one_take or PACES[pace] > Decimal('4.5'),
                f'第 {n} 句连续发声超过 3.8 秒，请按语义跨镜')
        require(units <= read * 6, f'第 {n} 句 {units} 个发音字只留了 {read:.1f} 秒，超过每秒 6 字，请顺延，勿提速吞字')
        how = direction(line, 'how')
        if kind == 'OS':
            require(not mouth_moves(action, who, [s['who'] for s in self.source]) and not mouth_moves(how),
                    f'{who}的内心 OS 须闭口，调整画面表演')
            prefix = f'{who}闭口，内心OS（{how}）'
        elif kind == '旁白':
            prefix = ('旁白' if who == '旁白' else who + '旁白') + f'（{how}）'
        else:
            prefix = who + ('画外' if off or kind == '画外' else '') + how
        self.offset += len(part)
        if self.offset == len(whole):
            self.index += 1
            self.offset = 0
        return f'{prefix}：“{part}”', units


def review_shot(shot, length, recent, muted, label, direct=False):
    recent.append(length)
    del recent[:-6]
    checks = []
    # Compare corresponding beats, including patterns that cross section boundaries.
    if direct and len(recent) == 6:
        for period in (1, 2, 3):
            groups = [recent[i::period] for i in range(period)]
            if all(max(g) - min(g) <= Decimal('0.2') for g in groups):
                require(shot.get('equal_reason') and field(shot, 'equal_reason'),
                        f'{label}最近六镜疑似均分或循环套时，请按动作与台词重看切点；确有节拍依据才写 equal_reason')
                break
    if len(recent) >= 3 and len(set(recent[-3:])) == 1:
        require(shot.get('equal_reason') and field(shot, 'equal_reason'),
                f'{label}连续三镜等长，请重看切点；确有同拍依据才写 equal_reason')
    elif len(recent) >= 3 and max(recent[-3:]) - min(recent[-3:]) <= Decimal('0.2'):
        checks.append('三镜近似等长，按表演落点复核，不要人为错开小数')
    elif any(len(recent) >= 2*k and recent[-2*k:-k] == recent[-k:] for k in (2, 3)):
        checks.append('镜长形成循环，检查是否套用了同一节拍')
    if len(recent) >= 2 and min(recent[-2:]) > Decimal('2.5') and not shot.get('hold_reason'):
        checks.append('连续长镜，确认每一拍都有新变化')
    missing = []
    contact = re.search(r'正中.{0,5}靶|击中.{0,4}靶|双剑相碰|两剑相撞|拳面触靶', shot['action'])
    if 'fight' not in shot and (contact or re.search('挥拳|出拳|格挡|架住来剑|刺向|劈向|踢向|闪避|击中|反击|拳头落空|横剑挡|挥刀|躲过来拳', shot['action'])):
        missing.append('疑有交手，核对是否缺打斗末注')
    if not muted and 'sound' not in shot and (contact or re.search('传来.{0,12}声|一声.{0,8}响|响起|碰撞声|警报声|脚步声|敲门声|铃铛响|钟声|门外.{0,4}轻叩', shot['action'])):
        missing.append('疑有声响，核对是否缺音效末注')
    if direct and missing:
        require('cue_reason' in shot, f'{label}：' + '；'.join(missing) +
                '。确有其事请补对应的 fight 或 sound；否定、误判等才填写 cue_reason 说明')
    else:
        checks.extend(missing)
    return [label + '：' + msg for msg in checks]


def render_section(section, number, speech, recent, audio, direct_at=None, default_pace='常规'):
    fields(section, 'scene shots fourth_reason one_take audio pace break_before', '分镜')
    pace = pace_for(section, default_pace)
    require(type(section.get('break_before', False)) is bool, 'break_before 须为布尔值')
    require(direct_at is None or not section.get('break_before'), '45 秒直出不可设置生成段断点')
    scene = direction(section, 'scene').rstrip('。；')
    local = section.get('audio', audio)
    require(local in ('原生', '静音'), 'audio 只接受原生或静音；后配请走专用工程')
    require(audio != '静音' or local == '静音', '全片静音时不能将本段改为原生')
    marked = MUTE.match(scene)
    require(not marked or section.get('audio') != '原生', '段首静音与本段原生声音设置矛盾')
    muted = local == '静音' or bool(marked)
    if marked:
        scene = scene[marked.end():].lstrip('。；，、：,;: ')
    require(scene and not re.search('同上|照前段|沿用前文|接上(?:一)?段|接前段|承接上段', scene),
            '请写清本段场景与起始状态')
    shots = section.get('shots')
    require(isinstance(shots, list) and 1 <= len(shots) <= 4, '每段通常 1～3 镜，动作特例最多 4 镜')
    if len(shots) == 4:
        field(section, 'fourth_reason')
    one_take = section.get('one_take', False)
    require(type(one_take) is bool and (not one_take or len(shots) == 1), '明确要求一镜到底时只写一个镜号')
    require(direct_at is None or not one_take, '45 秒直出是单条多镜稿，不能用 one_take 绕过镜长限制；真一镜请另排连续调度')
    rows = ['场景：' + ('静音。' if muted else '') + scene + '。']
    review = []
    effects = {'打斗': [], '音效': []}
    total, units = Decimal(0), 0
    for i, shot in enumerate(shots, 1):
        label = f'镜号{i}'
        allowed = 'camera action duration line fight sound hold_reason equal_reason pace state_in state_out'
        fields(shot, allowed if direct_at is None else allowed + ' cue_reason', label)
        if direct_at is not None:
            for key in ('cue_reason', 'hold_reason', 'equal_reason'):
                if key in shot:
                    require(field(shot, key).strip().rstrip('。；') not in ('', '无', '略', '没有', '占位', '同上'),
                            f'{label}的 {key} 请写本镜的实际依据，不填占位词')
        require(not muted or not {'line', 'sound'}.intersection(shot),
                f'{label} 静音与人声或音效冲突，请核对原文；保留交手画面和打斗末注，不要暗删原话')
        length = seconds(shot.get('duration'), f'{label}时长')
        shot_pace = pace_for(shot, pace)
        require(length <= PACES[shot_pace] or one_take,
                f'{label}超过{shot_pace}镜 {PACES[shot_pace]} 秒，请按表演变化拆镜')
        if 'hold_reason' in shot or (length > Decimal('3.8') and not one_take):
            require(field(shot, 'hold_reason').strip().rstrip('。；') not in ('','无','略','同上','占位','没有'),
                    f'{label}需说明持续表演和落点')
        total += length
        cam = direction(shot, 'camera')
        require(not re.search(r'[【】｜|]|\d+(?:\.\d+)?\s*(?:秒|s\b)', cam, re.I),
                f'{label}只填景别和机位或运镜，时长与括号自动生成')
        action = direction(shot, 'action').rstrip('。；')
        require(action, f'{label}缺少可看见的变化')
        review.extend(review_shot(shot, length, recent, muted, label, direct_at is not None))
        if 'line' in shot:
            try:
                phrase, chars = speech.take(shot['line'], length, one_take, action, shot_pace)
            except ValueError as exc:
                raise ValueError(f'{label}：{exc}') from exc
            action += ('' if action.endswith(('！', '？')) else '。') + phrase
            units += chars
        stop = '；' if i < len(shots) else ('' if action.endswith(('”', '！', '？')) else '。')
        rows.append(f'{label}：【{cam}｜{length:.1f}秒】{action}{stop}')
        for key, name in (('fight', '打斗'), ('sound', '音效')):
            if key in shot:
                value = direction(shot, key).rstrip('；。')
                require(not re.search(r'(?:分镜|镜号)\s*\d+', value), f'{label}的{name}由程序关联镜号，请勿手填')
                require(value not in ('', '无', '无打斗', '无音效', '静音', '无声', '无台词'),
                        f'{label}没有{name}时请省略 {key}')
                effects[name].append(f'{label} {value}')
    require(total <= 15, f'段长 {total:.1f} 秒超过 15 秒，请在自然落点另起分镜')
    require(units <= 30, f'有声原话共 {units} 字，超过 30 字，请按语义顺延，不删原话')
    notes(rows, effects)
    span = '' if direct_at is None else f'{direct_at:.1f}–{direct_at + total:.1f}秒｜'
    rows.insert(0, f'分镜{number}：（{span}共{total:.1f}秒）')
    return {'body': '\n'.join(rows), 'seconds': total, 'review': review, 'muted': muted,
            'isolate': one_take, 'break_before': section.get('break_before',False)}


def compile_sections(plan):
    require(isinstance(plan, dict), '工程须为对象')
    field(plan, 'title')
    require('tracks' not in plan and 'pair' not in plan, '即梦短稿与专用分轨请分工程导出')
    fields(plan, 'title source_lines sections first seconds offset audio direct45 pace project', '工程')
    pace = pace_for(plan, '常规')
    direct = plan.get('direct45', False)
    require(type(direct) is bool, 'direct45 只接受 true 或 false，未明确要求 45 秒直出时请省略')
    require(isinstance(plan.get('sections'), list) and plan['sections'], 'sections 不能为空')
    audio = plan.get('audio', '原生')
    require(audio in ('原生', '静音'), 'audio 只接受原生或静音；后配请走专用工程')
    speech = Dialogue(plan.get('source_lines'))
    start = plan.get('first', 1)
    require(type(start) is int and start > 0, '起始分镜号须为正整数')
    origin = seconds(plan.get('offset', 0), '续写起点 offset', True)
    if direct:
        require(start == 1 and origin == 0, '45 秒直出从分镜1、0.0 秒开始；返修时请带齐本条所有分镜')
        require('seconds' not in plan or seconds(plan['seconds'], '目标总长') == DIRECT_SECONDS,
                '45 秒直出与其他目标总长冲突，请确认是单条 45.0 秒还是普通分段稿')
    result, recent, elapsed = [], [], Decimal(0)
    for number, section in enumerate(plan['sections'], start):
        continuation = speech.offset > 0
        try:
            row = render_section(section, number, speech, recent, audio, elapsed if direct else None, pace)
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise ValueError(f'分镜{number}：{exc}') from exc
        row.update(number=number, offset=origin + elapsed, continuation=continuation)
        elapsed += row['seconds']
        result.append(row)
    require(speech.index == len(speech.source), f'第 {speech.index + 1} 句起还有原话未用完')
    if direct:
        diff = elapsed - DIRECT_SECONDS
        require(not diff, f'45 秒直出实际合计 {elapsed:.1f} 秒，{"超出" if diff > 0 else "还差"} {abs(diff):.1f} 秒。'
                          '请复核切点与可同步的动作，不平均回填、拖镜或删词')
    elif 'seconds' in plan:
        require(seconds(plan['seconds'], '目标总长') == elapsed, f'各镜合计 {elapsed:.1f} 秒与指定总长不符，不要平均回填')
    return result


def render_page(plan, rows, heading, panel=''):
    timeline, parts = [], []
    for row in rows:
        n, body, a = row['number'], row['body'], row['offset']
        b = a + row['seconds']
        timeline.append(f'<li><a href="#t{n}">分镜{n}　<span>{a:.1f}–{b:.1f} s</span></a></li>')
        if heading:
            caption, _, lines = body.partition('\n')
            parts.append(f'<span id="t{n}"><b>{html.escape(caption)}</b>\n{html.escape(lines)}</span>')
        else:
            parts.append(f'<article id="t{n}"><header><strong>{a:.1f}–{b:.1f} 秒</strong>'
                         f'<button type="button"><span>复制提示词</span></button></header>'
                         f'<pre>{html.escape(body)}</pre></article>')
    count = sum(len(s['shots']) for s in plan['sections'])
    elapsed = sum(row['seconds'] for row in rows)
    info = f'{len(rows)} 段 · {count} 镜 · {elapsed:.1f} 秒'
    if heading:
        # One pre keeps the copy button and its manual-selection fallback in sync.
        text = '\n\n'.join([heading, *parts])
        articles = (f'<article><header><strong>0.0–{elapsed:.1f} 秒</strong>'
                    '<button type="button"><span>复制整条分镜</span></button></header>'
                    f'<pre>{text}</pre></article>')
        info = '1 条 · ' + info
    else:
        articles = ''.join(parts)
    title = '45 秒直出' if heading else '即梦 2.0'
    page = (f'<section><h2>{title}</h2><ol class="segments" aria-label="分镜时间线">'
            + ''.join(timeline) + '</ol>' + articles + '</section>')
    values = {'TITLE': html.escape(plan['title']), 'INFO': info, 'PAGE': page + panel}
    assets = Path(__file__).resolve().parents[1] / 'assets'
    template = (assets / 'page.html').read_text(encoding='utf-8')
    if heading:
        style = (assets / 'direct45.css').read_text(encoding='utf-8')
        template = template.replace('</style>', style + '</style>', 1)
    return re.sub(r'@@(TITLE|INFO|PAGE)@@', lambda m: values[m[1]], template)


def export_sections(plan, rows, target, prompts_only=False, panel=''):
    heading = f'45秒直出：（共{DIRECT_SECONDS:.1f}秒）' if plan.get('direct45') else ''
    if heading:
        files = {'45秒直出.txt': '\n\n'.join([heading] + [row['body'] for row in rows])}
    else:
        width = max(2, len(str(rows[-1]['number'])))
        files = {f'分镜{row["number"]:0{width}d}.txt': row['body'] for row in rows}
        if not prompts_only:
            files['完整分镜.txt'] = '\n\n'.join(row['body'] for row in rows)
    if not prompts_only:
        files['分镜台.html'] = render_page(plan, rows, heading, panel)
    target.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        with (target / name).open('x', encoding='utf-8') as f:
            f.write(data + '\n')
