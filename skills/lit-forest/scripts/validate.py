"""Shared checks for the three offline reports."""
from urllib.parse import urlsplit
import re


def check(ok, message):
    if not ok:
        raise SystemExit(message)


def validate_review(d, modes):
    def filled(value):
        return isinstance(value,str) and value.strip()

    review=d['review']
    check(isinstance(review,dict) and review.get('stage') in ('检索中','待确认','已确认'),'review 阶段无效')
    if review['stage']!='已确认':
        check(modes=='A','请先确认深挖范围和精读名单，仅可输出 A')
    if review['stage']=='检索中':
        return
    for k,p in d['papers'].items():
        check(all(filled(p.get(x)) for x in ('priority','priority_reason','reading_reason'))
              and p.get('reading_priority') in ('精读','对照','暂缓'),k+' 缺引用分级或阅读建议及理由')
    if review['stage']=='待确认':
        return
    selected=review.get('selected')
    check(filled(review.get('confirmation')) and isinstance(selected,dict) and selected
          and all(k in d['papers'] and v in ('精读','对照') for k,v in selected.items()),'缺确认依据或名单无效')
    if 'B' not in modes:
        return
    cited={k for c in d['claims'] for k in c['papers']}
    shown={k for row in d.get('lanes',[]) for k in row['keys']} or cited
    check(cited<=shown==set(selected),'B 的论文与确认范围不符')
    check(filled(d.get('coverage')),'B 缺实际阅读覆盖说明')
    for k,depth in selected.items():
        p=d['papers'][k]
        state=p.get('reading_state')
        check(state in ('题录摘要','局部核对','待补原文','完整精读') and filled(p.get('reading_scope')),k+' 缺核查状态或范围')
        if state=='完整精读':
            check(depth=='精读' and (filled(p.get('note_url')) or filled(p.get('note_locator'))),k+' 缺精读授权或笔记定位')


def validate(d, modes='ABC'):
    for name in ('title','version','question'):
        check(isinstance(d.get(name),str) and d[name].strip(), '缺少 '+name)
    papers=d['papers']
    for field in ('sections','claims','edges','search'):
        check(isinstance(d.setdefault(field,[]), list), field+' 应为数组')
    for c in d['claims']:
        check(all(isinstance(c.get(x),str) and c[x].strip() for x in ('title','finding','impact','action')), '主张信息不完整')
        check(isinstance(c['papers'],list) and c['papers'] and all(k in papers for k in c['papers']), '主张缺论文或引用键未知')
    for p in papers.values():
        check(isinstance(p.get('discovery',''),str) and isinstance(p.get('comparison',{}),dict)
              and all(isinstance(v,str) for v in p.get('comparison',{}).values()),'文献比较字段应为文字')
        check(not p.get('url') or not any(c.isspace() for c in p['url']),'来源网址包含空白')
        url=p.get('note_url','')
        if url:
            u=urlsplit(url)
            check((u.scheme=='https' and u.netloc) or (u.scheme=='file' and not u.netloc and u.path.startswith('/') and u.path.endswith(('.pdf','.md'))),'笔记须为 https 或本地 PDF、Markdown')
    for key in ('history','intersection','scope','coverage','stats'):
        check(isinstance(d.get(key,''),str),'需要文字 '+key)
    for key in ('matrix','extras','paths','lanes','proposals'):
        check(isinstance(d.get(key,[]),list),key+' 应为数组')
    for item in d.get('extras',[])+d.get('proposals',[]):
        check(all(isinstance(item.get(k),str) for k in ('title','text')),'专题与写作建议缺文字')
    for row in d.get('matrix',[]):
        check(isinstance(row,list) and len(row)==len(d['matrix'][0]) and all(isinstance(v,str) for v in row),'比较表列不一致')
    for lane in d.get('lanes',[]):
        check(lane['keys'] and all(k in papers for k in lane['keys']) and lane['target'].strip() and lane['title'].strip(),'主张关系图缺节点')
    for obj in [d,*papers.values(),*d['claims']]:
        for url in list(obj.get('sources',{}).values())+list(obj.get('resources',{}).values())+list(obj.get('map_links',{}).values()):
            u=urlsplit(url)
            check(not re.search(r'[\x00-\x20\\]',url) and
                  ((u.scheme=='https' and u.netloc) or (u.scheme=='file' and not u.netloc and u.path.startswith('/') and
                  u.path.lower().endswith(('.pdf','.md','.tex','.bib','.tsv')))), '证据链接无效 '+url)
    for x,r,y,e in d['edges']:
        check(x in papers and y in papers and x!=y and r.strip() and e.strip(),'关系缺少有效端点或依据')

    if "review" in d:
        validate_review(d,modes)


def check_html(html):
    ids=re.findall(r' id="([^"]+)"',html)
    check(len(set(ids))==len(ids),'重复 HTML 锚点')
    check(set(re.findall(r'href="#([^"]+)"',html)) <= set(ids),'报告存在无效跳转')


if __name__=='__main__':
    from render import main
    main(check_only=True)
