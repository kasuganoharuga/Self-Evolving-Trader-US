"""An explicitly requested, read-only retrospective. No executable model output."""
from collections import Counter
import hashlib
import json
import math
import time

import httpx
from pydantic import BaseModel, ConfigDict, Field
from . import research
from .market import Problem


class Report(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True,str_strip_whitespace=True)
    evidence: str=Field(min_length=1,max_length=800)
    weakness: str=Field(min_length=1,max_length=800)
    experiment: str=Field(min_length=1,max_length=800)


def stats(cards):
    scores=[c["result"] for c in cards]
    return dict(样本=len(scores),正收益=sum(s>0 for s in scores),
                平均R=round(sum(scores)/len(scores),3) if scores else None,
                退出原因=dict(Counter(c["outcome"] for c in cards)))


def inputs(d):
    cards=d.get("cards",[])+d.get("archive",[])
    groups={}
    for c in cards:
        groups.setdefault(c["source"]+" / "+c["cycle"],[]).append(c)
    settings=d["settings"]
    decisions=Counter(p["action"] for h in d["history"] for p in h["picks"])
    trades=[t for t in d["book"]["trades"] if t["side"]=="sell"]
    return dict(不同来源及行情类型={k:stats(v) for k,v in sorted(groups.items())},
                模拟分析轮数=len(d["history"]),模拟信号=dict(decisions),
                模拟已平仓=len(trades),模拟盈利笔数=sum(t["pnl"]>0 for t in trades),
                已实现盈亏占当前模拟本金百分比=round(d["book"]["realized"]/settings["cap"],3),
                当前参数={k:settings[k] for k in ("interval","stopATR","reward","singlePct","riskPct","maxPositions","matchPct","learning")})


def review(d):
    model=d["settings"]["reviewModel"]
    if model not in research.MODELS or not (d["history"] or d.get("cards")):
        raise Problem("还没有可复盘的本地练习或模拟记录。")
    data=json.dumps(inputs(d),ensure_ascii=False,sort_keys=True)
    key=hashlib.sha256((model+data).encode()).hexdigest()
    cached=d.get("review")
    if cached and cached.get("key")==key:
        return cached,False
    secret=research.key()
    if not secret:
        raise Problem("Claude 密钥不可用。")
    system=("只复盘模拟策略，用中文。历史练习是每交易日固定时刻假设限买的单独样本，"
            "与真实的模拟选股记录分开。R为相对于初始风险的盈亏。避免幸存偏差和小样本外推。"
            "evidence 解释可验证证据，weakness 分析失效风险，experiment 设计一次单变量样本外模拟比较。"
            "每段不超过180字。不可下单、承诺收益或建议开启实盘。")
    fmt={"type":"json_schema","schema":{"type":"object","additionalProperties":False,
         "required":list(Report.model_fields),"properties":{f:{"type":"string"} for f in Report.model_fields}}}
    payload=dict(model=model,system=system,max_tokens=4096,messages=[{"role":"user","content":data}],
                 output_config={"format":fmt})
    if "-5-" in model:
        payload["output_config"]["effort"]="medium"
    try:
        with httpx.Client(timeout=110,trust_env=False,follow_redirects=False) as client:
            reply=client.post("https://api.anthropic.com/v1/messages",json=payload,
                              headers={"x-api-key":secret,"anthropic-version":"2023-06-01"})
        if reply.status_code!=200:
            raise Problem(f"Claude 复盘请求失败（{reply.status_code}），未重试。")
        obj=reply.json()
        if obj["stop_reason"]!="end_turn":
            raise ValueError()
        parsed=Report.model_validate_json("".join(b["text"] for b in obj["content"] if b["type"]=="text"))
        tokens=[int(obj["usage"][k]) for k in ("input_tokens","output_tokens")]
        cost=sum(a*b for a,b in zip(tokens,research.MODELS[model][1:]))/1000000
        if min(tokens)<0 or not math.isfinite(cost):
            raise ValueError()
        return dict(**parsed.model_dump(),tokens=tokens,usd=cost,key=key,model=model,at=int(time.time())),True
    except (httpx.HTTPError,KeyError,TypeError,ValueError,AttributeError):
        raise Problem("复盘未完成，未采用结果或重试。") from None
