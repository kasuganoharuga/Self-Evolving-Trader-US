"use strict";
// The native host only accepts the three fixed messages below from this local page.
const setupWindowsStartup=(()=>{
  const bridge=window.chrome?.webview;
  let timeout;
  function display(value){
    const toggle=$('startupToggle'),hint=$('startupHint');
    if(!toggle||!hint)return;
    clearTimeout(timeout);
    const ok=value==='startup:on'||value==='startup:off';
    toggle.disabled=!ok;
    toggle.setAttribute('aria-checked',String(value==='startup:on'));
    $('startupState').textContent=ok?(value==='startup:on'?'已开启':'已关闭'):'不可用';
    hint.textContent=ok?'登录 Windows 后启动到右下角托盘。切换立即生效，不更改定时模拟或实盘权限。':
      value==='startup:conflict'?'启动目录有其他同名快捷方式，未覆盖。':
      '未能读取或更新 Windows 启动项。请在最新桌面版打开设置。';
  }
  if(bridge)bridge.addEventListener('message',e=>{
    if(['startup:on','startup:off','startup:conflict','startup:error'].includes(e.data))display(e.data);
  });
  function send(msg){
    $('startupToggle').disabled=true;
    $('startupState').textContent='读取中…';
    clearTimeout(timeout);
    timeout=setTimeout(()=>display('startup:error'),3500);
    bridge.postMessage(msg);
  }
  return ()=>{
    $('windowsStartup').innerHTML='<div class="row"><h2>开机自启</h2><div class="startControl"><span id="startupState" class="muted">桌面版设置</span>'+
       '<button type="button" id="startupToggle" role="switch" aria-checked="false" aria-label="登录 Windows 后启动到托盘" disabled><i></i></button></div></div>'+
       '<p class="muted" id="startupHint">请在桌面版切换登录后自动启动。启动时直接收至托盘，无需打开浏览器。</p>';
    if(!bridge)return;
    $('startupToggle').onclick=()=>send($('startupToggle').getAttribute('aria-checked')==='true'?'startup:off':'startup:on');
    send('startup:get');
  };
})();
