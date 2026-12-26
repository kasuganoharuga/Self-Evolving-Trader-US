# Source and license notices

US Desk is a modified U.S. equity edition of [wang3076/Self-Evolving_Trader](https://github.com/wang3076/Self-Evolving_Trader). This edition is distributed under the [GNU Affero General Public License version 3](LICENSE). No affiliation with, or endorsement by, the upstream authors or data providers is implied.

Changes in this distribution on 2026-12-26 include the U.S. calendar and IBKR adapter, paper ledger, separate trading review programs, decision journal, performance analytics, desktop shell and interface translations. The `sim` folder retains selected upstream modules. The legacy market loaders, unrelated settings and standalone episode runner have been omitted from `data.py`, `config.py` and `labels.py`.

[TradingView Lightweight Charts™](https://www.tradingview.com/lightweight-charts/) v4.2.3 is included in `web/static/vendor` under its [Apache 2.0 license](web/static/vendor/lightweight-charts.LICENSE). See the [upstream notice](web/static/vendor/lightweight-charts.NOTICE). Copyright © TradingView, Inc.

Microsoft WebView2 SDK components are obtained during the Windows build. The build checks the package digest and binary signatures and copies the SDK notices alongside the local executable. Microsoft, Interactive Brokers, Anthropic and their respective services are independent of this project. No broker software, model credentials or licensed price history are bundled.
