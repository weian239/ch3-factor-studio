"""User-owned factors, validated before activation; bundled data are synthetic."""
from datetime import datetime, timezone
import hashlib
import io
import json
import os
import threading

import numpy as np
import pandas as pd
from paths import RESOURCE_ROOT, workspace

LOCK=threading.RLock()
FIELDS=['MKT','SMB','VMG','rf']


def _active():
    selection=workspace()/'active_factors.json'
    if selection.exists():
        metadata=json.loads(selection.read_text(encoding='utf-8'))
        name=metadata.get('file','')
        if not isinstance(name,str) or '/' in name or '\\' in name or not name.startswith('factors_'):
            raise ValueError('本机因子配置无效，请恢复合成演示或重新导入。')
        return workspace()/name,metadata
    return RESOURCE_ROOT/'data/factors.csv',dict(kind='synthetic',name='合成演示因子 · 非真实市场',source='软件内置确定性模拟',unit='decimal')


def load_factors():
    with LOCK:
        path,metadata=_active()
        raw=path.read_bytes()
        frame=pd.read_csv(io.BytesIO(raw))
        info={k:v for k,v in metadata.items() if k!='file'}
        info.update(start=str(frame.date.iloc[0]),end=str(frame.date.iloc[-1]),months=len(frame),sha256=hashlib.sha256(raw).hexdigest())
        return frame,info


def factor_status():
    return load_factors()[1]


def import_factors(body):
    text=body.get('text','')
    if not isinstance(text,str) or not text.strip() or len(text)>10_000_000:
        raise ValueError('请提供10MB以内的因子CSV。')
    if body.get('unit','decimal') not in ('decimal','percent'):
        raise ValueError('因子收益单位无效。')
    frame=pd.read_csv(io.StringIO(text.lstrip('\ufeff')),dtype=str,sep=None,engine='python')
    mapping=body.get('mapping') or {f:f for f in ['date',*FIELDS]}
    if not isinstance(mapping,dict) or any(mapping.get(f) not in frame.columns for f in ['date',*FIELDS]):
        raise ValueError('请将日期、MKT、SMB、VMG、rf映射到不同的CSV列。')
    if len(set(mapping[f] for f in ['date',*FIELDS]))!=5:
        raise ValueError('五个字段必须对应不同列。')
    raw_dates=frame[mapping['date']].str.strip()
    parsed=pd.to_datetime(raw_dates.where(~raw_dates.str.fullmatch(r'\d{6}'),raw_dates.str.slice(0,4)+'-'+raw_dates.str.slice(4,6)),format='mixed',errors='coerce')
    if parsed.isna().any():
        raise ValueError('因子日期无效，请使用YYYY-MM或YYYYMM。')
    result=pd.DataFrame({'date':parsed.dt.to_period('M').astype(str)})
    for field in FIELDS:
        raw=frame[mapping[field]].fillna('').str.strip().str.replace(',','',regex=False)
        values=pd.to_numeric(raw.str.rstrip('%'),errors='coerce').astype(float)
        if body.get('unit')=='percent':
            values/=100
        else:
            values.loc[raw.str.endswith('%')]/=100
        if not np.isfinite(values).all():
            raise ValueError('因子收益存在空值或无效数值。')
        result[field]=values
    if result.date.duplicated().any() or not 5<=len(result)<=2000:
        raise ValueError('因子每月只能一行，至少5个月，最多2000个月。')
    result=result.sort_values('date')
    if len(pd.period_range(result.date.iloc[0],result.date.iloc[-1],freq='M'))!=len(result):
        raise ValueError('因子存在内部缺月，请补齐后导入。')
    name=str(body.get('name') or '用户导入因子').strip()[:160]
    if not name:
        name='用户导入因子'
    raw=result.to_csv(index=False,float_format='%.17g').encode('utf-8')
    digest=hashlib.sha256(raw).hexdigest()
    with LOCK:
        filename='factors_'+digest[:16]+'.csv'
        target=workspace()/filename
        if not target.exists():target.write_bytes(raw)
        metadata=dict(file=filename,kind='user',name=name,source='用户提供；软件不验证其是否为真实CH-3',unit='decimal',imported_at=datetime.now(timezone.utc).isoformat())
        temp=workspace()/'active_factors.tmp'
        temp.write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
        os.replace(temp,workspace()/'active_factors.json')
        return factor_status()


def restore_demo(body=None):
    # Remove only the pointer, retaining all user-imported factor CSVs.
    with LOCK:
        selection=workspace()/'active_factors.json'
        if selection.exists():selection.unlink()
        return factor_status()
