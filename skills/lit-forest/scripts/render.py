"""Build a portable, offline reference map. Sources are read-only."""
import argparse, difflib, json, re
from html import escape as h
from pathlib import Path
from urllib.parse import urlsplit

from validate import check, validate, check_html

def cites(s):
    return list(dict.fromkeys(k.strip() for m in re.finditer(
        r'\\cite[pt]?\*?(?:\s*\[[^\]]*\])*\s*\{([^}]+)\}', s)
        for k in m[1].split(',')))

def diff(a,b):
    a,b = a.split(),b.split()
    parts=[]
    for op,i,j,k,l in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        if op in ('delete','replace'):
            parts.append('<del>'+h(' '.join(a[i:j]))+'</del>')
        if op in ('insert','replace'):
            parts.append('<ins>'+h(' '.join(b[k:l]))+'</ins>')
        if op=='equal':
            parts.append(h(' '.join(a[i:j])))
    return ' '.join(parts)

def discovery(d, ordered, link):
    papers=d['papers']
    groups={}
    adj={k:({}, {}) for k in papers}
    comparisons=[]
    related={k:[] for k in papers}
    for x,r,y,e in d['edges']:
        if r not in ('引用','索引引用'):
            comparisons.append(f'<p>{link(x)} · {h(r)} · {link(y)}　{h(e)}</p>')
            for a,b in ((x,y),(y,x)):
                related[a].append(h(r)+' '+link(b))
            continue
        source=d.get('edge_sources',{}).get(x+'>'+y)
        label=('原文' if r=='引用' else '索引待核')+' · '+h(e)
        if source:
            u=urlsplit(source)
            check((u.scheme=='https' and u.netloc) or (u.scheme=='file' and not u.netloc and u.path.startswith('/') and u.path.endswith('.pdf')) or (not u.scheme and not u.netloc and
                  re.fullmatch(r'[\w./-]+\.pdf',u.path) and '..' not in u.path.split('/')), '非法引证来源')
            label=f'<a href="{h(source)}" target="_blank" rel="noopener">{label} ↗</a>'
        for a,i,b in ((x,0,y),(y,1,x)):
            adj[a][i].setdefault(b,[]).append(label)
    direct={(x,y) for x,r,y,e in d['edges'] if r in ('引用','索引引用')}
    routes=[]
    for path in d.get('paths',[]):
        keys=path['keys']
        check(len(keys)>=2 and len(set(keys))==len(keys),'路径至少两个不同节点')
        verified=path['kind']=='引用'
        check(verified or path['kind']=='阅读','路径类型错误')
        check(not verified or all((y,x) in direct for x,y in zip(keys,keys[1:])), '缺直接引文依据')
        sep=' → ' if verified else ' ··· '
        routes.append('<div><small>'+h(path['title'])+(' · 被引 → 引用方' if verified else ' · 阅读建议，非引文')+'</small><p>'+sep.join(map(link,keys))+'</p></div>')
    target=h(d.get('intersection',''))
    total=sum(len(v[0]) for v in adj.values())
    state=d.get('trace_status','已录入部分引证' if total else '尚未录入直接引文')
    status=f'{h(state)} · {total} 条图内直接关系'
    if not total:
        status+='。没有记录不能推断论文之间没有引用。'
    extras={}
    for k in ordered:
        p=papers[k]
        groups.setdefault(p['topic'],[]).append(k)
        backward,forward=adj[k]
        def column(title,items):
            lines=''.join('<p>'+link(b)+'<br>'+'<br>'.join(sources)+'</p>' for b,sources in items.items())
            return f'<div><b>{title} · {len(items)}</b>{lines or "<p>本图未收录</p>"}</div>'
        extras[k]=h(p.get('discovery',''))
        if total:
            extras[k]+=f"""<details class="trace"><summary>追踪引文　后向 {len(backward)} · 前向 {len(forward)}</summary>
<div class="flow">{column('后向 · 它引用了谁',backward)}{column('前向 · 谁引用了它',forward)}</div></details>"""
        if related[k]:
            extras[k]+='<p>比较与关联　'+' · '.join(related[k])+'</p>'
    paths=[]
    for i,(t,keys) in enumerate(groups.items(),1):
        meta=d.get('topic_guides',{}).get(t,{})
        question=h(meta.get('question',f'{t} 与本文的研究任务有什么联系？'))
        guide=h(meta.get('guide',papers[keys[0]]['role']))
        paths.append(f'<a href="#group-{i}"><small>{i:02}　{len(keys)} 篇</small><b>{h(t)}</b>{question}</a>')
        groups[t]=f'<section class="group" id="group-{i}"><small>{i:02}　{h(t)} · {len(keys)} 篇</small><h2>{question}</h2><p>{guide}</p>'
    return extras,groups,dict(routes=''.join(routes),target=target,paths=''.join(paths),trace_status=status,comparisons=''.join(comparisons) or '暂无比较')


def main(check_only=False):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('data',type=Path)
    if not check_only:
        cli.add_argument('output',type=Path)
    cli.add_argument('--mode',choices=['A','B','C','ABC'])
    cli.add_argument('--root',type=Path)
    cli.add_argument('--bib',type=Path)
    cli.add_argument('--layout',choices=['original','extended'],default='original')
    a=cli.parse_args()
    d=json.loads(a.data.read_text(encoding='utf8'))
    modes=a.mode or ('ABC' if check_only else 'C')
    validate(d,modes)
    papers=d['papers']

    check(papers,'至少录入一条文献')
    if a.bib:
        keys=re.findall(r'(?m)^\s*@\w+\s*[{(]\s*([^,\s]+)\s*,',a.bib.read_text(encoding='utf8'))
        check(len(keys)==len(set(keys)),'书目键重复')
    locations={k:[] for k in papers}
    ids=set()
    blocks=[]
    def link(k):
        check(k in papers,'未知引用键 '+k)
        return '<a class="chip" href="#ref-'+h(k)+'">'+h(papers[k]['label'])+'</a>'
    levels={'A':'优先新增','B':'按需引用','C':'储备','原':'现稿已引','?':'待分级'}
    for k,p in papers.items():
        p.setdefault('priority','原' if p['status'] in ('已引','回引') else '?')
        check(p['priority'] in levels and isinstance(p.get('fresh',False),bool),'分级或轮次错误')
        check(re.fullmatch(r'[\w.:-]+',k) and isinstance(p['rank'],int) and p['rank']>0,k)
        check(p['status'] in ['已引','回引','拟新增','暂缓'],k+' 状态错误')
        check(all(p[f].strip() for f in ['label','title','topic','role','evidence','limit']),k+' 请补齐证据或注明待核')
        check(not p['url'] or (urlsplit(p['url']).scheme=='https' and urlsplit(p['url']).netloc),k+' 来源链接须用 https')
        p['map_role']=p['role']
        p['claim_evidence']=p['evidence']
        if 'review' in d and d['review']['stage']!='检索中':
            p['map_role']+=f"　{p['priority_reason']}　建议{p['reading_priority']}，{p['reading_reason']}"
            if 'B' in modes and k in d['review']['selected']:
                scope=p['reading_scope']
                if p.get('note_locator') and p['reading_state']=='完整精读':
                    scope+=f" · {p['note_locator']}"
                p['claim_evidence']=f"{p['reading_state']}（{scope}）　"+p['evidence']
    for g in d['sections']:
        sid=g['id']
        check(sid not in ids and re.fullmatch(r'[\w.-]+',sid),'重复或非法段号 '+sid)
        ids.add(sid)
        state=g['state']
        check(state in ['已写入','已确认','建议','暂缓'],sid+' 状态错误')
        done=state=='已写入'
        old=g['before']
        check(old.strip() and g['lines'] and all(len(row)==2 and all(x.strip() for x in row) for row in g['lines']),sid+' 缺原文或译文')
        tex='\n'.join(row[0] for row in g['lines'])
        notes=[]
        if a.root:
            f=(a.root/g['path']).resolve()
            check(a.root.resolve() in f.parents and f.is_file(),sid+' 路径无效')
            norm=lambda s:' '.join(s.split())
            manuscript=norm(f.read_text(encoding='utf8'))
            count=manuscript.count(norm(tex if done else old))
            if count!=1:
                if not done and count==0 and manuscript.count(norm(tex))==1:
                    notes.append('正文已匹配建议稿，请复核状态')
                elif count==0:
                    notes.append('正文与快照不符，请重新定位')
                else:
                    notes.append('正文有多处匹配，请重新定位')
        rows=''
        line_keys=[]
        for i,(en,zh) in enumerate(g['lines'],1):
            target=f'{sid}-{i}'
            refs=cites(en)
            line_keys.append(refs)
            chips=' '.join(map(link,refs))
            for k in refs:
                check(papers[k]['status']!='暂缓' or state=='暂缓',sid+' 仍引用暂缓文献 '+k)
                check(not done or papers[k]['status']!='拟新增',sid+' 已写入但仍标拟新增 '+k)
                locations[k].append(f'<a class="chip" href="#line-{target}">{sid} · {i}</a>')
                if a.bib and k not in keys: notes.append('书目缺键 '+k)
            rows+=f'<div class="row" id="line-{target}"><div lang="en">{h(en)}</div><div>{h(zh)}<br>{chips}</div></div>'
        g['line_keys']=line_keys
        available=list(dict.fromkeys(k for row in line_keys for k in row))
        g.setdefault('focus',available)
        check(isinstance(g['focus'],list) and len(g['focus'])==len(set(g['focus'])) and all(k in available for k in g['focus']),sid+' 选中文献与句子不匹配')
        warning=' / '.join(dict.fromkeys(notes))
        g['review_warning']=warning
        g['source_checked']=bool(a.root)
        if warning:
            check(not done,sid+' '+warning)
            print(sid,warning)
        blocks.append(f"""<article id="sec-{sid}"><small>{sid}　{state}　{h(g['path'])}</small>
<h2>{h(g['title'])}</h2><p>{h(g['note'])}</p><strong>{h(warning)}</strong>
<details open><summary>原文快照</summary><div lang="en">{h(old)}</div></details>
<details open><summary>逐句中英对照 · {state}</summary>{rows}</details>
<details><summary>英文差异　删除 / 新增</summary><div lang="en">{diff(old,tex)}</div></details>
<details><summary>LaTeX 源码</summary><button onclick="copyTex(this)">复制本段</button><pre>{h(tex)}</pre></details></article>""")
    ordered=sorted(papers,key=lambda k:papers[k]['rank'])
    topics={}
    cards={m:[] for m in 'ABC'}
    claims=[]
    tags={k:[] for k in papers}
    neighbors={k:[] for k in papers}
    relations=[]
    for x,r,y,e in d['edges']:
        direct=r in ('引用','索引引用')
        relations.append(f'<div>{link(x)} {h(r)} {"→" if direct else "·"} {link(y)}　{h(e)}</div>')
        neighbors[x].append(h(r)+' '+link(y))
        neighbors[y].append(('被引于' if direct else '关联')+' '+link(x)+' · '+h(r))
    for i,c in enumerate(d['claims'],1):
        for k in c['papers']:
            tags[k].append(f'<a class="chip" href="#claim-{i}">主张 {i}</a>')
        claims.append(f"""<article id="claim-{i}"><small>主张 {i}　{h(c['impact'])}</small>
<h3>{h(c['title'])}</h3><p>{h(c['finding'])}</p><b>建议　</b>{h(c['action'])}<p>{' '.join(map(link,c['papers']))}</p></article>""")
    discovery_cards,groups,meta=discovery(d,ordered,link)
    grouped={t:[] for t in groups}
    for k in ordered:
        p=papers[k]
        topics.setdefault(p['topic'],[]).append(link(k))
        dest=' '.join(locations[k]) or '未安排落点'
        src=' '.join(f'<a href="{h(url)}" target="_blank" rel="noopener">{label} ↗</a>'
                     for label,url in [('原文',p['url']),('笔记',p.get('note_url'))] if url)
        comparison=''.join(f'<p><b>{h(t)}　</b>{h(v)}</p>' for t,v in p.get('comparison',{}).items())
        adjacent='<br>'.join(neighbors[k])
        links=' '.join(tags[k])
        extras={'A':discovery_cards[k],
                'B':comparison+links+'<p>'+adjacent+'</p>', 'C':links+'<p>'+dest+'</p>'}
        for m in cards:
            cards[m].append(f"""<article id="ref-{k}" data-topic="{h(p['topic'])}" data-priority="{p['priority']}" data-fresh="{int(p.get('fresh',False))}"><span class="tier">{p['priority']} · {levels[p['priority']]}</span> <small>#{p['rank']:02}　{h(p['topic'])} · {p['status']}　{h(k)}</small>
<h3>{h(p['label'])}</h3><div lang="en">{h(p['title'])}</div><p>{h(p['map_role'] if m=='A' else p['role'])}</p>
<p><b>依据　</b>{h(p['claim_evidence'] if m=='B' else p['evidence'])}　{src or '待核来源'}</p>
<p><b>边界　</b>{h(p['limit'])}</p>{extras[m]}</article>""")
            if m=='A':
                grouped[p['topic']].append(cards[m].pop())
    cards['A']=[header+'<div class="group-grid">'+''.join(grouped[t])+'</div></section>' for t,header in groups.items()]
    branches=''.join(f'<p><b>{h(t)}</b>　{" ".join(v)}</p>' for t,v in topics.items())
    nav=' '.join(f'<a href="#sec-{g["id"]}">{g["id"]} {h(g["title"])}</a>' for g in d['sections'])
    assets=Path(__file__).resolve().parents[1]/'assets'
    def read(name):
        return (assets/name).read_text(encoding='utf8')
    files={'A':'map.html','B':'claim-map.html','C':'citation-insertion-map.html'}
    labels={'A':'A · 广度搜索','B':'B · 深度精读','C':'C · 引用修订'}
    parts=dict(title=h(d['title']),question=h(d['question']),search=h(chr(10).join(d['search'])),
               topics=branches,relations=''.join(relations) or '未录入关系',nav=nav,
               claims=''.join(claims) or '<p>尚未录入独立主张。下方仅展示逐篇证据与适用边界。</p>',
               options=''.join(f'<option>{h(t)}</option>' for t in topics),
               css=read('shared/style.css'),js=read('shared/common.js'))
    parts.update(meta)
    def fill(t):
        return re.sub(r'@@(\w+)@@',lambda match:parts[match[1]],t)
    summaries={'A':f"{len(topics)} 个主题 · {len(relations)} 条关系",
               'B':f"{len(claims)} 项主张",'C':f"{sum(bool(v) for v in locations.values())} 篇有落点 · {len(ids)} 段"}
    reports={}
    visible=modes
    if not check_only and modes!='ABC' and a.output.name==files[modes]:
        visible=''.join(n for n in files if (a.output.parent/files[n]).is_file())
    for m in modes:
        siblings=' '.join(f'<a href="{files[n]}">{labels[n]}</a>' for n in visible if n!=m)
        body=fill(read('templates/'+('literature-map.html' if m=='A' else 'citation-insertion.html' if m=='C' else files[m])))
        payload={k:d[k] for k in ('papers','sections','resources','scope','history') if k in d}
        payload['claimRefs']={k:[i for i,c in enumerate(d['claims'],1) if k in c['papers']] for k in papers}
        payload['pages']={n:files[n] for n in visible if n!=m}
        if m!='C':
            payload['sections']=[{k:g[k] for k in ('id','title','focus','line_keys')} for g in d['sections']]
        fields={'A':['matrix','extras','stats'],'B':['lanes','claims','coverage','proposals'],'C':[]}
        payload.update({k:d[k] for k in fields[m] if k in d})
        if a.layout=='original':
            from original import render
            reports[m]=render(m,d,payload['pages'])
            continue
        parts['js']='const data='+json.dumps(payload,ensure_ascii=False).replace('<',r'\u003c')+';\n'+read('shared/common.js')+'\n'+read('shared/'+m+'.js')+'\nstart();'
        parts.update(mode=labels[m],letter=m,subtitle=h(d['version'])+f'　{len(papers)} 篇 · '+summaries[m],
                     siblings=siblings,body=body,cards=''.join(cards[m]),blocks=''.join(blocks) if m=='C' else '')
        reports[m]=fill(read('report.html'))
        check_html(reports[m])
    if not check_only:
        if modes=='ABC':
            a.output.mkdir(exist_ok=True,parents=True)
        for m,html in reports.items():
            out=a.output/files[m] if modes=='ABC' else a.output
            check(out.suffix=='.html' and not out.is_symlink() and out.resolve()!=a.data.resolve(),'输出路径无效')
            out.write_text(html,encoding='utf8')
            print(out,summaries[m])
    else:
        print('OK',len(papers),'papers',modes)

if __name__=='__main__':
    main()
