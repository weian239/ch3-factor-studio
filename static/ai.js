"use strict";
// AI prose and user text are always escaped; evidence numbers come from Python.
let aiRevision=0, aiBusy=false, aiStatus=null;
const aiSection=document.createElement('section');
aiSection.id='ai';aiSection.className='tab-section';
aiSection.innerHTML=`
<article class="panel ai-intro"><div><span class="ai-badge">证据先行</span><h2>诊断结果，评审改动，设计下一轮实验</h2><p>本机程序负责计算；大模型负责解释。暴露高不等于策略差，判断要结合目标、置信区间、实际贡献和选择过程。</p></div><button class="btn" id="ai-settings">模型设置</button></article>
<article class="panel ai-controls">
 <div class="ai-form-grid"><label>本轮研究目标<select id="ai-goal"><option value="balanced">收益与风险兼顾</option><option value="return">提高扣费后收益</option><option value="drawdown">降低回撤</option><option value="enhancement">控制相对基准偏离</option></select></label><div id="ai-model-state" role="status">正在读取模型状态…</div></div>
 <label>本次规则改动（可选）<textarea id="ai-rule" maxlength="1600" placeholder="例如：老持仓仍在前75名时保留，其余条件不变。未提供时，AI不会猜测策略的实现。"></textarea></label>
 <label>希望重点回答的问题（可选）<textarea id="ai-question" maxlength="1200" placeholder="例如：新增收益是否主要来自增加小盘暴露？"></textarea></label>
 <details class="ai-thresholds"><summary>调整暴露提醒线</summary><p>比较β的绝对值，仅为研究提醒，不是公认风险界限。自身归因默认市场1.2、规模与价值1.0；主动与差值归因默认各0.3。区间跨零时单独提示不确定性。</p><div class="ai-threshold-grid">${['MKT','SMB','VMG'].map(f=>`<label>${names[f]} |β| 参考线<input type="number" id="ai-threshold-${f}" min="0.05" max="10" step="0.05" value="0.3"></label>`).join('')}</div></details>
 <div class="ai-actions"><button class="btn" id="ai-evidence-run">生成本机证据诊断</button><button class="btn primary" id="ai-review-run">请AI评审</button><button class="text-btn" id="ai-download" disabled>下载本次分析</button></div>
 <label class="checkbox ai-consent"><input type="checkbox" id="ai-consent">允许将当前分析摘要、规则说明和问题发送至所选模型接口</label>
 <p class="helper" id="ai-destination">不会发送原始CSV、逐股行情或API密钥到模型正文。分析摘要仍可能包含你的策略信息。</p>
 <p class="helper" id="ai-run-state" role="status" aria-live="polite">先运行归因，再生成本机证据诊断或请求模型评审。</p>
</article>
<div id="ai-error" class="error hidden" role="alert"></div>
<div id="ai-results"><div class="panel empty-state"><span class="empty-icon">✧</span><h3>把当前归因变成可核验的判断</h3><p>本机证据诊断不联网。配置DeepSeek后，可进一步获得模型解读与实验建议。</p></div></div>`;
document.querySelector('footer').before(aiSection);
const aiDialog=document.createElement('dialog');aiDialog.id='ai-config-dialog';
aiDialog.innerHTML=`<div class="dialog-header"><div><h2>模型连接设置</h2><p>默认DeepSeek官方接口。密钥仅保存在本机服务内存，不写入文件或浏览器存储；重启服务后需重新填写。</p></div><button class="close-btn" id="ai-config-close" aria-label="关闭模型设置">×</button></div>
<form id="ai-config-form"><div class="mapping-grid"><label>接口类型<select id="ai-provider"><option value="deepseek">DeepSeek官方API</option><option value="compatible">其他Chat Completions兼容接口</option><option value="local">本地模型兼容接口</option></select></label><label>模型名称<input id="ai-model" value="deepseek-flash" required maxlength="160" autocomplete="off"></label></div>
<label class="ai-config-field">接口基础地址<input id="ai-base-url" value="https://api.deepseek.com" type="url" required autocomplete="off"></label>
<label class="ai-config-field">API密钥<input id="ai-api-key" type="password" autocomplete="off" spellcheck="false" placeholder="仅在本机页面填写；已有密钥时留空保持" maxlength="2048"></label>
<label class="checkbox"><input id="ai-json-mode" type="checkbox" checked>请求JSON输出（DeepSeek支持）</label><p class="helper">仅支持Chat Completions接口，基础地址不要加/chat/completions。HTTP仅允许本机回环地址。保存不会调用模型；生成评审可能产生接口费用。</p>
<div id="ai-config-error" class="error hidden" role="alert"></div><div class="ai-actions"><button class="btn primary" type="submit">保存连接</button><button class="btn" type="button" id="ai-config-clear">清除内存密钥</button></div></form>`;
document.body.append(aiDialog);

function aiButtons(){
 const ready=!!state.result&&!$('run').disabled;
 $('ai-evidence-run').disabled=aiBusy||!ready;$('ai-review-run').disabled=aiBusy||!ready;
 $('ai-download').disabled=!state.aiAnalysis;
}
window.invalidateAI=()=>{aiRevision++;state.aiAnalysis=null;$('ai-results').innerHTML='<div class="panel empty-state"><h3>分析条件已变化</h3><p>请基于当前归因重新生成诊断，旧结果不会用于新条件。</p></div>';$('ai-error').classList.add('hidden');$('ai-run-state').textContent='等待当前归因完成后重新生成诊断。';aiButtons();};
let aiLastMode='';
window.aiAnalysisReady=()=>{
 if(aiLastMode!==state.result.mode){const defaults=state.result.mode==='strategy'?[1.2,1,1]:[.3,.3,.3];['MKT','SMB','VMG'].forEach((f,i)=>$('ai-threshold-'+f).value=defaults[i]);aiLastMode=state.result.mode;}
 $('ai-run-state').textContent=`当前归因：${label(state.result.strategy)} · ${state.result.start}至${state.result.end} · ${state.result.n}个月。`;
 // render() runs before the regression button is enabled.
 queueMicrotask(()=>{for(const id of ['ai-evidence-run','ai-review-run'])$(id).disabled=aiBusy;});
};
for(const id of ['ai-goal','ai-rule','ai-question','ai-threshold-MKT','ai-threshold-SMB','ai-threshold-VMG'])$(id).addEventListener('change',()=>{window.invalidateAI();if(state.result)window.aiAnalysisReady();});

function aiBody(){
 if(!state.result||!state.analysisInput||$('run').disabled)throw Error('请先完成当前归因。');
 return {analysis:state.analysisInput,dataset_id:state.dataset.id,goal:$('ai-goal').value,
  rule:$('ai-rule').value,question:$('ai-question').value,
  thresholds:Object.fromEntries(['MKT','SMB','VMG'].map(f=>[f,Number($('ai-threshold-'+f).value)])),consent:$('ai-consent').checked};
}
function aiRefs(ids){return '<div class="ai-refs">'+ids.map(id=>`<a href="#ai-fact-${esc(id)}" data-ai-ref="${esc(id)}">查看依据 · ${esc(id)}</a>`).join('')+'</div>';}
function aiObservation(n){const kind={fact:'计算事实',interpretation:'解释判断',hypothesis:'待验证假设'}[n.kind]||'解释判断';return `<article class="ai-note"><span class="ai-kind">${kind}</span><h3>${esc(n.title)}</h3><p>${esc(n.text)}</p>${aiRefs(n.evidence_ids)}</article>`;}
function aiExperiment(ex,title){return `<article class="panel ai-experiment"><h2>${esc(title)}</h2><dl>${[['question','要验证的问题'],['change','唯一改动或验证安排'],['hold_fixed','保持不变'],['acceptance','验收方法'],['fail_if','失败条件']].map(([k,label])=>`<dt>${label}</dt><dd>${esc(ex[k])}</dd>`).join('')}</dl>${aiRefs(ex.evidence_ids)}</article>`;}
function renderAI(packet){
 state.aiAnalysis=packet;
 const e=packet.evidence, model=packet.engine==='language_model', report=packet.report;
 const exposure=e.exposures.map(x=>`<article class="ai-exposure ${x.above_reference?'above-reference':''}"><span>${names[x.factor]} ${x.factor}</span><strong>${fmt(x.beta,3)}</strong><p>95%区间 [${fmt(x.low,3)}, ${fmt(x.high,3)}]</p><b>${x.above_reference?'超过当前参考线':'未超过当前参考线'}${x.excludes_zero?'':' · 区间跨零'}</b><p>单因子假设 ${pct(x.scenario_factor_return,0,true)}，估计影响 ${pct(x.scenario_contribution,3,true)}</p><small>固定β的情景贡献，不是总收益预测</small>${aiRefs(x.evidence_ids)}</article>`).join('');
 const facts=e.facts.map(f=>`<details id="ai-fact-${esc(f.id)}" class="ai-fact"><summary>${esc(f.title)} <span>${esc(f.id)}</span></summary><p>${esc(f.detail)}</p><pre>${esc(JSON.stringify(f.value,null,2))}</pre><small>单位：${esc(f.unit)}</small></details>`).join('');
 $('ai-results').innerHTML=`<article class="panel ai-report-head"><span class="ai-badge">${model?'大模型评审':'本机证据诊断 · 非大模型'}</span><h2>${esc(e.strategy)}${e.mode==='strategy'?'':' 相对 '+esc(e.benchmark)}</h2><p>研究目标：${esc(e.goal)} · 证据快照 ${packet.evidence_hash.slice(0,12)}</p>${model?`<p>${esc(report.summary)}</p><p class="helper">模型：${esc(packet.model)} · ${esc(packet.validation)}</p>`:'<p>以下结论由明确的本机规则生成。配置模型后，点击“请AI评审”获得模型解读。</p>'}</article>
 <div class="ai-exposure-grid">${exposure}</div>
 <article class="panel ai-notes"><h2>程序核验与必须保留的限制</h2>${e.observations.map(aiObservation).join('')}</article>
 ${model?'<article class="panel ai-notes"><h2>模型解读 · 请结合证据复核</h2>'+report.observations.map(aiObservation).join('')+'</article>':''}
 ${aiExperiment(model?report.next_experiment:e.next_experiment,model?'AI建议的下一轮实验 · 尚未执行':'本机实验卡草案 · 尚未执行')}
 <article class="panel ai-limits"><h2>目前不能据此判断的事项</h2><ul>${[...e.limitations,...(report?.limitations||[])].map(x=>'<li>'+esc(x)+'</li>').join('')}</ul></article>
 <article class="panel ai-evidence"><h2>查看计算依据</h2><p class="helper">点击上方依据链接会展开对应证据。数值来自本机回归及匹配的研究记录，模型正文不新增数字。</p>${facts}</article>`;
 $('ai-results').querySelectorAll('[data-ai-ref]').forEach(a=>a.onclick=()=>{const f=$('ai-fact-'+a.dataset.aiRef);if(f)f.open=true;});
 aiButtons();
}
async function refreshAIStatus(){
 try{const r=await fetch('/api/ai/status');if(!r.ok)throw Error('模型状态未加载');aiStatus=await r.json();
 $('ai-model-state').textContent=aiStatus.configured?'连接已配置 · '+aiStatus.model+'（尚不代表调用成功）':'DeepSeek尚未配置密钥 · 本机诊断可用';
 $('ai-destination').textContent='模型目的地：'+aiStatus.base_url+'。发送当前统计摘要、策略名称、规则和问题，不发送原始CSV或逐股行情。';
 }catch(e){$('ai-model-state').textContent=e.message;}
}
async function runAI(model){
 if(aiBusy)return;
 $('ai-error').classList.add('hidden');
 try{
  const body=aiBody();
  if(model&&!aiStatus?.configured){await openAISettings();return;}
  if(model&&!body.consent)throw Error('请先勾选将当前摘要发送到所选模型接口。');
  aiBusy=true;aiButtons();const revision=aiRevision;
  $('ai-run-state').textContent='正在本机重新核验当前输入与回归…';
  const local=await request('/api/ai/evidence',body);
  if(revision!==aiRevision)return;
  renderAI(local);
  if(model){
   $('ai-run-state').textContent='证据诊断已就绪，正在等待模型评审（最长约一分钟）…';
   const result=await request('/api/ai/review',body);
   if(revision!==aiRevision)return;
   if(result.evidence_hash!==local.evidence_hash)throw Error('分析依据已变化，请重新生成评审。');
   renderAI(result);
  }
  $('ai-run-state').textContent=model?'模型评审完成；证据引用已校验，解释仍需复核。':'本机证据诊断完成，未调用大模型。';
 }catch(e){$('ai-error').textContent=e.message;$('ai-error').classList.remove('hidden');$('ai-run-state').textContent='本次请求未完成，已有本机诊断仍可查看。';}
 finally{aiBusy=false;aiButtons();}
}
async function openAISettings(){
 await refreshAIStatus();
 if(aiStatus){$('ai-provider').value=aiStatus.provider;$('ai-base-url').value=aiStatus.base_url;$('ai-model').value=aiStatus.model;$('ai-json-mode').checked=aiStatus.json_mode;}
 $('ai-api-key').value='';$('ai-config-error').classList.add('hidden');aiDialog.showModal();
}
$('ai-settings').onclick=openAISettings;$('ai-config-close').onclick=()=>{aiDialog.close();$('ai-api-key').value='';};
aiDialog.addEventListener('close',()=>$('ai-api-key').value='');
$('ai-provider').onchange=()=>{const p=$('ai-provider').value;if(p==='deepseek'){$('ai-base-url').value='https://api.deepseek.com';$('ai-model').value='deepseek-flash';$('ai-json-mode').checked=true;}else if(p==='local'){$('ai-base-url').value='http://127.0.0.1:11434/v1';$('ai-model').value='';}$('ai-api-key').value='';};
$('ai-config-form').onsubmit=async event=>{
 event.preventDefault();const button=event.submitter;button.disabled=true;
 try{await request('/api/ai/config',{provider:$('ai-provider').value,base_url:$('ai-base-url').value,model:$('ai-model').value,api_key:$('ai-api-key').value,json_mode:$('ai-json-mode').checked});
  $('ai-api-key').value='';aiDialog.close();$('ai-consent').checked=false;await refreshAIStatus();
 }catch(e){$('ai-config-error').textContent=e.message;$('ai-config-error').classList.remove('hidden');}
 finally{button.disabled=false;}
};
$('ai-config-clear').onclick=async()=>{await request('/api/ai/config',{clear:true});$('ai-api-key').value='';$('ai-consent').checked=false;await refreshAIStatus();};
$('ai-evidence-run').onclick=()=>runAI(false);$('ai-review-run').onclick=()=>runAI(true);
$('ai-download').onclick=()=>state.aiAnalysis&&download('CH3_AI分析_'+state.result.start+'_'+state.result.end+'.json',JSON.stringify(state.aiAnalysis,null,2),'application/json;charset=utf-8');
refreshAIStatus();aiButtons();if(state.result)window.aiAnalysisReady();
