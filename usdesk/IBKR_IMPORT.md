# 用现有 IBKR 插件更新美股工作台

此接口只导入本人 IBKR 账户用于个人交易研究的美股常规时段行情。保留已有 OpenAI 连接，不新建或替换连接。不要提交订单、创建指令、申请额外权限或改动券商账户。运行中若模拟挂单满足条件，本地模拟账本会按新 K 线结算。

## 数据格式

以下路径均相对于项目根目录。新文件放在 usdesk/local/inbox/ 下，每个品种一个 SYMBOL.json，UTF-8 编码。不要直接覆盖主缓存。只处理这次要求更新的股票或 ETF。对已缓存品种，可复用 usdesk/local/SYMBOL.json 里核验过的 conid、symbol、name、venue。新增品种用 IBKR search_contracts 查找唯一精确匹配的美国上市 STK，核对国家、主交易所、股票代码和 underlying_contract_id。

所需字段如下。

| 字段 | 内容 |
|---|---|
| symbol | 大写代码，例如 AAPL |
| venue | 主交易所，例如 NASDAQ 或 ARCA |
| name | 合约说明 |
| conid | 美国 STK 的 underlying_contract_id，整数 |
| received | 真正读取这些行情时的 Unix 秒，不能用导入时刻代替旧快照时间 |
| bars.1d | get_price_history 的对象，security_type=STK，outside_rth=false，step=ONE_DAY，period=TWO_YEARS |
| bars.30m | get_price_history 的对象，security_type=STK，outside_rth=false，step=THIRTY_MINS，period=ONE_MONTH |

两个行情对象均含等长、由旧到新的 time、open、high、low、close、volume 数组，保留上游返回的 delayed 字段（如有）。时间使用带时区的 ISO 时间或 Unix 秒。不含账号、凭据、持仓、委托或用户身份。用工具将结构化原始结果直接序列化到本机，避免用文本重写数据。仅在需要时获取新行情。如某个请求失败，该品种继续保留旧记录。不要用模拟数据补空。

## 导入与核验

工作台运行时，在项目根目录执行以下 PowerShell 命令。

```powershell
# 在仓库根目录运行
.\usdesk\local\venv\Scripts\python.exe -m usdesk.import_ibkr
```

命令只调用 127.0.0.1:8778，验证合约、时间和 OHLCV 后更新自选列表并处理本地模拟挂单。成功后输入文件扩展名变为 .imported。检查每个品种的 /api/chart/SYMBOL/1d 及 /api/chart/SYMBOL/30m 所示 asof 和 K 线数量。页面可直接刷新。不要输出 /api/state 完整内容或本机防跨站请求令牌。

本机一次导入不会持续订阅券商行情。自动更新由独立的本机 TWS 只读行情连接提供。实盘使用 7496，个人 Paper 使用 7497，详见 [美股工作台说明](README.md)。
