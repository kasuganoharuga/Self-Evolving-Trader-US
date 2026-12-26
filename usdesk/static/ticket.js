"use strict";
// The web application can prepare files only. No broker transmission endpoint exists.
$('orderTicket').onclick=()=>{
  if(!stock||data?.key!==address()||stock.symbol!==sym)return notify('请等当前品种加载完成');
  const selected={...stock};
  modal('券商订单 · 人工复核',
    '<form id="brokerForm">'+
    '<div class="row"><h2>'+safe(selected.symbol)+' · '+safe(selected.venue)+'</h2><span class="tag">STK / USD / DAY</span></div>'+
    '<p class="muted">'+safe(selected.name)+' · 合约 '+safe(selected.conid)+'</p>'+
    '<label>交易环境<select id="env"><option value="PAPER">IBKR 模拟账户 Paper</option><option value="LIVE">真实资金 Live</option></select></label>'+
    '<div class="warn" id="riskLive" hidden>实盘上限 '+money(state.live?.cap||1000)+'。网页只准备草稿，独立程序确认才会向 TWS 发单。即时委托限常规时段，定时请使用「预约下单」。外部 CSV 不受软件总额控制。</div>'+
    '<label>方向<select id="action" required><option value="">请选择买入或卖出</option><option value="BUY">买入 BUY</option><option value="SELL">卖出 SELL</option></select></label>'+
    '<div class="pair"><label>整股数量<input id="orderQty" type="number" min="1" max="1000000" step="1" required></label>'+
    '<label>美元限价<input id="orderPrice" inputmode="decimal" type="text" maxlength="10" required placeholder="手动输入"></label></div>'+
    '<div id="amount" class="box"></div>'+
    '<p class="muted">仅常规时段限价单。选择一种方式，勿重复提交。导出 CSV 后需在 TWS 的 BasketTrader 内导入并确认。文件无法锁定账户，务必核对 TWS 是模拟还是真实环境。</p>'+
    '<label class="consent"><input id="agree" type="checkbox" required><span id="ackText"></span></label>'+
    '<button class="wide primary" value="basket">导出 TWS 篮子订单 CSV</button>'+
    '<button id="liveNow" class="wide" value="immediate" hidden disabled>即时限价 · 生成实盘复核码</button>'+
    '<button id="reviewCode" class="wide" value="review">生成独立复核码 · 有效期 5 分钟</button>'+
    '<p id="reviewHelp" class="muted">网页不会发单。复核码需要另行启动 review_ibkr_order.bat，经过券商预检和手工确认才会发送。API 只读时请选 CSV。</p></form>');
  const form=$('brokerForm');
  function changed(){
    const live=$('env').value==='LIVE';
    $('liveNow').hidden=!live;$('liveNow').disabled=!live||!state.clock.open;
    $('liveNow').textContent=state.clock.open?'即时限价 · 生成实盘复核码':'即时委托休市 · 请用预约下单';
    $('riskLive').hidden=!live;$('agree').checked=false;
    $('reviewCode').hidden=live;$('reviewCode').disabled=live;$('reviewHelp').hidden=live;
    $('ackText').textContent=live?'我已核对真实资金订单参数，理解实盘风险':'我已核对参数，将在模拟账户中测试';
    const q=Number($('orderQty').value),p=$('orderPrice').value.trim();
    $('amount').innerHTML=row('名义金额 · 未含费用',Number.isInteger(q)&&q>0&&/^\d{1,7}(\.\d{1,2})?$/.test(p)?money(q*Math.round(Number(p)*100)/100):'—');
  }
  $('env').onchange=()=>{
    $('orderQty').value=$('orderPrice').value=$('action').value='';
    changed();
  };
  for(const id of ['orderQty','orderPrice','action'])$(id).oninput=changed;
  changed();
  form.onsubmit=async e=>{
    e.preventDefault();
    if(form.dataset.busy||!$('agree').checked)return;
    const method=e.submitter?.value;
    if(!['basket','review','immediate'].includes(method))return;
    const req={mode:$('env').value,symbol:selected.symbol,action:$('action').value,
               qty:Number($('orderQty').value),price:$('orderPrice').value.trim()};
    if(!/^\d{1,7}(\.\d{1,2})?$/.test(req.price)||Number(req.price)<=0)return notify('请输入最多两位小数的正数限价');
    const detail=req.mode+' · '+req.action+' '+req.symbol+' × '+req.qty+' @ '+money(req.price);
    if(!deskLang.confirm(detail+'\n生成'+(method==='basket'?' CSV':'复核码')+'，本步不会提交委托。'))return;
    form.dataset.busy='1';
    try{
      const r=await api('ticket/'+method,req);
      if(!form.isConnected||!$('modal').open)return;
      if(method==='basket'){
        const a=document.createElement('a');
        a.href=URL.createObjectURL(new Blob([r.csv],{type:'text/csv;charset=utf-8'}));
        a.download=r.name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
        modal('已生成 CSV · 尚未提交','<p>'+safe(detail)+'</p><div class="box mono">'+safe(r.name)+'</div>'+
          '<p>请在 TWS 选择对应账户，在 BasketTrader 打开文件，核对方向、数量、限价与交易时段，再自行决定是否提交。</p>'+
          '<p class="warn">CSV 无法锁定交易环境。不要把 Paper 文件导入实盘。不要在 TWS 中重复提交。</p>');
      }else if(method==='immediate'){
        modal('即时实盘草稿 · 尚未发单','<p>'+safe(detail)+'</p>'+(r.stop?'<p>常规时段 GTC 止损 / 止盈 '+money(r.stop/100)+' / '+money(r.target/100)+'</p>':'')+'<div class="box mono">'+safe(r.ref)+'</div>'+
          '<p>请在 '+et(r.expires,true)+' ET 前，在本机独立程序 schedule_ibkr_order.bat 复核。只有你在终端明确确认并允许 TWS 交易后才会提交。</p>'+
          '<p class="warn">限价 DAY，常规时段有效。提交后在 TWS 查询和撤单。请勿重复下单。</p>');
      }else{
        modal('复核码已生成 · 尚未提交','<p>'+safe(detail)+'</p><div class="box"><h2 class="mono">'+safe(r.ref)+'</h2></div>'+
          '<p>5 分钟内在项目目录双击 <b>review_ibkr_order.bat</b>，输入复核码。先看 TWS 预检和费用，再决定是否输入完整确认文字。回车取消。</p>'+
          '<p class="warn">手动确认后会向 模拟 TWS 7497 发送 Paper 订单。如回报不明，请先在 TWS 查询委托，切勿重发。</p>');
      }
    }finally{delete form.dataset.busy}
  };
};
