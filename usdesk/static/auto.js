"use strict";
(()=>{
 const page=$('autoPage'),settings=$('settingsPage');
 const section=()=>location.hash.slice(1);
 const usd=c=>money(c/100);
 const modeId=c=>c.interval===30?c.scanModel:c.model;
 const model=(a,id)=>a.models[id]?.[0]||id;
 const badge=(s,css='')=>'<span class="tag '+css+'">'+safe(s)+'</span>';
 const simStatus=a=>a.running?badge(a.progress||'正在选股','gold'):a.enabled?badge('定时已开启','good'):badge('定时已关闭');
 const AU=new Intl.DateTimeFormat('sv-SE',{timeZone:'Australia/Melbourne',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
 const mel=t=>AU.format(new Date(t*1000));
 const pct=x=>fmt(x)+'%';
 const cost=x=>'$'+Number(x).toFixed(4);
 const stats=(title,value,sub,css='')=>'<div><span class="muted">'+title+'</span><strong class="mono '+css+'">'+value+'</strong><span class="muted">'+sub+'</span></div>';
 const num=(key,title,value,min,max,step=1)=>'<label>'+title+'<input type="number" required name="'+key+'" value="'+value+'" min="'+min+'" max="'+max+'" step="'+step+'"></label>';
 const select=(key,title,value,items)=>'<label>'+title+'<select name="'+key+'">'+Object.entries(items).map(([v,name])=>'<option value="'+safe(v)+'" '+(v===String(value)?'selected':'')+'>'+safe(name)+'</option>').join('')+'</select></label>';
 const panel=(title,content,action='')=>'<section class="panel"><div class="row"><h2>'+title+'</h2>'+action+'</div>'+content+'</section>';
 const tbl=(heads,rows,empty)=>rows.length?'<div class="tableArea"><table><thead><tr>'+heads.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p class="zero">'+empty+'</p>';
 const names={mixed:'扫描器 + 自选',market:'市场扫描器',watch:'仅自选股'};
 let last='',busyCommand=false,serial=0;

 function decisions(a,h){
    if(!h)return '<p class="zero">尚无结果。单次选股会比较候选并提交符合风控的本地模拟单。没有机会时会观望。</p>';
    const signals=h.picks.map(p=>'<div class="pick"><div class="row"><div><b>'+safe(p.symbol)+'</b>　'+
      (p.action==='BUY'?badge('试买','good'):p.action==='EXIT'?badge('转弱','exit'):badge('观察'))+
      '</div><span class="muted">'+safe(p.result)+'</span></div><p>'+safe(p.reason)+'</p></div>').join('');
    return '<p class="muted steps">'+safe(model(a,h.model))+' · '+(h.manual?'单次':'定时')+' · '+et(h.at,true)+' ET · 约 '+cost(h.usd)+'</p>'+
      '<p class="muted">依据 '+et(h.asof,true)+' ET 已收盘行情 · '+h.symbols.length+' 个候选 · 参考 '+(h.recalled||0)+' 条案例</p>'+
      '<p class="note">'+safe(h.summary)+'</p>'+signals+
      '<details><summary>候选池与用量</summary><div class="tickerTags">'+h.symbols.map(s=>badge(s)).join('')+'</div>'+
      '<p class="muted steps">'+safe(h.sources.join(' · '))+' · 输入 '+h.tokens[0]+' / 输出 '+h.tokens[1]+' tokens</p>'+
      (h.skipped.length?'<p class="muted">未取得有效行情 '+safe(h.skipped.join(' · '))+'</p>':'')+'</details>';
 }

 function learningPanel(a){
    const c=a.settings,l=a.learning,active=c.learning==='on';
    const tags={tp:'止盈',sl:'止损',exit:'主动退出',time:'到期'};
    const recent=tbl(['标的','行情','来源','退出','结果 R'],l.recent.map(x=>[safe(x.symbol),safe(x.cycle),safe(x.source),
      tags[x.outcome]||'—','<b class="'+color(x.result)+'">'+fmt(x.result)+'</b>']),'等待完整样本。');
    const b=a.running||a.reviewing||a.studying;
    const learn=panel('自主学习 · 美股模拟',
      '<div class="studyStats">'+stats('历史经验卡',l.drills,'共 '+l.attempts+' 次练习')+
      stats('模拟平仓案例',l.settled,'只计模拟往返成交')+stats('可检索经验卡',l.active,'已归档 '+l.archived+' 张')+'</div>'+
      '<p class="muted steps">仅用本机缓存回放。每次决策按当时能看到的行情检索，同类行情的盈亏案例分开挑选。历史练习不计入收益，不会改变实盘。</p>'+
      '<div class="tickerTags">'+Object.entries(l.cycles).map(([k,v])=>badge(k+' '+v)).join('')+'</div>'+
      '<div class="row steps"><span class="muted">'+(a.studying?safe(a.progress):l.last?'练习时间 '+et(l.last,true)+' ET':'尚未练习')+'</span>'+
      '<button id="practice" '+(b||!active?'disabled':'')+'>本地练习</button></div>'+
      (l.skipped.length?'<p class="muted">跳过 '+safe(l.skipped.join(' · '))+'</p>':'')+
      '<details><summary>最近案例与结果</summary>'+recent+'<p class="muted">R 代表初始风险的倍数。模拟和历史练习都未计真实费用及滑点。</p></details>',
      '<a href="#ai-learning" class="learnLink">查看学习历史 →</a>');
    const r=l.review;
    const review=panel('策略复盘',
      '<p class="muted steps">手动调用 '+safe(model(a,c.reviewModel))+' 分析匿名汇总统计。复盘不会下单、改参数或干预定时选股。</p>'+
      (r?'<div class="rules">'+row('最近复盘',safe(model(a,r.model))+' · '+et(r.at,true)+' ET')+row('累计复盘估算费用',cost(l.reviewSpend))+'</div>'+
        ['evidence','weakness','experiment'].map((key,i)=>'<div class="pick"><b>'+['证据','风险','下一组模拟实验'][i]+'</b><p>'+safe(r[key])+'</p></div>').join(''):'')+
      '<button type="button" class="wide" id="doReview" '+(b||!a.keyReady||(!l.active&&!a.history.length)?'disabled':'')+'>'+(a.reviewing?'正在复盘…':'生成策略复盘')+'</button>',
      badge('仅供研究'));
    return learn+review;
 }
 function render(a){
    const c=a.settings,cap=c.cap*100,used=a.used/cap*100,first=a.history[0];
    const line=a.running?'正在执行本轮任务':a.enabled?(a.next?'下次检查窗口 · 墨尔本 '+mel(a.next)+' / 纽约 '+et(a.next):'等待交易时段'):'未安排后续 Claude 请求';
    const disabled=a.running||a.studying||a.reviewing||!a.keyReady||!a.connected||a.billed||a.count>=c.calls;
    const why=a.studying?a.progress:a.reviewing?'正在复盘':a.running?a.progress:!a.keyReady?'未检测到 Claude 密钥':!a.connected?'等待只读 TWS 连接':a.count>=c.calls?'今日调用次数已用完':a.billed?'本根行情已分析，等待新的半小时线':'单次选股使用一次 Claude 调用';
    const commands='<div class="commands"><a href="#settings">调整设置</a><button id="oneScan" '+(disabled?'disabled':'')+'>单次选股</button>'+
      (!a.enabled?'<button id="autoEnable" class="primary" '+(!a.keyReady||a.running||a.studying||a.reviewing?'disabled':'')+'>开启定时分析</button>':'')+
      (a.running||a.enabled||a.orders.some(o=>o.side==='buy'||o.exitAfter)?'<button class="danger" id="autoStop">暂停并撤回</button>':'')+'</div>';
    const heading='<div class="row pageTitle"><div><h1>AI 模拟账户 '+simStatus(a)+'</h1><p class="muted">'+line+' · '+safe(why)+'</p></div>'+commands+'</div>';
    const cards='<div class="panel summaryStrip">'+
      stats('模拟净值 · USD',usd(a.equity),'模拟本金 '+money(c.cap))+
      stats('累计盈亏',usd(a.pnl),pct(a.pnl/cap*100)+' · 已实现 '+usd(a.realized),color(a.pnl))+
      stats('可投入金额',usd(a.available),'挂单占款 '+usd(a.reserved))+
      stats('平仓胜率',a.closed?pct(100*a.wins/a.closed):'—',a.closed+' 笔平仓 · 最大回撤 '+usd(a.drawdown))+'</div>';
    const rules=panel('资金与限制',
       '<div class="rules">'+row('持仓成本与买单占款',usd(a.used)+' / '+money(c.cap))+'</div>'+
       '<div class="gauge"><div style="width:'+Math.min(100,used)+'%"></div></div>'+
       '<div class="rules">'+row('单股最高投入',c.singlePct+'% · '+money(c.cap*c.singlePct/100))+
       row('单笔计划风险',c.riskPct+'% · '+money(c.cap*c.riskPct/100))+
       row('最大持股数',c.maxPositions+' 个')+row('止损 / 止盈',c.stopATR+' ATR / '+c.reward+' 倍风险')+
       row('选股范围',names[c.universe]+' · '+c.pool+' 个')+
       row('单次买单有效期',c.ttlBars+' 根半小时线内')+'</div>',badge('仅本地模拟','good'));
    const runs=panel('分析计划','<div class="rules">'+row('定时选股模型',safe(model(a,modeId(c))))+row('单次选股模型',safe(model(a,c.model)))+
       row('检查间隔',c.interval+' 分钟')+row('纽约当日调用',a.count+' / '+c.calls)+row('累计选股费用估算',cost(a.usd))+
       row('行情',a.connected?'TWS · 可能延迟':'未连接')+
       row('最近行情同步',a.lastSync?et(a.lastSync)+' ET':'—')+'</div>'+
       '<p class="muted steps">自动分析只在美股常规时段运行。关闭浏览器仍可运行，需要电脑唤醒、工作台服务和 TWS 保持在线。单次选股也可能提交模拟单。已有订单会继续按行情撮合。</p>');
    const positions=tbl(['股票','股数','成本','收盘参考','浮盈亏'],a.positions.map(p=>[safe(p.symbol),p.qty,usd(p.cost),usd(p.mark),usd(p.pnl)]),'暂无 AI 持仓。');
    const orders=tbl(['标的','模拟委托','股数','限价','止损 / 止盈','最早撮合 ET'],a.orders.map(o=>[safe(o.symbol),
      o.issue?safe(o.issue):o.exitAfter?'退出':o.side==='buy'?'买入':'保护',o.qty,o.limit?usd(o.limit):'—',
      usd(o.stop)+' / '+usd(o.target),et(o.exitAfter||o.after)]),'暂无待撮合委托。');
    const trades=tbl(['纽约时间','标的','事件','股数','价格','已实现'],a.trades.map(t=>[et(t.time),safe(t.symbol),
      (t.side==='buy'?'买入 ':t.side==='sell'?'卖出 ':'拒绝 ')+safe(t.reason),t.qty,usd(t.price),usd(t.pnl)]),'还没有成交。');
    const hist=a.history.slice(1).map(h=>'<details><summary>'+et(h.at,true)+' ET · '+safe(model(a,h.model))+' · '+h.symbols.length+' 个标的</summary>'+decisions(a,h)+'</details>').join('');
    const log=panel('运行记录','<div class="log">'+a.log.slice(0,12).map(v=>'<p><time class="muted">'+et(v.at)+' ET</time>'+safe(v.text)+'</p>').join('')+'</div>');
    page.innerHTML=heading+(a.issue?'<div class="warn">'+safe(a.issue)+'</div>':'')+cards+
      '<div class="duo"><div class="stack">'+panel('最近选股',decisions(a,first),badge(a.notice))+
      panel('AI 持仓与委托',positions+orders+'<p class="muted steps">按提交后下一根完整半小时线模拟撮合。延迟数据有 20 分钟缓冲，跳空可能扩大亏损。与手动模拟账户、IBKR 资金相互独立。</p>')+
      panel('模拟成交',trades)+learningPanel(a)+(hist?panel('历史分析',hist):'')+'</div><div class="stack">'+rules+runs+log+'</div></div>';
    $('practice').onclick=()=>command('practice','仅用本机历史行情补充经验卡，自动跳过已练习的时点。无需 API 费用，继续吗？');
    $('doReview').onclick=()=>command('review','使用 '+model(a,c.reviewModel)+' 复盘模拟统计，可能消耗 Claude 额度。模型和输入不变时复用上次结果。继续吗？');
    $('oneScan').onclick=()=>command('once','本次将消耗一次 Claude 选股额度。符合条件时会自动挂出本地模拟单，休市时留待下一交易时段。继续吗？');
    if($('autoEnable'))$('autoEnable').onclick=()=>command('enable','按每 '+c.interval+' 分钟、每天最多 '+c.calls+' 次自动调用 '+model(a,modeId(c))+'。使用你的 API 额度，开启后重启工作台会继续。仅本地模拟，确认开启？');
    if($('autoStop'))$('autoStop').onclick=()=>command('pause','停止后续分析，作废正在返回的信号，撤回未成交买单和主动退出计划，保留持仓及止损止盈。已发出的 Claude 请求仍可能计费。确认暂停？');
 }
 async function command(action,question){
    if(busyCommand||!deskLang.confirm(question))return;
    busyCommand=true;
    try{
      if(action==='review'||action==='practice'){
        const btn=$(action==='review'?'doReview':'practice');
        btn.disabled=true;btn.textContent='处理中…';
      }
      await api('ai-sim/'+action,{confirm:true});
      last='';
      await refresh();
    }catch(e){notify(e.message);last='';await refresh()}finally{busyCommand=false}
 }

 function configure(a){
    const c=a.settings,models=Object.fromEntries(Object.entries(a.models).map(([id,v])=>[id,v[0]]));
    const setup=panel('<span class="sectionNo">01</span> 模型与调用',
      '<div class="formGrid modelFields">'+select('model','日常选股与单股研判',c.model,models)+select('scanModel','高频扫描',c.scanModel,models)+select('reviewModel','复杂分析与策略复盘',c.reviewModel,models)+'</div>'+
      '<div class="formGrid">'+select('interval','选股间隔（分钟）',c.interval,{30:'30',60:'60',120:'120'})+num('calls','每日选股上限（次）',c.calls,1,20)+'</div>'+
      '<p class="muted">定时每 30 分钟用高频模型，每 60 或 120 分钟及单次选股用日常模型。每轮只调用一个模型。单股研判与手动复盘单独计费。实盘使用授权时的模型设置。</p>',badge(a.keyReady?'Claude 已配置':'未配置密钥'));
    const filt=panel('<span class="sectionNo">02</span> 选股范围',
      '<div class="formGrid">'+select('universe','股票来源',c.universe,names)+num('pool','候选数（4–20）',c.pool,4,20)+
      num('minPrice','最低股价（USD）',c.minPrice,1,1000)+num('ttlBars','买单有效期（半小时线）',c.ttlBars,1,13)+'</div>'+
      '<p class="muted">从 IBKR 活跃和放量榜单及自选股交替取样，优先复查持仓。扫描不可用时使用内置美股备选。未成交买单最迟当日收盘到期。</p>');
    const capital=panel('<span class="sectionNo">03</span> 独立模拟资金与风险',
      '<div class="formGrid">'+num('cap','总投入上限（USD）',c.cap,1,10000000)+num('maxPositions','最大持股数（含买单）',c.maxPositions,1,8)+
      num('singlePct','单只股票仓位上限（%）',c.singlePct,1,100,.1)+num('riskPct','每笔计划风险（%）',c.riskPct,.05,5,.05)+
      num('stopATR','止损距离（ATR 倍数）',c.stopATR,.5,5,.1)+num('reward','止盈距离（风险倍数）',c.reward,.5,6,.1)+'</div>'+
      '<p class="muted">上限约束持仓成本和挂单占款，市值可随价格浮动。调整上限会同步增减虚拟本金，保留盈亏记录。每轮最多新买两只。止损不保证成交价。</p>');
    const learn=panel('<span class="sectionNo">04</span> 自主学习',
      '<div class="formGrid">'+select('learning','模拟经验库',c.learning,{on:'练习并参考',off:'暂停并停用参考'})+
      num('cardsPerSide','盈利、亏损各最多（张）',c.cardsPerSide,1,6)+num('matchPct','最低相似度（%）',c.matchPct,50,95)+'</div>'+
      '<p class="muted">开启后自动用本机缓存补充历史练习，并从 AI 模拟平仓学习。每只股票分别选取相似盈利和亏损案例。停用后保留原有经验卡。练习不调用模型，模拟经验不会直接用于实盘。</p>');
    const l=a.live,p=l.protection;
    const fields='<div class="formGrid liveFields">'+
      '<label>独立实盘上限（USD）<input id="liveCap" name="cap" type="number" required min="1" max="10000000" step="1" value="'+l.cap+'"></label>'+
      num('sessions','授权时长（交易日）',p.sessions,1,5)+num('stopPct','止损距离（%）',p.stopPct,.1,25,.1)+num('targetPct','止盈距离（%）',p.targetPct,.1,100,.1)+
      select('overnight','AI 隔夜持仓',p.overnight,{review:'次日复核，可退出',protect:'仅保留保护单'})+
      select('manual','手动实盘买入',p.manual,{plain:'仅买入限价单',attach:'附带止盈止损'})+'</div>';
    const stateLabels={Working:'已报送',Owned:'已核对',Exiting:'退出中',Changing:'待核对',Closed:'已结束'};
    const live=panel('实盘保护与隔夜管理',
      '<form id="liveConfig">'+fields+'<div id="exampleProtection" class="rules"></div>'+
      '<p class="muted steps">AI 买单强制附带 GTC 止损市价单与止盈限价单，以买入限价为基准。仅常规时段触发，跳空可能穿过止损。保存只影响后续授权，不修改原订单。</p>'+
      '<button type="submit" class="wide" id="saveLive">单独保存实盘设置</button></form>'+
      (l.unknown?'<p class="warn">有结果未确认的实盘委托，请先在 TWS 核对。</p>':'')+
      '<details><summary>授权、隔夜与额度规则</summary><p class="muted">授权时长只限制另行启动的本机 AI 会话。1 天表示次日需重新确认，多个交易日可跨夜运行。到期、断线或锁定后停止新操作，不撤销已发委托。仅复核能匹配成交记录与两张原保护单的 AI 持仓。次日退出通过修改原止盈单限价执行，可能不成交。实盘需实时行情。已有美元股票成本、已发买单和费用预留占用额度，外部交易不受此限。</p></details>'+
      (l.brackets.length?'<details><summary>保护单最近记录 · 以 TWS 为准</summary>'+l.brackets.map(x=>'<div class="pick">'+safe(x.symbol)+' · '+x.qty+' 股 · '+safe(stateLabels[x.status]||x.status)+'<p>'+usd(x.stop)+' / '+usd(x.target)+' · '+safe(x.note)+'</p></div>').join('')+'</details>':''),
      '<span class="paper-tag" id="liveStatus">'+(l.active?'授权中 · '+safe(l.role):'已锁定')+'</span>');
    const prices=panel('Claude 费用参考',tbl(['模型','输入','输出'],Object.values(a.models).map(v=>[safe(v[0]),'$'+v[1],'$'+v[2]]))+
      '<p class="muted steps">标准短请求，每百万 tokens 美元价格。实际以 <a href="https://platform.claude.com/docs/en/about-claude/pricing" target="_blank" rel="noreferrer">Anthropic 账单 ↗</a> 为准。</p>'+
      '<p class="muted">初试推荐 Sonnet 5.6。频繁扫描可选 Haiku 5.5。不同模型应在相同风控条件下比较模拟表现。</p>');
    settings.innerHTML='<div class="row pageTitle"><div><h1>设置</h1><p class="muted">模型与模拟参数一起保存，实盘保护单独保存。网页不能解锁实盘。</p></div><a href="#ai-sim">返回 AI 模拟 →</a></div>'+
      '<div class="duo"><div class="stack"><section class="panel" id="windowsStartup"></section><section class="panel" id="languageSettings"></section><form class="stack" id="simConfig">'+setup+filt+capital+learn+'</form></div><div class="stack">'+
      panel('参数预览','<div id="sampleCost"></div><div class="steps"><button class="primary wide" form="simConfig" id="saveSim">保存模型与模拟设置</button><button type="button" class="wide" id="resetFields">撤销未保存的修改</button></div>'+
      '<p class="muted">'+(a.running?'请等当前任务完成再保存。':'保存不会开启自动分析。定时任务如已开启将暂停，已有挂单及保护价保持不变。')+'</p>')+live+prices+'</div></div>';
    setupWindowsStartup();
    deskLang.settings();
    const lf=$('liveConfig');
    const liveRead=()=>Object.fromEntries([...new FormData(lf)].filter(([k])=>k!=='cap').map(([k,v])=>[k,typeof p[k]==='number'?Number(v):v]));
    function previewLive(){
      const v=liveRead();
      $('exampleProtection').innerHTML=row('以 $100 买入限价为例','止损 '+money(100-v.stopPct)+' / 止盈 '+money(100+v.targetPct))+
        row('跨日授权',v.sessions===1?'仅一个交易日':'最多 '+v.sessions+' 个交易日');
    }
    lf.oninput=previewLive;previewLive();
    lf.onsubmit=e=>{
      e.preventDefault();
      const cap=Number($('liveCap').value),protection=liveRead();
      if(!deskLang.confirm('保存实盘上限 '+money(cap)+'、止损 '+protection.stopPct+'%、止盈 '+protection.targetPct+'% 及隔夜规则？不会开启交易或改动现有委托。'))return;
      busy($('saveLive'),async()=>{
        const updated=await api('live/budget',{cap,protection,revision:l.revision});
        Object.assign(l,updated.live);
        notify('实盘设置已保存 · 实盘仍锁定');
        await load();
      });
    };
    const f=$('simConfig');
    const read=()=>Object.fromEntries([...new FormData(f)].map(([k,v])=>[k,typeof c[k]==='number'?Number(v):v]));
    function change(){
      const v=read(),m=a.models[modeId(v)];
      $('sampleCost').innerHTML='<div class="sampleBig mono">'+money(v.cap)+'</div><div class="rules">'+row('当前持仓与买单占用',usd(a.used))+row('单股投入上限',money(v.cap*v.singlePct/100))+row('单笔计划风险',money(v.cap*v.riskPct/100))+
        row('选股调用上限',v.calls+' 次 / 日')+row('定时选股模型',safe(m[0]))+row('每次示例费用',cost((4000*m[1]+1000*m[2])/1e6))+'</div>'+
        '<p class="muted">示例按 4,000 输入和 1,000 输出 tokens 估算，并非费用上限。API 费用独立于模拟本金。</p>';
    }
    f.oninput=change;change();
    $('resetFields').onclick=()=>{f.reset();change()};
    f.onsubmit=e=>{
      e.preventDefault();
      if(a.enabled&&!deskLang.confirm('保存后将暂停定时选股，需要重新开启。继续保存？'))return;
      busy($('saveSim'),async()=>{
        const updated=await api('ai-sim/settings',read());
        last='';a.enabled=false;Object.assign(c,updated.settings);
        for(const input of f.elements){
          if(input.tagName==='SELECT')for(const option of input.options)option.defaultSelected=option.selected;
          else input.defaultValue=input.value;
        }
        notify('设置已保存 · 定时分析关闭');
        await load(true);
      });
    };
 }
 async function refresh(){
    const where=section(),n=++serial;
    if(where!=='settings'&&where!=='ai-sim')return;
    try{
      const a=await api('ai-sim');
      if(n!==serial||where!==section())return;
      if(where==='settings')configure(a);
      else{
        const key=JSON.stringify(a);
        if(key!==last){last=key;render(a)}
      }
    }catch(e){notify(e.message)}
 }
 function selectPage(){
    const h=section();
    page.hidden=h!=='ai-sim';settings.hidden=h!=='settings';
    $('journalPage').hidden=h!=='ai-learning';
    $('performancePage').hidden=h!=='performance';
    $('deskPage').hidden=!page.hidden||!settings.hidden||!$('journalPage').hidden||!$('performancePage').hidden;
    if(h==='performance')showPerformance();
    if(h==='ai-learning')showLearningJournal();
    document.querySelectorAll('#sections a').forEach(a=>a.toggleAttribute('aria-current',a.hash===(h?'#'+h:'#desk')));
    document.body.classList.toggle('analysisPage',$('deskPage').hidden);
    last='';window.scrollTo(0,0);refresh();
    if(!$('deskPage').hidden&&data)requestAnimationFrame(fit);
 }
 window.addEventListener('hashchange',selectPage);
 setInterval(()=>{if(section()==='ai-sim'&&!document.hidden)refresh()},4000);
 selectPage();
})();
