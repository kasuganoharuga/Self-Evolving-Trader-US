"""Claude reads only local, non-price technical features. No broker or trading tools."""
import json
import os
from pathlib import Path
import re
import threading
import time
import httpx
from .market import LOCAL, Problem, save

MODEL = "claude-sonnet-4-6"
# Standard USD per million input/output tokens for the short prompts used here.
MODELS = {"claude-sonnet-5-6":("Sonnet 5.6",2,10),"claude-haiku-5-5":("Haiku 5.5",.1,.5),
          "claude-opus-5-6":("Opus 5.6",4,20),MODEL:("Sonnet 4.6",3,15)}
KEY_PATH = LOCAL / "claude-key-path.txt"
LOCK = threading.Lock()
SYSTEM = """你是美股技术研究助理。只分析给出的常规时段已收盘指标，用简体中文，具体、清晰。
无新闻、估值、价格、账户资料，不得虚构事件或价位。升降序列从旧到新。周期 30m/1h/4h/1d/1w。
只做无杠杆做多模拟研究，考虑跳空风险和多周期冲突。若提前收市，成交量已按交易分钟归一化，仍需说明特殊时段局限。给出什么会改变判断，避免承诺收益。
只输出一个 JSON 对象，必须含以下 4 个字符串字段：
view 只能取 看多、观望、谨慎 之一；
summary 为 55 至 105 汉字，结合至少两个指标解释核心判断和矛盾；
trigger 为 30 至 70 汉字，说明后续要等什么收盘信号再考虑模拟买入；
risk 为 30 至 70 汉字，说明证伪条件和风险。不得输出 Markdown 或任何交易指令。"""


def key():
    secret = os.getenv("US_DESK_CLAUDE_KEY", "").strip()
    if not secret:
        try:
            source = Path(KEY_PATH.read_text(encoding="utf-8-sig").strip())
            if not source.is_absolute():
                return None
            secret = source.read_text(encoding="utf-8-sig").strip()
        except (OSError, ValueError):
            return None
    return secret if re.fullmatch(r"sk-ant-[a-zA-Z0-9_-]{50,160}", secret) else None


def path_for(sym, tf, model=MODEL):
    if model not in MODELS:
        raise Problem("模型不在允许列表内。")
    tag="" if model==MODEL else "_"+model
    return LOCAL / f"note_{sym}_{tf}{tag}.json"


def read_note(sym, tf, a, model=MODEL):
    path = path_for(sym, tf, model)
    if path.is_file():
        note = json.loads(path.read_text(encoding="utf-8"))
        if note["asof"] == a["asof"] and note["signal"] == a["signal"] and note["model"] == model:
            return note
    return None


def parse_note(response):
    try:
        text = "".join(x["text"] for x in response["content"] if x["type"] == "text").strip()
        data = json.loads(text.removeprefix('''```json''').removesuffix('''```''').strip())
        if data["view"] not in ("看多","谨慎","观望"):
            raise ValueError()
        fields = ("view","summary","trigger","risk")
        if not all(isinstance(data[k], str) and 0 < len(data[k].strip()) <= 450 for k in fields):
            raise ValueError()
        return {k:data[k] for k in fields}
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Problem("Claude 返回的结构不完整，本次结果未采用。") from None


def discuss(sym, tf, analysis, model=MODEL):
    if not LOCK.acquire(blocking=False):
        raise Problem("另一项 Claude 分析正在进行，请稍后再试。")
    try:
        note = read_note(sym, tf, analysis, model)
        if note:
            return note
        secret = key()
        if not secret:
            raise Problem("找不到 Claude 密钥，请检查本机密钥文件。")
        with httpx.Client(timeout=60, trust_env=False, follow_redirects=False) as client:
            try:
                resp = client.post("https://api.anthropic.com/v1/messages",
                    headers={"x-api-key":secret, "anthropic-version":"2023-06-01"},
                    json={"model":model, "max_tokens":3200 if "-5-" in model else 800, "system":SYSTEM, "messages":[
                        {"role":"user", "content":json.dumps(analysis["signal"], ensure_ascii=False)}]})
            except httpx.HTTPError:
                raise Problem("Claude 网络连接失败，未自动重试。") from None
        if resp.status_code != 200:
            raise Problem(f"Claude 服务返回 {resp.status_code}，请检查可用额度、模型权限或网络。")
        obj = resp.json()
        usage = obj.get("usage", {})
        note = dict(**parse_note(obj), model=model, asof=analysis["asof"], created=int(time.time()),
                    signal=analysis["signal"], tokens=[usage.get("input_tokens"),usage.get("output_tokens")])
        path=path_for(sym,tf,model)
        if path.is_file():
            prev=json.loads(path.read_text(encoding="utf-8"))
            folder=LOCAL/"note_history"
            folder.mkdir(exist_ok=True)
            save(folder/(path.stem+"_"+str(int(prev["created"]))+".json"),prev)
        save(path,note)
        return note
    finally:
        LOCK.release()
