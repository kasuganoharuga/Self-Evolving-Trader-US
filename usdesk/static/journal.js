"use strict";
const showLearningJournal=(()=>{
  const areas={decisions:'判断记录',cards:'学习历史',sim:'模拟买卖',live:'实盘回报',events:'运行日志'};
  const modes={
    decisions:{selection:'模拟选股',note:'单股研判',review:'策略复盘',live:'实盘分析',BUY:'买入信号',WATCH:'观察信号',EXIT:'退出信号'},
    cards:{历史练习:'历史练习',模拟平仓:'模拟平仓',profit:'盈利案例',loss:'亏损案例',archived:'已归档'},
    sim:{ai:'AI 模拟账户',manual:'手动模拟账户',pending:'挂单与保护单',buy:'已买入',sell:'已卖出',rejected:'拒单'},
    live:{fill:'逐笔成交',buy:'已买入',sell:'已卖出',receipt:'委托回报'},events:{}
  };
  const hints={
    decisions:'根据当时保存的模型判断、证据和执行结果整理。买入信号不代表已成交。',
    cards:'时间为案例结果已知时刻。R 是相对初始风险的盈亏倍数。历史练习独立于模拟收益。',
    sim:'挂单排在前面。AI 和手动账户分别记账，仅成交记录代表模拟买卖已经发生。',
    live:'仅展示本程序收到并核对的 IBKR 回报。委托不等于成交，离线期间或其他渠道的交易请到 TWS 核对。',
    events:'记录自动分析、练习、暂停、成交和异常。所有时间均按纽约当地时间显示。'
  };
  const root=$('journalPage');
  let area='decisions',number=1,seq=0,last='',wait=null,models={};
  const date=t=>et(t,true)+' ET';
  const tag=(t,k='')=>'<span class="tag '+k+'">'+safe(t)+'</span>';
  const text=t=>'<p>'+safe(t||'—')+'</p>';
  const cents=x=>x==null?'—':money(x/100);
  const names={BUY:'买入',EXIT:'退出',WATCH:'观察',buy:'买入',sell:'卖出',reject:'拒单',protect:'持仓保护',SELL:'卖出'};
  const signal={BUY:'买入信号',EXIT:'退出信号',WATCH:'观察'};
  const cause={sl:'止损',tp:'止盈',time:'到期',exit:'主动退出'};
  const stat=(a,b)=>'<div><span class="muted">'+safe(a)+'</span><strong>'+safe(b)+'</strong></div>';
  const cells=items=>'<div class="jFacts">'+items.filter(x=>x[1]!=null).map(x=>stat(x[0],x[1])).join('')+'</div>';
  const keyText=(k,t)=>t?'<div class="jPara"><span>'+safe(k)+'</span>'+text(t)+'</div>':'';
  const meta=r=>cells([['分析模型',models[r.model]||r.model],['行情截至',r.asof?date(r.asof):null],
    ['输入 / 输出 tokens',r.tokens?.join(' / ')],['估算费用',r.usd!=null?'$'+r.usd.toFixed(4):null]]);
  function report(r){
    if(r.kind==='review')return ['策略复盘',tag('仅分析'),r.evidence,
      meta(r)+keyText('主要证据',r.evidence)+keyText('策略风险',r.weakness)+keyText('下一组实验',r.experiment)];
    if(r.kind==='note')return [r.symbol+' · '+r.tf+' 研判',tag(r.view,r.view==='看多'?'good':''),r.summary,
      meta(r)+keyText('技术依据',r.summary)+keyText('触发条件',r.trigger)+keyText('失效条件与风险',r.risk)];
    const list=r.picks.map(p=>'<div class="jPick"><div><strong>'+safe(p.symbol)+'</strong> '+
      tag(signal[p.action]||p.action,p.action==='BUY'?'good':p.action==='EXIT'?'exit':'')+'</div><div>'+
      text(p.reason)+'<div class="jOutcome">'+safe(p.result)+(p.cases?' · 参考 '+p.cases+' 条经验':'')+'</div></div></div>').join('');
    const sym=$('jSymbol').value.trim().toUpperCase();
    const mode=$('jMode').value;
    const chosen=r.picks.find(p=>p.symbol.startsWith(sym)&&(!signal[mode]||p.action===mode));
    const title=(r.kind==='live'?'实盘分析':r.manual?'单次选股':'定时选股')+' · '+r.symbols.length+' 只';
    return [title,tag(chosen?chosen.symbol+' '+signal[chosen.action]:sym?'仅参与比较':'暂时观望',chosen?.action==='BUY'?'good':''),r.summary,
      meta(r)+keyText('本轮判断',r.summary)+list+
      '<div class="jFoot">比较范围　'+r.symbols.map(s=>safe(s)).join('　')+'</div>'+
      (r.sources?'<div class="jFoot">'+safe(r.sources.join(' · '))+'　参考 '+(r.recalled||0)+' 条案例</div>':'')];
  }
  function card(r){
    const x=r.labels;
    const detail=cells([['决策依据截至',date(r.asof)],['周期',r.interval],['短线 RSI',r.short?.[0]],['距 EMA20',r.short?.[1]!=null?r.short[1]+' ATR':null],
      ['最大有利波动',x.mfe_R!=null?x.mfe_R+' R':null],['最大不利波动',x.mae_R!=null?x.mae_R+' R':null],
      ['障碍标签',cause[x.tb_label]],['计入标签的第几根线',x.tb_bar]])+
      keyText('入场理由',r.reason)+
      '<p class="jFoot">'+(r.archived?'已归档，不参与检索。':'已收录，后续会按行情类型和相似度筛选。')+
      (r.source==='历史练习'?' 这是历史限价回放，未产生模拟或实盘订单。':' 来自已完成的 AI 模拟交易。')+'</p>';
    return [r.symbol+' · '+r.cycle,tag((r.result>0?'+':'')+r.result.toFixed(2)+' R',r.result>0?'good':r.result<0?'exit':''),
      [r.source,cause[r.outcome],r.archived?'归档':'在库'].join(' · '),detail];
  }
  function simulated(r){
    const pending=r.category==='pending',side=names[r.side],source=r.kind==='ai'?'AI 模拟':'手动模拟';
    const label=pending?(r.side==='protect'?'持仓保护':'等待成交'):r.category==='rejected'?'已拒绝':'已成交';
    const px=pending?r.limit:r.price;
    const sub=(r.planned?'计划撮合 · ':'')+r.qty+' 股'+(px?' × '+cents(px):'')+(r.reason?' · '+r.reason:'')+
      (r.side==='sell'&&r.category==='trade'?' · 已实现 '+cents(r.pnl):'');
    return [r.symbol+' · '+side,tag(source)+' '+tag(label,pending?'':r.category==='trade'?'good':'exit'),sub,
      cells([['股数',r.qty],['委托类型',pending?(r.side==='protect'?'卖出保护':r.limit?'限价':'市价'):null],
      [pending?'限价':'成交价',px&&r.category!=='rejected'?cents(px):null],['成交金额',r.category==='trade'?cents(px*r.qty):null],
      ['占用资金',r.reserved?cents(r.reserved):null],['最早撮合',r.after?date(r.exitAfter||r.after):null],
      ['止损',r.stop?cents(r.stop):null],['止盈',r.target?cents(r.target):null],['已实现盈亏',r.side==='sell'&&!pending?cents(r.pnl):null]])+
      keyText('入场理由',r.why)+keyText('退出依据',r.exitWhy)+keyText('状态提示',r.issue)];
  }
  function live(r){
    const statuses={Submitted:'已提交',PreSubmitted:'券商预收',Cancelled:'已撤销',ApiCancelled:'已撤销',Inactive:'未激活',Unknown:'待核对',Filled:'委托报已成交'};
    const order=r.kind==='receipt';
    const desc=order?'委托数量 '+r.qty+' 股 · '+(statuses[r.state]||r.state):
      r.qty+' 股 × $'+r.price+' · 成交金额 '+money(Number(r.qty)*Number(r.price));
    return [r.symbol+' · '+names[r.side],tag(r.ai?'AI 实盘':'手动实盘')+' '+tag(order?'委托回报':'逐笔成交',order?'':'good'),desc,
      cells([['来源',r.ai?'AI 实盘':'手动实盘'],['时间',date(r.at)],['方向',names[r.side]],
      ['委托类别',r.leg==='S'?'止损':r.leg==='T'?'关联限价单':'主委托'],['止损',r.stop?cents(r.stop):null],
      ['关联卖出限价',r.target?cents(r.target):null]])+keyText('保护单记录',r.note)+
      text(order?'此处记录提交时的首次回报。实际成交请对照逐笔成交记录和 TWS。':'按券商执行回报记账，金额未扣除费用。')];
  }
  function entry(r,i,open){
    if(r.kind==='event')return '<div class="jEvent"><time>'+date(r.at)+'</time>'+text(r.text)+'</div>';
    const [title,mark,subtitle,body]=area==='decisions'?report(r):area==='cards'?card(r):area==='sim'?simulated(r):live(r);
    return '<details class="jItem" '+(open?'open':'')+'><summary><time>'+date(r.at)+'</time><div class="jTitle">'+
      '<b>'+safe(title)+'</b> '+mark+'</div><span class="jSub">'+safe(subtitle)+'</span><span class="jChevron">⌄</span></summary>'+
      '<div class="jBody">'+body+'</div></details>';
  }
  function metric(key,title,value,detail){
    return '<button type="button" data-area="'+key+'" class="jMetric"><span>'+title+'</span><strong class="mono">'+value+
      '</strong><small>'+detail+'</small></button>';
  }
  function render(a,reset){
    models=a.models;
    const s=a.totals;
    $('jStats').innerHTML=metric('cards','经验卡',s.cards,s.drills+' 次历史练习')+metric('decisions','AI 判断记录',s.decisions,s.scans+' 轮模拟选股')+
      metric('sim','AI 模拟买入成交',s.aiBuys,'两个模拟账户共 '+s.pending+' 张挂单或保护单')+metric('live','IBKR 买入成交',s.liveBuys,'已记录 '+s.liveFills+' 笔实盘成交');
    $('jNav').innerHTML=Object.entries(areas).map(([key,label])=>'<button type="button" data-area="'+key+'" aria-pressed="'+(area===key)+'">'+label+' <span>'+s[key]+'</span></button>').join('');
    $('jCount').textContent='共 '+a.total+' 条 · 纽约时间';
    const previouslyOpen=new Set([...root.querySelectorAll('.jItem[open]')].map(x=>x.querySelector('summary').textContent));
    const list=$('journalRows');
    list.innerHTML=a.rows.length?a.rows.map((row,i)=>entry(row,i,reset&&i===0&&area==='decisions')).join(''):
      '<div class="jEmpty"><b>'+(area==='live'&&!s.live?'暂无本机实盘回报':'没有符合条件的记录')+'</b><p>'+
      (area==='live'&&!s.live?'不会为查看历史而连接交易账户。模拟成交单独列在「模拟买卖」。':'试试清空筛选条件或切换记录类型。')+'</p></div>';
    if(!reset)for(const el of list.querySelectorAll('details'))el.open=previouslyOpen.has(el.querySelector('summary').textContent);
    number=a.number;
    $('jPage').textContent=number+' / '+a.pages;
    $('jPrev').disabled=number<=1;$('jNext').disabled=number>=a.pages;
    $('jPager').hidden=a.pages<=1;
  }
  async function refresh(reset=true){
    const id=++seq;
    const q=new URLSearchParams({section:area,number,mode:$('jMode').value,symbol:$('jSymbol').value.trim(),start:$('jFrom').value,end:$('jTo').value});
    try{
      const a=await api('journal?'+q);
      if(id!==seq||location.hash!=='#ai-learning')return;
      $('jError').hidden=true;
      const key=JSON.stringify(a);
      if(reset||key!==last){render(a,reset);last=key}
      $('jUpdated').textContent='更新于 '+new Date().toLocaleTimeString('zh-CN',{hour12:false})+' 本机时间';
    }catch(e){
      if(id!==seq)return;
      $('jError').textContent=e.message;$('jError').hidden=false;
      if(reset){last='';$('journalRows').innerHTML='';$('jCount').textContent='';$('jPager').hidden=true}
    }
  }
  function change(next){
    area=next;number=1;last='';
    $('jMode').innerHTML='<option value="all">全部类型</option>'+Object.entries(modes[area]).map(([k,l])=>'<option value="'+k+'">'+l+'</option>').join('');
    $('jMode').parentElement.hidden=area==='events';
    $('jHint').textContent=hints[area];
    refresh();
  }
  function setup(){
    root.innerHTML='<div class="row pageTitle"><div><h1>AI 学习</h1><p class="muted">回看选股依据、相似案例与实际执行结果</p></div>'+
      '<div class="commands"><small id="jUpdated"></small><button id="jRefresh">刷新记录</button></div></div>'+
      '<div id="jStats"></div><section class="panel jBoard"><nav id="jNav" aria-label="历史分类"></nav>'+
      '<div class="jFilters"><label>股票代码<input id="jSymbol" type="search" autocomplete="off" maxlength="8" placeholder="例如 AAPL"></label>'+
      '<label>记录类型<select id="jMode"></select></label><label>开始日期<input type="date" id="jFrom"></label><label>结束日期<input type="date" id="jTo"></label>'+
      '<button id="jClear">清空筛选</button></div><div class="row jIntro"><span id="jHint"></span><span id="jCount"></span></div>'+
      '<div class="warn" id="jError" hidden></div><div id="journalRows"></div>'+
      '<div id="jPager" hidden><button id="jPrev">上一页</button><span id="jPage" class="mono"></span><button id="jNext">下一页</button></div></section>';
    root.addEventListener('click',e=>{const el=e.target.closest('[data-area]');if(el)change(el.dataset.area)});
    $('jSymbol').oninput=()=>{clearTimeout(wait);wait=setTimeout(()=>{number=1;refresh()},250)};
    for(const k of ['jMode','jFrom','jTo'])$(k).onchange=()=>{number=1;refresh()};
    $('jRefresh').onclick=()=>refresh(false);
    $('jClear').onclick=()=>{for(const k of ['jSymbol','jFrom','jTo'])$(k).value='';change(area)};
    for(const k of ['jPrev','jNext'])$(k).onclick=()=>{number+=k==='jNext'?1:-1;refresh();$('jNav').scrollIntoView({block:'nearest'})};
    change(area);
    setInterval(()=>{if(location.hash==='#ai-learning'&&!document.hidden)refresh(false)},20000);
  }
  return ()=>{if(!root.childElementCount)setup();else refresh(false)};
})();
