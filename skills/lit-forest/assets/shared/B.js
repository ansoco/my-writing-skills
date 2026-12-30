function setup(){
 const box=$('#lanes'),writing=$('#writing')
 const lanes=data.lanes||data.claims.map(c=>({title:c.title,keys:c.papers,target:c.action}))
 if(lanes.length){
  box.append(el('h2','研究问题与本文增量'),el('p','从左到右读作已有工作对本文定位的约束，箭头不表示直接引用。'))
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg')
  function draw(parent,type,attrs,text){
   const x=document.createElementNS(svg.namespaceURI,type)
   for(const [k,v] of Object.entries(attrs))x.setAttribute(k,v)
   if(text)x.textContent=text;parent.append(x);return x
  }
  const ctx=el('canvas').getContext('2d');ctx.font='16px sans-serif'
  function lines(s,w){
   const result=[];let line=''
   for(const c of s){if(ctx.measureText(line+c).width>w-27||c==='\n'){result.push(line);line=''}if(c!=='\n')line+=c}
   return [...result,line]
  }
  let y=8
  for(const l of lanes){
   const count=Math.min(4,l.keys.length),w=708/count
   const group=draw(svg,'g',{})
   const left=lines(l.title,180),right=lines(l.target,207)
   const entries=l.keys.map(k=>[k,lines(papers[k].label,w-8),lines(papers[k].tag||papers[k].role,w-8)])
   const row=Math.max(88,...entries.map(([k,a,b])=>28+22*(a.length+b.length)))
   const height=Math.max(row*Math.ceil(entries.length/count),28+22*Math.max(left.length,right.length))
   function tile(parent,x,top,width,h,rows,ink,base){
    draw(parent,'rect',{x,y:top,width,height:h-7,rx:9,fill:base,stroke:ink})
    rows.forEach((t,i)=>draw(parent,'text',{x:x+12,y:top+26+i*22,fill:ink,'font-size':15,'font-weight':i?400:650},t))
   }
   tile(group,4,y,180,height,left,'#184859','#e9f0f2')
   entries.forEach(([k,a,b],i)=>{
    const anchor=draw(group,'a',{href:'#ref-'+k})
    tile(anchor,195+(i%count)*w,y+Math.floor(i/count)*row,w-8,row,[...a,...b],color(k),'#fff')
   })
   draw(group,'text',{x:905,y:y+height/2+7,'font-size':23},'→')
   tile(group,938,y,207,height,right,'#125e50','#dbf4ea')
   y+=height+8
  }
  svg.setAttribute('viewBox','0 0 1150 '+y);svg.setAttribute('width','1150');svg.setAttribute('height',y)
  svg.setAttribute('font-family','sans-serif');svg.setAttribute('aria-label','研究分支与本文贡献')
  const wrap=el('div',null,'overflow');wrap.append(svg);box.append(wrap)
  function download(blob,name){
   const a=link('',URL.createObjectURL(blob));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  }
  const copy=svg.cloneNode(true)
  copy.querySelectorAll('a').forEach(a=>a.removeAttribute('href'))
  const image=new Blob([new XMLSerializer().serializeToString(copy)],{type:'image/svg+xml;charset=utf-8'})
  box.append(action('下载 SVG',()=>download(image,'claim-graph.svg')),action('下载 PNG',()=>{
   const img=new Image();img.onload=()=>{
    const canvas=el('canvas');canvas.width=2300;canvas.height=y*2
    const g=canvas.getContext('2d');g.fillStyle='white';g.fillRect(0,0,2300,y*2);g.drawImage(img,0,0,2300,y*2)
    canvas.toBlob(blob=>download(blob,'claim-graph.png'));URL.revokeObjectURL(img.src)
   };img.src=URL.createObjectURL(image)
  }),action('打印 / 保存 PDF',()=>window.print()))
  const keys=new Set(lanes.flatMap(l=>l.keys))
  for(const c of cards)c.classList.toggle('background-paper',!keys.has(keyOf(c)))
  const core=()=>{reset();match=c=>keys.has(keyOf(c));filter()}
  tools.append(action('只看核心证据 · '+keys.size,core),action('展开全部文献',reset))
  const full=el('input');full.type='checkbox'
  const choice=el('label');choice.append(full,' 打印时包含背景文献');tools.append(choice)
  full.onchange=()=>document.body.classList.toggle('print-all',full.checked)
  core()
  clearExtras=()=>{match=()=>true}
 }
 if(data.coverage)box.append(el('p',data.coverage,'log'))
 data.claims.forEach((c,i)=>{
  const block=$('#claim-'+(i+1))
  if(c.metric)block.querySelector('h3').after(el('div',c.metric,'metric'))
  if(c.conditions)block.append(el('p',c.conditions,'log'))
  sources(block,c.sources)
  if(data.pages.C)for(const g of sections){
   const key=c.papers.find(k=>g.line_keys.flat().includes(k))
   if(key)block.append(link('查看 '+g.id+' 对照',data.pages.C+'#pick/'+g.id+'/'+key))
  }
 })
 for(const x of data.proposals||[]){
  const d=fold(writing,x.title);if(x.note)d.append(el('p',x.note));d.append(el('pre',x.text))
 }
 if(data.proposals?.length)writing.prepend(el('h2','引用落点 · 主方案与备选'))
}
