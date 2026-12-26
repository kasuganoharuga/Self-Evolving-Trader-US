"use strict";
// No broker calls here. Confirmation of a particular draft is local to the separate terminal.
(()=>{
  const AU='Australia/Melbourne',NY='America/New_York';
  const modeName={DRY:'本地演练',LIVE:'实盘 Live',PAPER:'券商 Paper'};
  const statusName={Draft:'待复核 · 未发单',Expired:'复核过期 · 未发单',Discarded:'已作废 · 未发单',
    Unknown:'结果待核对 · 勿重发',PreSubmitted:'已接收 · 待激活',Submitted:'已提交',Filled:'已成交',
    Cancelled:'已取消',ApiCancelled:'API 已取消',Inactive:'未激活 · 查 TWS'};
  const formats=Object.fromEntries([AU,NY].map(zone=>[zone,new Intl.DateTimeFormat('sv-SE',{
    timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'
  })]));
  const stamp=(epoch,zone)=>formats[zone].format(new Date(epoch*1000));
  const hm=(epoch,zone)=>stamp(epoch,zone).slice(-5);
  const interval=(start,end,zone)=>{
    const a=stamp(start,zone),b=stamp(end,zone);
    return a+' – '+(a.slice(0,10)===b.slice(0,10)?b.slice(-5):b);
  };
  const span=(start,end)=>row('墨尔本',interval(start,end,AU))+row('纽约',interval(start,end,NY));
  const detail=p=>(p.automatic?'AI · ':p.immediate?'即时 · ':'')+safe(modeName[p.mode])+' · '+safe(p.symbol)+' · '+(p.action==='BUY'?'买入':'卖出')+' '+p.qty+' 股 × '+money(p.price);
  const minute=v=>Number(v.slice(0,2))*60+Number(v.slice(-2));
  const localEpoch=(v,op,zone)=>v?op+((minute(v)-minute(hm(op,zone))+1440)%1440)*60:NaN;
  const advisory='<p class="muted">这里显示本机复核记录和首次回报。已送交 IBKR 的委托须到 TWS 查看、修改或撤销。关闭工作台不会撤单。</p>';
  const guidance='<p>请在本机双击项目根目录的 <b>schedule_ibkr_order.bat</b>，输入复核码。核对环境与账户后完成预检，逐字确认才会立即送交 IBKR。</p>'+
    '<div class="warn">TWS 只读模式会阻止发单。确认发送后请在 TWS 核对开始及到期时间。结果不明时不要重发。</div>'+
    '<details><summary>本机权限与撤单说明</summary><p>只读 API 位于 TWS 的文件 → 全局配置 → API → 设置。关闭只读会让其他可连接的本机程序也能尝试下单。仅在你决定交易并核实本机软件后手动调整，保留仅本机连接和风险提示，完成后恢复只读。</p><p>券商收到的委托必须到 TWS 撤销，恢复只读或关闭窗口不会撤单。</p></details>';
  function openPanel(title,html){
    modal(title,html);
    $('modal').scrollTop=0;
  }
  function summary(p){
    return '<div class="box windowCard"><b>'+detail(p)+'</b>'+row('限价金额 · 未含费用',money(p.amount))+span(p.start,p.end)+(p.stop?row('GTC 止损 / 止盈',money(p.stop/100)+' / '+money(p.target/100)):'')+'</div>';
  }
  function result(p){
    const dry=p.state==='Rehearsal';
    openPanel(dry?'演练通过 · 未连接券商':'预约草稿 · 尚未发单',
      summary(p)+(dry?'<p>常规时段限价单，开始前等待，到期取消未成交部分。以下为将传给 IBKR 的 UTC 时间。本次仅检查参数，未检查券商权限、余额或持股。</p>'+
        '<div class="box mono">'+row('开始 GAT',safe(p.gat))+row('到期 GTD',safe(p.gtd))+'</div>':
        '<div class="box">'+row('本次复核码','<strong id="scheduleRef" class="gold mono">'+safe(p.ref)+'</strong>')+
        row('墨尔本复核截止',stamp(p.expires,AU))+'</div>'+guidance)+
      '<button id="planList" class="wide">'+(dry?'查看预约记录':'查看记录或作废草稿')+'</button>'+
      '<button class="wide" id="newPlan">返回预约下单</button>');
    $('planList').onclick=records;
    $('newPlan').onclick=planner;
  }
  async function records(){
    const {plans}=await api('schedules');
    openPanel('预约记录 · 最近 40 笔',advisory+
      '<div class="pair"><button id="newPlan">新建预约</button><button id="reloadPlans">刷新记录</button></div>'+
      (plans.length?plans.map(p=>{
        const draft=p.state==='Draft';
        return '<section class="planRow"><div class="row"><b class="mono">'+safe(p.ref)+'</b><span class="tag '+(p.state==='Unknown'?'neg':'')+'">'+safe(statusName[p.state]||p.state)+'</span></div>'+
          summary(p)+(draft?row('墨尔本复核截止',stamp(p.expires,AU))+
          '<button class="wide" data-discard="'+safe(p.ref)+'">作废未发送草稿</button>':
          '<div class="muted">记录于 '+stamp(p.updated,AU)+' 墨尔本'+(p.orderId?' · 委托号 '+safe(p.orderId):'')+(p.permId?' · 永久编号 '+safe(p.permId):'')+'</div>')+'</section>';
      }).join(''):'<p class="empty">暂无预约记录。演练不会生成委托或复核码。</p>')+
      (plans.some(p=>p.state==='Draft')?guidance:''));
    $('newPlan').onclick=planner;
    $('reloadPlans').onclick=records;
    document.querySelectorAll('[data-discard]').forEach(btn=>btn.onclick=()=>busy(btn,async()=>{
      if(!deskLang.confirm('作废本机未发送草稿 '+btn.dataset.discard+'？此操作不能撤销券商委托。'))return;
      await api('schedules/discard/'+btn.dataset.discard,{});
      await records();
    }));
  }

  async function planner(){
    if(!stock)return records();
    const selected={...stock};
    const {sessions,plans}=await api('schedules');
    if(!sessions.length)return notify('交易日历暂不可用');
    const dates=sessions.map((s,i)=>'<option value="'+i+'">'+safe(s.day)+' · '+hm(s.open,NY)+' – '+hm(s.close,NY)+(s.early?' · 提前收盘':'')+'</option>').join('');
    openPanel('预约下单 · IBKR',
      '<form id="planForm" autocomplete="off">'+
      '<div class="row"><h2>'+safe(selected.symbol)+' <small>'+safe(selected.venue)+' · USD</small></h2><button type="button" id="planList" class="plain">预约记录'+(plans.length?' ('+plans.length+')':'')+' ↗</button></div>'+
      '<div class="pair"><label>模式<select id="planMode"><option value="DRY">本地演练</option><option value="PAPER">IBKR Paper</option><option value="LIVE">实盘 Live</option></select></label>'+
      '<label>交易方向<select id="planSide" required><option value="">请选择</option><option value="BUY">买入 BUY</option><option value="SELL">卖出 SELL</option></select></label></div>'+
      '<div class="warn" id="planWarning" hidden></div>'+
      '<div class="pair"><label>整股数量<input type="number" id="planQty" min="1" max="1000000" step="1" required placeholder="股数"></label>'+
      '<label>每股限价（美元）<input id="planPrice" type="text" inputmode="decimal" maxlength="10" required placeholder="手动输入"></label></div>'+
      '<div id="planNotional" class="row muted"></div>'+
      '<label>美股交易日 · 纽约时间<select id="planDay">'+dates+'</select></label>'+
      '<div class="row"><b>委托时段</b><div class="tabs" id="planZone"><button type="button" class="active" data-zone="au">墨尔本</button><button type="button" data-zone="ny">纽约</button></div></div>'+
      '<div class="pair"><label>开始时间<input id="planStart" type="time" step="60" required></label>'+
      '<label>到期时间<input id="planEnd" type="time" step="60" required></label></div>'+
      '<div class="box windowCard" id="windowPreview"></div>'+
      '<p class="muted">限价单仅在指定的美股常规时段有效。到期取消剩余数量。手动实盘买单可在设置里选配保护单。行情可能延迟，请自行核对价格。</p>'+
      '<label class="consent" id="planApproval" hidden><input type="checkbox" id="planAgree"><span id="planAck"></span></label>'+
      '<button class="wide primary" id="planPrepare">演练预约 · 不连接券商</button>'+
      '<p class="muted">网页不发单。实盘或 Paper 需白天在独立程序逐笔确认。IBKR 接收后按预约时间激活，不保证成交。</p></form>');
    $('planList').onclick=records;
    const form=$('planForm');
    let zone=AU;
    const session=()=>sessions[Number($('planDay').value)];
    const windowTimes=()=>['planStart','planEnd'].map(id=>localEpoch($(id).value,session().open,zone));
    function setWindow(start,end){
      $('planStart').value=hm(start,zone);
      $('planEnd').value=hm(end,zone);
    }
    function resetTime(){
      setWindow(session().default,session().close);
    }
    function update(){
      $('planAgree').checked=false;
      const s=session(),[start,end]=windowTimes(),kind=$('planMode').value;
      const qty=Number($('planQty').value),price=$('planPrice').value.trim();
      const amount=Number.isInteger(qty)&&qty>0&&/^\d{1,7}(\.\d{1,2})?$/.test(price)&&Number(price)>0;
      const valid=start>=s.earliest&&end<=s.close&&end>start;
      $('windowPreview').innerHTML=valid?span(start,end):'<span class="gold">请在 '+interval(s.earliest,s.close,zone)+' 内选择起止时间，至少提前两分钟复核。</span>';
      $('planNotional').innerHTML=row('限价金额 · 未含费用',amount?money(qty*Math.round(Number(price)*100)/100):'—');
      const live=kind==='LIVE',dry=kind==='DRY';
      $('planWarning').hidden=dry;
      $('planWarning').textContent=live?'实盘上限 '+money(state.live?.cap||1000)+'。卖出仅限已有持股。须分别获得本机单笔授权和 TWS 交易权限，网页不能解锁。':'需要本人有交易权限的 IBKR Paper 账户。此功能与本机模拟账本互相独立。';
      $('planApproval').hidden=dry;
      $('planAgree').required=!dry;
      $('planAck').textContent=live?'我已核对实盘参数和两地时间，理解独立程序确认后会立即向 IBKR 提交真实委托。':'我会在个人 IBKR 模拟账户中复核。';
      $('planPrepare').textContent=dry?'演练预约 · 不连接券商':'生成'+(live?'实盘':'模拟')+'预约复核码 · 暂不发单';
      $('planPrepare').disabled=!valid||!amount||!$('planSide').value;
    }
    $('planDay').onchange=()=>{resetTime();update()};
    $('planMode').onchange=()=>{
      $('planQty').value=$('planPrice').value=$('planSide').value='';
      update();
    };
    form.oninput=e=>{if(e.target.id!=='planAgree')update()};
    for(const b of document.querySelectorAll('[data-zone]'))b.onclick=()=>{
      const times=windowTimes();
      zone=b.dataset.zone==='ny'?NY:AU;
      document.querySelectorAll('[data-zone]').forEach(k=>k.classList.toggle('active',k===b));
      if(times.every(Number.isFinite))setWindow(...times);else resetTime();
      update();
    };
    form.onsubmit=e=>{
      e.preventDefault();
      if($('planPrepare').disabled||($('planMode').value!=='DRY'&&!$('planAgree').checked))return;
      const [start,end]=windowTimes();
      const req={mode:$('planMode').value,action:$('planSide').value,qty:Number($('planQty').value),
        price:$('planPrice').value.trim(),symbol:selected.symbol,conid:selected.conid,start,end};
      busy($('planPrepare'),async()=>{
        const p=await api('schedules/draft',req);
        if(form.isConnected&&$('modal').open)result(p);
      },'正在检查预约…');
    };
    resetTime();
    update();
  }
  $('schedule').onclick=()=>busy($('schedule'),planner,'加载中…');
})();
