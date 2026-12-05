"""Generate synthetic factors and strategies. No market data or historical backtest."""
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]


def main():
    rng=np.random.default_rng(20261205)
    dates=pd.period_range('2020-11','2026-10',freq='M').astype(str)
    n=len(dates)
    factors=pd.DataFrame(dict(date=dates,MKT=rng.normal(.005,.045,n),SMB=rng.normal(.002,.028,n),VMG=rng.normal(.003,.022,n),rf=np.full(n,.0015)))
    base=factors.rf+1.0*factors.MKT+.45*factors.SMB+.40*factors.VMG+rng.normal(0,.012,n)
    strategies={'demo_original':base,'demo_variant':base+.0006+rng.normal(0,.003,n),
                'demo_small':factors.rf+.8*factors.MKT+1.6*factors.SMB-.1*factors.VMG+rng.normal(0,.012,n),
                'demo_benchmark':factors.rf+factors.MKT}
    rows=[dict(date=str(date),strategy=sid,**{'return':float(value)},complete=True) for sid,values in strategies.items() for date,value in zip(dates,values)]
    demo=dict(labels={'demo_original':'合成策略A · 原版','demo_variant':'合成策略A · 改动版','demo_small':'合成策略B · 高小盘暴露','demo_benchmark':'合成市场基准'},
              benchmarks={'demo_original':'demo_benchmark','demo_variant':'demo_original','demo_small':'demo_benchmark'},
              datasets=[dict(id='synthetic-demo',name='合成演示 · 72个月 · 非真实回测',note='全部收益和因子由固定随机种子生成，仅用于学习操作；未模拟实际交易成本或成交条件。',
                            primary=['demo_original','demo_variant','demo_small'],rows=rows,
                            defaults=dict(strategy='demo_variant',benchmark='demo_original',mode='difference'))])
    (ROOT/'data').mkdir(exist_ok=True)
    factors.to_csv(ROOT/'data/factors.csv',index=False,float_format='%.17g')
    (ROOT/'data/demo.json').write_text(json.dumps(demo,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    examples=[dict(date=str(date),strategy=demo['labels'][sid],**{'return':float(value)},benchmark_return=float(strategies['demo_benchmark'].iloc[i]))
              for sid in ('demo_original','demo_variant') for i,(date,value) in enumerate(zip(dates,strategies[sid]))]
    pd.DataFrame(examples).to_csv(ROOT/'data/strategy_example.csv',index=False,float_format='%.17g')
    manifest={'kind':'synthetic','seed':20261205,'generator':'scripts/generate_demo.py',
              'notice':'No commercial prices, private research results, or third-party factor datasets are redistributed.',
              'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'data').glob('*') if p.name!='manifest.json'}}
    (ROOT/'data/manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':main()
