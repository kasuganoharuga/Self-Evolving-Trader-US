# Self-Evolving Trader · US Desk

A Windows desktop workspace for researching US equities, testing AI decisions with paper money, and measuring results against the S&P 500. The interface supports **简体中文 · 繁體中文 · English · 日本語**.

[中文使用指南](usdesk/README.md) · [Source and attribution](NOTICE.md) · [AGPL-3.0](LICENSE)

**Start with paper trading.** Live execution is locked on a fresh install. The independent live tools can send real orders after explicit authorization. The market-data connection only reads quotes. No broker account, historical feed, API key or funded portfolio is included.

![Performance view using explicitly synthetic trades and prices](docs/performance-demo.png)

*Interface example with generated prices and trades. The chart does not present investment results.*

## What the desk does

| View | Purpose |
| --- | --- |
| Markets | Manage a watchlist, inspect regular-session charts, replay a historical entry and place local paper orders. |
| AI Paper | Compare candidates, control simulated capital and schedule scans. The paper strategy has its own ledger. |
| AI Learning | Review saved reports, evidence, case histories, outcomes and matched execution reports. The system retrieves prior examples for simulation. It does not train model weights. |
| Performance | Switch between AI paper and recorded AI live results. Inspect daily profit and loss, win rate, drawdown, cumulative return and the benchmark. |
| Settings | Select language, tray startup, three model roles, scan interval and separate trading limits. Interface language and startup apply immediately. Saving paper parameters pauses scheduled scans. |

## Run locally on Windows

Use 64-bit Windows with Python 3.12, the .NET Framework 4.x compiler and a WebView2 runtime. Run the following from the repository root in PowerShell. The desktop build obtains a pinned WebView2 SDK from NuGet.

```powershell
py -3.12 -m venv usdesk\local\venv
.\usdesk\local\venv\Scripts\python.exe -m pip install -r usdesk\requirements.txt
.\usdesk\desktop\Build.ps1 -Shortcut
.\start_us_trader.bat
```

The desktop shortcut opens the window. Minimize or close it to keep the desk in the notification area. The tray menu can quit the desktop service. Sign-in startup is opt-in, per Windows user and independent of broker sign-in. The local browser entry is available at `http://127.0.0.1:8778/` when the service is running.

### First use

1. A fresh checkout opens with no private watchlist. Use [IBKR Trader Workstation](https://www.interactivebrokers.com/en/trading/download-tws.php?p=stable) separately. For market data, keep socket access limited to localhost and the API read-only. Select the matching port under **IBKR Quotes**. Add the first symbol with the watchlist control. Availability and delay depend on data permissions.
2. For optional paid analysis, supply `US_DESK_CLAUDE_KEY` in the launch environment or put the absolute path of an external key file in `usdesk/local/claude-key-path.txt`. Keep the key outside the repository. Check model access and pricing with your provider before using scheduled calls. Saved AI reports and some broker, error and confirmation messages retain their original language.
3. Run a paper scan and inspect **AI Learning**. Orders, simulations and historical drills are distinct. A scheduled scan may incur charges and create simulated orders. The existing schedule resumes when the desk restarts.
4. Inspect **Performance** after a completed market session. Opening this view does not request a model decision, unlock live access or submit orders.

### How returns are measured

- The dashboard uses New York trading days and allows 20 minutes after the regular close. Profit includes changes in open position value. The daily return denominator is the assigned budget plus cumulative P/L through the previous close. Budget changes affect capital, not profit.
- Daily returns are compounded. The maximum drawdown is the largest decline from a running peak in the selected interval. A position counts once when fully closed, including partial executions. Only strictly profitable round trips count as wins.
- The preferred benchmark is the SPX price index. If any required close is missing, the whole interval uses [SPY](https://www.ssga.com/us/en/individual/etfs/state-street-spdr-sp-500-etf-trust-spy) as a labeled proxy when available. No index series are spliced. Missing position marks interrupt valuation. Before an AI fill the chart previews the benchmark alone.
- The latest 20 completed trades are compared with the preceding 20. Changes in market conditions, position size and decisions can affect these statistics. This comparison cannot establish that learning caused a change.
- All results are gross estimates. Taxes, commissions, model charges, distributions and corporate actions are excluded. Live statistics cover only locally received and matched AI fills, excluding manual and external activity. Reconcile against official broker statements.

## Tests

Unit tests use generated data. The UI check also needs Chrome and Playwright. Desktop checks use port 18778, an isolated service and a temporary startup shortcut.

```powershell
.\usdesk\local\venv\Scripts\python.exe -m pip install playwright
.\usdesk\local\venv\Scripts\python.exe -m unittest discover -s usdesk/tests
.\usdesk\local\venv\Scripts\python.exe -m usdesk.tests.ui_check
.\usdesk\desktop\Build.ps1 -Check
```

## Privacy and operations

Keep `usdesk/local/` private. It contains generated environments, price history, analysis, settings, review drafts and trading ledgers. Never publish a running installation folder. Do not expose the service to a network. The external trading tools require separate confirmation. Closing the desk or locking live sessions does not cancel orders already accepted by a broker.

See the [Chinese guide](usdesk/README.md) for the execution boundaries and operating details. Based on [Self-Evolving_Trader](https://github.com/wang3076/Self-Evolving_Trader), with selected indicator and learning modules. Charts use [TradingView Lightweight Charts™](https://www.tradingview.com/lightweight-charts/).
