"""Optional, append-only story continuity snapshots. No changes to input files."""
from copy import deepcopy

CATEGORIES = ('characters', 'costumes', 'props', 'locations', 'abilities')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def string(x):
    return isinstance(x, str) and x and x.strip() == x and len(x.splitlines()) == 1


def position(rec):
    ep, sc = rec.get('episode'), rec.get('scene')
    need(all(type(x) is int and x > 0 for x in (ep, sc)), 'episode 和 scene 需为正整数')
    return ep, sc


def entries(m, profiles, where):
    need(isinstance(m, dict), where + ' 须为对象')
    for key, val in m.items():
        bits = key.split('.')
        need(len(bits) == 3 and all(string(s) for s in bits)
             and bits[1] in profiles.get(bits[0], {}) and string(val),
             f'{where} 的 {key} 需使用已登记的 类别.名称.属性 和非空文字值')
    return m


def iter_units(plan):
    if 'sections' in plan:
        for n, section in enumerate(plan['sections'], plan.get('first', 1)):
            for i, shot in enumerate(section['shots'], 1):
                yield f'分镜{n} 镜号{i}', shot
    else:
        for eid in plan['order']:
            yield eid, plan['events'][eid]


def merge_profiles(store, patch):
    need(isinstance(patch, dict) and set(patch) <= set(CATEGORIES), 'profiles 类别有误')
    for category, values in patch.items():
        need(isinstance(values, dict), f'{category} 须为名称与描述的映射')
        for name, desc in values.items():
            need(string(name) and '.' not in name and string(desc), f'{category} 名称或描述有误')
            prev = store[category].setdefault(name, desc)
            need(prev == desc, f'{category}.{name} 已有不同档案。请登记新版名称，或核对项目')


def advance(plan, old=None):
    if 'project' not in plan:
        need(old is None and not any({'state_in','state_out'} & set(u) for _, u in iter_units(plan)),
             '使用 --memory 或 state_in / state_out 时须指定 project')
        return None
    p = plan['project']
    allowed = {'name','episode','scene','summary','profiles','initial','new'}
    need(isinstance(p, dict) and set(p) <= allowed, 'project 含未知字段或格式错误')
    ep, sc = position(p)
    need(string(p.get('name')) and string(p.get('summary')), '场记需要项目名 name 和本场实际结果 summary')
    need(type(p.get('new',False)) is bool, 'project.new 须为布尔值')
    if isinstance(plan.get('work'), dict):
        need(position(plan['work']) == (ep, sc), '场记与工作版的集场编号不一致')
    profiles = {k:{} for k in CATEGORIES}
    if old is None:
        need(p.get('new') is True, '缺少上场快照 --memory。首次建档才写 project.new 为 true')
        state, history = {}, []
    else:
        need(not p.get('new') and isinstance(old,dict) and old.get('schema') == 'qianli-1'
             and old.get('name') == p['name'], '上场快照与项目名、版本或新建标志冲突')
        need(all(k in old for k in ('profiles','state','timeline')), '上场快照字段不完整')
        merge_profiles(profiles, old['profiles'])
        state = dict(entries(old['state'], profiles, '上场状态'))
        history = deepcopy(old['timeline'])
        need(isinstance(history,list) and history and isinstance(history[-1],dict)
             and position(history[-1]) < (ep,sc), '续写须晚于上次集场。返修请从目标场之前的快照开始')
    merge_profiles(profiles, p.get('profiles',{}))
    initial = entries(p.get('initial',{}), profiles, 'initial')
    for k,v in initial.items():
        need(k not in state, f'不能用 initial 重置已有状态 {k}，请在镜内注明变化')
        state[k] = v
    need(any(profiles.values()), '场记至少需要一项人物、服装、道具、场景或能力档案')
    changes = []
    for label, unit in iter_units(plan):
        before = entries(unit.get('state_in',{}), profiles, label+' state_in')
        after = entries(unit.get('state_out',{}), profiles, label+' state_out')
        for key, val in before.items():
            need(state.get(key) == val, f'{label} {key} 接点不符，应为「{state.get(key,"尚未初始化")}」，收到「{val}」')
        for key, val in after.items():
            need(key in before, f'{label} {key} 变化前须明确 state_in')
            if val != before[key]:
                changes.append(dict(at=label, key=key, before=before[key], after=val, action=unit['action']))
                state[key] = val
    history.append(dict(episode=ep, scene=sc, title=plan['title'], summary=p['summary'],
                        initial=initial, changes=changes))
    return dict(schema='qianli-1', name=p['name'], profiles=profiles, state=state, timeline=history)
