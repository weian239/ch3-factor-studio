"""Monthly CH-3 analysis with OLS and Bartlett HAC intervals."""
from pathlib import Path
import io

import numpy as np
import pandas as pd
from statsmodels.regression.linear_model import OLS
from statsmodels.tools.tools import add_constant
from factor_store import load_factors

ROOT = Path(__file__).resolve().parent
FACTORS = ["MKT", "SMB", "VMG"]


def parse_csv(body):
    text = body.get("text", "")
    if not text.strip():
        raise ValueError("文件为空，请选择含日期和收益的 CSV。")
    try:
        frame = pd.read_csv(io.StringIO(text.lstrip("\ufeff")), dtype=str, sep=None, engine="python")
    except Exception as exc:
        raise ValueError("CSV 无法读取，请检查分隔符、引号和编码。") from exc
    frame.columns = frame.columns.str.strip()
    if frame.empty or len(frame.columns) < 2 or len(frame) > 200000:
        raise ValueError("需要至少两列和一行数据，最多支持20万行。")
    return frame


def preview(body):
    frame = parse_csv(body)
    return {"columns":frame.columns.tolist(),"rows":frame.head(5).fillna("").to_dict("records"),"count":len(frame)}


def convert_upload(body):
    frame = parse_csv(body)
    mapping = body.get("mapping", {})
    date_col, value_col = mapping.get("date"), mapping.get("value")
    if date_col not in frame or value_col not in frame:
        raise ValueError("请选择日期列和净值／收益列。")
    raw = frame[value_col].fillna("").str.strip().str.replace(",", "", regex=False)
    has_percent = raw.str.endswith("%")
    values = pd.to_numeric(raw.str.rstrip("%"),errors="coerce").astype(float)
    if body.get("unit") == "percent":
        values /= 100
    elif has_percent.any():
        values.loc[has_percent] /= 100
    dates = pd.to_datetime(frame[date_col], errors="coerce",format="mixed")
    if dates.isna().any() or values.isna().any() or not np.isfinite(values).all():
        raise ValueError("日期或数值中存在空值、无效值，请修正后导入。")
    id_col = mapping.get("strategy")
    ids = frame[id_col].fillna("").str.strip() if id_col in frame else pd.Series(body.get("name") or "上传策略", index=frame.index)
    if ids.eq("").any():
        raise ValueError("策略名称不能留空。")
    points = pd.DataFrame({"date":dates.dt.normalize(),"strategy":ids,"value":values})
    bench_col = mapping.get("benchmark")
    if bench_col in frame:
        braw = frame[bench_col].fillna("").str.strip().str.replace(",","",regex=False)
        bvalues = pd.to_numeric(braw.str.rstrip("%"),errors="coerce").astype(float)
        if body.get("unit") == "percent":
            bvalues /= 100
        else:
            bvalues.loc[braw.str.endswith("%")] /= 100
        if bvalues.isna().any() or not np.isfinite(bvalues).all():
            raise ValueError("基准列包含无效数值。")
        base = pd.DataFrame({"date":points.date,"strategy":"上传基准","value":bvalues})
        if base.groupby("date").value.nunique().gt(1).any():
            raise ValueError("同一天的基准数值不一致，请按统一基准整理。")
        points = pd.concat([points,base.drop_duplicates("date")],ignore_index=True)
    if points.duplicated(["date","strategy"]).any():
        raise ValueError("同一策略存在重复日期，请去重后导入。")
    kind, freq = body.get("kind","return"), body.get("frequency","monthly")
    if kind not in ("return","nav") or freq not in ("monthly","daily"):
        raise ValueError("不支持的数据类型或频率。")
    warnings, result = [], []
    for sid, group in points.groupby("strategy", sort=False):
        group = group.sort_values("date").copy()
        input_months = group.date.dt.to_period("M")
        if kind == "nav" and freq == "monthly" and len(pd.period_range(input_months.min(),input_months.max(),freq="M")) != len(group):
            raise ValueError("月频净值存在缺月，不能把跨多月涨跌当作单月收益。")
        if kind == "nav":
            if group.value.le(0).any():
                raise ValueError("净值必须大于零。")
            group["value"] = group.value.pct_change()
            group = group.iloc[1:]
            warnings.append(f"{sid} 首个净值点作为基期，从下一日期计算收益。")
        elif group.value.lt(-1).any():
            raise ValueError("单期收益不能小于−100%，请检查收益单位。")
        if group.empty:
            raise ValueError("净值数据至少需要两个日期。")
        group["month"] = group.date.dt.to_period("M")
        if freq == "monthly":
            if group.month.duplicated().any():
                raise ValueError("月频模式下同一策略每月只能有一行，可切换日频模式。")
            monthly = group.set_index("month").value
        else:
            monthly = group.groupby("month").value.agg(lambda a: np.prod(1+a)-1)
            warnings.append(f"{sid} 日频数据按已提供日期复利；请确认首月完整及期间没有遗漏交易日。")
            if body.get("exclude_last",True):
                # A calendar-month boundary is an explicit user confirmation.
                last_month = group.month.max()
                if group.date.max() < last_month.end_time.normalize():
                    monthly = monthly.drop(last_month)
                    warnings.append(f"{sid} 最后一个月 {last_month} 已排除。若已含该月最后交易日，可取消末月排除。")
        for month, value in monthly.items():
            result.append({"date":str(month),"strategy":str(sid),"return":float(value),"complete":True})
    if not result:
        raise ValueError("转换后无完整月份，请检查频率和末月排除设置。")
    return {"rows":result, "warnings":warnings, "strategies":list(dict.fromkeys(r["strategy"] for r in result))}


def fit(frame, mode, lags):
    fields = FACTORS if mode == "CH3" else ["MKT"]
    x = add_constant(frame[fields],has_constant="add")
    if len(frame) <= len(fields)+1 or np.linalg.matrix_rank(x) != len(fields)+1:
        raise ValueError("共同月份不足或因子不满秩，无法估计带截距的回归。")
    result = OLS(frame.Y, x).fit(cov_type="HAC",cov_kwds={
        "maxlags":min(lags,len(frame)-1),"kernel":"bartlett","use_correction":False},use_t=False)
    ci = result.conf_int()
    terms = []
    for field in ["const",*fields]:
        terms.append({"name":"alpha" if field=="const" else field,
            "estimate":float(result.params[field]), "low":float(ci.loc[field,0]),"high":float(ci.loc[field,1]),
            "p":float(result.pvalues[field]), "t":float(result.tvalues[field]),"se":float(result.bse[field])})
    return result,{"terms":terms,"adjusted_r2":float(result.rsquared_adj),"r2":float(result.rsquared),
                    "df_resid":int(result.df_resid),"condition":float(result.condition_number)}


def analyse(body):
    rows = body.get("rows",[])
    if not isinstance(rows,list) or len(rows)>100000 or not rows:
        raise ValueError("请先加载示例或导入收益。")
    table = pd.DataFrame(rows)
    if not {"date","strategy","return"} <= set(table):
        raise ValueError("收益数据需要日期、策略和收益三列。")
    table["date"] = pd.PeriodIndex(table.date,freq="M")
    table["return"] = pd.to_numeric(table["return"],errors="coerce")
    if table.duplicated(["date","strategy"]).any():
        raise ValueError("同一策略的月份重复。")
    if table["return"].isna().any() or not np.isfinite(table["return"]).all() or table["return"].lt(-1).any():
        raise ValueError("收益存在无效数值或小于−100%。")
    if "complete" in table:
        table = table[table.complete.eq(True)]
    series = table.pivot(index="date",columns="strategy",values="return").sort_index()
    factors, factor_metadata = load_factors()
    if body.get('dataset_id')=='synthetic-demo' and factor_metadata['kind']!='synthetic':
        raise ValueError('合成策略只能配合合成因子演示。请导入与你的真实因子对应的策略收益，或恢复合成演示。')
    factors["date"] = pd.PeriodIndex(factors.date,freq="M")
    factors = factors.set_index("date")
    sid = body.get("strategy")
    base = body.get("benchmark")
    mode = body.get("mode","strategy")
    if sid not in series:
        raise ValueError("请选择有效策略。")
    if mode not in ("strategy","active","difference"):
        raise ValueError("归因模式无效。")
    if base == sid or (mode != "strategy" and base not in series):
        raise ValueError("主动收益／策略差需要选择另一条有效基准。")
    try:
        lags=int(body.get("lags",3))
        window=int(body.get("window",36))
    except (ValueError,TypeError) as exc:
        raise ValueError("HAC阶数和滚动窗口需为整数。") from exc
    if lags not in (0,1,3,6) or window not in (12,36,60):
        raise ValueError("不支持的HAC阶数或滚动窗口。")
    primary = series[sid].dropna()
    selected = pd.DataFrame({"strategy_return":series[sid]})
    if base in series:
        selected["benchmark_return"] = series[base]
    else:
        selected["benchmark_return"] = np.nan
    if body.get("start"):
        selected=selected[selected.index>=pd.Period(body["start"],freq="M")]
    if body.get("end"):
        selected=selected[selected.index<=pd.Period(body["end"],freq="M")]
    requested=selected.index[selected.strategy_return.notna()]
    joined=selected.join(factors,how="inner").dropna(subset=["strategy_return",*FACTORS,"rf"])
    if mode!="strategy":
        joined=joined.dropna(subset=["benchmark_return"])
    if len(joined)<5:
        raise ValueError(f"仅有{len(joined)}个共同有效月份，CH-3至少需要5个月且因子满秩。")
    expected=pd.period_range(joined.index.min(),joined.index.max(),freq="M")
    if len(expected)!=len(joined):
        missing=expected.difference(joined.index).astype(str).tolist()
        raise ValueError("共同月份存在内部缺口："+ "、".join(missing[:8])+"。请补齐后回归，避免HAC把不相邻月份当作相邻。")
    joined["Y"]=joined.strategy_return-(joined.rf if mode=="strategy" else joined.benchmark_return)
    model,stats=fit(joined,"CH3",lags)
    _,capm=fit(joined,"CAPM",lags)
    monthly=[]
    for month,r in joined.iterrows():
        parts={f:float(model.params[f]*r[f]) for f in FACTORS}
        total=sum(parts.values())
        alpha=float(model.params["const"])
        monthly.append({"date":str(month),"strategy_return":float(r.strategy_return),
            "benchmark_return":float(r.benchmark_return) if pd.notna(r.benchmark_return) else None,
            "rf":float(r.rf),"actual":float(r.Y),**parts,"alpha":alpha,
            "residual":float(r.Y-total-alpha),"remaining":float(r.Y-total)})
    means={f:float(joined[f].mean()*model.params[f]) for f in FACTORS}
    rolling=[]
    for end in range(window,len(joined)+1):
        subset=joined.iloc[end-window:end]
        _,r=fit(subset,"CH3",lags)
        rolling.append({"date":str(subset.index[-1]),"start":str(subset.index[0]),
                        **{t["name"]:t["estimate"] for t in r["terms"]},
                        "adjusted_r2":r["adjusted_r2"]})
    warnings=[]
    if factor_metadata['kind']=='synthetic':
        warnings.append('当前为合成演示因子，结果不能解释为真实市场归因或投资业绩。')
    if len(joined)<36:
        warnings.append(f"共同样本只有{len(joined)}个月，残差自由度{stats['df_resid']}。短样本HAC区间和p值仅供探索。")
    if not rolling:
        warnings.append(f"{window}个月滚动窗口还需{max(0,window-len(joined))}个月历史。")
    excluded=requested.difference(joined.index).astype(str).tolist()
    if excluded:
        warnings.append("共同样本未纳入的月份："+ "、".join(excluded[:12])+("…" if len(excluded)>12 else ""))
    if abs(stats["condition"])>1000:
        warnings.append("因子矩阵条件数较高，系数可能不稳定。")
    comparison=[]
    # A comparison uses exactly the selected analysis's dates.
    compare_ids=body.get("compare_ids",series.columns.tolist())
    for name in compare_ids:
        if name not in series or name == base and mode!="strategy":
            continue
        y=series[name].reindex(joined.index)
        if y.isna().any():
            continue
        view=joined.copy()
        view["Y"]=y-(view.rf if mode=="strategy" else view.benchmark_return)
        _,s=fit(view,"CH3",lags)
        comparison.append({"strategy":name,"n":len(view),**{t["name"]:t["estimate"] for t in s["terms"]},
                           "alpha_p":s["terms"][0]["p"],"adjusted_r2":s["adjusted_r2"]})
    return {"strategy":sid,"benchmark":base,"mode":mode,"n":len(joined),
        "start":str(joined.index[0]),"end":str(joined.index[-1]),"factor_end":str(factors.index.max()),
        "source_start":str(primary.index.min()),"source_end":str(primary.index.max()),
        "lags":lags,"window":window,"excluded":excluded,"warnings":warnings,
        "stats":stats,"capm":capm,"mean":{"actual":float(joined.Y.mean()),
          "strategy":float(joined.strategy_return.mean()),"rf":float(joined.rf.mean()),
          "alpha":float(model.params["const"]),**means},
        "monthly":monthly,"rolling":rolling,"comparison":comparison,
        "fit_kind":"全样本事后归因","factor_source":factor_metadata['source'],"factor_metadata":factor_metadata}
