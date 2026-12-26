"use strict";
const showPerformance=(()=>{
  const root=$('performancePage');
  let account='sim',period='all',seq=0,data=null,limit=21;
  const pct=x=>x==null?'—':signed(x)+'%';
  const cash=x=>x==null?'—':(x>0?'+':'')+money(x);
  const tile=(label,value,sub,style='')=>'<div><span>'+label+'</span><strong class="'+style+'">'+value+'</strong><small>'+sub+'</small></div>';
  function graph(a){
    const host=$('pPlot'), pts=a.curve, w=Math.max(310,host.clientWidth),h=258,x0=12,x1=w-65,y0=14,y1=h-32;
    const vals=[0,...pts.flatMap(r=>[r.strategy,r.benchmark]).filter(v=>v!=null)];
    let low=Math.min(...vals),high=Math.max(...vals);
    const pad=Math.max((high-low)*.09,.05);
    low-=pad;high+=pad;
    const x=i=>x0+(x1-x0)*i/Math.max(1,pts.length-1);
    const y=v=>y0+(y1-y0)*(high-v)/(high-low);
    const zero=y(0);
    let svg='<svg width="100%" height="'+h+'" viewBox="0 0 '+w+' '+h+'" aria-hidden="true"><defs><linearGradient id="pFade" x2="0" y2="1"><stop stop-color="#53ddba" stop-opacity=".23"/><stop offset="1" stop-color="#53ddba" stop-opacity=".01"/></linearGradient></defs>';
    for(let i=0;i<=4;i++){
      const v=low+(high-low)*i/4;
      svg+='<path d="M'+x0+' '+y(v)+'H'+x1+'" stroke="#243444"/><text x="'+(x1+9)+'" y="'+(y(v)+4)+'">'+v.toFixed(high-low<4?2:1)+'%</text>';
    }
    svg+='<path d="M'+x0+' '+zero+'H'+x1+'" stroke="#758998" stroke-dasharray="4 5"/>';
    const ticks=w<530?3:5;
    for(const i of new Set(Array.from({length:ticks},(_,k)=>Math.round(k*(pts.length-1)/(ticks-1))))){
      const d=pts[i].day;
      svg+='<text x="'+x(i)+'" y="'+(h-8)+'" text-anchor="'+(i===0?'start':i===pts.length-1?'end':'middle')+'">'+(w<530?d.slice(5):d)+'</text>';
    }
    for(const [key,tint] of [['benchmark','#87a9ff'],['strategy','#59dcb4']]){
      if(pts[0][key]==null)continue;
      const points=pts.map((p,i)=>x(i)+','+y(p[key])).join(' ');
      if(key==='strategy')svg+='<polygon fill="url(#pFade)" points="'+x0+','+y1+' '+points+' '+x1+','+y1+'"/>';
      svg+='<polyline fill="none" stroke="'+tint+'" stroke-width="2.3" stroke-linejoin="round" points="'+points+'"/>';
      svg+='<circle cx="'+x1+'" cy="'+y(pts.at(-1)[key])+'" r="3.4" fill="'+tint+'"/>';
    }
    host.innerHTML=svg+'<line id="pCursor" y1="'+y0+'" y2="'+y1+'" stroke="#94a9c5" stroke-dasharray="3 3"/></svg>';
    const show=i=>{
      const t=pts[i];
      $('pCursor').setAttribute('x1',x(i));$('pCursor').setAttribute('x2',x(i));
      $('pStamp').textContent=t.day;
      $('pAIval').textContent=pct(t.strategy);
      $('pMarketVal').textContent=pct(t.benchmark);
      host.dataset.point=i;
    };
    host.onpointermove=e=>show(Math.max(0,Math.min(pts.length-1,Math.round((e.clientX-host.getBoundingClientRect().left-x0)/(x1-x0)*(pts.length-1)))));
    host.onpointerleave=()=>show(pts.length-1);
    host.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();show(Math.max(0,Math.min(pts.length-1,+host.dataset.point+(e.key==='ArrowLeft'?-1:1))))}};
    show(pts.length-1);
  }
  function table(a){
    const rows=a.rows.slice(0,limit);
    $('pRows').innerHTML=rows.map(r=>'<tr><td>'+r.day+'</td><td class="'+color(r.pnl)+'">'+cash(r.pnl)+'</td><td>'+pct(r.daily)+'</td><td>'+pct(r.cumulative)+'</td><td>'+pct(r.market)+'</td><td>'+pct(-r.drawdown)+'</td><td>'+r.wins+' / '+r.closed+'</td><td>'+money(r.equity)+'</td></tr>').join('');
    $('pMore').hidden=limit>=a.rows.length;
  }
  function render(a){
    const live=a.account==='live',empty=!a.rows.length;
    const market=a.benchmark==='SPX'?'S&P 500 · SPX':a.benchmark==='SPY'?'SPY · 标普 500 代理':'基准暂缺';
    const last=a.rows[0];
    $('pInfo').textContent=(live?'AI 实盘':'AI 模拟')+' · '+a.asof+' ET · USD';
    $('pMetrics').innerHTML=tile('区间盈亏',cash(a.profit),'最近交易日 '+cash(last?.pnl),color(a.profit))+
      tile('累计收益率',pct(a.rate),'基准收益 '+pct(a.market),color(a.rate))+
      tile('超额收益',a.excess==null?'—':signed(a.excess)+' pp','策略 − 基准',color(a.excess))+
      tile('平仓胜率',a.winRate==null?'—':fmt(a.winRate)+'%',a.wins+' / '+a.closed+' 笔盈利')+
      tile('最大回撤',a.drawdown==null?'—':fmt(a.drawdown)+'%','按日收盘净值',a.drawdown>0?'neg':'');
    $('pRange').textContent=a.fromDay+' → '+a.toDay;
    $('pMarket').textContent=market;
    $('pLegend').textContent=live?'AI 实盘':'AI 模拟';
    $('pNote').textContent=live?'仅本机匹配的 AI 实盘成交，按独立额度估算。离线、手动交易和其他渠道不计入，请与 TWS 核对。':'仅 AI 模拟账本。手动买卖、挂单和历史练习均不计入。';
    $('pEmpty').hidden=!empty;
    $('pEmpty').textContent=(a.pending?'当日成交将在收盘数据齐备后计入。':a.first?'所选区间暂无完整净值记录。':'尚无已结算的 AI 成交。')+(a.benchmark?'下图仅预览基准走势。':'');
    $('pGap').hidden=!a.missing;
    if(a.missing)$('pGap').textContent=a.missing.day+' · '+a.missing.symbols.join(', ')+' · 估值缺失，收益曲线暂未继续。';
    $('pPlot').hidden=empty&&!a.benchmark;
    $('pKey').hidden=$('pPlot').hidden;
    if(!$('pPlot').hidden)graph(a);
    $('pDays').hidden=empty;
    const col=s=>'<span>'+s.n+'</span><span>'+(s.winRate==null?'—':fmt(s.winRate)+'%')+'</span><span class="'+color(s.mean)+'">'+pct(s.mean)+'</span><span>'+cash(s.profit)+'</span>';
    $('pReview').innerHTML='<div><b>已平仓</b><span>笔数</span><span>胜率</span><span>单笔均值</span><span>盈亏</span></div><div><b>最近 20 笔</b>'+col(a.recent)+'</div><div><b>此前 20 笔</b>'+col(a.prior)+'</div>';
    $('pTake').textContent=a.samples<40?'样本不足，还需 '+(40-a.samples)+' 笔完整交易。':'胜率变化 '+signed(a.recent.winRate-a.prior.winRate)+' pp · 单笔均值变化 '+signed(a.recent.mean-a.prior.mean)+' pp';
    table(a);
  }
  async function refresh(reset=false){
    const id=++seq;
    if(reset){limit=21;data=null;$('pBody').hidden=true}
    $('pError').hidden=true;
    $('pRefresh').disabled=true;
    try{
      const a=await api('performance?account='+account+'&period='+period);
      if(seq!==id||location.hash!=='#performance')return;
      $('pBody').hidden=false;
      data=a;render(a);
    }catch(e){
      if(seq===id){$('pError').textContent=e.message;$('pError').hidden=false;$('pBody').hidden=true}
    }finally{if(id===seq)$('pRefresh').disabled=false}
  }
  function init(){
    root.innerHTML='<div class="row pageTitle"><div><h1>收益统计</h1><p class="muted" id="pInfo"></p></div><div class="pTools"><div id="pSwitch"><button data-book="sim" aria-pressed="true">AI 模拟</button><button data-book="live" aria-pressed="false">AI 实盘</button></div><select aria-label="统计区间" id="pPeriod"><option value="all">全部历史</option><option value="month">近 21 个交易日</option><option value="quarter">近 63 个交易日</option><option value="year">近 252 个交易日</option></select><button id="pRefresh">刷新统计</button></div></div>'+
      '<p class="warn" id="pError" hidden></p><div id="pBody" hidden><div id="pMetrics"></div><section class="panel"><div class="row"><h2>收益曲线</h2><span id="pRange" class="muted"></span></div>'+
      '<p class="muted" id="pNote"></p><p class="warn" id="pGap" hidden></p><p id="pEmpty" hidden></p><div id="pKey"><b id="pLegend"></b><strong id="pAIval"></strong><b id="pMarket"></b><strong id="pMarketVal"></strong><span id="pStamp"></span></div>'+
      '<div id="pPlot" tabindex="0" role="img" aria-label="累计收益对比，左右键查看各日数值"></div></section>'+
      '<section class="panel"><div class="row"><h2>表现有没有改善？</h2><span class="muted">全部历史 · 完整交易</span></div><div id="pReview"></div><p id="pTake"></p><p class="muted">单笔均值按每笔平仓盈亏除以买入金额，再取平均。两个阶段的差异也可能来自行情和仓位变化。</p></section>'+
      '<section id="pDays" class="panel"><h2>每日盈亏</h2><div class="tableArea"><table><thead><tr><th>交易日</th><th>当日盈亏</th><th>当日收益</th><th>累计收益</th><th>基准当日</th><th>回撤</th><th>盈利 / 平仓</th><th>策略净值</th></tr></thead><tbody id="pRows"></tbody></table></div><button id="pMore">显示更多</button></section>'+
      '<details class="panel"><summary>统计口径与限制</summary><p>纽约常规时段收盘后预留 20 分钟。首笔成交前仅预览基准。盈亏含浮动盈亏，未扣税费、佣金和模型费用，也未计股息或公司行动。拆股或成交缺失时请核对原始记录。</p><p>以策略额度加累计盈亏计算净值。调整额度按当日收盘前最后一次设置计入本金，逐日连乘收益率。回撤按区间内累计收益曲线从高点到低点计算。</p><p>同一股票从建仓到全部卖出算一笔，盈亏为正才算赢。标普 500 优先取 SPX 收盘价，缺失时整个区间改用 SPY 收盘价。超额收益用百分点表示。</p></details></div>';
    $('pSwitch').onclick=e=>{
      const el=e.target.closest('[data-book]');if(!el||account===el.dataset.book)return;
      account=el.dataset.book;for(const b of $('pSwitch').children)b.setAttribute('aria-pressed',String(b===el));
      $('pInfo').textContent='';refresh(true);
    };
    $('pPeriod').onchange=()=>{period=$('pPeriod').value;refresh(true)};
    $('pMore').onclick=()=>{limit+=42;table(data)};
    $('pRefresh').onclick=()=>refresh();
    let width=0;
    new ResizeObserver(()=>{const w=$('pPlot').clientWidth;if(data&&w&&w!==width){width=w;graph(data)}}).observe($('pPlot'));
    setInterval(()=>{if(location.hash==='#performance'&&!document.hidden)refresh()},60000);
  }
  return ()=>{if(!root.childElementCount)init();refresh(true)};
})();
