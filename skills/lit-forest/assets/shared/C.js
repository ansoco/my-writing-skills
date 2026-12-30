function setup(){
 const plan=$('#planner'),reader=$('#reader'),index=$('#priority')
 if(data.scope)fold(index,'变动范围与可选方案').append(el('p',data.scope,'log'))
 if(!sections.length){plan.append(el('p','尚无段落方案。'));return}
 const ids=g=>[...new Set(g.line_keys.flat())]
 const chapters=new Map(),targets=new Map()
 for(const g of sections){
  const ch=g.chapter||g.path
  if(!chapters.has(ch))chapters.set(ch,new Set())
  const row=el('div',null,'lane')
  row.append(link(g.id+' · '+g.title,'#pick/'+g.id+'/'+(g.focus[0]||'')))
  for(const k of g.focus){
   chapters.get(ch).add(k)
   if(!targets.has(k))targets.set(k,[])
   targets.get(k).push(g.id)
   row.append(paper(k,'#pick/'+g.id+'/'+k))
  }
  plan.append(row)
  const art=document.getElementById('sec-'+g.id)
  art.classList.add('full')
  art.querySelector('h2').after(el('small',locationOf(g)))
  art.querySelectorAll('details')[0].classList.add('original')
  art.querySelectorAll('details')[1].classList.add('suggestion')
 }
 plan.prepend(link('按必要性查找','#priority'),el('h2','插入地图 · '+targets.size+' 篇'),el('p',[...chapters].map(([k,v])=>k+' · '+v.size+' 篇').join('　')))
 const rows=[['次序','文献','落点','引用作用','引用键']]
 for(const [k,where] of [...targets].sort(([a],[b])=>(papers[a].order||papers[a].rank)-(papers[b].order||papers[b].rank))){
  const p=papers[k],links=el('div')
  where.forEach(id=>links.append(link(id,'#pick/'+id+'/'+k)))
  rows.push([String(rows.length),paper(k,'#pick/'+where[0]+'/'+k),links,p.insertion_role||p.role,k])
 }
 index.prepend(el('h2','引用必要性 · '+targets.size+' 篇'));table(index,rows)
 function locationOf(g){
  return [g.chapter,g.path,g.location,g.anchor,g.previous?'原 '+g.previous+' → '+g.id:'',g.state].filter(Boolean).join('　')
 }
 function show(g,k,view='both',scroll=true){
  const p=papers[k],i=sections.indexOf(g)
  function move(step){const n=sections[(i+step+sections.length)%sections.length];return '#pick/'+n.id+'/'+(n.focus[0]||'')+'/'+view}
  reader.hidden=false;reader.replaceChildren();reader.style.borderTopColor=p?color(k):''
  const bar=el('nav');bar.append(link('上一段',move(-1)),link('下一段',move(1)),link('返回地图','#planner'),link('连续阅读 · 词级差异','#sec-'+g.id))
  reader.append(bar,el('small',locationOf(g)),el('h2',g.id+'　'+g.title),el('b',g.target||''))
  for(const key of new Set([...g.focus,...ids(g)])){
   const a=paper(key,'#pick/'+g.id+'/'+key+'/'+view);a.setAttribute('aria-current',String(key===k));reader.append(a,' ')
  }
  if(p){
   reader.append(el('h3',p.title),el('small',[p.journal,k].filter(Boolean).join(' · ')),el('p',p.insertion_role||p.role),el('p',p.why||p.evidence))
   if(p.why)reader.append(el('p',p.evidence))
   sources(reader,{...(p.url?{'发表版本':p.url}:{}),...(p.note_url?{'精读笔记':p.note_url}:{}),...p.sources});reader.append(related(k))
  }
  const choices=el('nav')
  for(const [id,label] of Object.entries({both:'中英对照',compare:'原文与建议',tex:'LaTeX'})){
   const a=link(label,'#pick/'+g.id+'/'+k+'/'+id);a.setAttribute('aria-current',String(view===id));choices.append(a)
  }
  const pre=el('pre',g.lines.map(x=>x[0]).join('\n'));pre.hidden=view!=='tex'
  const copy=action('复制本段 LaTeX',async()=>{pre.hidden=false;await copyTex(copy);if(copy.textContent.startsWith('已复制'))pre.hidden=view!=='tex'})
  reader.append(choices,copy,pre)
  if(view!=='tex'){
   const cols=el('div',null,'row'),left=el('div'),right=el('div')
   left.append(el('b',view==='both'?'英文建议':'正式稿'));right.append(el('b',view==='both'?'中文对照':'英文建议'))
   if(view==='compare')left.append(el('p',g.before,'log'))
   g.lines.forEach(([en,zh],j)=>{
    const hit=g.line_keys[j].includes(k)
    const sentence=t=>el('p',t,hit?'highlight':'')
    if(view==='both'){left.append(sentence(en));right.append(sentence(zh))}else right.append(sentence(en))
   })
   cols.append(left,right);reader.append(cols)
  }
  reader.append(el('p',g.note,'metric'))
  for(const a of plan.querySelectorAll('a'))a.setAttribute('aria-current',String(a.hash==='#pick/'+g.id+'/'+k))
  if(scroll)reader.scrollIntoView()
 }
 onRoute=h=>{
  const [tag,id,k='',view]=h.split('/')
  if(tag!=='pick')return false
  const g=sections.find(s=>s.id===id)
  if(!g||k&&!ids(g).includes(k))return false
  show(g,k,['both','tex','compare'].includes(view)?view:'both');return true
 }
 show(sections[0],sections[0].focus[0]||'','both',false)
}
