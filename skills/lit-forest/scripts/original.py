"""Data adapters for the original report layouts. No manuscript text is trusted HTML."""
import json
import re
from html import escape as h
from pathlib import Path


def js(obj):
    return json.dumps(obj, ensure_ascii=False).replace('<',r'\u003c')


def number(n):
    return '零一二三四五六七八九十'[n] if n<=10 else str(n)


def render(mode,d,pages):
    template=(Path(__file__).resolve().parents[1]/'assets/original'/(mode+'.html')).read_text()
    values={'title':h(d['title'])}
    values.update({'A':overview,'B':claims,'C':insertion}[mode](d,pages))
    return re.sub(r'@@(\w+)@@',lambda m:values[m[1]],template)


def link(url,label):
    return f'<a href="{h(url)}" target="_blank" rel="noopener">{h(label)}</a>' if url else h(label)


def links(items):
    return '　'.join(link(url,name) for name,url in items.items())


def overview(d,pages):
    papers=d['papers']
    refs={k:list(map(h,(p['label'],p['title'],p['url'],p['role']))) for k,p in papers.items()}
    edges=[]
    for x,r,y,e in d['edges']:
        if r in ('引用','索引引用'):
            src=d.get('edge_sources',{}).get(x+'>'+y,'')
            edges.append([x,y,link(src,('原文 ' if r=='引用' else '')+e)])
    header='<header><small>'+h(d.get('masthead',d['version']+'　'+d.get('stats',d.get('trace_status',''))))+'</small><h1>'+h(d.get('heading',d['title']))+'</h1>'
    if 'B' in pages:
        header+='<p><a href="claim-map.html" style="background:#d4f4ec;color:#133d40;padding:7px 12px;display:inline-block;border-radius:6px">'+h(d.get('reading_label','精读 · 贡献边界与引用建议 →'))+'</a></p>'
    header+=('点击论文查看它引用了谁、后来又被谁引用。箭头从被引论文指向引用它的工作。' if edges else h(d.get('trace_status','尚未录入直接引文。')))
    paths={}
    for route in d.get('paths',[]):
        sep=' → ' if route['kind']=='引用' else ' ··· '
        labels=[f'<button data-key="{k}" title="{refs[k][1]}">{refs[k][0]}</button>' for k in route['keys']]
        paths.setdefault(route['title'],[]).append('<p>'+('阅读建议　' if sep!=' → ' else '')+sep.join(labels)+'</p>')
    if paths:
        header+='<div class="paths">'+''.join('<div><b>'+h(t)+'</b><br>'+h(d.get('path_questions',{}).get(t,''))+''.join(lines)+'</div>' for t,lines in paths.items())+'</div>'
    target=d.get('intersection',d['question']).split('\n',1)
    header+='<div class="target">'+h(target[0])+('<br><strong>'+h(target[1])+'</strong>' if len(target)>1 else '')+'</div></header>'
    def fold(x):
        return '<details><summary>'+h(x['title'])+'</summary>'+''.join('<p>'+h(v)+'</p>' for v in x['text'].splitlines())+'</details>'
    extra=list(d.get('extras',[]))
    if d.get('matrix'):
        header+='<div id="reading"><h2>'+h(d.get('matrix_title','原文对照'))+'</h2><p>'+h(d.get('matrix_lead',''))+'</p><table>'
        for i,row in enumerate(d['matrix']):
            header+='<tr>'+''.join(f'<{t}>{h(v)}</{t}>' for j,v in enumerate(row) for t in ['td' if i*j else 'th'])+'</tr>'
        header+='</table>'+(fold(extra.pop(0)) if extra else '')+'</div>'
    topics={}
    for k,p in papers.items():
        topics.setdefault(p['topic'],[]).append(k)
    nav='<button data-g="0">全部主题</button>'
    timeline=''
    def year(k):
        return str(papers[k].get('year') or next(iter(re.findall(r'(?:19|20)\d{2}',papers[k]['label'])),'—'))
    for i,(topic,keys) in enumerate(topics.items()):
        gid=chr(65+i) if i<26 else 'topic'+str(i)
        meta=d.get('topic_guides',{}).get(topic,{})
        nav+=f'<button data-g="{gid}">{h(topic)}</button>'
        timeline+=f'<article id="{gid}"><h2>{i+1:02}　{h(topic)} · {h(meta.get("question",d["question"]))}</h2><p>{h(meta.get("guide",""))}</p>'
        for k in sorted(keys,key=year):
            p=papers[k];tier=p['priority']
            byline=p.get('byline') or ' · '.join(filter(None,[p['label'],p.get('journal')]))
            timeline+=f"""<section data-r="{tier}" data-new="{int(p.get('fresh',False))}" id="ref-{k}"><aside>{h(year(k))}<br><em class="{tier}">{tier}</em></aside><main><b>{link(p['url'],p['title'])}</b><br><small>{h(byline)}</small><p>{h(p['map_role'])}</p><code>{k}</code>　<button data-key="{k}">追踪引文</button></main></section>"""
        timeline+='</article>'
    return dict(header=header,nav=nav,timeline=timeline,refs=js(refs),edges=js(edges),count=str(len(papers)),
                extras=''.join(map(fold,extra))+links(d.get('map_links',{})),footer=h(d.get('map_footer',' '.join(d['search'])))+'<br>'+links(d.get('resources',{})))


def claims(d,pages):
    papers=d['papers']
    lanes=d.get('lanes') or [dict(title=c['title'],keys=c['papers'],target=c['action']) for c in d['claims']]
    colors=[('#126959','#dbefe7'),('#335888','#e2eaf8'),('#914916','#fae7d4')]
    nodes={};rows=''
    def split(text):
        return (text.split(' · ',1)+[''])[:2]
    for i,lane in enumerate(lanes):
        ink,pale=colors[i%3]
        name,sub=map(h,split(lane['title']))
        target,note=map(h,split(lane['target']))
        rows+=f'<div class="lane" style="--ink:{ink};--pale:{pale}"><div><b>{name}</b><br><small>{sub}</small></div><div class="rail">'
        for k in lane['keys']:
            nodes[k]=ink;p=papers[k]
            rows+=f'<a href="#{k}"><b>{h(p.get("claim_label",p.get("short",p["label"])))}</b>{h(p.get("claim_tag",p.get("tag",p["role"])))}</a>'
        rows+=f'</div><b class="arrow">→</b><div class="target"><b>{target}</b>{note}</div></div>'
    if not nodes:
        nodes=dict.fromkeys(papers,colors[0][0])
    evidence=''
    for k,ink in nodes.items():
        p=papers[k];src=dict(p.get('sources',{}))
        if not src and p['url']:src['原文']=p['url']
        if p.get('note_url'):src['精读笔记']=p['note_url']
        trace=f'　<a href="map.html#{k}">引文追踪</a>' if 'A' in pages else ''
        evidence+=f"""<article style="--ink:{ink}" id="{k}"><div class="top"><b>{h(p.get('claim_label',p.get('short',p['label'])))}　{h(p.get('claim_tag',p.get('tag',p['role'])))}</b><small>{links(src)}{trace}　{k}</small></div><p>{h(p['claim_evidence'])} <strong>本文定位</strong>　{h(p.get('position',p['limit']))}</p></article>"""
    results=''
    for i,c in enumerate(d['claims'],1):
        title=h(c['title'])
        results+=f'<div class="end" id="claim-{i}"><b>{title}</b>　　'+h(c['metric']).replace('\n','<br>')+'</div>' if c.get('metric') else f'<h3 id="claim-{i}">{title}</h3>'
        results+='<p>'+re.sub(r'\^\{([^{}]+)\}',r'<sup>\1</sup>',h(c['finding']))+'</p>'
        if c.get('conditions') or c.get('sources'):
            conditions=h(c.get('conditions',''))
            for name,url in c.get('sources',{}).items():
                conditions=conditions.replace(h(name),link(url,name),1) if h(name) in conditions else conditions+' '+link(url,name)
            results+='<p><small>'+conditions+'</small></p>'
    writing=''.join('<section><h3>'+h(x['title'])+'</h3>'+h(x.get('note',''))+'<pre>'+h(x['text'])+'</pre></section>' for x in d.get('proposals',[]))
    nav='<a href="map.html">← 全部文献与引文网络</a>' if 'A' in pages else ''
    if d.get('pdf_ready'):nav+='<a href="claim-map.pdf">下载 PDF</a>'
    lead=h(d.get('claim_lead',d['question']+'　箭头表示主张约束，不表示实际引文。'))
    if d.get('emphasis'):
        phrase=h(d['emphasis'])
        lead=lead.replace(phrase,'<strong>'+phrase+'</strong>',1)
    return dict(nav=nav,heading=h(d.get('claim_heading','哪些工作最接近本文？')),lead=lead,lanes=rows,claims=results,evidence=evidence,number=number(len(nodes)),intro=h(d.get('writing_intro','')),writing=writing,footer=links(d.get('resources',{})),coverage=h(d.get('coverage','')))


def insertion(d,pages):
    groups=[];papers=d['papers'];counts={};selected={}
    for i,g in enumerate(d['sections']):
        keys=g['focus']
        chapter=g.get('chapter') or g['path']
        if not keys:continue
        counts.setdefault(chapter,set()).update(keys)
        aliases={}
        for k in keys:
            alias=k if k not in selected else k+'--'+g['id']
            aliases[k]=alias
            p=papers[k]
            src=dict(p.get('sources',{}))
            if p.get('note_url'):src['精读笔记']=p['note_url']
            evidence=link(p['url'],'发表版本 ↗')+' '+links(src)
            if 'B' in pages and (not d.get('lanes') or any(k in l['keys'] for l in d['lanes'])):
                evidence+=f' <a href="claim-map.html#{k}">文献地图证据</a>'
            selected[alias]=dict(key=k,label=h(p.get('short',p['label'])),tag=h(p.get('tag',p['role'])),title=p['title'],
                role=h(p.get('insertion_role',p['role'])),why=h(p.get('why',p['evidence'])),journal=h(p.get('journal','')),links=evidence)
        color=g.get('color','bgov'[i%4])
        groups.append(dict(id=g['id'],state=h(g['state']),warning=h(g['review_warning']),color=color if color in ('b','g','o','v') else 'g',title=h(g['title']),
            where=h({'引言':'Introduction','讨论':'Discussion'}.get(chapter,chapter)+'  ·  '+Path(g['path']).name),range=h(g.get('location','')),note=h(g['note']),target=h(g.get('target',g['title'])),
            anchor=h(g.get('anchor','')),original=g['before'],lines=[[en,zh,[aliases[k] for k in ks if k in aliases]] for (en,zh),ks in zip(g['lines'],g['line_keys'])],keys=list(aliases.values())))
    selected=dict(sorted(selected.items(),key=lambda item:papers[item[1]['key']].get('order',papers[item[1]['key']]['rank'])))
    totals=''.join(f'<div><b>{len(keys)}</b>{h(ch)}</div>' for ch,keys in counts.items())
    nav=('<a href="map.html">← 文献地图</a> ' if 'A' in pages else '')+('<a href="claim-map.html">'+h(d.get('detail_label','原文对照'))+'</a>' if 'B' in pages else '')
    scope=d.get('scope','').splitlines()
    detail='<details><summary>'+h(scope[0])+'</summary>'+''.join('<p>'+h(t)+'</p>' for t in scope[1:])+'</details>' if scope else ''
    checked=all(g['source_checked'] for g in d['sections']) and bool(groups)
    history='<details id="history"><summary>版本记录</summary><small>'+h(d['version'])+'<br>'+h(d.get('history','')).replace('\n','<br>')+'<br>'+('已在生成时核对正文' if checked else '本次未核对正文')+'</small></details>'
    return dict(history=history,papers=js(selected),groups=js(groups),names=js({k:h(p.get('author',p['label'])) for k,p in papers.items()}),
        nav=nav,lead=h(d.get('insertion_lead',d['title']+' · 点击论文，定位到对应的中英文句子。')),totals=totals,
        number=number(len({p['key'] for p in selected.values()})),scope=detail,footer=h(d['version'])+'　'+links(d.get('resources',{})))
