'use strict';
// Source phrase, English, Japanese. Traditional Chinese is generated from the same UI vocabulary.
const deskPhrases=`美股工作台|US Equities Desk|米国株ワークスペース
工作台|Workspace|ワークスペース
美股行情|Markets|米国株
模拟|Simulation|シミュレーション
学习|Learning|学習
收益统计|Performance|運用成績
设置|Settings|設定
使用说明|Help|使い方
锁定实盘|Lock live trading|実取引をロック
行情|Quotes|相場
券商订单|Broker orders|証券注文
预约下单|Schedule|予約注文
自选股|Watchlist|ウォッチリスト
添加股票|Add symbol|銘柄を追加
美股常规时段|US regular session|米国通常取引時間
更新当前行情|Refresh quotes|相場を更新
重置视图|Reset view|表示をリセット
研判|Research|分析
模拟交易|Paper trade|模擬取引
历史回放|Replay|検証
技术面概览|Technical overview|テクニカル概要
分析|Analyze|分析
用|With|使用
打开模拟订单|Open paper order|模擬注文を開く
本地模拟|Local paper|ローカル模擬
买入|Buy|買い
卖出|Sell|売り
订单类型|Order type|注文タイプ
限价单|Limit|指値
市价单|Market|成行
股数|Shares|株数
限价|Limit price|指値
保护价|Exit levels|決済価格
选填|optional|任意
按|Use|基準
试填|Autofill|自動入力
止损|Stop loss|損切り
止盈|Take profit|利確
确认模拟买入|Confirm paper buy|模擬買いを確定
成交取提交后下一根完整|Fills use the next full|注文後の次の完全な
分钟线|min bar|分足
收盘并经过延迟缓冲后结算|settled after close and delay buffer|確定後に遅延分を待って処理
挂单持续有效|Orders stay open|未約定注文は有効
可在下方撤销|cancel below|下で取消可能
每个品种只允许一张挂单或保护单|One pending order or protection per symbol|銘柄ごとに未約定または保護注文は1件まで
独立回放|Isolated replay|独立検証
用历史行情试一笔做多交易|Test one long trade with historical data|過去のデータで買い取引を1件検証
以起点收盘时的|Use the initial closing|開始時の終値の
设置止损|to set the stop|で損切りを設定
下一根开盘模拟买入|Buy at the next open|次の始値で買い
期末平仓|close at the end|期末に決済
不会写入模拟账户|No paper ledger changes|模擬口座への記帳なし
回看|Lookback|遡る
线数|bars|本数
止损距离|Stop distance|損切り幅
目标盈亏比|Reward / risk|リスクリワード
运行回放|Run replay|検証開始
固定条件的单笔情景测试|One fixed scenario|固定条件による単独検証
未调用|No call to|呼び出しなし
也不代表策略胜率|not a strategy win rate|戦略の勝率を示すものではありません
回放结束后可在图上查看成交位置|See fills on the chart after replay|検証後にチャート上で約定位置を確認
模拟账户|Paper account|模擬口座
本机账本|Local ledger|ローカル台帳
无杠杆|No leverage|レバレッジなし
持仓|Positions|保有
挂单|Orders|未約定
成交记录|Fills|約定履歴
关闭|Close|閉じる
分|m|分
小时|h|時間
日线|1D|日足
周线|1W|週足
请求失败|Request failed|リクエスト失敗
处理中|Working|処理中
请检查本机服务|Check local service|ローカルサービスを確認
近|Last|直近
个交易日收盘价|session closes|営業日終値
授权中|Authorized|許可中
已锁定|Locked|ロック中
交易中|Open|取引中
收市|Closes|終了
休市|Closed|休場
下次开市|Next open|次の開始
待更新|Update due|更新待ち
查看连接状态|Connection status|接続状況
自动更新|Auto update|自動更新
等待|Waiting|待機中
本地快照|Snapshot|スナップショット
延迟行情|Delayed|遅延
行情可能延迟|Quotes may be delayed|相場遅延の可能性
分钟收盘|min close|分終値
延迟参考|Delayed reference|遅延参考値
成交|Fill|約定
接收|Received|受信
暂无新报价|No new quotes|新しい価格なし
最近价|Last|直近値
主图使用收盘价|Chart uses closed bars|確定足を表示
已连接|Connected|接続済み
等待盘中报价|Waiting for quotes|価格待ち
显示已收盘|Showing closed|確定済み
线|bars|足
主图为|Chart displays|チャート表示
收盘数据|closes|終値
连接|Connect|接続
自动更新已暂停|Updates paused|自動更新停止中
本机|Local|ローカル
本地缓存|Cached|キャッシュ
请选择更新方式|Choose data source|更新方法を選択
收盘|Close|終値
根|bars|本
延迟数据|Delayed data|遅延データ
可能延迟|May be delayed|遅延の可能性
开|O|始
高|H|高
低|L|安
收|C|終
量|Vol|出来高
万|×10k|万
行情已过期|Stale quotes|相場データが古い
暂停新挂单|New orders paused|新規注文を停止
请更新|Update|更新
快照|snapshot|スナップショット
有|For|対象
根的高低价已扩至包含开收盘价|bars the range includes open and close|本は始値と終値を含むよう調整
历史含超过|History has gaps above|次を超えるギャップあり
的跳空|gap|の窓
请核对公司行动|Check corporate actions|企業行動を確認
较上根|vs prior bar|前足比
相对量|Relative vol.|相対出来高
分钟|min|分
收盘价|Close|終値
高于|above|上回る
低于|below|下回る
周期均线|period MA|期間平均線
趋势|Trend|トレンド
根区间位置|bar range percentile|本のレンジ位置
支撑参考|Support|支持線
阻力参考|Resistance|抵抗線
观察条件|Watch for|注目条件
风险与失效条件|Risks and invalidation|リスクと無効条件
结合当前周期与可用的大周期|Use this and higher timeframes|現在と上位の時間足で
分析趋势|Study trend|トレンド
量能|volume|出来高
模拟入场条件和风险|paper entries and risk|模擬エントリー条件とリスクを分析
只分析已收盘的|Only completed|確定済みの
分析中|Analyzing|分析中
未检测到|Missing|未検出
密钥|key|キー
生成|Generate|生成
已缓存|Cached|保存済み
按次计费|Charged per call|従量課金
仅发送相对指标|Relative indicators only|相対指標のみ送信
结果自动缓存|Results cached|結果を自動保存
请等图表加载完成|Wait for the chart|チャートの読込をお待ちください
卖出保护|Protective sell|保護売り
拒单|Rejected|拒否
确认模拟|Confirm paper|模擬確認
可用|Available|利用可能
持有|Holding|保有
股|shares|株
分钟参考价|min reference|分参考値
估算金额|Est. value|概算金額
止损价差|Stop distance|損切り差額
行情过期|Stale quotes|相場期限切れ
已暂停挂单|Orders paused|注文停止
仅本地模拟撮合|Local fills only|ローカル模擬のみ
挂单将在下次导入新的已收盘行情后结算|Orders settle with the next completed bars|次の確定足取得後に注文を処理
止损遇跳空可能超出估算|Gaps may exceed the stop estimate|窓開けで損失拡大の可能性
参考价太低|Price too low|価格が低すぎます
请手动设置|Enter manually|手入力してください
倍|×|倍
可手动修改|Editable|編集可能
请等当前品种加载完成|Wait for the symbol to load|銘柄を読み込み中
已写入本地模拟挂单|Paper order saved|模擬注文保存済み
未发送至券商|Not sent to broker|証券会社には未送信
账户净值|Equity|純資産
可用现金|Available cash|利用可能現金
已实现盈亏|Realized P/L|実現損益
总盈亏|Total P/L|総損益
品种|Symbol|銘柄
成本价|Avg. cost|平均取得単価
估值价|Mark|評価単価
市值|Value|時価
浮动盈亏|Unrealized|評価損益
暂无持仓|No positions|保有なし
可用历史回放先试一笔|Try replay first|まず検証を試す
或在模拟交易中挂单|or place a paper order|または模擬発注
类型|Type|種類
等待的|Awaiting|待機
操作|Action|操作
撤销|Cancel|取消
暂无模拟挂单|No paper orders|未約定なし
方向|Side|売買
成交价|Fill price|約定価格
原因|Reason|理由
暂无模拟成交|No paper fills|模擬約定なし
撤销这张本地模拟单|Cancel local paper order|模擬注文を取り消す
若为保护单|For a protective order|保護注文の場合
持仓仍会保留|position remains open|保有は維持
起点收盘|Starting close|開始終値
起点趋势|Initial trend|初期トレンド
单笔盈亏|Trade P/L|取引損益
行情与连接|Data connection|データ接続
行情方式|Data mode|取得方法
行情模块|Data feed|相場モジュール
只读|Read-only|読取専用
不发单|No orders|発注なし
历史数据|History|履歴
行情模块始终只读|Data feed is read-only|相場モジュールは読取専用
交易权限以|Trading access follows|取引権限は
客户端设置为准|client settings|クライアント設定に従います
工作台不会更改该设置|App never changes them|アプリは変更しません
接收行情时建议保留只读|Keep read-only for quotes|相場取得時は読取専用を推奨
限制仅本机连接|Localhost only|ローカル接続限定
行情端口|Data port|相場ポート
仅读行情|Quotes only|相場のみ
只读测试并保存设置|Test read-only and save|読取テストして保存
保存端口并自动重连|Save and reconnect|保存して自動再接続
停止自动更新|Stop updates|更新を停止
只接受与端口匹配的单个个人账户|Only a single personal account matching this port|ポートと一致する個人口座1件のみ
拒绝|Reject|拒否
保存设置后自动重连|Reconnect after saving|保存後に再接続
无报价时显示已收盘行情|Show closed bars without quotes|価格なしの場合は確定足を表示
分析和模拟撮合只用已收盘|Analysis and paper fills use closed|分析と模擬約定には確定済みの
备用方式|Alternative|代替
手动更新|Manual refresh|手動更新
保留|Keep|維持
仅在需要手动导入时|For manual import only|手動取込時のみ
将请求发到可访问本机的|send request to a local|ローカルを参照できる
对话|chat|チャット
并选用|and select|を選択
插件|plugin|プラグイン
复制更新请求|Copy refresh request|更新依頼をコピー
请用已连接的|Use connected|接続済みの
插件只读更新美股工作台的|plugin for read-only US quotes|プラグインで相場を読取更新
的格式导入本机|format to import locally|形式でローカルに取込
只取真实常规时段行情|Regular session quotes only|通常時間の実データのみ
不更换授权|Keep authorization unchanged|権限を変更しない
不创建订单或交易指令|No orders or trading instructions|発注も取引指図もしない
已复制|Copied|コピー済み
粘贴到|Paste into|貼り付け先
对话即可|chat|チャット
只读测试|Read-only test|読取テスト
合约|Contract|契約
最近半小时收盘|Latest 30m close|直近30分終値
时间|Time|時刻
正在读取|Reading|読込中
已保存自动更新设置|Updates saved|自動更新設定済み
实盘已锁定|Live trading locked|実取引ロック中
已送交券商的委托请在|Check submitted orders in|送信済み注文は次で確認
行情已更新|Quotes updated|更新済み
更新中|Updating|更新中
管理自选股|Edit watchlist|銘柄リスト編集
美国上市股票或|US stocks or|米国株または
例如|e.g.|例
添加并获取行情|Add and fetch|追加して取得
先连接|Connect first|先に接続
移除|Remove|削除
请检查代码|Check symbol|銘柄コードを確認
正在查询|Searching|検索中
查看真实行情|Market data|市場データ
左侧显示相对前一交易日的涨跌幅和近|Left panel shows prior close change and the past|左側は前日比と直近
个交易日的走势|sessions|営業日の推移
主图显示当前周期收盘价|Chart shows selected timeframe closes|選択した足の終値を表示
相对上一根|Change vs previous|直前の
线计算涨跌|bar|足との差
图表使用纽约时间|Chart uses New York time|チャートは米東部時間
预约同时显示墨尔本时间|Schedules also show Melbourne time|予約はメルボルン時間も表示
数据来自|Source|提供元
仅限本人使用|Personal use only|個人利用のみ
本地指标仅用已收盘数据|Indicators use closed bars|指標は確定足のみ
支撑和阻力取近|Support and resistance use the last|支持と抵抗は過去
根最低|bar lows and|本の安値と
最高价|highs|高値
点击|Click|クリック
分析会发送相对指标|to send relative metrics|相対指標を送信
不发账户|No account|口座
订单|order|注文
股票代码或原始报价|ticker or raw quotes|銘柄コードや生データは送信しません
结果按周期缓存|Cached per timeframe|時間足別に保存
切换周期需另行发起|Request again for another interval|別の時間足は再実行
试一笔|Try a trade|取引を試す
现在就能用历史回放|Replay is available immediately|検証はすぐ利用可能
模拟账户另有|Paper balance|模擬残高
美元现金|USD cash|米ドル現金
按提交后下一根完整的|Use next complete|次の確定
分钟线撮合|minute candle|分足で約定
模拟订单不会发送给|Paper orders never reach|模擬注文は未送信
若同根触及止损和止盈|If both stops trigger in one bar|同じ足で損切りと利確に達した場合
按已知开盘跳空优先|opening gaps have priority|寄付きの窓を優先
其余先计止损|otherwise use stop loss first|それ以外は損切り優先
更新数据|Update data|データ更新
通过|Via|経由
插件导入或本机只读|plugin or local read-only|プラグインまたはローカル読取
更新|Refresh|更新
常规时段|Regular session|通常時間
线结束|bar closes|足の終了後
分钟后才参与计算|min until eligible|分待機して計算
若上游延迟更长则继续等待|Wait longer for delayed data|遅延時は追加待機
手动模拟挂单跨日有效|Manual paper orders carry over|手動模擬注文は翌日も有効
历史断档|History gaps|履歴の欠落
拆并股等请核对|Check splits|株式分割等を確認
模拟未含分红|Simulation excludes dividends|模擬は配当
公司行动|corporate actions|企業行動
税费|tax and fees|税・費用
点差|spread|スプレッド
滑点和部分成交|slippage and partial fills|スリッページと部分約定を除外
先在|First open|先に開く
选择模型|choose models|モデル選択
资金上限|budget|資金枠
扫描频率和风险参数|frequency and risk|頻度とリスク
单次选股与定时分析都可能产生独立模拟委托|One-off and automatic scans can create paper orders|単発・自動スキャンは模擬注文を生成可能
定时默认关闭|Off by default|既定はオフ
已有挂单仍会撮合|Open orders can still fill|既存注文は引き続き約定可能
点|Choose|選択
暂停并撤回|Pause and withdraw|停止して撤回
可撤掉未成交买单|to withdraw pending buys|未約定の買いを撤回
保留持仓和保护价|retain positions and protection|保有と保護は維持
历史练习整理经验卡|Historical drills build case cards|履歴演習で事例を蓄積
不调用|without calling|呼び出しなし
策略复盘需手动确认|Confirm review manually|振り返りは手動確認
按模型用量计费|Usage charges apply|従量課金
在|In|場所
判断记录|Decisions|判断履歴
展开选股理由|expand selection reasons|選定理由を展開
风险与处理结果|risks and outcomes|リスクと処理結果
学习历史|Learning history|学習履歴
展示历史练习和已平仓的模拟案例|Drills and closed simulations|演習と模擬決済事例
查买入数量和价格时|For buy quantity and price|買付数量と価格は
模拟买卖|Paper trades|模擬売買
或|or|または
实盘回报|Live reports|実取引報告
筛选|Filter|絞込
已买入|Bought|買付済み
只有匹配的逐笔回报才计入实盘成交|Only matched fills count as executions|照合済み約定のみ集計
完整记录请到|For full history see|全履歴は次で確認
核对|verify|照合
浏览历史不调用模型|Browsing invokes no models|閲覧時はモデル不使用
实盘与预约|Live and scheduled orders|実取引と予約
实盘额度单独保存|Separate live budget|実取引枠は個別保存
网页不能解锁|Cannot unlock here|ここでは解除不可
券商订单支持即时限价买卖|Immediate limit buys and sells|即時指値売買
预约下单可在澳洲白天预设夜间委托|Schedule overnight orders from Australia|豪州の日中に夜間注文を予約
单笔和|Manual and|手動と
会话须在独立程序分别确认|sessions need separate confirmation|セッションは個別確認が必要
实盘买单附带常规时段止损止盈|Live buy orders use regular-session exits|実取引の買いには通常時間の損切りと利確
隔夜复核限授权有效期|Overnight review requires active authorization|翌日再確認は許可期間限定
手动买单可在设置中选配|Manual buys optionally protected|手動買いは保護を選択可能
会阻止发单|blocks orders|発注を遮断
已发出的订单请在|For existing orders use|既存注文は
核对和撤销|verify and cancel|確認・取消
开机自启|Start at sign-in|ログイン時に起動
桌面版|Desktop|デスクトップ
的开关即时生效|Takes effect immediately|即時反映
登录|Sign in to|ログイン
后自动进入托盘|to start in tray|トレイに常駐
单击图标恢复|click icon to restore|アイコンで復元
沿用原有定时模拟设置|Saved scan settings apply|保存した設定を使用
交易时段可能产生模型费用|Model costs may apply|取引時間中にモデル費用発生の可能性
仍需单独登录|Separate login required|別途ログインが必要
实盘不会自动解锁|Live stays locked|実取引は自動解除されません
正在选股|Scanning|銘柄選定中
定时已开启|Schedule on|自動分析オン
定时已关闭|Schedule off|自動分析オフ
扫描器|Scanner|スキャナー
自选|Watchlist|ウォッチリスト
市场扫描器|Market scanner|市場スキャン
仅自选股|Watchlist only|リストのみ
尚无结果|No results yet|結果なし
单次选股会比较候选并提交符合风控的本地模拟单|Run a scan to compare stocks and place eligible paper orders|候補を比較し条件に合う模擬注文を作成
没有机会时会观望|Wait if no opportunities|機会がなければ見送り
试买|Trial buy|試し買い
转弱|Weakening|弱含み
观察|Watch|観察
单次|One-off|単発
定时|Scheduled|定期
约|Approx.|約
依据|Based on|根拠
已收盘行情|completed data|確定データ
个候选|candidates|候補
参考|Reference|参照
条案例|cases|事例
候选池与用量|Candidates & usage|候補と利用量
输入|Input|入力
输出|Output|出力
未取得有效行情|No valid data|有効な相場なし
主动退出|Active exit|自主決済
到期|Expired|期限切れ
标的|Instrument|対象
来源|Source|出所
退出|Exit|決済
结果|Result|結果
等待完整样本|Waiting for completed cases|完全な事例を待機
自主学习|Self-learning|自律学習
美股模拟|US simulation|米国株模擬
历史经验卡|Historical cases|過去の事例
共|Total|合計
次练习|drills|回演習
模拟平仓案例|Paper round trips|模擬決済事例
只计模拟往返成交|Only completed paper trades|模擬往復のみ
可检索经验卡|Searchable cases|検索対象事例
已归档|Archived|保存済み
张|cards|件
仅用本机缓存回放|Replay local data only|ローカル履歴のみ
每次决策按当时能看到的行情检索|Only data available then is used|判断時点の情報のみ参照
同类行情的盈亏案例分开挑选|Select similar wins and losses separately|類似の利益・損失事例を別々に選択
历史练习不计入收益|Drills excluded from returns|過去演習は収益に含めません
不会改变实盘|Live unaffected|実取引に影響なし
练习时间|Last practice|最終演習
尚未练习|Not started|未実施
本地练习|Run local drill|ローカル演習
跳过|Skipped|スキップ
最近案例与结果|Recent cases and outcomes|最近の事例と結果
代表初始风险的倍数|multiples of initial risk|初期リスクの倍率
模拟和历史练习都未计真实费用及滑点|Paper and drills omit real fees and slippage|模擬と演習では手数料・スリッページを除外
查看学习历史|View history|学習履歴を見る
策略复盘|Strategy review|戦略レビュー
手动调用|Manually call|手動呼出
分析匿名汇总统计|for anonymized aggregates|匿名集計を分析
复盘不会下单|Review cannot place orders|レビューは発注せず
改参数或干预定时选股|or alter settings or scans|設定変更や定期分析にも影響なし
最近复盘|Latest review|最新レビュー
累计复盘估算费用|Estimated review cost|レビュー累計概算費用
证据|Evidence|根拠
风险|Risk|リスク
下一组模拟实验|Next paper experiment|次の模擬検証
正在复盘|Reviewing|レビュー中
生成策略复盘|Generate review|レビュー生成
仅供研究|Research only|研究用
正在执行本轮任务|Running|実行中
下次检查窗口|Next check|次回確認
墨尔本|Melbourne|メルボルン
纽约|New York|ニューヨーク
等待交易时段|Waiting for market hours|取引時間待ち
未安排后续|No more scheduled|次回未設定
请求|requests|リクエスト
等待只读|Waiting for read-only|読取接続待ち
今日调用次数已用完|Daily limit reached|本日上限到達
本根行情已分析|Bar already analyzed|この足は分析済み
等待新的半小时线|Waiting for next 30m bar|新しい30分足を待機
单次选股使用一次|One-off scan uses one|単発分析で1回使用
调用|call|呼出
调整设置|Edit settings|設定変更
单次选股|Run one scan|単発分析
开启定时分析|Enable auto scans|自動分析を開始
模拟净值|Paper equity|模擬純資産
模拟本金|Paper capital|模擬元本
累计盈亏|Total P/L|累積損益
已实现|Realized|実現済み
可投入金额|Available budget|投資可能額
挂单占款|Reserved|拘束額
平仓胜率|Win rate|決済勝率
笔平仓|closed|件決済
最大回撤|Max drawdown|最大ドローダウン
资金与限制|Capital & limits|資金と上限
持仓成本与买单占款|Cost and reserves|保有原価と買付拘束額
单股最高投入|Max per symbol|銘柄別上限
单笔计划风险|Risk per trade|取引リスク
最大持股数|Max positions|最大保有銘柄
个|positions|件
倍风险|× risk|倍リスク
选股范围|Universe|選定範囲
单次买单有效期|Order lifetime|買い有効期間
根半小时线内|30m bars|本の30分足
仅本地模拟|Local simulation only|ローカル模擬のみ
分析计划|Scan schedule|分析計画
定时选股模型|Scheduled model|定期分析モデル
单次选股模型|One-off model|単発分析モデル
检查间隔|Interval|確認間隔
纽约当日调用|Calls today (NY)|本日呼出数（米東部）
累计选股费用估算|Estimated scan costs|選定累計概算費用
未连接|Offline|未接続
最近行情同步|Last quote sync|最終同期
自动分析只在美股常规时段运行|Automatic scans run during regular hours|自動分析は米国通常取引時間のみ
关闭浏览器仍可运行|Browser may close|ブラウザ終了可
需要电脑唤醒|Keep computer awake|スリープさせず
工作台服务和|desk service and|サービスと
保持在线|online|を接続状態に
单次选股也可能提交模拟单|One-off scans can create paper orders|単発でも模擬注文が作成されます
已有订单会继续按行情撮合|Pending orders continue matching|既存注文は引き続き約定可能
股票|Symbol|銘柄
成本|Cost|取得原価
收盘参考|Close|終値
浮盈亏|Open P/L|評価損益
暂无|None|なし
模拟委托|Paper orders|模擬注文
最早撮合|Earliest fill|最短約定
保护|Protection|保護
暂无待撮合委托|No pending orders|未約定なし
纽约时间|New York time|米東部時間
事件|Event|イベント
价格|Price|価格
还没有成交|No fills yet|約定なし
个标的|symbols|銘柄
运行记录|Activity|動作記録
最近选股|Latest scan|最新の選定
持仓与委托|Positions & orders|保有と注文
按提交后下一根完整半小时线模拟撮合|Paper fills use the next full 30m bar|次の完全な30分足で模擬約定
延迟数据有|Delayed data uses a|遅延データは
分钟缓冲|min buffer|分待機
跳空可能扩大亏损|Gaps can increase losses|窓開けで損失拡大の可能性
与手动模拟账户|Separate from manual paper|手動模擬口座と
资金相互独立|capital|資金は独立
模拟成交|Paper fills|模擬約定
历史分析|Analysis history|分析履歴
仅用本机历史行情补充经验卡|Add cases from local data|ローカルデータから事例追加
自动跳过已练习的时点|Skip existing times|既存時点をスキップ
无需|No|不要
费用|fees|費用
继续吗|Continue?|続けますか
使用|Use|使用
复盘模拟统计|to review paper results|模擬統計のレビュー
可能消耗|May consume|消費の可能性
额度|credits|利用枠
模型和输入不变时复用上次结果|Reuse unchanged model and inputs|同一モデル・入力なら結果を再利用
本次将消耗一次|Consumes one|1回消費
选股额度|scan allowance|選定枠
符合条件时会自动挂出本地模拟单|Eligible paper orders will be submitted automatically|条件を満たす模擬注文を自動で発注
休市时留待下一交易时段|After hours wait for next session|休場中は次の取引時間を待機
按每|Every|毎
每天最多|Daily limit|1日最大
次自动调用|automatic calls|回の自動呼出
使用你的|Uses your|利用者の
开启后重启工作台会继续|Resumes on restart|再起動後も継続
确认开启|Confirm activation|有効化を確認
停止后续分析|Stop future scans|分析を停止
作废正在返回的信号|Discard signals in progress|処理中のシグナルを破棄
撤回未成交买单和主动退出计划|Withdraw pending buys and planned exits|未約定買いと予定決済を撤回
保留持仓及止损止盈|Keep holdings and protection|保有と保護を維持
已发出的|Submitted|送信済み
请求仍可能计费|requests can incur charges|リクエストは課金の可能性
确认暂停|Confirm pause|停止確認
模型与调用|Models & usage|モデルと利用
日常选股与单股研判|Daily scan & research|通常分析と個別銘柄
高频扫描|Frequent scans|高頻度スキャン
复杂分析与策略复盘|Deep analysis & review|高度分析と戦略レビュー
选股间隔|Scan interval|分析間隔
每日选股上限|Daily scan limit|日次上限
次|calls|回
定时每|Every|毎
分钟用高频模型|min uses frequent model|分は高頻度モデル
每|Every|毎
分钟及单次选股用日常模型|min and manual scans use daily model|分と単発は通常モデル
每轮只调用一个模型|One model per cycle|毎回1モデル
单股研判与手动复盘单独计费|Research and review billed separately|個別分析とレビューは別料金
实盘使用授权时的模型设置|Live sessions use models at authorization|実取引は許可時のモデルを使用
已配置|Configured|設定済み
未配置密钥|No key|キーなし
股票来源|Stock source|選定元
候选数|Candidates|候補数
最低股价|Min price|最低株価
买单有效期|Buy expiry|買い有効期限
半小时线|30m bars|30分足
从|From|対象
活跃和放量榜单及自选股交替取样|Alternate active and high-volume stocks with watchlist|活況・出来高上位とリストから交互に抽出
优先复查持仓|Holdings first|保有を優先
扫描不可用时使用内置美股备选|Use fallback US list if unavailable|利用不可なら予備の米国株を使用
未成交买单最迟当日收盘到期|Unfilled buys expire at close or earlier|買いは当日終了までに失効
独立模拟资金与风险|Paper capital & risk|模擬資金とリスク
总投入上限|Total limit|総投資上限
含买单|Includes buy orders|買い注文含む
单只股票仓位上限|Position cap|銘柄別上限
每笔计划风险|Planned trade risk|予定リスク
倍数|Multiple|倍率
止盈距离|Target distance|利確幅
风险倍数|Risk multiple|リスク倍率
上限约束持仓成本和挂单占款|Cap covers cost and pending buys|上限は保有原価と未約定買いを含む
市值可随价格浮动|Market value fluctuates|時価は変動
调整上限会同步增减虚拟本金|Changing cap adjusts virtual capital|上限変更で模擬元本を調整
保留盈亏记录|P/L is retained|損益は維持
每轮最多新买两只|Up to two new symbols per cycle|新規買付は毎回2銘柄まで
止损不保证成交价|Stop fill price not guaranteed|損切り価格は保証されません
模拟经验库|Paper case library|模擬事例集
练习并参考|Practice and retrieve|学習と参照
暂停并停用参考|Pause and disable retrieval|停止して参照しない
盈利|Wins|利益
亏损各最多|max losses per side|損失ごとの上限
最低相似度|Min similarity|最低類似度
开启后自动用本机缓存补充历史练习|Drills use cached data automatically|ローカルデータで自動練習
并从|Learn from|学習元
模拟平仓学习|paper round trips|模擬決済
每只股票分别选取相似盈利和亏损案例|Retrieve similar wins and losses per stock|銘柄ごとに類似する利益・損失例を参照
停用后保留原有经验卡|Cases retained when disabled|停止時も事例を保持
练习不调用模型|Drills do not call models|演習はモデル不使用
模拟经验不会直接用于实盘|Paper cases stay out of live trading|模擬事例は実取引に直接使用しません
独立实盘上限|Live budget cap|実取引枠
授权时长|Authorization period|許可期間
交易日|sessions|取引日
隔夜持仓|Overnight positions|翌日持越
次日复核|Next-day review|翌日確認
可退出|exit allowed|決済可能
仅保留保护单|Keep protection only|保護注文のみ
手动实盘买入|Manual live buys|実取引の手動買い
仅买入限价单|Limit only|指値のみ
附带止盈止损|With stop and target|損切り・利確付
已报送|Submitted|送信済み
已核对|Verified|確認済み
退出中|Exiting|決済中
待核对|Check required|要確認
已结束|Ended|終了
实盘保护与隔夜管理|Live protection & overnight|実取引の保護と持越
买单强制附带|Buys require|買いには必須
止损市价单与止盈限价单|market stop and limit target|成行損切りと指値利確
以买入限价为基准|Based on entry limit|買い指値が基準
仅常规时段触发|Regular session only|通常時間のみ
跳空可能穿过止损|Gaps may cross stops|窓で損切りを超える場合あり
保存只影响后续授权|Next authorization only|次回許可から反映
不修改原订单|Existing orders unchanged|既存注文は変更なし
单独保存实盘设置|Save live settings only|実取引設定のみ保存
有结果未确认的实盘委托|Unconfirmed live orders|未確認の実注文あり
请先在|First use|先に
授权|authorization|許可
隔夜与额度规则|Overnight & budget rules|持越・資金ルール
授权时长只限制另行启动的本机|Duration limits separately launched local|許可期間は別途起動するローカル
会话|session|セッション
天表示次日需重新确认|day requires reauthorization next day|日なら翌日再確認
多个交易日可跨夜运行|Multiple sessions may run overnight|複数営業日は夜間も稼働可能
断线或锁定后停止新操作|Disconnect or lock halts new actions|切断・ロックで新規操作停止
不撤销已发委托|Submitted orders remain|送信済み注文は維持
仅复核能匹配成交记录与两张原保护单的|Only match fills and both protective orders for|約定と保護注文2件を照合して確認
次日退出通过修改原止盈单限价执行|Next-day exits modify the original target limit|翌日決済は元の利確指値を変更
可能不成交|Fill not guaranteed|約定保証なし
实盘需实时行情|Live requires real-time data|実取引はリアルタイム相場必須
已有美元股票成本|USD stock costs|米ドル株取得原価
已发买单和费用预留占用额度|submitted buys and reserves use budget|送信済み買いと費用引当も枠を使用
外部交易不受此限|External trades excluded|外部取引には適用外
保护单最近记录|Recent protection history|最近の保護注文
以|See|参照
为准|for confirmation|で確認
费用参考|Cost guide|費用目安
模型|Model|モデル
标准短请求|Short requests|短い標準リクエスト
每百万|per million|100万あたり
美元价格|USD|米ドル
实际以|Actual charges per|請求元
账单|invoice|請求書
初试推荐|For trials|初回推奨
频繁扫描可选|For frequent scans|高頻度時の候補
不同模型应在相同风控条件下比较模拟表现|Compare models under identical risk limits|同じリスク条件で比較
模型与模拟参数一起保存|Models and paper settings save together|モデルと模擬設定を一括保存
实盘保护单独保存|Live protection saves separately|実取引の保護設定は別に保存
网页不能解锁实盘|Cannot unlock live here|ここでは実取引解除不可
返回|Back to|戻る
参数预览|Preview|プレビュー
保存模型与模拟设置|Save models & paper settings|モデルと模擬設定を保存
撤销未保存的修改|Discard edits|変更を破棄
请等当前任务完成再保存|Wait for current task|処理完了後に保存
保存不会开启自动分析|Saving does not enable scans|保存しても自動分析は開始されません
定时任务如已开启将暂停|Active schedules pause|定期分析は停止
已有挂单及保护价保持不变|Orders and protection remain unchanged|既存注文・保護価格は維持
买入限价为例|example limit|指値の例
跨日授权|Overnight allowed|持越許可
仅一个交易日|One session only|1営業日のみ
最多|Up to|最大
个交易日|sessions|営業日
保存实盘上限|Save live cap|実取引枠を保存
及隔夜规则|and overnight rules|および持越ルール
不会开启交易或改动现有委托|No activation or change to existing orders|取引開始や既存注文の変更なし
实盘设置已保存|Live settings saved|実取引設定を保存
实盘仍锁定|Live stays locked|実取引はロック継続
当前持仓与买单占用|Allocated to positions and buys|保有・買い注文の使用額
单股投入上限|Max per symbol|銘柄別上限
选股调用上限|Scan limit|呼出上限
日|day|日
每次示例费用|Example cost per call|1回の費用例
示例按|Assumes|例
输入和|input and|入力と
估算|estimate|概算
并非费用上限|not a spending cap|費用上限ではありません
费用独立于模拟本金|Billed separately from paper capital|模擬元本と費用は別
保存后将暂停定时选股|Saving pauses auto scans|保存後は定期分析が停止
需要重新开启|Re-enable manually|手動で再開
继续保存|Save anyway|保存を続行
设置已保存|Saved|保存済み
定时分析关闭|Schedule off|自動分析オフ
运行日志|Activity log|動作ログ
模拟选股|Paper scan|模擬選定
单股研判|Stock research|個別分析
实盘分析|Live analysis|実取引分析
买入信号|Buy signal|買いシグナル
观察信号|Watch signal|観察シグナル
退出信号|Exit signal|決済シグナル
历史练习|Historical drill|履歴演習
模拟平仓|Paper close|模擬決済
盈利案例|Winners|利益事例
亏损案例|Losers|損失事例
手动模拟账户|Manual paper|手動模擬口座
挂单与保护单|Open and protective orders|未約定と保護注文
已卖出|Sold|売却済み
逐笔成交|Executions|個別約定
委托回报|Order status|注文報告
根据当时保存的模型判断|Based on saved model decisions|保存した判断
证据和执行结果整理|evidence and outcomes|根拠と処理結果
买入信号不代表已成交|Buy signals do not confirm fills|買いシグナルは約定を意味しません
时间为案例结果已知时刻|Time is when the outcome became known|時刻は結果確定時点
是相对初始风险的盈亏倍数|is P/L divided by initial risk|は初期リスクに対する損益倍率
历史练习独立于模拟收益|Drills do not count toward returns|履歴演習は模擬損益と別
挂单排在前面|Open orders first|未約定を先頭に表示
和手动账户分别记账|and manual ledgers are separate|と手動は別口座
仅成交记录代表模拟买卖已经发生|Only fills count as trades|約定のみ売買として計上
仅展示本程序收到并核对的|Only locally verified|本機で照合済みの
回报|reports|報告
委托不等于成交|Orders may not fill|注文は約定を保証しません
离线期间或其他渠道的交易请到|For offline or external trades check|オフライン時や外部の取引は
记录自动分析|Auto scans|自動分析
练习|drills|演習
暂停|pauses|停止
成交和异常|fills and errors|約定とエラー
所有时间均按纽约当地时间显示|Times in New York|米東部時間表示
持仓保护|Position protection|保有保護
分析模型|Model|分析モデル
行情截至|Data through|相場時点
估算费用|Est. cost|概算費用
仅分析|Research only|分析のみ
主要证据|Key evidence|主な根拠
策略风险|Strategy risks|戦略のリスク
下一组实验|Next test|次の検証
看多|Bullish|強気
技术依据|Technical evidence|テクニカル根拠
触发条件|Trigger|発動条件
失效条件与风险|Invalidation and risks|無効条件とリスク
条经验|examples|事例
定时选股|Scheduled scan|定期選定
只|stocks|銘柄
仅参与比较|Compared only|比較のみ
暂时观望|Wait|見送り
本轮判断|Assessment|今回の判断
比较范围|Universe|比較対象
决策依据截至|Data available at|判断時点
周期|Timeframe|時間足
短线|Short-term|短期
距|From|乖離
最大有利波动|Max favorable move|最大有利変動
最大不利波动|Max adverse move|最大不利変動
障碍标签|Exit label|決済ラベル
计入标签的第几根线|Bar at exit|決済時の足番号
入场理由|Entry rationale|エントリー根拠
不参与检索|Excluded from retrieval|参照対象外
已收录|In library|登録済み
后续会按行情类型和相似度筛选|Filter by regime and similarity|相場と類似度で検索
这是历史限价回放|Historical limit replay|指値の履歴検証
未产生模拟或实盘订单|No paper or live orders created|模擬・実注文なし
来自已完成的|From completed|完了した
归档|Archived|保管済み
在库|Active|利用中
手动模拟|Manual paper|手動模擬
等待成交|Pending|約定待ち
已拒绝|Rejected|拒否
已成交|Filled|約定済み
计划撮合|Planned match|約定予定
委托类型|Order type|注文タイプ
市价|Market|成行
成交金额|Fill value|約定金額
占用资金|Reserved|拘束額
退出依据|Exit rationale|決済根拠
状态提示|Status|状態
已提交|Submitted|送信済み
券商预收|Pre-submitted|事前受付
已撤销|Cancelled|取消済み
未激活|Inactive|無効
委托报已成交|Reported filled|約定報告あり
委托数量|Order quantity|注文数量
实盘|Live|実取引
手动实盘|Manual live|手動実取引
委托类别|Order leg|注文区分
关联限价单|Linked limit|関連指値
主委托|Parent|親注文
关联卖出限价|Linked sell limit|関連売り指値
保护单记录|Protection log|保護履歴
此处记录提交时的首次回报|Initial submission response|初回受付報告
实际成交请对照逐笔成交记录和|Verify executions against|約定履歴と照合
按券商执行回报记账|Broker execution report|証券会社の約定報告
金额未扣除费用|Gross of fees|手数料控除前
经验卡|Cases|経験カード
次历史练习|historical drills|回の履歴演習
轮模拟选股|paper scans|回模擬選定
模拟买入成交|paper buys|模擬買付約定
两个模拟账户共|Both paper accounts|両模擬口座で
张挂单或保护单|open or protective orders|件の未約定・保護注文
买入成交|buys filled|買付約定
已记录|Recorded|記録済み
笔实盘成交|live fills|件の実約定
条|entries|件
暂无本机实盘回报|No local live reports|本機に実取引報告なし
没有符合条件的记录|No matching records|該当記録なし
不会为查看历史而连接交易账户|History never connects to a trading account|履歴閲覧で口座に接続しません
模拟成交单独列在|See paper fills in|模擬約定は次に表示
试试清空筛选条件或切换记录类型|Clear filters or change record type|条件をクリアするか種類を変更
更新于|Updated|更新
本机时间|local time|現地時間
全部类型|All types|全種類
回看选股依据|Review signals|選定根拠
相似案例与实际执行结果|similar cases and outcomes|類似事例と実行結果
刷新记录|Refresh history|履歴更新
历史分类|Categories|履歴分類
股票代码|Ticker|銘柄コード
记录类型|Type|記録種別
开始日期|From|開始日
结束日期|To|終了日
清空筛选|Clear filters|条件クリア
上一页|Previous|前へ
下一页|Next|次へ
标普|S&P|S&P
代理|proxy|代替
基准暂缺|No benchmark|ベンチマークなし
区间盈亏|Period P/L|期間損益
最近交易日|Last session|直近取引日
累计收益率|Total return|累積リターン
基准收益|Benchmark|ベンチマーク
超额收益|Excess return|超過収益
策略|Strategy|戦略
基准|benchmark|ベンチマーク
笔盈利|profitable|件が利益
按日收盘净值|Daily closes|日次終値基準
仅本机匹配的|Matched only|本機で照合済みの
实盘成交|live fills|実約定
按独立额度估算|Estimated on separate budget|専用枠で推計
离线|Offline|オフライン
手动交易和其他渠道不计入|manual and external fills excluded|手動や外部の取引は除外
请与|Verify with|照合先
仅|Only|対象
模拟账本|paper ledger|模擬台帳
手动买卖|Manual trades|手動売買
挂单和历史练习均不计入|orders and drills excluded|未約定と履歴演習は除外
当日成交将在收盘数据齐备后计入|Today’s fills count after close data arrives|本日の約定は終値取得後に反映
所选区间暂无完整净值记录|No complete valuations in this period|期間内に完全な評価記録なし
尚无已结算的|No settled|決済対象のない
下图仅预览基准走势|Benchmark preview only|ベンチマークのみ表示
估值缺失|Missing valuation|評価データ不足
收益曲线暂未继续|Curve paused|曲線更新停止
已平仓|Closed trades|決済済み
笔数|Count|件数
胜率|Win rate|勝率
单笔均值|Mean return|平均収益率
盈亏|P/L|損益
最近|Latest|直近
笔|trades|件
此前|Previous|その前の
样本不足|Small sample|サンプル不足
还需|Need|あと
笔完整交易|more round trips|件の往復取引が必要
胜率变化|Win rate change|勝率変化
单笔均值变化|Mean return change|平均収益率変化
统计区间|Period|集計期間
全部历史|All time|全期間
刷新统计|Refresh|更新
收益曲线|Return curve|収益曲線
累计收益对比|Compare cumulative returns|累積収益比較
左右键查看各日数值|Use arrows for daily values|左右キーで日次値を確認
表现有没有改善|Is performance improving|成績は改善したか
完整交易|Round trips|往復取引
单笔均值按每笔平仓盈亏除以买入金额|Each return is closed P/L over purchase cost|決済損益を買付代金で割り
再取平均|then averaged|平均を計算
两个阶段的差异也可能来自行情和仓位变化|Market conditions and position size also affect outcomes|相場やポジションサイズも結果に影響します
每日盈亏|Daily P/L|日次損益
当日盈亏|P/L|当日損益
当日收益|Daily return|当日収益率
累计收益|Cumulative|累積収益率
基准当日|Benchmark day|基準日次
回撤|Drawdown|ドローダウン
平仓|Closed|決済
策略净值|Strategy equity|戦略純資産
显示更多|Show more|さらに表示
统计口径与限制|Methodology & limits|計算方法と制約
纽约常规时段收盘后预留|Allow after regular close (NY)|米国通常取引終了後の待機時間
首笔成交前仅预览基准|Benchmark preview before first fill|初約定前はベンチマークのみ
盈亏含浮动盈亏|P/L includes unrealized changes|評価損益を含む
未扣税费|Excludes tax|税金
佣金和模型费用|commissions and model charges|手数料とモデル費用は控除前
也未计股息或公司行动|Dividends and corporate actions excluded|配当や企業行動を除外
拆股或成交缺失时请核对原始记录|Check source records for splits and missing fills|株式分割や約定漏れは原始記録と照合
以策略额度加累计盈亏计算净值|Equity equals budget plus cumulative P/L|純資産は資金枠と累積損益の和
调整额度按当日收盘前最后一次设置计入本金|Use last budget before each close|各終値時点の最終枠を元本に使用
逐日连乘收益率|Compound daily returns|日次収益率を複利計算
回撤按区间内累计收益曲线从高点到低点计算|Drawdown is peak to trough within the period|選択期間内のピークからの下落率
同一股票从建仓到全部卖出算一笔|Count an entry to full exit as one trade|同銘柄の建玉から全決済までを1件と集計
盈亏为正才算赢|Only positive P/L wins|利益が正の場合のみ勝ち
优先取|prefer|優先
缺失时整个区间改用|If incomplete use for entire period|欠落時は全期間を代替
超额收益用百分点表示|Excess is in percentage points|超過収益はパーセントポイント表示
已开启|On|オン
已关闭|Off|オフ
不可用|Unavailable|利用不可
后启动到右下角托盘|to start in the tray|起動してトレイに常駐
切换立即生效|Changes apply immediately|即時反映
不更改定时模拟或实盘权限|No change to scans or live access|定期分析や実取引権限は変更なし
启动目录有其他同名快捷方式|Startup shortcut name conflict|同名のスタートアップ項目あり
未覆盖|Not overwritten|上書きなし
未能读取或更新|Cannot read or update|読取・更新失敗
启动项|startup item|起動項目
请在最新桌面版打开设置|Open settings in the latest desktop app|最新版のデスクトップで設定を開く
读取中|Reading|読込中
桌面版设置|Desktop setting|デスクトップ設定
后启动到托盘|to start in tray|トレイ起動
请在桌面版切换登录后自动启动|Use desktop settings to start at login|ログイン時起動はデスクトップ版で設定
启动时直接收至托盘|Starts hidden in tray|トレイに常駐
无需打开浏览器|No browser needed|ブラウザ不要
本地演练|Local test|ローカル検証
券商|Broker|証券会社
待复核|Review pending|確認待ち
未发单|Unsent|未送信
复核过期|Expired|期限切れ
已作废|Voided|無効
结果待核对|Check outcome|結果確認待ち
勿重发|Do not resend|再送禁止
已接收|Received|受付済み
待激活|Pending activation|有効化待ち
已取消|Cancelled|取消済み
查|Check|照会
即时|Immediate|即時
这里显示本机复核记录和首次回报|Local review history and first responses|ローカル確認履歴と初回応答
已送交|Sent to|送信先
的委托须到|orders require|注文は要確認
查看|View|表示
修改或撤销|amend or cancel|変更・取消
关闭工作台不会撤单|Closing the desk does not cancel orders|終了しても注文は取消されません
请在本机双击项目根目录的|Double-click in the project folder|プロジェクト直下でダブルクリック
输入复核码|enter review code|確認コード入力
核对环境与账户后完成预检|verify mode and account before preflight|環境と口座を確認し事前審査
逐字确认才会立即送交|Exact confirmation submits immediately to|指定文の確認後すぐに送信
只读模式会阻止发单|Read-only mode blocks orders|読取専用では発注不可
确认发送后请在|After sending check|送信後に確認
核对开始及到期时间|start and expiry|開始と期限
结果不明时不要重发|Do not retry if uncertain|結果不明時は再送禁止
本机权限与撤单说明|Access and cancellations|権限と取消
位于|Located in|場所
的文件|File|ファイル
全局配置|Global Configuration|グローバル設定
关闭只读会让其他可连接的本机程序也能尝试下单|Disabling read-only also allows other local programs to try placing orders|読取専用を解除すると他のローカルプログラムも発注可能
仅在你决定交易并核实本机软件后手动调整|Change manually only after verifying trading intent and local software|取引意思とローカル環境を確認後に手動変更
保留仅本机连接和风险提示|Keep localhost restriction and warnings|ローカル接続制限と警告を維持
完成后恢复只读|Restore read-only afterwards|終了後は読取専用に戻す
券商收到的委托必须到|Manage submitted orders in|送信済み注文の管理先
恢复只读或关闭窗口不会撤单|Read-only or closing does not cancel orders|読取専用や終了では取消されません
限价金额|Limit value|指値金額
未含费用|Excludes fees|費用別
演练通过|Test passed|検証成功
未连接券商|Broker offline|証券会社未接続
预约草稿|Schedule draft|予約下書き
尚未发单|No order sent|未発注
常规时段限价单|Regular session limit|通常取引時間指値
开始前等待|Wait until start|開始まで待機
到期取消未成交部分|Cancel unfilled remainder at expiry|期限に未約定分を取消
以下为将传给|Will be sent to|送信先
的|of|の
本次仅检查参数|Parameters checked only|パラメータ確認のみ
未检查券商权限|Broker access not checked|権限未確認
余额或持股|balance or holdings|残高や保有株
开始|Start|開始
本次复核码|Review code|確認コード
墨尔本复核截止|Review by (Melbourne)|確認期限（メルボルン）
查看预约记录|View schedules|予約履歴を見る
查看记录或作废草稿|View or void drafts|履歴表示・下書き無効化
返回预约下单|Back to scheduling|予約に戻る
预约记录|Schedule history|予約履歴
新建预约|New schedule|新規予約
作废未发送草稿|Void unsent draft|未送信下書きを破棄
记录于|Recorded|記録時刻
委托号|Order ID|注文番号
永久编号|Permanent ID|永久ID
暂无预约记录|No schedules|予約なし
演练不会生成委托或复核码|Test creates no orders or codes|検証では注文もコードも生成しません
作废本机未发送草稿|Void local draft|ローカル下書きを破棄
此操作不能撤销券商委托|Does not cancel broker orders|証券注文は取消されません
交易日历暂不可用|Calendar unavailable|取引カレンダー利用不可
提前收盘|Early close|短縮取引
模式|Mode|モード
交易方向|Side|売買区分
请选择|Select|選択
整股数量|Whole shares|整数株数
每股限价|Limit per share|1株当たり指値
美元|USD|米ドル
手动输入|Manual input|手入力
美股交易日|US trading day|米国取引日
委托时段|Order window|注文時間帯
开始时间|Start time|開始時刻
到期时间|Expiry|有効期限
限价单仅在指定的美股常规时段有效|Regular session in selected window only|指定した米国通常時間内のみ有効
到期取消剩余数量|Cancel remainder at expiry|期限に残りを取消
手动实盘买单可在设置里选配保护单|Add protection to manual buys in settings|手動買いの保護は設定で追加可能
请自行核对价格|Check price|価格を確認
演练预约|Test schedule|予約を検証
不连接券商|No broker connection|証券会社に接続しません
网页不发单|Page cannot submit|画面から発注不可
实盘或|Live or|実取引または
需白天在独立程序逐笔确认|Confirm each in separate app|別アプリで個別確認が必要
接收后按预约时间激活|Activates on schedule after receipt|受付後に予約時刻で有効化
不保证成交|Fill not guaranteed|約定保証なし
请在|Use|次を利用
内选择起止时间|choose start and end within|範囲内で開始と終了を選択
至少提前两分钟复核|Review at least two minutes early|開始2分前までに確認
实盘上限|Live cap|実取引上限
卖出仅限已有持股|Sell existing shares only|売却は保有株のみ
须分别获得本机单笔授权和|Requires local order approval and|ローカル個別許可と
交易权限|trading permission|取引権限
需要本人有交易权限的|Requires a trading-enabled|取引可能な
账户|account|口座
此功能与本机模拟账本互相独立|Independent of local paper trading|ローカル模擬とは独立
我已核对实盘参数和两地时间|I checked live parameters and both time zones|実取引条件と両地域の時刻を確認済み
理解独立程序确认后会立即向|Confirmation in the separate app immediately sends to|別アプリ確認後すぐに送信
提交真实委托|a real order|実際の注文
我会在个人|I will use my personal|個人の
模拟账户中复核|paper account to verify|模擬口座で確認
预约复核码|Schedule code|予約確認コード
暂不发单|Do not send yet|まだ発注しない
正在检查预约|Checking schedule|予約を確認中
加载中|Loading|読込中
人工复核|Manual review|手動確認
交易环境|Environment|取引環境
真实资金|Real money|実資金
网页只准备草稿|Drafts only here|この画面は下書きのみ
独立程序确认才会向|Separate confirmation required for|別アプリでの確認後に
发单|submit|発注
即时委托限常规时段|Immediate orders during regular hours|即時注文は通常時間のみ
定时请使用|For scheduling use|予約には
外部|External|外部
不受软件总额控制|outside app cap|アプリ上限の対象外
请选择买入或卖出|Choose buy or sell|売買を選択
美元限价|USD limit price|米ドル指値
仅常规时段限价单|Regular session limit only|通常時間の指値のみ
选择一种方式|Choose one method|方法を1つ選択
勿重复提交|Do not submit twice|二重発注禁止
导出|Export|出力
后需在|then use|次を使用
内导入并确认|to import and confirm|取込み確認
文件无法锁定账户|File cannot restrict account|ファイルで口座は固定不可
务必核对|Always check|必ず確認
是模拟还是真实环境|paper or live mode|模擬か実取引か
篮子订单|Basket orders|バスケット注文
即时限价|Immediate limit|即時指値
生成实盘复核码|Create live review code|実取引コード生成
生成独立复核码|Create review code|確認コード生成
有效期|Valid for|有効期間
网页不会发单|No order sent by this page|画面から発注なし
复核码需要另行启动|Review separately using|別途起動して確認
经过券商预检和手工确认才会发送|Broker preflight and manual confirmation required|証券事前審査と手動確認後に送信
只读时请选|For read-only choose|読取専用時は
即时委托休市|Closed for immediate orders|即時注文は時間外
请用预约下单|Use scheduling|予約注文を使用
我已核对真实资金订单参数|I checked the real-money order parameters|実資金の注文条件を確認済み
理解实盘风险|I understand live risk|実取引リスクを理解
我已核对参数|I reviewed the parameters|条件を確認済み
将在模拟账户中测试|I will test in paper mode|模擬口座でテスト
名义金额|Notional|想定金額
请输入最多两位小数的正数限价|Positive limit with up to two decimal places|正の指値を小数第2位までで入力
复核码|Review code|確認コード
本步不会提交委托|This step sends no orders|この段階では発注しません
已生成|Created|生成済み
尚未提交|Not submitted|未送信
选择对应账户|Choose matching account|対応口座を選択
打开文件|Open file|ファイルを開く
核对方向|Check side|売買を確認
数量|quantity|数量
限价与交易时段|limit and session|指値・時間帯
再自行决定是否提交|Decide whether to submit|送信するか判断
无法锁定交易环境|Cannot lock mode|取引環境は固定不可
不要把|Do not import|取込禁止
文件导入实盘|file into live|実取引にファイルを取込まない
不要在|Do not|禁止
中重复提交|submit twice|重複発注
即时实盘草稿|Immediate live draft|即時実取引下書き
前|before|前
在本机独立程序|In the separate local app|別のローカルアプリで
复核|Review|確認
只有你在终端明确确认并允许|Only explicit terminal confirmation and permission for|端末で明示確認し許可した場合のみ
交易后才会提交|trading submit the order|発注が実行されます
常规时段有效|Regular hours only|通常時間のみ有効
提交后在|After sending use|送信後は
查询和撤单|check and cancel|照会と取消
请勿重复下单|Do not duplicate orders|二重発注禁止
复核码已生成|Review code created|確認コード生成済み
分钟内在项目目录双击|min to double-click in project folder|分以内にプロジェクトでダブルクリック
先看|First check|先に確認
预检和费用|preflight and fees|事前審査と費用
再决定是否输入完整确认文字|then decide whether to confirm exactly|確認文を入力するか判断
回车取消|Enter cancels|Enterで中止
手动确认后会向|Manual confirmation sends to|手動確認後に送信
发送|Send|送信
如回报不明|If uncertain|応答不明時
查询委托|check orders|注文を照会
切勿重发|Never resend|再送禁止
AI 模拟|AI Paper|AI 模擬
AI 学习|AI Learning|AI 学習
AI 实盘|AI Live|AI 実取引
AI 模拟账户|AI paper account|AI 模擬口座
AI 判断记录|AI decisions|AI 判断履歴
AI 模拟买入成交|AI paper buy fills|AI 模擬買い約定
IBKR 买入成交|IBKR buy fills|IBKR 買付約定
美股工作台 · Self-Evolving Trader|US Desk · Self-Evolving Trader|米国株 · Self-Evolving Trader
AI 研判|AI Research|AI 分析
语言|Language|言語
界面语言|Language|表示言語
切换立即生效。历史记录和模型原文保留原语言。|Applies immediately. History and model responses keep their original language.|即時反映します。履歴とモデルの回答は原文を保持します。
尚无已结算的 AI 成交。|No settled AI fills yet.|集計可能な AI 約定はまだありません。
仅 AI 模拟账本。手动买卖、挂单和历史练习均不计入。|AI paper fills only. Manual trades, pending orders and historical drills are excluded.|AI 模擬口座の約定のみ。手動取引、未約定、履歴演習は除外します。
仅本机匹配的 AI 实盘成交，按独立额度估算。离线、手动交易和其他渠道不计入，请与 TWS 核对。|Based on locally matched AI executions and the live budget. Check TWS for other trades and any missing fills.|本機で照合した AI 約定と実取引枠から推計。その他の取引や約定漏れは TWS で確認してください。
表现有没有改善？|Is performance improving?|成績は改善したか？
最近 20 笔|Latest 20|直近20件
此前 20 笔|Previous 20|その前の20件
全部历史 · 完整交易|All time · Round trips|全期間・往復取引
SPY · 标普 500 代理|SPY · S&P 500 proxy|SPY · S&P 500 代替
近 21 个交易日|Last 21 sessions|直近21営業日
近 63 个交易日|Last 63 sessions|直近63営業日
近 252 个交易日|Last 252 sessions|直近252営業日
策略 − 基准|Strategy − benchmark|戦略 − 基準
单笔均值按每笔平仓盈亏除以买入金额，再取平均。两个阶段的差异也可能来自行情和仓位变化。|Mean return averages closed P/L divided by purchase cost for each round trip. Market conditions and position sizing can also explain differences.|1取引の平均は、各決済損益を買付金額で割った値の平均です。相場やポジションサイズの変化も差の要因になります。
回看选股依据、相似案例与实际执行结果|Review past decisions, similar cases and execution outcomes|選定根拠、類似事例、実際の結果を確認
根据当时保存的模型判断、证据和执行结果整理。买入信号不代表已成交。|Saved decisions, evidence and results. A buy signal is not a fill.|保存時点の判断と根拠、実行結果です。買いシグナルは約定を意味しません。
登录 Windows 后启动到右下角托盘。切换立即生效，不更改定时模拟或实盘权限。|Launch in the tray after Windows sign-in. This does not change scheduled scans or live permissions.|Windows ログイン時にトレイで起動。定期分析や実取引の許可には影響しません。
模型与模拟参数一起保存，实盘保护单独保存。网页不能解锁实盘。|Save model and paper settings together. Live protection is separate. This page cannot unlock live trading.|モデルと模擬設定は一緒に保存します。実取引の保護設定は別です。この画面から実取引は解除できません。
返回 AI 模拟 →|Back to AI Paper →|AI 模擬へ戻る →
保存不会开启自动分析。定时任务如已开启将暂停，已有挂单及保护价保持不变。|Saving pauses scheduled scans. Existing orders and protective levels remain unchanged.|保存すると定期分析は停止します。既存注文と保護価格は維持されます。
定时每 30 分钟用高频模型，每 60 或 120 分钟及单次选股用日常模型。每轮只调用一个模型。单股研判与手动复盘单独计费。实盘使用授权时的模型设置。|30-minute scans use the frequent model. Hourly, two-hour and one-off scans use the daily model. Stock research and reviews are billed separately. Live sessions use the settings at authorization.|30分間隔は高頻度モデル、60分・120分および単発は通常モデルを利用します。個別分析とレビューは別料金です。実取引は許可時の設定を使用します。
未检测到 Claude 密钥|No Claude key|Claude キーなし
自动分析已关闭，保留持仓止盈止损|Scans off. Existing protections retained.|定期分析停止。既存の保護は維持。
尚未扫描|No scans yet|未スキャン
自动分析已开启|Auto scans on|定期分析オン
定时分析已启用，等待合适的收盘数据。|Waiting for the next eligible close.|定期分析は次の有効な確定足を待っています。
查看学习历史 →|Learning history →|学習履歴 →
更新时间|Updated|更新時刻
盈亏为正才算赢。|Only positive trades count as wins.|利益が正の取引だけを勝ちとします。`.split('\n').map(line=>line.split('|'));
const hantFrom='万与两个为义习买亏产仅从仓价优会传佣侧关内写冲决净准减几击划则创别务动势区单卖却历参双发变台号吗启响唤围国图场块处备复学实对导将尔尝带库应废开异张强归当录径态总户执扩扫护报拟择挂损换据撑数断无时显暂术机杂权杆条来标样档检残汇没测浏涨点状独环现电画盖盘码确碍离种税笔筛签篮类红约纽线练组终经结给绝统继续缓编网联胜脑荐获虚补观规视览触计订认让议记许设访证试话询该语说请读调败账贴费资赢趋跃车转轮软载较输过运还这进连迟适选钟钥销锁键长闭问间阶际险随页项须预频额风验齐',hantTo='萬與兩個為義習買虧產僅從倉價優會傳傭側關內寫沖決凈準減幾擊劃則創別務動勢區單賣卻歷參雙發變臺號嗎啟響喚圍國圖場塊處備復學實對導將爾嘗帶庫應廢開異張強歸當錄徑態總戶執擴掃護報擬擇掛損換據撐數斷無時顯暫術機雜權桿條來標樣檔檢殘匯沒測瀏漲點狀獨環現電畫蓋盤碼確礙離種稅筆篩簽籃類紅約紐線練組終經結給絕統繼續緩編網聯勝腦薦獲虛補觀規視覽觸計訂認讓議記許設訪證試話詢該語說請讀調敗賬貼費資贏趨躍車轉輪軟載較輸過運還這進連遲適選鐘鑰銷鎖鍵長閉問間階際險隨頁項須預頻額風驗齊';
