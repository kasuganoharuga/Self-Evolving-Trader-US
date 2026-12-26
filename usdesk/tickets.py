"""Single stock tickets. The web app can prepare, but cannot transmit, an order."""
import csv
import io
import json
import re
import secrets
import time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from . import market
from .ibkr import VENUES

FOLDER = market.LOCAL/"review"
TTL = 300


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mode: Literal["PAPER","LIVE"]
    action: Literal["BUY","SELL"]
    symbol: str = Field(pattern=r"^[A-Z]{1,6}([.][A-Z])?$")
    qty: int = Field(ge=1, le=1000000)
    price: str = Field(pattern=r"^[0-9]{1,7}([.][0-9]{1,2})?$")

    @field_validator("price")
    @classmethod
    def price_string(cls, v):
        d=Decimal(v)
        if d<=0:
            raise ValueError("限价必须大于零。")
        return f"{d:.2f}"

    @property
    def value(self):
        return Decimal(self.price)*self.qty


class Ticket(Draft):
    ref: str = Field(pattern=r"^[0-9A-F]{12}$")
    venue: str
    conid: int = Field(gt=0)
    created: int

    def current(self):
        return 0 <= time.time()-self.created < TTL

    def description(self):
        return f"{self.mode} {self.action} {self.symbol} {self.qty} @ {self.price} USD / DAY / RTH / {self.ref}"


def build(req,doc):
    if doc["symbol"]!=req.symbol or doc["venue"] not in VENUES:
        raise market.Problem("合约或上市地不匹配。")
    return Ticket(**req.model_dump(),conid=doc["conid"],venue=doc["venue"],
                  ref=secrets.token_hex(6).upper(),created=int(time.time()))


def prepare(req,doc):
    if req.mode!="PAPER":
        raise market.Problem("实盘接口仅读行情。实盘草稿只能导出 CSV 并由你在 TWS 手动复核。")
    ticket=build(req,doc)
    FOLDER.mkdir(exist_ok=True)
    with (FOLDER/(ticket.ref+".json")).open("x",encoding="utf-8") as f:
        f.write(ticket.model_dump_json())
    return dict(ref=ticket.ref,expires=ticket.created+TTL,description=ticket.description(),
                amount=str(ticket.value))


def read(ref):
    if not re.fullmatch(r"[0-9A-F]{12}",ref):
        raise market.Problem("复核码格式错误。")
    try:
        item=Ticket.model_validate_json((FOLDER/(ref+".json")).read_text(encoding="utf-8"))
    except (ValueError,OSError):
        raise market.Problem("未找到有效草稿。") from None
    if item.ref!=ref or not item.current() or (FOLDER/(ref+".used")).exists():
        raise market.Problem("草稿已被使用或已过期。请先在 TWS 核对委托状态。")
    return item


def consume(ticket):
    # Exclusive claim before any transmission. Keep a used marker even on timeout.
    if read(ticket.ref)!=ticket:
        raise market.Problem("订单参数发生变化，已停止。")
    try:
        with (FOLDER/(ticket.ref+".used")).open("x",encoding="ascii") as f:
            f.write(str(int(time.time())))
    except FileExistsError:
        raise market.Problem("订单已复核，禁止重复发送。") from None


def basket(req,doc):
    item=build(req,doc)
    dest="SMART/"+item.venue
    buf=io.StringIO(newline="")
    out=csv.writer(buf)
    out.writerow(["Action","Quantity","Symbol","SecType","Exchange","Currency","TimeInForce",
                  "OrderType","LmtPrice","OutsideRth","BasketTag"])
    out.writerow([item.action,item.qty,item.symbol.replace("."," "),"STK",dest,"USD","DAY",
                  "LMT",item.price,"FALSE",item.mode+item.ref])
    return {"csv":buf.getvalue(),"name":f"{item.mode}-{item.symbol}-{item.ref}.csv"}
