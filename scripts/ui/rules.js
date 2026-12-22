const tabs=[['start','结果总览'],['units','逐条对比'],['testing','验证记录'],['human','复核事项'],['scope','来源与边界']];
const R=D.rules,S=D.stats,C=D.cards,ready=D.state==='READY',formal=R.filter(r=>r.formal_expr).length,issues=S.issues,awaiting=issues.filter(x=>x.includes('human confirmation required')),other=issues.filter(x=>!x.includes('human confirmation required'));

const levels={L1_light:'简单条件',L1_lean:'公式条件',L2_hybrid:'公式与语境',L3_context:'专业判断'},kinds={normal:'正常输入',boundary:'边界',counter:'最小反例',missing:'缺材料',outside:'域外',global:'换场景'};
const statusLabel=ready?'全量校验通过':other.length?'存在未解决缺口':'等待人工复核';
const title='原 Skill 与知识包对照';
document.title=title+' · V5.5';
const exportJSON=(label,v)=>btn(label+' ↓',()=>download(label+'.json',JSON.stringify(v,null,2),'application/json'),'pill');
function detail(r,i){
 const z=C[i],x=r.source;
 let body='<p>'+tag(levels[r.tier])+'　'+mono(r.rule_id)+'　'+esc(r.scope)+' · '+esc(r.role)+'</p><h4>原文 · '+esc(x.uri)+' 第 '+x.line_span.join('–')+' 行</h4>'+pre(x.quote)+'<h4>内化后如何使用</h4><p>'+esc(r.meaning)+'</p>';
 if(r.residual)body+=fold('判断过程、例外与复核依据',esc(r.residual),true);
 if(r.formal_expr)body+=fold('公式、事实绑定与所需证据',json([r.formal_expr,r.bind,r.evidence_requirements]));
 body+='<h4>五项确认卡</h4>'+table(['情形','输入','预期 / 实际','判断依据'],z.items.map(o=>[kinds[o.kind],esc(o.raw??'无输入'),esc(o.expected+' / '+o.decision.verdict),esc((o.review?'人工预期 '+o.review+' · ':'')+(o.why||o.decision.reason))]));
 body+=fold('反向复核 · 另一路的解读',esc(D.second[r.rule_id]||'未录入'))+fold('证据 · 变异、事实与判定原始记录',json(z))+'<p>确认摘要</p>'+mono(z.digest);
 show(r.rule_id+' · '+levels[r.tier],body)
}
const main='<section id="start"><div class="label">FORMSY　 /　 V5.5　 /　全量吸收</div><h1>'+title+'</h1><div class="sub">'+'按原始行号对齐规则，覆盖所有文件及配套材料。点击下方条目查看输入、条件和证据。'+'</div>'+nums([R.length,'条规则记录'],[formal,'条含公式'],[R.length-formal,'条语境判断'])+
note(statusLabel,awaiting.length?'待确认 '+awaiting.length+' 张卡。验证材料已保存。确认前不可作为正式发布包。 '+anchor('human','查看复核项'):other.length?'有 '+other.length+' 个阻塞项，详见复核清单。':'所列检查已通过。使用范围和未运行的外部环境见证据边界。',ready?'':'amber')+
'<div class="box">'+Object.entries(levels).map(([k,v])=>[k,v,R.filter(r=>r.tier===k).length]).filter(x=>x[2]).map(([k,v,n])=>'<a class="navrow" href="#units" data-level="'+k+'"><div><b>'+v+'</b><small>'+k+'</small></div><div class="result">'+n+' 条'+meter(n,0,R.length-n)+'</div><em>'+({L1_light:'按常量或名单判定',L1_lean:'检查硬条件与边界',L2_hybrid:'硬条件成立后继续查证',L3_context:'保留判断过程与正反例'})[k]+'</em><div class="arr">→</div></a>').join('')+'</div><div class="summarybar">'+anchor('units','逐条看原文')+anchor('testing','验证记录')+'</div></section>';
const body=part('units','原文如何变成可用规则',browser('按编号或原文查找',['编号与行号','内化后的判断','方法','详情'],R.map((r,i)=>row([r.rule_id,r.source.quote,r.scope,r.meaning,r.residual],levels[r.tier],[mono(r.rule_id)+'<br><small>L'+r.source.line_span.join('–')+'</small>',esc(r.meaning),esc(levels[r.tier])],()=>detail(r,i))),'方法','',8)+fold('配套材料与关联规则',json(D.support))+fold('完整原文 · 按行核对',Object.keys(T).filter(k=>k.startsWith('source/')).map(k=>raw(k,k)).join('')));
const mutations=C.flatMap(z=>z.mutations),cases=C.flatMap(z=>z.items);
const testing=part('testing','验证覆盖与限制',grid(metric('Lean 有限样例',String(S.lean_verified||0),'机器检查具体输入上的公式与预期。'),metric('变异检出',mutations.filter(x=>x.witness).length+' / '+mutations.length,'比较符切换、反转等已列变动。'),metric('五项卡片',String(cases.length),'含缺材料和作用域检查。语境转交不计作专家裁决。'))+
card('可追溯材料','<p>字段对照匹配 '+S.fact_matches+' 次。使用独立写明的预期值核对样例输入，不代表真实设计的字段可全部自动取得。</p><div class="buttons">'+exportJSON('规则',R)+exportJSON('确认卡',C)+'</div>'+fold('计量与状态',json(S))+Object.keys(T).filter(k=>!k.startsWith('source/')).map(k=>raw(k,k)).join('')));
const human=part('human','争议与人工复核',card('当前状态',note(statusLabel,'需人工确认 '+awaiting.length+' 项，其他阻塞 '+other.length+' 项。'+(ready?'':'只记录实际确认。'),ready?'':'amber')+other.map(x=>'<p>'+esc(x)+'</p>').join('')+fold('逐项摘要',pre(awaiting.join('\n')||'无待确认项'))));
const scope=part('scope','证据与边界',card('材料来源',esc(D.review.coverage_review||'待核查')+'<p>'+esc(D.review.no_native_tests||'')+'</p>'+fold('原始文件清单与摘要',json(D.manifest.files))+fold('依赖清单',json(D.review.dependencies)))+
note('如何看待“完整”','逐文件核对、全量规则记录、样例求值和自然语言理解分别检查。语境项不能自动判定。两路复核不等于独立证明。没有可靠模型回执时，Token 记为未知。'));
let sections=[main,body];
mount(sections.concat([testing,human,scope]));
document.querySelectorAll('[data-level]').forEach(a=>a.onclick=()=>{const z=document.querySelector('#units select');z.value=levels[a.dataset.level];z.dispatchEvent(new Event('change'))})
