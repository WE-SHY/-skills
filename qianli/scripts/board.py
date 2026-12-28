"""潜力 3.0：即梦 2.0 分段稿、45 秒直出及兼容分轨工程。校验后才输出，不访问网络。Python 3.9+。"""
import argparse
import html
import json
import math
from pathlib import Path
import re
import sys
from workprint import documents, state_text, effect_text
from jimeng import compile_sections, export_sections, mouth_moves, notes as append_effects
from continuity import advance
from grouping import generation_files
from review import check_source, report


LIMITS = {'HappyWan': (2, 45), 'Seedance 2.5': (4, 30), 'Seedance 2.0': (4, 15)}
COUNTS = {'HappyWan': (50,10,10), 'Seedance 2.5': (30,10,10), 'Seedance 2.0': (9,3,3)}
TAG = re.compile(r'@(图片|图|视频|音频|image|video|audio)(\d+)', re.I)
OTHER = re.compile(r'seedance|即梦|doubao-|\[镜头切换\]|--(?:ratio|ar|duration|seed)\b|omni_reference_task_type|generate_audio\s*[:=]', re.I)


def check(test, message):
    if not test:
        raise ValueError(message)


def text(obj, key):
    value = obj.get(key)
    check(isinstance(value, str) and value.strip(), f'{key} 不能为空')
    return value.strip()


def positive(n):
    return type(n) in (int, float) and math.isfinite(n) and n > 0


def unique_pairs(pairs):
    d = {}
    for k, v in pairs:
        check(k not in d, f'重复字段或编号：{k}')
        d[k] = v
    return d


def tag_id(m):
    kind, num = m.groups()
    kind = {'image':'图', '图片':'图', 'audio':'音频', 'video':'视频'}.get(kind.lower(), kind)
    return kind, int(num)


def check_refs(refs, body, track):
    wan = track == 'HappyWan'
    seen = set()
    for tag, purpose in refs.items():
        m = TAG.fullmatch(tag)
        check(m and isinstance(purpose, str) and purpose.strip(), f'素材缺少有效编号或用途：{tag}')
        code = tag_id(m)
        check(not wan or tag == '@'+code[0]+str(code[1]), f'本包 HappyWan 统一用 @图1、@视频1、@音频1：{tag}')
        check(code not in seen, f'同一素材编号重复：{tag}')
        seen.add(code)
    for k,limit in zip(('图','视频','音频'),COUNTS[track]):
        ids = sorted(n for kind,n in seen if kind == k)
        check(ids == list(range(1,len(ids)+1)), f'{k}索引应从 1 连续排列')
        check(len(ids) <= limit, f'{k}数量超出本轨上限 {limit}')
    if track == 'Seedance 2.0' and seen:
        check(any(k != '音频' for k,n in seen), '2.0 音频参考还需图片或视频')
    for m in TAG.finditer(body):
        check(m.group() in refs, f'未绑定素材或写法不一致：{m.group()}')
    if wan:
        bad = OTHER.search(body)
        check(not bad, f'疑似混入异轨语法：{bad.group() if bad else ""}，请人工确认')
    else:
        check(not re.search(r'happywan|reference_task_type\s*[:=]|1\.0x\s*专用',body,re.I), '疑似混入另一轨指令')


def speech(p, event, notes, span, duration):
    line = event.get('line')
    if line is None:
        return ''
    who, kind, how, words = (text(line,k) for k in ('who','kind','how','text'))
    check(kind=='旁白' or who in p['cast'], f'未知说话人：{who}')
    mouth = {'对白':'仅本人开口对词', 'OS':'内心声，嘴不动、闭唇，无口型，旁人听不见', '画外':'声源在画外，画内人不对口型', '旁白':'独立旁白，画内人不对口型'}
    check(kind in mouth, f'未知发声方式：{kind}')
    check('mouth' not in line, '口型由 kind 生成，勿另写 mouth')
    check(p['audio'] != '静音', '纯静音不能带声词，请改用后配')
    if len(re.findall(r'[\u3400-\u9fff]',words)) > 5*duration:
        notes.append(f'试读提醒 {span} {who}｜语速可能过快，先实读，勿直接删词。')
    if line.get('reading'):
        notes.append(f'纠音 {span} {who}｜{text(line,"reading")}')
    spoken = f'{who}（{kind}，{how}，{mouth[kind]}）：“{words}”'
    if p['audio'] == '后配':
        notes.append(f'后配 {span}｜{spoken}')
        return f'；{who}：' + ('无声做口型，按后配时窗表演' if kind == '对白' else '闭唇，不跟读')
    return '；' + spoken


def shot_line(s):
    check(positive(s['mm']) and positive(s['f']), '缺少有效焦段或光圈')
    return (f'{text(s,"size")}，等效 {s["mm"]:g}mm，f/{s["f"]:g}，'
            f'{text(s,"depth")}；构图：{text(s,"frame")}；机位：{text(s,"move")}。')


PAIR_TRACK = 'Seedance 2.5'
DEPENDENCY = re.compile(r'同上|如上所述|见上文|(?:如|照|与)前段|上[一半]?[段条]|前一段|'
                        r'(?:继承|沿用|参照|接续|承接|延续|接着|根据|选择|导入|上传|使用|跟随|保留)\s*(?:前段|刚才|[Aa](?:\s*段|\s*的|\s*片|\s*视频|\s*成片)|原片|原视频)|'
                        r'尾帧|末帧|视频延长|延长视频|向后延长|视频参考|参考视频|原片结尾|@(?:视频|video|音频|audio)\d+', re.I)


def pair_setup(p):
    pair = p['pair']
    keys = {'state','hands','prop','gaze','motion'}
    check(isinstance(pair,dict) and keys <= set(pair) <= keys | {'images'}, 'pair 需提供接点、手别、物件、视线、运动状态，图序可选')
    code = text(pair,'state')
    state_text(p,code)
    clips = p['tracks'].get(PAIR_TRACK)
    check(isinstance(clips,list) and len(clips)==2 and p['seconds']==60 and all(c['seconds']==30 for c in clips),
          '双段必须一次编排 60 秒，A、B 各 30 秒')
    check(p['edit']!='真一镜', '两次独立生成不能标为全片真一镜')
    check(not p.get('work',{}).get('generic'), '双段工程须交付两条执行稿，不可隐藏为通用工作版')
    a,b = clips
    check(a['cast']==b['cast'], '双段角色表与顺序须一致')
    check(not any(c.get(k) for c in clips for k in ('refs','frames','tail','video','source','extension')), '双段只用共用图序或纯文字，不绑定其他输入')
    refs = {}
    if 'images' in pair:
        names = pair['images']
        check(isinstance(names,list) and len(names)==3 and len(set(names))==3 and '全景' in names and
              set(names)-{'全景'} <= set(a['cast']), '三图须为两名不同的已绑定角色及一张全景，按实际图序排列')
        for i,who in enumerate(names,1):
            refs[f'@图片{i}'] = ('只取全景空间、地标和光向，不复制人物' if who=='全景' else
                               f'只取{who}的脸、发型和衣装特征，不取背景和姿势')
    check(all(c.get('shots') and all(s.get('beats') for s in c['shots']) for c in clips),'双段每镜都要分配时间和动作')
    x,y = a['shots'][-1],b['shots'][0]
    for key in ('mm','f','size','depth','frame','move'):
        check(x[key]==y[key],f'第 30 秒两侧的 {key} 不一致')
    if 'slates' in a or 'slates' in b:
        check(all(len(c.get('slates',[]))==len(c['shots']) for c in clips),'每镜需一份场记')
        s,t = a['slates'][-1],b['slates'][0]
        check(s['angle']==t['angle'] and s['motion']==t['motion'] and (s.get('light') or p['light'])==(t.get('light') or p['light']), '第 30 秒两侧机位、运镜或主光不一致')

    left,right = ([beat for shot in c['shots'] for beat in shot['beats']] for c in clips)
    last,first = left[-1][0],right[0][0]
    prev = left[-2][1] if len(left)>1 else 0
    check(0.5 <= 30-prev <= 2 and 0.5 <= right[0][1] <= 2,'第 30 秒前后各安排 0.5 至 2 秒不同的动作')
    events = p['events']
    end,start = events[last],events[first]
    check(end['out']==start['in']==code, 'A 的结束位置与 B 的开场必须指向同一接点状态')
    check(end['in']!=code and start['out']!=code,'接点前后必须有动作进展，不能停格重演')
    check(all(not e.get('line') and not e.get('change') and not e.get('cue') for e in (end,start)),
          '接点两侧只做衔接动作，不换装、不放台词或一次性声响')
    if p['audio']=='原生':
        check(text(end,'sound')==text(start,'sound'),'接点两侧须写相同的持续环境声')

    def key(s):
        return re.sub(r'[\W_]+','',s).casefold() or s.strip()

    actions,lines,cues = set(),set(),set()
    for part,beats in enumerate((left,right)):
        for eid,_ in beats:
            e = events[eid]
            action = key(text(e,'action'))
            if not part:
                actions.add(action)
            elif e.get('intentional_repeat') is not True or eid==first:
                check(action not in actions, f'{eid} 重演了 A 段动作')
            if e.get('line'):
                line = e['line']
                spoken = (text(line,'who'),key(text(line,'text')))
                if not part:
                    lines.add(spoken)
                elif e.get('intentional_repeat') is not True:
                    check(spoken not in lines,f'{eid} 重复了 A 段同一角色的台词')
            if 'cue' in e:
                cue = text(e,'cue')
                check(cue not in cues,f'一次性声响重复：{cue}')
                cues.add(cue)
    return refs


def compile_clip(p, track, c, previous, c_offset, clothes, pair_refs=None):
    wan = track == 'HappyWan'
    lo,hi = LIMITS[track]
    sec = c['seconds']
    check(type(sec) is int and lo <= sec <= hi, f'{track} 单条须为 {lo} 至 {hi} 整秒')
    shots = c['shots']
    check(isinstance(shots,list) and shots, '镜头不能为空')
    check(not (p['edit'] != '可切' and len(shots) != 1), '连续镜头被拆成多个镜头')
    check(isinstance(c['cast'],list) and len(set(c['cast'])) == len(c['cast']), '本条角色名单重复或格式错误')
    frames = c.get('frames',{})
    refs = c.get('refs',{})
    check(isinstance(refs,dict) and isinstance(frames,dict), '素材表必须为对象')
    check(not (refs and frames), '本工具不混用首尾帧和全模态参考')
    if frames:
        check(set(frames) <= {'首帧','尾帧'} and ('首帧' in frames or wan), '首尾帧组合无效')
    mode = '首尾帧控制' if frames else ('全模态参考' if refs else '文生视频')
    notes = []
    paired = pair_refs is not None
    if paired:
        refs = pair_refs
        mode = ('A' if c_offset==0 else 'B')+' · 独立生成 30 秒 · '+('三图参考' if refs else '纯文字')
    if frames and track=='Seedance 2.5':
        notes.append('平台设置｜比例选择 adaptive，输入首帧须与目标画幅相符。')
    if p['audio'] == '原生':
        notes.append('声音｜开启原生音频。目标 48 kHz，成片未核验；试听嘴型、动作同步。')
    else:
        notes.append('声音｜关闭平台声轨。' + ('按时窗后期配音。' if p['audio']=='后配' else '保持无声。'))
    lens = '同一镜头连续完成，不跳时、不换机位剪接' if len(shots)==1 else '仅在标注的镜头交界处切换'
    head = f'{p["mode"]}，{p["ratio"]}，{p["medium"]}，{sec} 秒。{lens}。'
    if wan:
        head += '全程 1.0x 生活原速，保持自然惯性，不降速、不升格。'
    else:
        head = '拍摄要求｜' + head + '保持生活原速，以动作落点衔接。'
    if paired:
        head += ('结尾保持场内动作，不定格、不淡出、不出片尾。' if c_offset==0 else
                 '首帧直接呈现开场站位，不淡入、不另加建立镜头。')
    rows = [head]
    if refs or frames:
        rows.append('参考关系：'+'；'.join(f'{k} {text(refs or frames,k)}' for k in (refs or frames))+'。')
    scene = f'{text(p,"space")}。{text(p,"light")}。{text(p,"assets")}。'
    rows.append(scene if wan else '场景与道具｜'+scene)
    if p['medium']=='2D':
        rows.append('焦段和光圈指构图与清晰层次的等效效果。线条粗细、角色轮廓不变，按前中后景分层移动。')
    elif p['medium']=='3D':
        rows.append('维持模型比例与材质，检查脚底接触、遮挡和衣料惯性，避免穿模。')
    for who in c['cast']:
        person = p['cast'][who]
        desc = f'{who}：{text(person,"look")}，起始穿着{clothes[who]}'
        if p['voice_lock']:
            voice = text(person,'voice')
            if p['audio']=='后配':
                notes.append(f'后配音色｜{who}：{voice}')
            else:
                desc += f'；音色：{voice}'
        rows.append(desc+'。')
    rows.append(('起始：' if wan else '开场站位｜') + state_text(p,previous)+'。')
    rows.append('原生声画同步，只录场内环境、动作与指定人声。' if p['audio']=='原生' else '画面无声。')
    ids, t = [], 0
    effects = {'打斗': [], '音效': []}
    for num,shot in enumerate(shots,1):
        cam = shot_line(shot)
        check(shot['beats'], '空镜头缺动作时窗')
        if paired and c.get('slates'):
            local_light = c['slates'][num-1].get('light')
            if local_light and local_light!=p['light']:
                cam += '本镜光影：'+local_light.rstrip('。')+'。'
        transition = '在此切到：' if wan and num > 1 else ''
        rows.append(f'镜号{num}：' + transition + cam)
        for eid,end in shot['beats']:
            check(positive(end) and t < end <= sec, f'{eid} 时间倒置或溢出')
            e = p['events'][eid]
            check(e['in'] == previous, f'{eid} 与前拍尾态断开：应从 {previous} 开始')
            previous = e['out']
            text(p['states'],previous)
            ids.append(eid)
            span = f'{t:g}–{end:g}秒'
            action = text(e,'action')
            for who in e.get('change',{}):
                check(who in c['cast'],f'{eid} 换装者未列入本条')
                clothes[who] = text(e['change'],who)
                action += f'；{who}此后穿着'+clothes[who]
            if 'at' in e:
                check(type(e['at']) in (int,float) and math.isclose(e['at'],c_offset+t,abs_tol=1e-6), f'{eid} 未在锁定的全局时刻发生')
            if e.get('line'):
                check(e['line']['kind']=='旁白' or e['line']['who'] in c['cast'],f'{eid} 说话人未绑定本条')
                if e['line']['kind']=='OS':
                    check(not mouth_moves(action,e['line']['who'],p['cast']) and not mouth_moves(e['line']['how']),
                          f'{eid} 内心声与嘴部动作冲突')
            fight, sound = effect_text(e,'fight'), effect_text(e,'sound')
            if fight:
                effects['打斗'].append(f'镜号{num}（{span}）' + fight)
            if p['audio']=='原生' and sound:
                effects['音效'].append(f'镜号{num}（{span}）' + sound)
            elif p['audio']=='后配' and sound:
                notes.append(f'拟音 {span}｜{sound}')
            rows.append(span+'：'+action+speech(p,e,notes,span,end-t))
            t = end
    check(t == sec, '最后一拍未覆盖全条时长')
    rows.append('结束位置：'+state_text(p,previous)+'。')
    append_effects(rows, effects)
    body = '\n'.join(rows)
    if paired:
        bad = DEPENDENCY.search(re.sub(r'：“[^”]*”','',body))
        check(not bad, f'独立正文不能依赖外部视频或前文：{bad.group() if bad else ""}')
    check_refs(refs,body,track)
    return previous, ids, dict(entry=mode,body=body,notes=notes,rhythm=text(c,'rhythm'),seconds=sec)


def compile_plan(p):
    check('direct45' not in p, 'direct45 只用于含 sections 的单条分镜稿，不能与平台轨道或双段工程混用')
    text(p,'title')
    for k,choices in {'mode':['短剧','电影'],'ratio':['9:16','21:9','16:9'], 'medium':['真人','3D','2D'],
                      'audio':['原生','静音','后配'],'edit':['真一镜','条内连续','可切']}.items():
        check(p[k] in choices, f'{k} 应为 {choices} 之一')
    check(type(p['voice_lock']) is bool and not (p['audio']=='静音' and p['voice_lock']), '音色锁须为布尔值且不能在静音时启用')
    check(type(p['seconds']) is int and p['seconds']>0, '总时长须为正整数')
    check(isinstance(p['tracks'],dict) and p['tracks'], '至少指定一条平台轨')
    check(isinstance(p['cast'],dict) and isinstance(p['events'],dict) and isinstance(p['states'],dict),'角色、事件和状态须为对象')
    check(isinstance(p['order'],list) and p['order'] and len(p['order']) == len(p['events']) and set(p['order']) == set(p['events']), '事件清单不全或重复')
    for who,person in p['cast'].items():
        check(who.strip(), '角色未命名')
        text(person,'look')
        text(person,'wardrobe')
        if p['voice_lock']:
            text(person,'voice')
    for eid,e in p['events'].items():
        check(isinstance(e.get('change',{}),dict) and set(e.get('change',{})) <= set(p['cast']), f'{eid} 换装角色无效')
        if p['audio']=='静音':
            check(not (e.get('line') or effect_text(e,'sound') or e.get('cue')), f'{eid} 静音不能带人声或音效，需保留请改用后配')
    check(not {'extension','tail'} & set(p), '旧工程需重排为两条独立正文，使用 pair 统一接点')
    if p['seconds']==60 and len(p['tracks'].get(PAIR_TRACK,[]))==2:
        check('pair' in p,'即梦一分钟两条直出必须用 pair 锁定共享接点')
    pair_refs = pair_setup(p) if 'pair' in p else None
    out = {}
    for name,clips in p['tracks'].items():
        check(name in LIMITS and isinstance(clips,list) and clips, f'轨道或分条无效：{name}')
        check(p['edit']!='真一镜' or len(clips)==1, f'{name} 真一镜不能分条')
        previous = p['start']
        clothes = {who:text(person,'wardrobe') for who,person in p['cast'].items()}
        ids, compiled, total = [], [], 0
        for i,c in enumerate(clips,1):
            try:
                previous,used,row = compile_clip(p,name,c,previous,total,clothes,pair_refs if name==PAIR_TRACK else None)
            except (ValueError,KeyError,IndexError,TypeError,AttributeError) as exc:
                raise ValueError(f'{name} 第{i}条：{exc}') from exc
            ids.extend(used)
            row['offset'] = total
            total += row['seconds']
            compiled.append(row)
        check(total==p['seconds'], f'{name} 时长 {total} 与目标 {p["seconds"]} 不符')
        check(ids==p['order'], f'{name} 遗漏、重复或调换了原事件')
        check(previous==p['end'], f'{name} 尾态不符')
        out[name] = compiled
    return out


def export(p, plan, target, prompts_only=False):
    title = p['title']
    info = ' · '.join([p['mode'],p['medium'],p['ratio'],str(p['seconds'])+' 秒',{'原生':'原生音画','后配':'后期配音','静音':'静音'}[p['audio']]])
    files, page = {}, []
    esc = html.escape
    for name,clips in plan.items():
        page.append(f'<section><h2>{esc(name)} <small>{len(clips)} 条</small></h2>')
        page.append('<ol aria-label="分条时间线">')
        for i,row in enumerate(clips,1):
            start = row['offset']
            end = start + row['seconds']
            page.append(f'<li style="flex-grow:{row["seconds"]}"><a href="#t{len(files)+i}" title="第{i}条，{start}至{end}秒">{start}–{end} s</a></li>')
        page.append('</ol>')
        for i,row in enumerate(clips,1):
            a = row['offset']
            label = f'{i:02d}　{a}–{a+row["seconds"]} 秒 · {row["entry"]}'
            filename = f'{name}-{i:02d}.txt'
            if name==PAIR_TRACK and 'pair' in p:
                filename = 'A-全片00至30秒-独立生成30秒.txt' if i==1 else 'B-全片30至60秒-独立生成30秒.txt'
            files[filename] = row['body']
            page.append(f'<article id="t{len(files)}"><header><strong>{label}</strong><button type="button"><span>复制提示词</span></button></header><pre>{esc(row["body"])}</pre><p><b>节奏</b>　{esc(row["rhythm"])}</p>')
            page.extend(f'<aside>{esc(n)}</aside>' for n in row['notes'])
            page.append('</article>')
        page.append('</section>')
    if not prompts_only:
        template = (Path(__file__).resolve().parents[1]/'assets'/'page.html').read_text(encoding='utf-8')
        fields = {'INFO':esc(info),'TITLE':esc(title),'PAGE':''.join(page)}
        files['分镜台.html'] = re.sub(r'@@(INFO|TITLE|PAGE)@@',lambda m:fields[m[1]],template)
        drafts = documents(p)
        files = drafts if p['work'].get('generic') else {**drafts,**files}
    target.mkdir(parents=True,exist_ok=False)
    for filename,data in files.items():
        with (target/filename).open('x',encoding='utf-8') as f:
            f.write(data+'\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('plan',type=Path)
    ap.add_argument('--prompts-only',action='store_true',help='只导出每条独立提交的纯正文')
    ap.add_argument('--out',type=Path,help='新目录；省略时仅核对')
    ap.add_argument('--memory',type=Path,help='本项目上一场的场记.json')
    ap.add_argument('--source',type=Path,help='另存的小说原文 TXT 或独立核准清单 JSON')
    ap.add_argument('--review',action='store_true',help='输出复核清单（与 --out 合用）')
    ap.add_argument('--group',choices=list(LIMITS),help='按所选平台的本地时长预设组合普通小节')
    ap.add_argument('--range',dest='bounds',type=int,nargs=2,metavar=('MIN','MAX'),help='覆盖本次生成范围，单位整秒')
    ap.add_argument('--exact',action='store_true',help='组合时禁止预留剪辑余量')
    args = ap.parse_args()
    try:
        p = json.loads(args.plan.read_text(encoding='utf-8-sig'),object_pairs_hook=unique_pairs)
        check(isinstance(p,dict), '工程须为对象')
        short = 'sections' in p or 'source_lines' in p
        check(args.group or not (args.bounds or args.exact), '--range 和 --exact 需配合 --group')
        check(not args.group or (short and not p.get('direct45')), '自动组合仅适用普通分段工程')
        check(not args.review or (args.out and not args.prompts_only), '--review 需要 --out 且不能与 --prompts-only 合用')
        check(not args.prompts_only or not p.get('work',{}).get('generic'), '通用工作版没有独立平台正文，请移除 --prompts-only')
        check(not args.source or args.source.resolve() != args.plan.resolve(), '请提供独立于工程的原文或核准清单')
        result = compile_sections(p) if short else compile_plan(p)
        old = None
        if args.memory:
            old = json.loads(args.memory.read_text(encoding='utf-8-sig'),object_pairs_hook=unique_pairs)
            check(isinstance(old,dict), '场记快照须为对象')
        snapshot = advance(p,old)
        source_message = check_source(p,args.source,unique_pairs)
        files, notices, panel = {}, [], ''
        if args.group:
            bounds = args.bounds or LIMITS[args.group]
            files, notices, panel = generation_files(result,args.group,bounds,args.exact,args.prompts_only)
            print(f'按 {args.group} 的 {bounds[0]}–{bounds[1]} 整秒范围组合为 {sum(k.endswith(".txt") for k in files)} 个生成段。')
            for note in notices:
                print(note,file=sys.stderr)
        if args.review:
            files['复核.md'] = report(p,result,source_message,snapshot,notices)
        if args.source:
            print(source_message)
        if snapshot:
            if not args.prompts_only:
                files['场记.json'] = json.dumps(snapshot,ensure_ascii=False,indent=2)
            print('场记接点已核对。' + ('本次不保存快照。' if not args.out or args.prompts_only else ''))
        if short:
            for row in result:
                for message in row['review']:
                    print(f'复核分镜{row["number"]} {message}', file=sys.stderr)
            label = '45 秒直出：1 条，' if p.get('direct45') else '即梦短稿：'
            summary = f'{label}{len(result)} 段，合计 {sum(r["seconds"] for r in result):.1f} 秒。原剧本覆盖、演出与实际音画需另核对。'
        else:
            for track,clips in result.items():
                for idx,clip in enumerate(clips,1):
                    for note in clip['notes']:
                        if note.startswith('试读提醒'):
                            print(f'{track} 第{idx}条 {note}', file=sys.stderr)
            if not args.out and 'work' in p and not args.prompts_only:
                documents(p)
            summary = '结构检查通过：'+'；'.join(f'{name} {len(clips)} 条' for name,clips in result.items())+'。画面、台词发音、实际采样率仍须验收。'
        if args.out:
            if args.prompts_only and args.group:
                args.out.mkdir(parents=True,exist_ok=False)
            elif short:
                export_sections(p,result,args.out,args.prompts_only,panel)
            else:
                export(p,result,args.out,args.prompts_only)
            for filename,data in files.items():
                with (args.out/filename).open('x',encoding='utf-8') as f:
                    f.write(data+'\n')
        print(summary)
    except (ValueError,KeyError,TypeError,IndexError,AttributeError,OSError) as exc:
        sys.exit(f'未交付：{exc}')


if __name__ == '__main__':
    main()
