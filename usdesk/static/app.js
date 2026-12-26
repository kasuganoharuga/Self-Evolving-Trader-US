"use strict";
const $ = id => document.getElementById(id);
const safe = v => String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = x => Number(x).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
const money = x => (x<0?'−':'')+'$'+fmt(Math.abs(x));
const signed = x => (x>0?'+':'')+fmt(x);
const color = x=>x>0?'pos':x<0?'neg':'';
const nyTime=new Intl.DateTimeFormat("sv-SE",{timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit"});
const et=(ts,year=false)=>nyTime.format(new Date(ts*1000)).slice(year?0:5);
const n=id=>$(id).value?Number($(id).value):null;
const row=(k,v)=>'<div class="row"><span class="muted">'+k+'</span><span>'+v+'</span></div>';
const metric=(k,v,cls='')=>'<div><span>'+k+'</span><strong class="'+cls+'">'+v+'</strong></div>';
const tfNames={'30m':'30分','1h':'1小时','4h':'4小时','1d':'日线','1w':'周线'};
let state, data, stock, sym=localStorage.usSymbol||'AAPL', tf=tfNames[localStorage.usPeriod]?localStorage.usPeriod:'1d';
let seq=0, book='positions', side='buy', tab='ai', timer, asking=false, stateSeq=0;
const address=()=>encodeURIComponent(sym)+'/'+tf;
function notify(msg) {
  let t=$('toast');
  if($('modal').open) $('modal').append(t); else document.body.append(t);
  t.hidden=false;t.textContent=msg;clearTimeout(timer);timer=setTimeout(()=>t.hidden=true,4500);
}
async function api(path,body) {
  const res=await fetch('/api/'+path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Desk-Key':state.key},body:JSON.stringify(body)});
  const result=await res.json();
  if(!res.ok)throw new Error(result.error||'请求失败');
  return result;
}
async function busy(btn,fn,label='处理中…'){
  if(btn.disabled)return;
  let old=btn.textContent;btn.disabled=true;btn.textContent=label;
  try{await fn()}catch(e){notify(e.message)}finally{btn.disabled=false;btn.textContent=old}
}
window.addEventListener('unhandledrejection',e=>notify(e.reason?.message||'请检查本机服务'));
function spark(values) {
  const min=Math.min(...values), span=Math.max(...values)-min||1;
  const pts=values.map((v,i)=>[i*64/(values.length-1),24-(v-min)*21/span].join(',')).join(' ');
  return '<svg viewBox="0 0 64 28" width="68" aria-label="近24个交易日收盘价"><polyline points="'+pts+'" fill="none" stroke="'+(values.at(-1)>values[0]?'#59dcb4':'#ff8794')+'" stroke-width="1.5"/></svg>';
}
function watch(){
  const c=state.clock;
  $('lockLive').hidden=!state.live?.active;
  if($('liveStatus')&&state.live)$('liveStatus').textContent=state.live.active?'授权中 · '+state.live.role:'已锁定';
  $('clock').innerHTML='<i class="dot '+(c.open?'on':'')+'"></i>'+(c.open?'交易中 · 收市 ':'休市 · 下次开市 ')+et(c.next)+' ET';
  $('count').textContent=state.stocks.length+'/12';
  $('broker').innerHTML='<i class="dot '+(state.connected?'on':'')+'"></i>IBKR '+(state.connected?(state.port===7496?'Live 行情':'Paper 行情'):'行情');
  $('list').innerHTML=state.stocks.map(s=>'<button data-s="'+safe(s.symbol)+'" class="stock '+(s.symbol===sym?'active':'')+'"><div><b>'+safe(s.symbol)+'</b><small>'+safe(s.venue)+(s.stale?' · 待更新':'')+'</small></div>'+spark(s.spark)+'<div class="right mono">'+fmt(s.price)+'<span class="'+color(s.change)+'">'+signed(s.change)+'%</span></div></button>').join('');

  if(data&&stock)stamp();
  $('refresh').textContent=state.connected?'更新当前行情':'查看连接状态';
  $('sync').textContent=(state.connected?'自动更新 · '+state.port:state.port?'等待 TWS · '+state.port:'本地快照')+(stock?' · '+et(stock.received)+' ET':'');
  if(stock){
    const q=stock.quote;
    const timing=stock.historyDelayed?'延迟行情':'行情可能延迟';
    if(q?.minuteEnd){
      $('lastQuote').textContent='TWS 1 分钟收盘 '+money(q.price)+' · 延迟参考 · '+et(q.minuteEnd,true)+' ET';
    }else if(q){
      const at=q.tick?' · 成交 '+et(q.tick,true)+' ET':q.received?' · 接收 '+et(q.received,true)+' ET':'';
      const age=q.received&&state.clock.now-q.received>180?' · 暂无新报价':'';
      $('lastQuote').textContent='TWS 最近价 '+money(q.price)+' · '+q.kind+at+age+' · 主图使用收盘价';
    }else{
      $('lastQuote').textContent=state.connected?'TWS 已连接 · '+(state.clock.open?'等待盘中报价':'休市')+' · '+timing+'，显示已收盘 K 线':'主图为 IBKR 收盘数据 · '+(state.port?'等待 TWS 连接':'自动更新已暂停');
    }
  }
  if($('feedMsg'))$('feedMsg').textContent=state.feed;
  if($('feedSource'))$('feedSource').textContent=state.connected?(state.port===7496?'本机 Live · ':'本机 Paper · ')+state.port:'本地缓存';

}
async function load(force=false,reset=false) {
  const epoch=++stateSeq;
  const s=await api('state'); if(epoch!==stateSeq)return;
  let old=stock;const changedModel=state&&state.model!==s.model;state=s;
  if(!s.stocks.some(x=>x.symbol===sym))sym=s.stocks[0]?.symbol||'';
  stock=s.stocks.find(x=>x.symbol===sym);watch();portfolio();
  if(!stock){$('name').textContent='请选择更新方式 添加股票';$('ask').disabled=true;$('place').disabled=true;return}
  if(force||changedModel||!data||old?.symbol!==sym||stock.received!==old?.received)await show(reset);
  else{estimate();warnings()}
}
function setTab(name){
  tab=name;
  document.querySelectorAll('[data-tab]').forEach(el=>{const on=el.dataset.tab===tab;el.classList.toggle('active',on);$(el.dataset.tab).hidden=!on});
  if(name!=='play')candles.setMarkers([]);
  if(name==='trade')estimate();
}
function modal(title,html){
  $('modalTitle').textContent=title;$('modalContent').innerHTML=html;
  if(!$('modal').open)$('modal').showModal();
}
$('dismiss').onclick=()=>$('modal').close();
$('modal').onclose=()=>{document.body.append($('toast'));$('toast').hidden=true};
const container=$('chart'), L=LightweightCharts;
const chart=L.createChart(container,{
  autoSize:true,layout:{background:{color:'#101925'},textColor:'#899eb6',fontSize:11},
  grid:{vertLines:{color:'#182331'},horzLines:{color:'#202c3b'}},
  rightPriceScale:{borderVisible:false,scaleMargins:{top:.06,bottom:.24}},
  timeScale:{borderColor:'#263346',rightOffset:3,tickMarkFormatter:t=>tf==='1d'||tf==='1w'?et(t).slice(0,5):et(t)},
  localization:{timeFormatter:t=>et(t,true)+' ET'},
  crosshair:{mode:0,vertLine:{color:'#8396ab'},horzLine:{color:'#8396ab'}}
});
const up='#4bd5ae',down='#fa788a';
const candles=chart.addCandlestickSeries({upColor:up,downColor:down,wickUpColor:up,wickDownColor:down,borderVisible:false});
const ema=chart.addLineSeries({color:'#eab35b',lineWidth:2,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false});
const vol=chart.addHistogramSeries({priceFormat:{type:'volume'},priceScaleId:'vol',lastValueVisible:false,priceLineVisible:false});
vol.priceScale().applyOptions({scaleMargins:{top:.815,bottom:0}});
let index=new Map();
function stamp(){
  $('asof').textContent=stock.source+' · '+et(data.asof,true)+' ET 收盘 · '+data.rows.length+' 根'+(stock.historyDelayed?' · 延迟数据':state.connected?' · 可能延迟':'')+(state.connected?'':' · 本地快照');
}
function ohlc(r){
  if(!r)return;
  $('ohlc').innerHTML=et(r.time).slice(0,5)+' &nbsp;开 '+fmt(r.open)+' 高 '+fmt(r.high)+' 低 '+fmt(r.low)+' 收 '+fmt(r.close)+' &nbsp;量 '+(r.volume/1e4).toFixed(1)+'万'+(r.ema?' <span class="gold"> EMA20 '+fmt(r.ema)+'</span>':'');
}
chart.subscribeCrosshairMove(e=>ohlc(index.get(e.time)||data?.rows.at(-1)));
function fit(){
  if(data)chart.timeScale().setVisibleLogicalRange({from:Math.max(0,data.rows.length-(container.clientWidth<460?40:78)),to:data.rows.length+2});
}
$('fit').onclick=fit;
function warnings(){
  if(!data||!stock)return;
  let notes=[];
  if(stock.issue)notes.push(stock.issue);
  if(stock.stale)notes.push('行情已过期，暂停新挂单。请更新 IBKR 快照。');
  const adj=data.rows.filter(x=>x.adjusted).length;
  if(adj)notes.push('有 '+adj+' 根的高低价已扩至包含开收盘价。');
  const gaps=data.rows.filter((v,i,a)=>i&&Math.abs(v.open/a[i-1].close-1)>.25);
  if(gaps.length)notes.push('历史含超过 25% 的跳空，请核对公司行动。');
  $('warn').hidden=!notes.length;$('warn').textContent=notes.join(' ');
}
async function show(reset=true){
  if(!stock)return;
  const id=++seq, key=address();
  const d=await api('chart/'+key);
  if(id!==seq||key!==address())return;
  data=d;localStorage.usSymbol=sym;localStorage.usPeriod=tf;
  $('ticker').textContent=sym;$('venue').textContent=stock.venue+' · USD';
  $('name').textContent=stock.name;
  $('price').textContent=money(d.price);
  $('change').innerHTML='<span class="'+color(d.change)+'">'+signed(d.price-d.prev)+' ('+signed(d.change)+'%)</span> · 较上根';
  $('tfs').innerHTML=Object.entries(tfNames).map(([k,v])=>'<button class="'+(k===tf?'active':'')+'" data-tf="'+k+'">'+v+'</button>').join('');
  stamp();
  index=new Map(d.rows.map(r=>[r.time,r]));
  candles.setMarkers([]);candles.setData(d.rows);
  ema.setData(d.rows.filter(r=>r.ema).map(r=>({time:r.time,value:r.ema})));
  vol.setData(d.rows.map(r=>({time:r.time,value:r.volume,color:r.close>=r.open?'#307867':'#904754'})));
  ohlc(d.rows.at(-1));if(reset)fit();warnings();
  $('metrics').innerHTML=metric('EMA 20',fmt(d.ema),'gold')+metric('RSI 14',fmt(d.rsi))+metric('ATR 14',fmt(d.atr))+metric('相对量 / 分钟',d.volume==null?'—':fmt(d.volume)+'×');
  $('trend').textContent=tfNames[tf]+' · '+d.bias;
  $('trendDetail').innerHTML='<p>收盘价'+(d.price>d.ema?'高于':'低于')+' 20 周期均线 '+fmt(Math.abs(d.price/d.ema-1)*100)+'%。'+(d.context?tfNames[d.higher]+'趋势'+d.context+'。':'')+'近 20 根区间位置 '+d.pos+'%。</p>';
  $('range').innerHTML='<div class="track"><div class="knob" style="left:'+d.pos+'%"></div></div>'+row('支撑参考 '+fmt(d.low),'阻力参考 '+fmt(d.high));
  $('bars').max=Math.min(120,d.rows.length-25);$('bars').value=Math.min(n('bars')||10,+$('bars').max);
  document.querySelectorAll('.instrument').forEach(e=>e.textContent=sym+' · '+tfNames[tf]);
  if(reset){$('kind').value='limit';$('limit').value=stock.paper_ref.toFixed(2);$('target').value=$('stop').value='';$('qty').value=1;setSide('buy')}
  data.key=key;
  $('result').innerHTML='';report();estimate();
}
function report(){
  const a=data.note?.model===state.model?data.note:null;
  $('verdict').innerHTML=a?'<span class="tag">'+safe(a.view)+'</span>':'';
  $('report').innerHTML=a?'<p class="summary">'+safe(a.summary)+'</p><h3>观察条件</h3><p>'+safe(a.trigger)+'</p><h3>风险与失效条件</h3><p>'+safe(a.risk)+'</p>':'<p>结合当前周期与可用的大周期，分析趋势、量能、模拟入场条件和风险。只分析已收盘的 K 线。</p>';
  $('ask').hidden=!!a;$('ask').disabled=!state.claude||asking;
  $('ask').textContent=asking?'Claude 分析中…':state.claude?'用 Claude 分析 '+sym:'未检测到 Claude 密钥';
  $('model').textContent=state.model+(a?' · '+et(a.created,true)+' ET 生成 · 已缓存':' · 按次计费，仅发送相对指标，结果自动缓存');
}
$('ask').onclick=async()=>{
  if(data?.key!==address())return notify('请等图表加载完成');
  const key=address();asking=true;report();
  try{const a=await api('analysis/'+key,{});if(address()===key&&data.asof===a.asof)data.note=a}
  finally{asking=false;report()}
};
$('draft').onclick=()=>setTab('trade');
$('actions').onclick=e=>{if(e.target.dataset.tab)setTab(e.target.dataset.tab)};
$('tfs').onclick=async e=>{if(e.target.dataset.tf){tf=e.target.dataset.tf;await show()}};
$('list').onclick=async e=>{const s=e.target.closest('[data-s]');if(s){sym=s.dataset.s;await load(true,true)}};
const sideName={buy:'买入',sell:'卖出',protect:'卖出保护',reject:'拒单'};
function setSide(x){
  side=x;
  document.querySelectorAll('[data-side]').forEach(b=>b.classList.toggle('active',b.dataset.side===x));
  $('protection').hidden=side==='sell';$('stop').disabled=$('target').disabled=side==='sell';
  $('place').textContent='确认模拟'+sideName[side];
  estimate();
}
function estimate(){
  if(!stock||!data)return;
  const b=state.account, q=n('qty')||0, px=$('kind').value==='limit'?n('limit'):stock.paper_ref;
  $('available').textContent='可用 '+money(b.available/100)+' · 持有 '+(b.positions[sym]?.qty||0)+' 股';
  $('lp').hidden=$('limit').disabled=$('kind').value!=='limit';
  $('estimate').innerHTML=row('30 分钟参考价',money(stock.paper_ref))+row('估算金额',money(px*q))+(side==='buy'&&n('stop')?row('止损价差 × 股数',money((px-n('stop'))*q)):'');
  $('next').textContent=stock.stale?'行情过期，已暂停挂单。':(state.connected?'已连接 TWS 行情，仅本地模拟撮合。':'挂单将在下次导入新的已收盘行情后结算。')+'止损遇跳空可能超出估算。';
  $('place').disabled=stock.stale;
}
$('trade').oninput=estimate;
$('sides').onclick=e=>{if(e.target.dataset.side)setSide(e.target.dataset.side)};
$('atr').onclick=()=>{
  const base=$('kind').value==='limit'?n('limit'):stock.paper_ref;
  if(base<=1.5*data.atr)return notify('参考价太低，请手动设置');
  $('stop').value=(base-1.5*data.atr).toFixed(2);$('target').value=(base+3*data.atr).toFixed(2);estimate();
  notify(tfNames[tf]+' ATR · 止损 1.5 倍，止盈 3 倍，可手动修改');
};
$('trade').onsubmit=async e=>{
  e.preventDefault();
  if(data?.key!==address()||!stock||stock.symbol!==sym)return notify('请等当前品种加载完成');
  const req={symbol:sym,side,qty:n('qty'),limit:$('kind').value==='limit'?n('limit'):null,stop:side==='buy'?n('stop'):null,target:side==='buy'?n('target'):null};
  await busy($('place'),async()=>{
    await api('paper/place',req);book='orders';await load();notify('已写入本地模拟挂单，未发送至券商');
  });
};
function portfolio(){
  const b=state.account,profit=(b.equity-b.initial)/100;
  $('balances').innerHTML=metric('账户净值',money(b.equity/100))+metric('可用现金',money(b.available/100))+metric('已实现盈亏',money(b.realized/100),color(b.realized))+metric('总盈亏',money(profit),color(profit));
  document.querySelectorAll('[data-book]').forEach(el=>el.classList.toggle('active',el.dataset.book===book));
  let heads,body,hint;
  if(book==='positions'){
    heads=['品种','股数','成本价','估值价','市值','浮动盈亏'];
    body=Object.entries(b.positions).map(([s,p])=>[safe(s),p.qty,fmt(p.cost/p.qty/100),fmt(p.mark),money(p.value/100),'<span class="'+color(p.pnl)+'">'+money(p.pnl/100)+'</span>']);
    hint='暂无持仓。可用历史回放先试一笔，或在模拟交易中挂单。';
  }else if(book==='orders'){
    heads=['品种','类型','股数','限价','止损 / 止盈','等待的 K 线 (ET)','操作'];
    const px=x=>x?fmt(x/100):'—';
    body=b.orders.map(o=>[safe(o.symbol),sideName[o.side],o.qty,px(o.limit),px(o.stop)+' / '+px(o.target),o.issue?safe(o.issue):et(o.after),'<button data-cancel="'+o.id+'">撤销</button>']);
    hint='暂无模拟挂单';
  }else{
    heads=['K 线 (ET)','品种','方向','股数','成交价','原因','已实现盈亏'];
    body=b.trades.map(t=>[et(t.time,true),safe(t.symbol),sideName[t.side],t.qty,t.side==='reject'?'—':fmt(t.price/100),safe(t.reason),money(t.pnl/100)]);
    hint='暂无模拟成交';
  }
  $('ledger').innerHTML=body.length?'<table><thead><tr>'+heads.map(k=>'<th>'+k+'</th>').join('')+'</tr></thead><tbody>'+body.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>':'<div class="empty">'+hint+'</div>';
}
$('ledgerTabs').onclick=e=>{if(e.target.dataset.book){book=e.target.dataset.book;portfolio()}};
$('ledger').onclick=async e=>{
  if(e.target.dataset.cancel){
    if(!deskLang.confirm('撤销这张本地模拟单？若为保护单，持仓仍会保留。'))return;
    await api('paper/cancel/'+e.target.dataset.cancel,{});await load()
  }
};
$('play').onsubmit=async e=>{
  e.preventDefault();const key=address();
  if(data?.key!==key)return notify('请等图表加载完成');
  $('result').innerHTML='';candles.setMarkers([]);
  const r=await api('replay/'+key,{count:n('bars'),qty:n('units'),stop_atr:n('distance'),reward:n('reward')});
  if(address()!==key||tab!=='play')return;
  $('result').innerHTML='<div class="box">'+row('起点收盘',et(r.start,true))+row('起点趋势',r.bias)+row('止损 / 止盈',fmt(r.stop)+' / '+fmt(r.target))+r.trades.map(t=>row(et(t.time)+' · '+sideName[t.side],t.reason+(t.side==='reject'?'':' '+fmt(t.price/100)))).join('')+row('单笔盈亏','<b class="'+color(r.pnl)+'">'+money(r.pnl/100)+'</b>')+'</div>';
  fit();
  chart.timeScale().setVisibleLogicalRange({from:Math.max(0,data.rows.length-Math.max(36,r.count+6)),to:data.rows.length+2});
  candles.setMarkers(r.trades.filter(t=>t.side!=='reject').map(t=>({time:t.time,position:t.side==='buy'?'belowBar':'aboveBar',color:t.side==='buy'?up:down,shape:t.side==='buy'?'arrowUp':'arrowDown',text:t.side==='buy'?'买入':t.reason})));
};
function broker(toAdd=''){
  const tick=toAdd||sym||'AAPL';
  const symbols=[...new Set([...state.stocks.map(x=>x.symbol),tick])];
  modal('IBKR 行情与连接','<div class="box">'+row('行情方式','<span id="feedSource">'+(state.connected?(state.port===7496?'本机 Live · ':'本机 Paper · ')+state.port:'本地缓存')+'</span>')+row('行情模块','只读 · 不发单')+(stock?row(safe(stock.symbol)+' 历史数据',stock.historyDelayed?'延迟行情':'可能延迟'):'')+'<p class="muted" id="feedMsg">'+safe(state.feed)+'</p>'+'</div>'+
    '<h3>TWS 自动更新</h3>'+
    '<p>行情模块始终只读。交易权限以 TWS 客户端设置为准，工作台不会更改该设置。接收行情时建议保留只读 API，限制仅本机连接。</p>'+
    '<select aria-label="行情端口" id="port"><option value="7496">TWS Live · 7496 · 仅读行情</option><option value="7497">TWS Paper · 7497</option><option value="4002">IB Gateway Paper · 4002</option></select>'+
    '<button class="wide primary" id="test">只读测试并保存设置 · '+safe(tick)+'</button><div id="probe"></div>'+
    '<button id="enableFeed" class="wide">保存端口并自动重连</button>'+(state.port?'<button class="wide" id="logout">停止自动更新</button>':'')+
    '<p class="muted">只接受与端口匹配的单个个人账户，拒绝 Demo。保存设置后自动重连。无报价时显示已收盘行情，分析和模拟撮合只用已收盘 K 线。</p>'+
    '<a target="_blank" rel="noreferrer" href="https://www.interactivebrokers.com/en/trading/tws.php">IBKR Trader Workstation ↗</a>'+
    '<div class="divider"></div><h3>备用方式 · 手动更新</h3><p>保留 OpenAI 连接。仅在需要手动导入时，将请求发到可访问本机的 Codex 对话，并选用 IBKR 插件。</p>'+
    '<button class="wide" id="copy">复制更新请求 · '+safe(symbols.join(' / '))+'</button><div id="request"></div>');
  $('port').value=String(state.port||7497);
  $('copy').onclick=async()=>{
    const text='请用已连接的 Interactive Brokers (IBKR) 插件只读更新美股工作台的 '+symbols.join('、')+'，按 项目根目录下 usdesk/IBKR_IMPORT.md 的格式导入本机。只取真实常规时段行情，不更换授权，不创建订单或交易指令。';
    try{await navigator.clipboard.writeText(text);notify('已复制，粘贴到 Codex 对话即可')}
    catch{$('request').textContent=text}
  };
  $('test').onclick=()=>busy($('test'),async()=>{
    const r=await api('ibkr/test/'+encodeURIComponent(tick)+'/'+$('port').value,{});
    sym=r.symbol;await load(true,true);broker();
    $('probe').innerHTML='<div class="box">'+row('只读测试',safe(r.symbol)+' · '+safe(r.venue))+row('合约 ID',safe(r.conid))+row('最近半小时收盘',money(r.price))+row('时间 ET',et(r.end,true))+'</div>';
  },'正在读取 TWS…');
  $('enableFeed').onclick=async()=>{await api('ibkr/auto/'+$('port').value,{});await load(true);broker();notify('已保存自动更新设置')};
  if($('logout'))$('logout').onclick=async()=>{await api('ibkr/disconnect',{});await load(true);broker()};
}
$('lockLive').onclick=async()=>{
  await api('live/lock',{confirm:true});
  await load();
  notify('实盘已锁定。已送交券商的委托请在 TWS 撤销。');
};
$('broker').onclick=()=>broker();
$('refresh').onclick=()=>{if(!state.connected)return broker();busy($('refresh'),async()=>{
  await api('refresh/'+sym,{});await load(true);notify('IBKR 行情已更新');
},'更新中…')};
$('add').onclick=()=>{
  modal('管理自选股','<form id="addForm"><label>美国上市股票或 ETF<input id="code" placeholder="例如 TSLA" required maxlength="8" autocomplete="off"></label><button class="wide primary">'+(state.connected?'添加并获取行情':'先连接 IBKR')+'</button></form>'+
  '<div class="divider"></div>'+state.stocks.map(s=>row(safe(s.symbol)+' · '+safe(s.venue),'<button class="plain" data-drop="'+safe(s.symbol)+'">移除</button>')).join(''));
  $('addForm').onsubmit=e=>{e.preventDefault();busy(e.submitter,async()=>{
    const s=$('code').value.toUpperCase().trim();
    if(!/^[A-Z]{1,6}([. ][A-Z])?$/.test(s))return notify('请检查代码');
    if(!state.connected)return broker(s);
    const r=await api('refresh/'+encodeURIComponent(s),{});sym=r.symbol;$('modal').close();await load(true,true);
  },'正在查询 IBKR…')};
  document.querySelectorAll('[data-drop]').forEach(btn=>btn.onclick=async()=>{
    await api('remove/'+btn.dataset.drop,{});$('modal').close();await load(true,true)
  });
};
$('guide').onclick=()=>modal('使用说明','<h3>01 · 查看真实行情</h3><p>左侧显示相对前一交易日的涨跌幅和近 24 个交易日的走势。主图显示当前周期收盘价，相对上一根 K 线计算涨跌。图表使用纽约时间 ET，预约同时显示墨尔本时间。数据来自 IBKR，仅限本人使用。</p>'+
 '<h3>02 · 分析</h3><p>本地指标仅用已收盘数据。支撑和阻力取近 20 根最低、最高价。点击 Claude 分析会发送相对指标，不发账户、订单、股票代码或原始报价。结果按周期缓存，切换周期需另行发起。</p>'+
 '<h3>03 · 试一笔</h3><p>现在就能用历史回放。模拟账户另有 100,000 美元现金，按提交后下一根完整的 30 分钟线撮合。模拟订单不会发送给 IBKR。若同根触及止损和止盈，按已知开盘跳空优先，其余先计止损。</p>'+
  '<h3>04 · 更新数据</h3><p>通过 IBKR 插件导入或本机只读 TWS 更新。常规时段 K 线结束 20 分钟后才参与计算，若上游延迟更长则继续等待。手动模拟挂单跨日有效。历史断档、拆并股等请核对。模拟未含分红、公司行动、税费、点差、滑点和部分成交。</p>'+
  '<h3>05 · AI 模拟</h3><p>先在「设置」选择模型、资金上限、扫描频率和风险参数。单次选股与定时分析都可能产生独立模拟委托。定时默认关闭，已有挂单仍会撮合。点「暂停并撤回」可撤掉未成交买单，保留持仓和保护价。历史练习整理经验卡，不调用 Claude。策略复盘需手动确认，按模型用量计费。</p>'+
 '<h3>06 · AI 学习</h3><p>在「判断记录」展开选股理由、风险与处理结果。「学习历史」展示历史练习和已平仓的模拟案例。查买入数量和价格时，在「模拟买卖」或「实盘回报」筛选「已买入」。只有匹配的逐笔回报才计入实盘成交，完整记录请到 TWS 核对。浏览历史不调用模型。</p>'+
 '<h3>07 · 实盘与预约</h3><p>实盘额度单独保存，网页不能解锁。券商订单支持即时限价买卖，预约下单可在澳洲白天预设夜间委托。单笔和 AI 会话须在独立程序分别确认。AI 实盘买单附带常规时段止损止盈。隔夜复核限授权有效期。手动买单可在设置中选配。只读 API 会阻止发单，已发出的订单请在 TWS 核对和撤销。</p>'+
 '<h3>08 · 开机自启</h3><p>桌面版「设置 → 开机自启」的开关即时生效。登录 Windows 后自动进入托盘，单击图标恢复。沿用原有定时模拟设置，交易时段可能产生模型费用。TWS 仍需单独登录，实盘不会自动解锁。</p>');
async function boot(){
  await load(true,true);
  setInterval(()=>{if(!document.hidden)load()},5000);
}
boot();
