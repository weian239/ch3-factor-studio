"use strict";
const $ = id => document.getElementById(id);
const state = {demo:null,dataset:null,rows:[],labels:{},benchmarks:{},result:null,uploadText:"",scenario:[0,-5,0],sortKey:"date",sortDir:-1};
const colors = {MKT:"#5571dd",SMB:"#2c9c8a",VMG:"#aa77c6",remaining:"#aeb8c8",alpha:"#d2a153"};
const names = {MKT:"市场",SMB:"规模",VMG:"价值",alpha:"Alpha",remaining:"因子后剩余"};
const esc = s => String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (n,d=3) => Number.isFinite(n)?n.toFixed(d):"—";
const pct = (n,d=2,signed=false) => Number.isFinite(n)?(signed&&n>0?"+":"")+(n*100).toFixed(d)+"%":"—";
const pp = n => (n>0?"+":"")+(n*100).toFixed(3);
const label = id => state.labels[id]||id;
async function request(path,body){
 const response = await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
 const result = await response.json();
 if(!response.ok) throw Error(result.error||"请求未完成");
 return result;
}
function options(id,items,value){
 $(id).innerHTML=items.map(([v,t])=>'<option value="'+esc(v)+'">'+esc(t)+'</option>').join("");
 if(items.some(x=>x[0]===value))$(id).value=value;
}
function useDataset(id){
 state.dataset=state.demo.datasets.find(d=>d.id===id);
 if(!state.dataset)return;
 state.rows=state.dataset.rows;
 const all=[...new Set(state.rows.map(r=>r.strategy))];
 const preferred=state.dataset.primary||all.filter(s=>s!=="上传基准");
 options("strategy",preferred.map(s=>[s,label(s)]));
 if(state.dataset.defaults?.strategy)$("strategy").value=state.dataset.defaults.strategy;
 options("benchmark",[["","不设基准"],...all.map(s=>[s,label(s)])]);
 const current=$("strategy").value;
 if(all.includes(state.benchmarks[current]))$("benchmark").value=state.benchmarks[current];
 const dates=state.rows.map(r=>r.date).sort();
 $("start").value=dates[0];$("end").value=dates.at(-1);
 $("dataset-pill").textContent=id.startsWith("upload")?"自有收益":"研究示例";
 $("sample-note").textContent=state.dataset.note||"";
 $("mode").value=state.dataset.defaults?.mode||"strategy";
 if(state.dataset.defaults?.benchmark)$("benchmark").value=state.dataset.defaults.benchmark;
 experimentPanel();
 run();
}
function experimentPanel(){
 const e=state.dataset.experiment;
 $("experiment-panel").classList.toggle("hidden",!e);
 if(!e)return;
 $("experiment-rule").textContent=e.rule;
 const enhanced=e.performance.some(p=>Number.isFinite(p.sharpe));
 const headers=['版本','扣费后区间收益',...(enhanced?['年化收益','月频超额Sharpe']:[]),'最大回撤幅度','累计双边换手率','累计费用（元）'];
 const makeTable=(head,rows)=>'<div class="table-wrap"><table><thead><tr>'+head.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 const sections=(e.scopes||[{id:'full',label:'全回测'},{id:'factor_common',label:'因子共同期'}]).map(s=>{const p=e.performance.find(p=>p.scope===s.id);return [s.id,s.label+'：'+p.start+' 至 '+p.end];});
 let content='<div class="warning">'+esc(e.finding)+'</div><p class="helper" style="padding:0 20px">'+esc(e.note)+' 以下回测指标固定展示各自区间，不随上方归因日期、模式或HAC设置变化。</p>';
 content+=sections.map(([scope,title])=>'<p style="padding:0 20px;font-weight:600">'+esc(title)+'</p>'+makeTable(headers,e.performance.filter(p=>p.scope===scope).map(p=>[label(p.strategy),fmt(p.net_ytd_pct,6)+'%',...(enhanced?[fmt(p.cagr_pct,6)+'%',fmt(p.sharpe,4)]:[]),fmt(p.mdd_pct,6)+'%',fmt(p.two_way_traded_pct,3)+'%',fmt(p.fees_cny,2)]))).join('');
 if(e.annual?.length)content+='<p style="padding:0 20px;font-weight:600">逐年收益（以实际覆盖月份为准）</p>'+makeTable(['年份','实际月份','版本','扣费后区间收益'],[...e.annual].sort((a,b)=>a.year.localeCompare(b.year)||a.strategy.localeCompare(b.strategy)).map(p=>[p.year,p.start+'至'+p.end,label(p.strategy),fmt(p.net_return_pct,6)+'%']));
 if(e.additional_review?.length)content+='<p style="padding:0 20px;font-weight:600">附加历史检查</p><p class="helper" style="padding:0 20px">不完整月份不能当作完整月；历史检查不代表实盘验证。</p>'+makeTable(['版本','实际日期','交易日','扣费后区间收益'],e.additional_review.map(p=>[label(p.strategy),p.start+'至'+p.end,p.days,fmt(p.net_return_pct,6)+'%']));
 if(e.candidate_development?.length)content+='<details style="padding:20px"><summary>查看所有候选的开发期结果</summary>'+makeTable(['版本','累计净收益','最大回撤幅度','Sharpe','Calmar'],e.candidate_development.map(p=>[label(p.strategy),fmt(p.net_ytd_pct,6)+'%',fmt(p.mdd_pct,6)+'%',fmt(p.sharpe,4),fmt(p.calmar,4)]))+'</details>';
 $("experiment-tables").innerHTML=content;
}
async function run(){
 const button=$("run");
 if(button.disabled){state.rerun=true;window.invalidateAI?.();return;}
 state.rerun=false;
 button.disabled=true;window.invalidateAI?.();$("run-state").textContent="计算中…";
 $("metrics").style.opacity="0.45";
 $("error").classList.add("hidden");
 try{
  const analysisInput={rows:state.rows,dataset_id:state.dataset.id,strategy:$("strategy").value,benchmark:$("benchmark").value||null,
   mode:$("mode").value,start:$("start").value,end:$("end").value,lags:Number($("lags").value),window:Number($("window").value),
   compare_ids:state.dataset.primary};
  const result=await request("/api/analyse",analysisInput);
  if(state.rerun)return;
  state.analysisInput=structuredClone(analysisInput);state.result=result;render(result);
  $("run-state").textContent="已完成 · "+new Date().toLocaleTimeString("zh-CN",{hour:"2-digit",minute:"2-digit"});
 }catch(e){state.result=null;$("metrics").innerHTML="";document.querySelectorAll(".tab-section").forEach(s=>s.style.visibility="hidden");$("sample-info").textContent="分析未完成";$("warnings").innerHTML="";$("error").textContent=e.message;$("error").classList.remove("hidden");$("run-state").textContent="请检查分析设置";}
 finally{button.disabled=false;$("metrics").style.opacity="1";if(state.rerun)run();}
}
function metrics(r){
 const alpha=r.stats.terms[0];
 const cards=[
  ["共同有效月份",r.n+'<em>个月</em>',r.start+" — "+r.end],
  ["月度 Alpha",pct(alpha.estimate,3,true),'95% CI '+pct(alpha.low,3)+" 至 "+pct(alpha.high,3)],
  ["调整后 R²",pct(r.stats.adjusted_r2,1),"同月 CAPM "+pct(r.capm.adjusted_r2,1)],
  ["Alpha p 值",Number.isFinite(alpha.p)?(alpha.p<.0001?"< 0.0001":fmt(alpha.p,4)):"—","HAC("+r.lags+") · 正态参考 · 未校正多重比较"]
 ];
 $("metrics").innerHTML=cards.map(([title,value,note])=>'<div class="metric"><div class="metric-label">'+title+'</div><div class="metric-value">'+value+'</div><div class="metric-note">'+esc(note)+'</div></div>').join("");
}
function betaChart(r){
 const terms=r.stats.terms.slice(1);
 let min=Math.min(-.25,...terms.map(t=>t.low)),max=Math.max(.5,...terms.map(t=>t.high));
 const padding=(max-min)*.12;min-=padding;max+=padding;
 const position=x=>100*(x-min)/(max-min);
 $("beta-chart").innerHTML=terms.map(t=>'<div class="beta-row"><div class="beta-label"><b>'+names[t.name]+' '+t.name+'</b><small>['+fmt(t.low,2)+', '+fmt(t.high,2)+']</small></div><div class="beta-track" title="95%区间 '+fmt(t.low)+' 至 '+fmt(t.high)+'"><div class="zero-line" style="left:'+position(0)+'%"></div><div class="ci-line" style="left:'+position(t.low)+'%;width:'+(position(t.high)-position(t.low))+'%;color:'+colors[t.name]+';background:'+colors[t.name]+'"></div><div class="estimate-dot" style="left:'+position(t.estimate)+'%;background:'+colors[t.name]+';color:'+colors[t.name]+'"></div></div><div class="beta-num">'+fmt(t.estimate)+'</div></div>').join("")+'<div class="beta-axis"><span>'+fmt(min,1)+'</span><span>β = 0</span><span>'+fmt(max,1)+'</span></div>';
}
function meanChart(r){
 const values=[["MKT",r.mean.MKT],["SMB",r.mean.SMB],["VMG",r.mean.VMG],["alpha",r.mean.alpha]];
 const limit=Math.max(...values.map(x=>Math.abs(x[1])),.00001)*1.1;
 $("mean-chart").innerHTML=values.map(([key,value])=>'<div class="mean-row"><span>'+names[key]+'<small> '+(key==="alpha"?"":"· "+key)+'</small></span><div class="mean-bar"><span style="position:absolute;left:50%;height:18px;top:-2px;border-left:1px solid #c8d1e0"></span><div class="mean-fill" style="left:'+(value<0?50-Math.abs(value)/limit*50:50)+'%;width:'+Math.abs(value)/limit*50+'%;background:'+colors[key]+'"></div></div><span class="mean-value">'+pp(value)+'</span></div>').join("")+'<div class="mean-row mean-total"><span>实际平均收益</span><span></span><span class="mean-value">'+pp(r.mean.actual)+'</span></div>';
 $("contribution-desc").textContent=r.mode==="strategy"?"三项风格与 alpha 相加，对账平均超额收益":"三项风格与 alpha 相加，对账平均收益差";
}
function canvasPlot(container,data,kind){
 const div=$(container);div.innerHTML='<canvas aria-label="'+(kind==="monthly"?"逐月收益贡献图":"滚动因子暴露图")+'" role="img"></canvas>';
 const canvas=div.firstChild,box=div.getBoundingClientRect(),width=Math.max(box.width,300),height=Math.max(box.height,200),dpr=window.devicePixelRatio||1;
 canvas.width=width*dpr;canvas.height=height*dpr;
 const ctx=canvas.getContext("2d");ctx.scale(dpr,dpr);
 const left=55,right=15,top=15,bottom=32,plotW=width-left-right,plotH=height-top-bottom;
 const fields=kind==="monthly"?["MKT","SMB","VMG","remaining"]:["MKT","SMB","VMG"];
 let all=[];
 if(kind==="monthly"){data.forEach(r=>{all.push(fields.reduce((a,k)=>a+Math.max(0,r[k]),0),fields.reduce((a,k)=>a+Math.min(0,r[k]),0),r.actual);});}
 else data.forEach(r=>fields.forEach(k=>all.push(r[k])));
 let low=Math.min(0,...all),high=Math.max(.01,...all),span=(high-low)||1;
 low-=span*.08;high+=span*.08;
 const y=v=>top+(high-v)/(high-low)*plotH;
 ctx.font='11px "Segoe UI","Microsoft YaHei"';ctx.textAlign="right";
 for(let i=0;i<5;i++){let value=low+(high-low)*i/4;ctx.strokeStyle="#edf0f6";ctx.beginPath();ctx.moveTo(left,y(value));ctx.lineTo(width-right,y(value));ctx.stroke();ctx.fillStyle="#91a0b5";ctx.fillText(kind==="monthly"?(value*100).toFixed(1)+"%":value.toFixed(2),left-9,y(value)+4);}
 const step=plotW/Math.max(data.length,1);
 if(kind==="monthly"){
  data.forEach((r,i)=>{let pos=0,neg=0;fields.forEach(k=>{let v=r[k],start=v>=0?pos:neg,end=start+v;ctx.fillStyle=colors[k];ctx.fillRect(left+i*step+step*.18,Math.min(y(start),y(end)),Math.max(1,step*.64),Math.abs(y(end)-y(start)));if(v>=0)pos=end;else neg=end;});});
  ctx.strokeStyle="#263956";ctx.lineWidth=1.6;ctx.beginPath();data.forEach((r,i)=>{const x=left+(i+.5)*step;i?ctx.lineTo(x,y(r.actual)):ctx.moveTo(x,y(r.actual));});ctx.stroke();
 }else{
  fields.forEach(k=>{ctx.strokeStyle=colors[k];ctx.lineWidth=1.7;ctx.beginPath();data.forEach((r,i)=>{let x=left+(i+.5)*step;i?ctx.lineTo(x,y(r[k])):ctx.moveTo(x,y(r[k]));});ctx.stroke();if(data.length===1){ctx.fillStyle=colors[k];ctx.beginPath();ctx.arc(left+.5*step,y(data[0][k]),3.5,0,Math.PI*2);ctx.fill();}});
 }
 ctx.textAlign="center";ctx.fillStyle="#91a0b5";
 const every=Math.max(1,Math.ceil(data.length/Math.max(3,Math.floor(plotW/75))));
 data.forEach((r,i)=>{if(i%every===0||i===data.length-1)ctx.fillText(r.date,left+(i+.5)*step,height-9);});
}
function monthlyTable(r){
 const columns=[["date","月份"],["actual",r.mode==="strategy"?"实际超额收益":"实际收益差"],["MKT","市场贡献"],["SMB","规模贡献"],["VMG","价值贡献"],["alpha","Alpha"],["residual","残差"],["remaining","因子后剩余"]];
 const rows=[...r.monthly].sort((a,b)=>state.sortDir*(a[state.sortKey]>b[state.sortKey]?1:a[state.sortKey]<b[state.sortKey]?-1:0));
 $("monthly-table").innerHTML='<thead><tr>'+columns.map(([k,t])=>'<th><button class="sort-button" data-sort="'+k+'">'+t+(k===state.sortKey?(state.sortDir===1?" ↑":" ↓"):"")+'</button></th>').join("")+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+columns.map(([k])=>'<td>'+(k==="date"?row[k]:pct(row[k],3,true))+'</td>').join("")+'</tr>').join("")+'</tbody>';
 $("monthly-table").querySelectorAll("[data-sort]").forEach(b=>b.onclick=()=>{state.sortDir=b.dataset.sort===state.sortKey?-state.sortDir:-1;state.sortKey=b.dataset.sort;monthlyTable(r);});
}
function compare(r){
 $("compare-note").textContent=r.start+" 至 "+r.end+" · "+r.n+"个共同月份 · "+(r.mode==="strategy"?"各策略减 rf":"所有策略减同一个对照 "+label(r.benchmark));
 $("compare-table").innerHTML='<thead><tr><th>策略</th><th>市场 β</th><th>规模 β</th><th>价值 β</th><th>月度 Alpha</th><th>Alpha p</th><th>调整后 R²</th></tr></thead><tbody>'+r.comparison.map(t=>'<tr style="'+(t.strategy===r.strategy?'background:#f1f5ff':'')+'"><td>'+esc(label(t.strategy))+'</td><td>'+fmt(t.MKT)+'</td><td>'+fmt(t.SMB)+'</td><td>'+fmt(t.VMG)+'</td><td>'+pct(t.alpha,3,true)+'</td><td>'+(t.alpha_p<.0001?"< 0.0001":fmt(t.alpha_p,4))+'</td><td>'+pct(t.adjusted_r2,1)+'</td></tr>').join("")+'</tbody>';
}
function rolling(r){
 if(!r.rolling.length){
  $("rolling-content").innerHTML='<div class="empty-state"><span class="empty-icon">⌁</span><h3>当前历史不足 '+r.window+' 个月</h3><p>现有 '+r.n+' 个月，还需要 '+(r.window-r.n)+' 个月。请选择较短窗口，或导入更长的策略收益历史。</p></div>';
 }else{
  $("rolling-content").innerHTML='<div class="rolling-legend"><span>● MKT 市场</span><span>● SMB 规模</span><span>● VMG 价值</span><span>'+r.rolling.length+' 个窗口</span></div><div id="rolling-plot" class="plot" style="height:320px"></div><div class="table-toolbar"><span>每个点表示截至该月的窗口估计</span><button class="text-btn" id="download-rolling">下载滚动回归 CSV</button></div>';
  if(r.rolling.length===1){const note=document.createElement("p");note.className="helper";note.style.padding="0 22px";note.textContent=r.n+"个月样本对应一个"+r.window+"个月窗口，因此图中为三个系数点。可选择较短窗口探索变化；更长窗口仍需更多历史。";$("rolling-content").appendChild(note);}
  if($("rolling").classList.contains("active"))canvasPlot("rolling-plot",r.rolling,"rolling");
  $("download-rolling").onclick=()=>download("CH3_滚动暴露.csv",csv(r.rolling));
 }
}
function stress(r){
 const terms=r.stats.terms.slice(1);
 const parts=terms.map((t,i)=>({name:t.name,value:t.estimate*state.scenario[i]/100}));
 const total=parts.reduce((a,x)=>a+x.value,0);
 $("stress-total").textContent=pct(total,2,true);
 $("stress-total").className=total<0?"negative":"positive";
 $("stress-subtitle").textContent=(r.mode==="strategy"?"策略自身":"相对 "+label(r.benchmark))+" · 固定 "+r.start+"—"+r.end+" 估计的 beta";
 $("stress-breakdown").innerHTML=parts.map((t,i)=>'<div class="breakdown-row"><span>'+names[t.name]+' '+t.name+' · β '+fmt(terms[i].estimate)+' × '+state.scenario[i].toFixed(1)+'%</span><b>'+pp(t.value)+' 个百分点</b></div>').join("");
}
function insight(r){
 const t=r.stats.terms, beta=Object.fromEntries(t.map(x=>[x.name,x]));
 const size=(r.mode==="strategy"?"":"相对更")+(beta.SMB.estimate>0?"偏小盘": "偏大盘");
 const ci=beta.SMB.low<=0&&beta.SMB.high>=0?"，规模区间跨零":"";
 const value=beta.VMG.estimate>0?"与高 E/P 价值风格正向相关":"与高 E/P 价值风格反向相关";
 const alpha=beta.alpha.low<=0&&beta.alpha.high>=0?"alpha 区间跨零，本期证据不足以确认平均剩余收益偏离零。":"alpha 区间未跨零，需结合样本长度和多次比较判断。";
 $("insight").textContent=label(r.strategy)+(r.mode==="strategy"?"":" 相对 "+label(r.benchmark))+" 的规模系数为 "+fmt(beta.SMB.estimate)+"，"+size+ci+"；"+value+"。"+alpha+" "+(r.n<36?"当前样本较短，估计需随历史增加持续复核。":"以上为历史收益敏感度，未代表未来固定暴露。");
}
function render(r){
 document.querySelectorAll(".tab-section").forEach(s=>s.style.visibility="visible");
 document.querySelector(".formula-chip").innerHTML=(r.mode==="strategy"?'R − R<sub>f</sub>':r.mode==="active"?'R<sub>P</sub> − R<sub>B</sub>':'R<sub>new</sub> − R<sub>old</sub>')+' = α + β<sub>M</sub>MKT + β<sub>S</sub>SMB + β<sub>V</sub>VMG + ε';
 $("sample-info").textContent=r.start+" — "+r.end+" · "+r.n+" 个共同月份 · 残差自由度 "+r.stats.df_resid;
 $("warnings").innerHTML=r.warnings.map(w=>'<div class="warning"><strong>数据提示</strong> · '+esc(w)+'</div>').join("");
 $("factor-date").textContent=(r.factor_metadata?.kind==='synthetic'?'合成演示因子':'用户导入因子')+"截至 "+r.factor_end+" · HAC("+r.lags+")";
 metrics(r);betaChart(r);meanChart(r);monthlyTable(r);compare(r);rolling(r);stress(r);insight(r);
 window.aiAnalysisReady?.();
 if($("overview").classList.contains("active"))canvasPlot("monthly-chart",r.monthly,"monthly");
}
function setTab(tab){
 document.querySelectorAll(".nav-item").forEach(b=>b.classList.toggle("active",b.dataset.tab===tab));
 document.querySelectorAll(".tab-section").forEach(s=>s.classList.toggle("active",s.id===tab));
 const titles={overview:["看清收益背后的风格","把市场、规模与价值暴露，放在同一套可核验的分析框架里。"],
 compare:["让策略在同一标准下比较","在共同月份和相同因子下，检查暴露差异与剩余收益。"],
 rolling:["追踪风格暴露的变化","观察市场、规模和价值敏感度，何时增强、何时减弱。"],
 stress:["给风格逆风一个量级","设定市场情景，查看历史暴露对应的收益影响。"],
 ai:["让判断有依据，让改进可验证","结合风格暴露、收益风险和研究目标，评审一项改动。"]};
 $("page-title").textContent=titles[tab][0];$("page-desc").textContent=titles[tab][1];
 if(state.result){if(tab==="overview")canvasPlot("monthly-chart",state.result.monthly,"monthly");if(tab==="rolling"&&state.result.rolling.length)canvasPlot("rolling-plot",state.result.rolling,"rolling");}
}
function csv(rows){
 if(!rows.length)return "";
 const columns=[...new Set(rows.flatMap(x=>Object.keys(x)))];
 const cell=x=>{let s=String(x??"");if(/^[=+@]/.test(s)||/^-[^\d.]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
 return "\ufeff"+[columns.map(cell).join(","),...rows.map(r=>columns.map(c=>cell(r[c])).join(","))].join("\r\n");
}
function download(name,content,type="text/csv;charset=utf-8"){
 const url=URL.createObjectURL(new Blob([content],{type}));const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function exportExposure(){
 const r=state.result;if(!r)return;
 download("CH3_回归系数.csv",csv(r.stats.terms.map(t=>({...t,strategy:label(r.strategy),benchmark:label(r.benchmark),mode:r.mode,
 n:r.n,start:r.start,end:r.end,hac_lags:r.lags,adjusted_r2:r.stats.adjusted_r2}))));
}
function exportAll(){
 const r=state.result;if(!r)return;
 const snapshot={...r,strategy_label:label(r.strategy),
 benchmark_label:label(r.benchmark),dataset_note:state.dataset.note,experiment:state.dataset.experiment||null,
 input_rows:state.rows,ai_analysis:state.aiAnalysis||null,method:"OLS with intercept; Bartlett HAC; normal intervals; retrospective attribution"};
 const table=(headers,rows)=>'<table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
 const terms=table(['系数','估计值','95%下限','95%上限','HAC p'],r.stats.terms.map(t=>[t.name,fmt(t.estimate,9),fmt(t.low,9),fmt(t.high,9),fmt(t.p,9)]));
 const monthly=table(['月份','实际收益','MKT贡献','SMB贡献','VMG贡献','Alpha','残差'],r.monthly.map(m=>[m.date,...['actual','MKT','SMB','VMG','alpha','residual'].map(f=>pct(m[f],6))]));
 const html='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CH-3 归因报告</title><style>body{font:15px/1.8 "Segoe UI","Microsoft YaHei",sans-serif;color:#203049;max-width:1100px;margin:40px auto;padding:0 25px}h1,h2{color:#334e90}table{width:100%;border-collapse:collapse;font-size:12px;font-variant-numeric:tabular-nums;margin:24px 0}th,td{border-bottom:1px solid #dce2ee;padding:9px;text-align:right}th:first-child,td:first-child{text-align:left}pre{white-space:pre-wrap;word-break:break-all;font-size:11px}aside{padding:15px;background:#f3f5fa}@media print{body{margin:0;padding:0}details{display:none}thead{display:table-header-group}tr{break-inside:avoid}}</style><h1>CH-3 因子归因报告</h1><p>'+esc(label(r.strategy))+' · '+esc(r.mode==='strategy'?'策略收益减无风险利率':'策略收益减 '+label(r.benchmark))+'</p><p>'+r.start+' 至 '+r.end+' · '+r.n+'个月 · HAC('+r.lags+') · 调整后 R² '+pct(r.stats.adjusted_r2,2)+' · 同样本 CAPM '+pct(r.capm.adjusted_r2,2)+'</p><aside>'+esc(state.dataset.note)+'<br>'+r.warnings.map(esc).join('<br>')+'</aside><h2>风格暴露与 Alpha</h2><p>Alpha系数使用小数月收益，乘100转成百分比。区间和p值采用正态参考，未校正多重比较。</p>'+terms+'<h2>逐月收益归因</h2><p>实际超额/主动收益 = MKT贡献 + SMB贡献 + VMG贡献 + Alpha + 残差。百分比保留六位小数；跨月复利不能直接相加。</p>'+monthly+'<h2>方法与来源</h2><p>带截距OLS，Bartlett HAC，不做小样本修正。事后归因，VMG为E/P价值因子。因子快照截至 '+r.factor_end+'，当前来源：'+esc(r.factor_metadata?.name||r.factor_source)+'。滚动结果、对照结果和完整输入记录附于下方。</p><details><summary>查看完整计算快照（JSON，含输入收益）</summary><pre>'+esc(JSON.stringify(snapshot,null,2))+'</pre></details></html>';
 download("CH3_归因报告_"+r.start+"_"+r.end+".html",html,"text/html;charset=utf-8");
}
function uploadError(e){$("upload-error").textContent=e.message;$("upload-error").classList.remove("hidden");}
async function readFile(){
 const file=$("file").files[0];if(!file)return;
 $("upload-error").classList.add("hidden");$("mapping").classList.add("hidden");
 try{
  if(file.size>10_000_000)throw Error("文件超过10MB，请缩减文件。");
  const bytes=await file.arrayBuffer();let text=new TextDecoder("utf-8").decode(bytes);
  if(text.includes("\ufffd"))text=new TextDecoder("gb18030").decode(bytes);
  state.uploadText=text;
  const result=await request("/api/preview",{text});
  const fields=result.columns.map(c=>[c,c]);
  for(const id of ["map-date","map-value"])options(id,fields);
  for(const id of ["map-strategy","map-benchmark"])options(id,[["","无"],...fields]);
  const find=rx=>result.columns.find(x=>rx.test(x));
  $("map-date").value=find(/date|month|日期|月份/i)||result.columns[0];
  $("map-value").value=find(/net_return|return|收益|净值|nav/i)||result.columns[1];
  $("map-strategy").value=find(/^strategy$|strategy_id|策略/i)||"";
  $("map-benchmark").value=find(/^benchmark_return$|基准收益/i)||"";
  $("upload-name").value=file.name.replace(/\.csv$/i,"");
  $("preview-table").innerHTML='<thead><tr>'+result.columns.map(c=>'<th>'+esc(c)+'</th>').join("")+'</tr></thead><tbody>'+result.rows.map(r=>'<tr>'+result.columns.map(c=>'<td>'+esc(r[c])+'</td>').join("")+'</tr>').join("")+'</tbody>';
  $("preview-count").textContent="共 "+result.count+" 行 · 以上展示前5行";
  $("mapping").classList.remove("hidden");
 }catch(e){uploadError(e);}
}
async function importData(){
 const button=$("import-confirm");button.disabled=true;$("upload-error").classList.add("hidden");
 try{
  const result=await request("/api/import",{text:state.uploadText,
   mapping:{date:$("map-date").value,value:$("map-value").value,strategy:$("map-strategy").value,benchmark:$("map-benchmark").value},
   kind:$("kind").value,frequency:$("frequency").value,unit:$("unit").value,name:$("upload-name").value,exclude_last:$("exclude-last").checked});
  const id="upload-"+Date.now();
  const primary=result.strategies.filter(x=>x!=="上传基准");
  state.demo.datasets.push({id,name:$("upload-name").value+" · 已导入",note:"用户上传收益 · 费用口径由上传者确认 · "+result.warnings.join(" "),primary,rows:result.rows});
  result.strategies.forEach(x=>{state.labels[x]=x;if(result.strategies.includes("上传基准"))state.benchmarks[x]="上传基准";});
  options("dataset",state.demo.datasets.map(d=>[d.id,d.name]),id);$("import-dialog").close();useDataset(id);
 }catch(e){uploadError(e);}
 finally{button.disabled=false;}
}
async function initialize(){
 document.querySelectorAll("[data-tab]").forEach(b=>b.onclick=()=>setTab(b.dataset.tab));
 document.querySelectorAll("[data-close]").forEach(b=>b.onclick=()=>$(b.dataset.close).close());
 $("upload-open").onclick=()=>$("import-dialog").showModal();
 for(const id of ["method-open","method-bottom"])$(id).onclick=()=>$("method-dialog").showModal();
 $("file").onchange=readFile;$("import-confirm").onclick=importData;
 $("run").onclick=run;$("dataset").onchange=()=>useDataset($("dataset").value);
 $("strategy").onchange=()=>{const b=state.benchmarks[$("strategy").value];if(b)$("benchmark").value=b;else if($("benchmark").value===$("strategy").value){$("benchmark").value="";$("mode").value="strategy";}run();};
 for(const id of ["mode","benchmark","lags","window"])$(id).onchange=run;
 $("export-all").onclick=exportAll;$("download-exposure").onclick=exportExposure;
 $("download-monthly").onclick=()=>state.result&&download("CH3_月度贡献.csv",csv(state.result.monthly));
 $("difference-mode").onclick=()=>{$("mode").value="difference";run();};
 $("template").onclick=()=>download("策略月收益模板.csv","\ufeffdate,strategy,return,benchmark_return\r\n2025-01,策略A,0.01,0.005\r\n2025-02,策略A,-0.02,-0.01\r\n2025-03,策略A,0.03,0.02\r\n2025-04,策略A,0.015,0.01\r\n2025-05,策略A,-0.005,0.002\r\n2025-06,策略A,0.02,0.01\r\n");
 $("sliders").innerHTML=["MKT","SMB","VMG"].map((f,i)=>'<div class="slider-row"><div class="slider-title"><b>'+names[f]+' '+f+'</b><label><input type="number" min="-20" max="20" step="0.5" value="'+state.scenario[i]+'" data-scenario-number="'+i+'" aria-label="'+names[f]+'假设涨跌百分比"></label></div><input type="range" min="-20" max="20" step="0.5" value="'+state.scenario[i]+'" data-scenario="'+i+'" aria-label="'+names[f]+'情景滑块"><div class="slider-ticks"><span>−20%</span><span>0%</span><span>+20%</span></div></div>').join("");
 function updateScenario(i,value){state.scenario[i]=Math.max(-20,Math.min(20,Number(value)||0));document.querySelector('[data-scenario="'+i+'"]').value=state.scenario[i];document.querySelector('[data-scenario-number="'+i+'"]').value=state.scenario[i];if(state.result)stress(state.result);}
 document.querySelectorAll("[data-scenario]").forEach(s=>s.oninput=()=>updateScenario(Number(s.dataset.scenario),s.value));
 document.querySelectorAll("[data-scenario-number]").forEach(s=>s.oninput=()=>updateScenario(Number(s.dataset.scenarioNumber),s.value));
 $("stress-reset").onclick=()=>[0,-5,0].forEach((x,i)=>updateScenario(i,x));
 let resizeTimer;window.addEventListener("resize",()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(state.result){const tab=document.querySelector(".tab-section.active").id;setTab(tab);}},120);});
 try{
  const response=await fetch("/api/demo");if(!response.ok)throw Error("示例数据未加载，请检查本地服务。");
  state.demo=await response.json();state.labels={...state.demo.labels};state.benchmarks={...state.demo.benchmarks};
  const requested=new URLSearchParams(location.search).get("dataset");
  const initial=state.demo.datasets.some(d=>d.id===requested)?requested:state.demo.datasets[0].id;
  options("dataset",state.demo.datasets.map(d=>[d.id,d.name]),initial);useDataset(initial);
  const view=new URLSearchParams(location.search).get('view');
  if(['overview','compare','rolling','stress','ai'].includes(view))setTab(view);
 }catch(e){$("error").textContent=e.message;$("error").classList.remove("hidden");$("run-state").textContent="服务未就绪";}
}
initialize();
