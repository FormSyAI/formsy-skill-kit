'use strict';
const $=x=>document.getElementById(x),D=JSON.parse($('raw').textContent),T=D.txt,drawer=$('drawer'),esc=t=>String(t??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'),mono=t=>'<span class="mono">'+esc(t)+'</span>',tag=(s,c='')=>'<span class="tag '+c+'">'+esc(s)+'</span>',good=b=>b?tag('通过'):tag('未通过','bad'),stat=t=>t=='skipped'?tag('跳过','dim'):t=='FAIL'?tag('失败','bad'):tag('通过'),pre=t=>'<pre>'+esc(t||'无输出')+'</pre>',card=(h,b)=>'<div class="panel"><h3>'+h+'</h3>'+b+'</div>',note=(h,b,a='')=>'<div class="note '+a+'"><b>'+h+'</b><div>'+b+'</div></div>',fold=(h,b,open=false)=>'<details '+(open?'open':'')+'><summary>'+h+'</summary><div>'+b+'</div></details>',grid=(...items)=>'<div class="grid '+(items.length===3?'three':'')+'">'+items.map(x=>'<div>'+x+'</div>').join('')+'</div>',metric=(name,s,desc)=>'<span class="label">'+name+'</span><strong>'+s+'</strong><p>'+desc+'</p>';
function section(i,heading,sub,b){return '<section id="'+tabs[i][0]+'"><div class="label">'+String(i).padStart(2,'0')+'　/　'+tabs[i][1]+'</div><h2>'+heading+'</h2><div class="sub">'+sub+'</div>'+b+'</section>'}
function go(id){const el=$(id);if(el.tagName=='DETAILS')el.open=true;el.scrollIntoView({block:'start'})}
const act=[],register=f=>{act.push(f);return act.length-1};
function btn(text,fn,c='ln'){return '<button class="'+c+'" data-act="'+register(fn)+'">'+esc(text)+'</button>'}
function show(h,b){$('title').textContent=h;$('content').innerHTML=b;if(!drawer.open)drawer.showModal();drawer.scrollTop=0}
function download(name,body,type='text/plain'){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([body],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
function file(p,n){if(!Object.hasOwn(T,p))throw Error(p);return btn((n||p.split('/').pop())+' ↗',()=>show(n||p,mono(p)+'<p>'+btn('保存文本',()=>download(p.split('/').pop()+'.txt',T[p]))+'</p>'+pre(T[p])))}
function raw(p,name,open=false){if(!Object.hasOwn(T,p))throw Error(p);return fold(name||p,mono(p)+pre(T[p]),open)}
function table(head,rows){return '<div class="tablewrap"><table><thead><tr>'+head.map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+rows.map(x=>{const [a,f]=Array.isArray(x[0])?x:[x,null];return '<tr'+(f?' tabindex="0" data-act="'+register(f)+'"':'')+'>'+a.map(t=>'<td>'+t+'</td>').join('')+'</tr>'}).join('')+'</tbody></table></div>'}
function meter(a,b,c){return '<div class="meter">'+[a,b,c].map(q=>'<i style="flex:'+q+';'+(q?'':'display:none')+'"></i>').join('')+'</div>'}
const configs=[];
function browser(title,headers,rows,filter,defaultValue='',max=8){
 const k=configs.length;configs.push({title,headers,rows,filter,defaultValue,max});return '<div class="panel" id="list'+k+'"></div>'
}
function boot(z,k){
 const base=$('list'+k),u=z.filter?[...new Set(z.rows.map(x=>x.cat))]:[];
 base.innerHTML='<div class="picker"><strong>'+z.title+'</strong>'+(u.length?'<select aria-label="'+z.filter+'"><option value="">全部'+z.filter+'</option>'+u.map(x=>'<option>'+esc(x)+'</option>').join('')+'</select>':'')+'<input placeholder="搜索名称、编号或关键词" aria-label="搜索'+z.title+'"></div><div class="out"></div><div class="pager"><span></span><button class="pill">上一页</button><button class="pill">下一页</button></div>';
 const input=base.querySelector('input'),sel=base.querySelector('select'),[back,next]=base.querySelectorAll('.pager button');let page=0;
 const update=()=>{const subset=z.rows.filter(x=>(!sel?.value||x.cat===sel.value)&&x.key.toLowerCase().includes(input.value.toLowerCase().trim())),pages=Math.ceil(subset.length/z.max);
 base.querySelector('.out').innerHTML=subset.length?table(z.headers,subset.slice(page*z.max,(page+1)*z.max).map(x=>[x.cells.concat('<span style="color:#00776d">查看 ›</span>'),x.fn])):'<p>没有匹配的记录，请清除关键词或切换筛选项。</p>';
 base.querySelector('.pager span').textContent=subset.length+' 条 · '+(pages?page+1:0)+' / '+pages+' 页';back.disabled=!page;next.disabled=page>=pages-1};
 input.oninput=()=>{page=0;update()};if(sel){sel.value=z.defaultValue;sel.onchange=input.oninput}back.onclick=()=>{page--;update()};next.onclick=()=>{page++;update()};update()
}
function row(key,cat,cells,fn){return {key:String(key)+' '+cat,cat,cells,fn}}
const json=v=>pre(JSON.stringify(v,null,2)), anchor=(id,n)=>'<a href="#'+id+'">'+esc(n)+' ↗</a>', nums=(...args)=>'<div class="totals">'+args.map(([n,k])=>'<div><b>'+n+'</b>'+k+'</div>').join('')+'</div>';
function part(id,h,b){return '<section id="'+id+'"><div class="label">FORMSY　 /　 '+tabs.find(t=>t[0]===id)[1]+'</div><h2>'+h+'</h2>'+b+'</section>'}
function mount(sections){$('report').innerHTML=sections.join('');$('nav').innerHTML=tabs.map(([id,n],i)=>'<a href="#'+id+'"><span>'+String(i).padStart(2,'0')+'</span>'+n+'</a>').join('');configs.forEach(boot);active()}
function active(){const links=[...document.querySelectorAll('nav a')];let i=tabs.filter(([id])=>$(id).getBoundingClientRect().top<135).length-1;i=Math.max(i,0);if(!links[i].classList.contains('active')){links.forEach((l,j)=>l.classList.toggle('active',i===j));if(innerWidth<=820)$('nav').scrollLeft=links[i].offsetLeft-60}}
window.addEventListener('scroll',active,{passive:true});
document.addEventListener('click',e=>{const el=e.target.closest('[data-act]');if(el)act[Number(el.dataset.act)]();else if(e.target===drawer&&e.clientX<drawer.getBoundingClientRect().left)drawer.close()});
document.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches('tr[data-act]')){e.preventDefault();e.target.click()}});
