function setup(){
 q.placeholder='作者、题名、年份、观点、引用键'
 const rank=el('select');rank.id='rank';rank.setAttribute('aria-label','引用优先级')
 for(const [value,label] of Object.entries({'':'全部优先级',A:'A 优先新增',B:'B 按需引用',C:'C 储备',原:'原 已引','?':'待分级'}))rank.add(new Option(label,value))
 const fresh=el('input');fresh.type='checkbox';fresh.id='fresh'
 const label=el('label');label.append(fresh,' 仅本轮新增');tools.prepend(rank,label)
 match=c=>(!rank.value||rank.value===c.dataset.priority)&&(!fresh.checked||c.dataset.fresh==='1')
 clearExtras=()=>{rank.value='';fresh.checked=false};rank.onchange=fresh.onchange=filter
 const box=$('#context'),panel=$('#focus')
 if(data.stats)box.append(el('p',data.stats,'log'))
 if(data.matrix?.length)table(fold(box,'重点论文与本文对照'),data.matrix)
 for(const x of data.extras||[])fold(box,x.title).append(el('p',x.text,'log'))
 if(sections.length){
  const summary=fold(box,'引用规划 · '+sections.length+' 段')
  for(const g of sections){
   const p=el('p',g.id+' '+g.title+'　')
   for(const k of g.focus)p.append(paper(k,data.pages.C?data.pages.C+'#pick/'+g.id+'/'+k:'#ref-'+k))
   summary.append(p)
  }
 }
 all('.group').forEach((g,i)=>{g.style.borderTop='4px solid '+palette[i%palette.length];all('.paths a')[i].style.borderTopColor=palette[i%palette.length]})
 for(const c of cards)c.querySelector('h3').replaceChildren(paper(keyOf(c)))
 onRoute=h=>{
  panel.hidden=true
  if(!h.startsWith('ref-'))return false
  const k=h.slice(4),p=papers[k],c=document.getElementById(h);if(!c)return false
  panel.replaceChildren(action('收起并返回条目',()=>{panel.hidden=true;history.replaceState(null,'',location.pathname);c.scrollIntoView()}),el('h2',p.label),el('p',p.title),el('p',p.role))
  if(p.url)panel.append(link('查看原文 ↗',p.url))
  const flow=c.querySelector('.flow')
  sources(panel,p.sources);panel.append(flow?flow.cloneNode(true):el('p','尚未录入直接引文'),related(k))
  panel.hidden=false;panel.scrollIntoView();return true
 }
}
