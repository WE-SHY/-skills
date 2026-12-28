"""Group complete editorial sections into proposed generation windows."""
from decimal import Decimal
from html import escape
from math import ceil


def partition(rows, lo, hi, exact=False):
    # Compare solutions by under-minimum groups, number of calls, then total trim.
    n = len(rows)
    best = {n: ((0,0,Decimal(0)), None)}
    for i in range(n-1,-1,-1):
        if rows[i].get('continuation'):
            continue
        total = Decimal(0)
        for j in range(i,n):
            row = rows[j]
            if j>i and (row['break_before'] or row['isolate'] or rows[i]['isolate']
                        or row['muted'] != rows[i]['muted']):
                break
            total += row['seconds']
            if total > hi:
                break
            requested = max(lo, ceil(total))
            if j+1 not in best or (exact and requested != total):
                continue
            small, count, trim = best[j+1][0]
            score = (small + int(total < lo), count+1, trim + requested - total)
            if i not in best or score < best[i][0]:
                best[i] = (score, (j+1,total,requested))
    if 0 not in best:
        raise ValueError(f'无法按 {lo}–{hi} 整秒组合完整小节。请检查跨段原话、断点、单节长度、声音模式和整秒要求，不自动拆镜或改时长')
    groups = []
    i = 0
    while i<n:
        end,total,requested = best[i][1]
        groups.append((rows[i:end],total,requested))
        i = end
    return groups


def generation_files(rows, name, limits, exact=False, only=False):
    lo,hi = limits
    if not 1 <= lo <= hi:
        raise ValueError('生成范围须为递增或相等的正整秒')
    groups = partition(rows,lo,hi,exact)
    guide = [f'# {name} 生成分段计划', '',
             f'按本次采用的 {lo}～{hi} 整秒范围排出 {len(groups)} 段。实际入口、可选时长和素材限制请在提交前核对。','',
             '时间线沿用剪辑时长。申请时长超过剪辑时长的部分留给后期裁切，不拉慢动作、不重复台词。实际素材须核对动作落点后再裁切。','',
             '|生成段|原分镜|剪辑时间（秒）|净长（秒）|申请（秒）|余量（秒）|声音|',
             '|---|---|---|---:|---:|---:|---|']
    files, notices, panel = {}, [], []
    if not only:
        panel.append(f'<section><h2>生成段 · {escape(name)} <small>{len(groups)} 条</small></h2>'
                     f'<p>本地预设 {lo}–{hi} 整秒。提交前核对实际入口，剪辑余量不计入剧情。每条时间从零开始。</p>')
    for idx,(batch,total,requested) in enumerate(groups,1):
        first,last = batch[0],batch[-1]
        start = first['offset']
        numbers = str(first['number']) if len(batch)==1 else f'{first["number"]}–{last["number"]}'
        diff = requested-total
        audio = '静音' if first['muted'] else '原生'
        guide.append(f'|{idx}|{numbers}|{start:.1f}–{start+total:.1f}|{total:.1f}|{requested}|{diff:.1f}|{audio}|')
        if diff:
            notices.append(f'生成段{idx} 申请 {requested} 秒，净长 {total:.1f} 秒，需留 {diff:.1f} 秒剪辑余量')
        blocks = []
        for r in batch:
            a = r['offset']-start
            body = r['body'].split('\n',1)[1]
            blocks.append(f'分镜{r["number"]}：（{a:.1f}–{a+r["seconds"]:.1f}秒｜共{r["seconds"]:.1f}秒）\n'+body)
        body = '\n\n'.join(blocks)
        files[f'生成段{idx:02d}.txt'] = body
        if not only:
            panel.append(f'<article id="group{idx}"><header><strong>生成段{idx}　申请 {requested} 秒</strong>'
                         '<button type="button"><span>复制生成段</span></button></header>'
                         f'<aside>全片 {start:.1f}–{start+total:.1f} 秒　·　净长 {total:.1f} 秒　·　'
                         f'余量 {diff:.1f} 秒　·　{audio}</aside><pre>{escape(body)}</pre></article>')
    if not only:
        files['生成计划.md'] = '\n'.join(guide)
        panel.append('</section>')
    return files, notices, ''.join(panel)
