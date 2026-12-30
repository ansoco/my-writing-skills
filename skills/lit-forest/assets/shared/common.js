async function copyTex(button){const el=button.nextElementSibling;try{await navigator.clipboard.writeText(el.textContent);button.textContent='已复制'}
catch{const r=document.createRange();r.selectNodeContents(el);const s=getSelection();s.removeAllRanges();s.addRange(r);button.textContent='已选中，请手动复制'}}
const $=s=>document.querySelector(s),all=s=>Array.from(document.querySelectorAll(s));
const papers=data.papers,sections=data.sections,q=$('#q'),topic=$('#topic'),tools=$('.tools');
const cards=all('#cards article'),keyOf=el=>el.id.slice(4),mode=document.body.className;
const palette=['#126959','#3d5ca0','#974423','#79569b','#846520','#06677b'];
const topics=Array.from(new Set(cards.map(c=>c.dataset.topic)));
const color=k=>palette[topics.indexOf(papers[k].topic)%palette.length];
function el(tag,text,cls){
 const x=document.createElement(tag);if(text!=null)x.textContent=text;if(cls)x.className=cls;return x
}
function link(label,url){
 const a=el('a',label,'chip');a.href=url;return a
}
function action(label,fn){
 const b=el('button',label);b.onclick=fn;return b
}
function paper(k,url='#ref-'+k){
 const a=link(papers[k].label,url);a.title=papers[k].title;a.style.borderLeft='4px solid '+color(k);return a
}
function fold(parent,title){
 const d=el('details');d.append(el('summary',title));parent.append(d);return d
}
function sources(parent,items){
 for(const [name,url] of Object.entries(items||{})){
  const a=link(name+' ↗',url);a.target='_blank';a.rel='noopener';parent.append(a,' ')
 }
}
function related(k){
 const div=el('div',null,'jump');
 if(data.pages.B)for(const n of data.claimRefs[k]||[])div.append(link('B 主张 '+n,data.pages.B+'#claim-'+n),' ')
 for(const [m,url] of Object.entries(data.pages)){
  const g=sections.find(g=>g.focus.includes(k))||sections.find(g=>g.line_keys.flat().includes(k))
  div.append(link({A:'A 追踪',B:'B 证据',C:g?'C '+g.id:'C 索引'}[m],url+(m==='C'&&g?'#pick/'+g.id+'/'+k:'#ref-'+k)),' ')
 }
 return div
}
function table(parent,rows){
 const box=el('div',null,'overflow'),t=el('table');box.append(t);parent.append(box)
 rows.forEach((row,i)=>{const tr=t.insertRow();for(const v of row){const c=el(i?'td':'th');c.append(v);tr.append(c)}})
}
let match=()=>true,clearExtras=()=>{},onRoute=()=>{},syncPrint=()=>{};
function filter(){
 for(const c of cards)c.hidden=!!((topic.value&&c.dataset.topic!==topic.value)||!c.textContent.toLowerCase().includes(q.value.trim().toLowerCase())||!match(c));
 for(const g of all('.group'))g.hidden=!g.querySelector('article:not([hidden])')
 const n=cards.filter(c=>!c.hidden).length;
 $('output').textContent=n?n+' / '+cards.length+' 篇':'无匹配项，请重置筛选'
}
function reset(){q.value=topic.value='';clearExtras();filter()}
function route(){
 const h=location.hash.slice(1),target=document.getElementById(h)
 if(target?.hidden||target?.matches('.group'))reset()
 if(target)for(let x=target;x;x=x.parentElement)if(x.tagName==='DETAILS')x.open=true
 if(h.startsWith('ref-'))for(const row of all('.row'))row.classList.toggle('highlight',[...row.querySelectorAll('a')].some(a=>a.hash===location.hash))
 if(!onRoute(h)&&target)target.scrollIntoView()
}
function start(){
 for(const c of cards){
  const k=keyOf(c),p=papers[k];c.style.borderTopColor=color(k)
  if(p.journal)c.querySelector('h3').after(el('small',p.journal))
  if(p.position)c.append(el('b','本文定位'),el('p',p.position))
  sources(c,p.sources);c.append(related(k))
 }
 if(data.resources){const r=el('nav');sources(r,data.resources);$('footer').before(r)}
 if(data.history){
  const log=fold(document.body,'检索轮次与确认记录');log.append(el('p',data.history,'log'));$('header').nextElementSibling.after(log)
 }
 tools.append(action('重置筛选',reset));q.oninput=topic.onchange=filter
 setup()
 // Browser history restores the active filters without writing the research data.
 const restore=history.state?.filters
 const controls=[q,topic,...all('#rank,#fresh')]
 if(restore)controls.forEach((c,i)=>{if(i<restore.length)c[c.type==='checkbox'?'checked':'value']=restore[i]})
 window.addEventListener('pagehide',()=>history.replaceState({filters:controls.map(c=>c.type==='checkbox'?c.checked:c.value)},''))
 filter();route();window.addEventListener('hashchange',route)
 document.addEventListener('click',e=>{const a=e.target.closest('a');if(a&&a.getAttribute('href')===location.hash){e.preventDefault();route()}})
 let opened=[]
 window.onbeforeprint=()=>{opened=all('details:not([open])');opened.forEach(x=>x.open=true);[...cards,...all('.group')].forEach(c=>c.hidden=false);syncPrint(true)}
 window.onafterprint=()=>{opened.forEach(x=>x.open=false);filter();syncPrint(false)}
}
