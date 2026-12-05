"""Safe native report/export helpers shared by GUI and tests."""
import csv
from html import escape
import io
import json


def csv_text(rows):
    if not rows:return ''
    fields=list(dict.fromkeys(k for r in rows for k in r))
    def safe(v):
        if isinstance(v,(int,float)) or v is None:return '' if v is None else v
        s=str(v)
        if s.startswith(('=','+','@')) or (s.startswith('-') and not s[1:2].isdigit()):s="'"+s
        return s
    buffer=io.StringIO(newline='');writer=csv.writer(buffer);writer.writerow(fields)
    for row in rows:writer.writerow([safe(row.get(k)) for k in fields])
    return '\ufeff'+buffer.getvalue()


def report_html(result,labels,dataset_note,analysis_input,ai_packet=None):
    e=lambda v:escape(str(v if v is not None else ''))
    table=lambda heads,rows:'<table><tr>'+''.join('<th>'+e(x)+'</th>' for x in heads)+'</tr>'+''.join('<tr>'+''.join('<td>'+e(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</table>'
    r=result;source=r['factor_metadata']
    terms=table(['系数','估计','标准误','95%下限','95%上限','p值'],[[t['name'],*[f"{t[k]:.9f}" for k in ('estimate','se','low','high','p')]] for t in r['stats']['terms']])
    monthly=table(['月份','实际分析收益','MKT贡献','SMB贡献','VMG贡献','Alpha','残差'],[[m['date'],*[f"{m[f]*100:.6f}%" for f in ('actual','MKT','SMB','VMG','alpha','residual')]] for m in r['monthly']])
    snapshot=dict(result=r,analysis_input=analysis_input,ai_analysis=ai_packet,dataset_note=dataset_note)
    return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>CH3归因报告</title><style>body{font:16px/1.8 sans-serif;max-width:1100px;margin:35px auto;padding:20px;color:#263c57}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:9px;border-bottom:1px solid #ddd;text-align:right}td:first-child,th:first-child{text-align:left}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}aside{background:#f1f4fa;padding:15px}</style><h1>CH3因子归因报告</h1><p>'+e(labels.get(r['strategy'],r['strategy']))+' · '+e(r['start'])+'至'+e(r['end'])+' · '+str(r['n'])+'个月 · '+e(r['mode'])+'</p><aside>'+e(dataset_note)+'<br>因子来源：'+e(source['name'])+'；'+e(source['source'])+'<br>SHA-256：'+e(source['sha256'])+'</aside><h2>回归系数</h2>'+terms+'<h2>逐月收益贡献</h2>'+monthly+'<p>OLS；Bartlett HAC；正态参考；默认未校正多重比较。归因不是因果证明，合成数据不代表真实业绩。跨月复利收益不能直接相加。</p><h2>完整计算快照</h2><p>含输入收益，请妥善保管；不含模型API密钥。</p><pre>'+e(json.dumps(snapshot,ensure_ascii=False,indent=2))+'</pre></html>'


def ai_report_html(packet):
    e=lambda s:escape(str(s if s is not None else ''))
    evidence=packet['evidence'];model=packet.get('report');kind='模型评审' if model else '本机证据诊断 · 非大模型'
    refs=lambda ids:'<p style="color:#5973aa">'+''.join('<a href="#fact-'+e(i)+'">查看依据：'+e(i)+'</a>&nbsp; ' for i in ids)+'</p>'
    parts=['<h2>'+kind+'</h2><h3>'+e(evidence['strategy'])+'</h3><p>目标：'+e(evidence['goal'])+' · 证据快照 '+e(packet['evidence_hash'][:12])+'</p>']
    if model:parts+=['<p><b>'+e(model['summary'])+'</b></p><p>模型：'+e(packet['model'])+'；引用及结构已校验，语义仍需复核。</p>']
    for title,notes in [('程序核验与限制',evidence['observations']),('模型解读',model['observations'] if model else [])]:
        if not notes:continue
        parts.append('<h3>'+title+'</h3>')
        for n in notes:parts.append('<h4>'+e(n['title'])+'</h4><p>'+e(n['text'])+'</p>'+refs(n['evidence_ids']))
    ex=model['next_experiment'] if model else evidence['next_experiment']
    parts.append('<h3>下一轮实验卡 · 尚未执行</h3>')
    for k,title in [('question','问题'),('change','改动或验证安排'),('hold_fixed','保持不变'),('acceptance','验收方法'),('fail_if','失败条件')]:parts.append('<p><b>'+title+'：</b>'+e(ex[k])+'</p>')
    parts.append(refs(ex['evidence_ids']))
    parts.append('<h3>判断边界</h3><ul>'+''.join('<li>'+e(x)+'</li>' for x in evidence['limitations']+(model['limitations'] if model else []))+'</ul><h3>计算依据</h3>')
    for f in evidence['facts']:
        parts.append('<h4><a name="fact-'+e(f['id'])+'"></a>'+e(f['title'])+'</h4><p>'+e(f['detail'])+'</p><pre>'+e(json.dumps(f['value'],ensure_ascii=False,indent=2))+'</pre>')
    return '<html><head><style>body{font-family:"Microsoft YaHei UI";font-size:15px;color:#34465e}h2,h3{color:#263c60}h4{margin-bottom:5px}p{line-height:1.7}pre{font-size:12px;background:#f3f5f9}a{color:#496bb6}</style></head><body>'+''.join(parts)+'</body></html>'
