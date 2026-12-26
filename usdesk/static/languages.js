"use strict";
// Local, display-only translation. No text is sent to a translation service.
// Keep input values, option identifiers and the original wording of research intact.
const deskLang=(()=>{
  const languages={'zh-CN':'简体中文','zh-TW':'繁體中文','en':'English','ja':'日本語'};
  const dict=new Map(deskPhrases.map(([key,en,ja])=>[key,{en,ja}]));
  const tc=new Map([...hantFrom].map((c,i)=>[c,hantTo[i]]));
  const original=new WeakMap();
  let current=Object.hasOwn(languages,localStorage.deskLanguage)?localStorage.deskLanguage:'zh-CN';
  const ignore='script,style,svg,textarea,code,pre,[data-original],#report .summary,#report .summary ~ p,#autoPage .note,#autoPage .pick p,#journalRows .jPara p,#journalRows .jEvent p,.jPick p,#journalRows .jItem:has(.jPara) .jSub';
  function translate(s){
    if(current==='zh-CN'||!/[一-鿿]/.test(s))return s;
    if(current==='zh-TW')return s.replace(/[一-鿿]/g,c=>tc.get(c)||c).replaceAll('設置','設定').replaceAll('賬戶','帳戶').replaceAll('賬本','帳本').replaceAll('數據','資料').replaceAll('默認','預設').replaceAll('軟件','軟體').replaceAll('托盤','系統匣').replaceAll('開機自啟','開機自動啟動');
    const key=s.trim(),whole=dict.get(key)?.[current];
    if(whole)return s.replace(key,whole);
    const en=current==='en';
    if(key.startsWith('尚无已结算的 AI 成交。'))return [dict.get('尚无已结算的 AI 成交。')[current],key.includes('下图')?(en?'Benchmark preview only.':'ベンチマークのみ表示します。'):''].join(' ');
    if(key.startsWith('AI 模拟 · ')||key.startsWith('AI 实盘 · '))return dict.get(key.slice(0,5))[current]+key.slice(5);
    let m=key.match(/^样本不足，还需 (\d+) 笔完整交易。$/);
    if(m)return en?'Small sample. '+m[1]+' more completed trades needed.':'サンプル不足。あと'+m[1]+'件の往復取引が必要です。';
    m=key.match(/^共 (\d+) 条 · 纽约时间$/);
    if(m)return en?m[1]+' records · New York time':m[1]+'件 · 米東部時間';
    // Only whole interface fragments are matched. Never translate text by HTML injection.
    const value=s.replace(/[一-鿿]+/g,t=>dict.get(t)?.[current]||t);
    if(value===s)return s;
    return en?value.replaceAll('，',', ').replaceAll('。','. ').replaceAll('、',', ').replaceAll('？','? ').replaceAll('（',' (').replaceAll('）',')'):value.replaceAll('，','、');
  }
  function apply(node,key,input,write){
    let saved=original.get(node);
    if(!saved){saved={};original.set(node,saved)}
    const prev=saved[key];
    const raw=prev?.output===input?prev.raw:input;
    const output=translate(raw);
    saved[key]={raw,output};
    if(output!==input)write(output);
  }
  function walk(node){
    if(node.nodeType===3){
      if(!node.parentElement||node.parentElement.closest(ignore))return;
      if(original.has(node)||/[一-鿿]/.test(node.data))apply(node,'text',node.data,t=>node.data=t);
      return;
    }
    if(node.nodeType!==1||node.matches(ignore))return;
    // Options without an explicit value would otherwise change their submitted value.
    if(node.tagName==='OPTION'&&!node.hasAttribute('value'))return;
    for(const k of ['placeholder','aria-label','title'])if(node.hasAttribute(k))apply(node,k,node.getAttribute(k),t=>node.setAttribute(k,t));
    for(let c=node.firstChild;c;c=c.nextSibling)walk(c);
  }
  const observer=new MutationObserver(records=>{
    if(current==='zh-CN')return;
    observer.disconnect();
    try{for(const r of records){
      if(r.type==='childList'){for(const n of r.addedNodes)if(n.isConnected)walk(n)}
      else if(r.target.isConnected)walk(r.target);
    }}finally{observe()}
  });
  function observe(){observer.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['placeholder','aria-label','title']})}
  function update(){
    document.documentElement.lang=current;
    observer.disconnect();walk(document.body);observe();
    document.title=translate('美股工作台 · Self-Evolving Trader');
    window.chrome?.webview?.postMessage('language:'+current);
    window.dispatchEvent(new Event('resize'));
  }
  function settings(){
    const host=document.getElementById('languageSettings');
    host.innerHTML='<label><h2>界面语言</h2><select id="uiLanguage" data-original>'+Object.entries(languages).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select></label><p class="muted">切换立即生效。历史记录和模型原文保留原语言。</p>';
    const select=document.getElementById('uiLanguage');select.value=current;
    select.onchange=()=>{current=select.value;localStorage.deskLanguage=current;update()};
  }
  update();
  return {settings,translate,confirm:s=>window.confirm(translate(s))};
})();
