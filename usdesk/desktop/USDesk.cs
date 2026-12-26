using System;
using System.Diagnostics;
using System.IO;
using System.Drawing;
using System.Threading;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using System.Reflection;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Timer=System.Windows.Forms.Timer;

[assembly: AssemblyTitle("美股工作台")]
[assembly: AssemblyProduct("Self-Evolving Trader")]
[assembly: AssemblyDescription("美股行情、AI 模拟和策略复盘")]
[assembly: AssemblyVersion("1.5.0.0")]
[assembly: AssemblyFileVersion("1.5.0.0")]

namespace USDesk {
    static class Program {
        [DllImport("user32")] static extern bool AllowSetForegroundWindow(int id);
        [DllImport("shell32")] static extern int SetCurrentProcessExplicitAppUserModelID([MarshalAs(UnmanagedType.LPWStr)] string id);
        [STAThread] static int Main(string[] args) {
            bool trayStart=args.Length==1 && args[0]==StartupShortcut.Argument;
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            SetCurrentProcessExplicitAppUserModelID(Host.Identity);
            bool first;
            using(var activate=new EventWaitHandle(false,EventResetMode.AutoReset,@"Local\"+Host.Identity+".Activate",out first)) {
                if(!first) {
                    if(trayStart) return 0;
                    using(var current=Process.GetCurrentProcess())
                        foreach(var p in Process.GetProcessesByName(current.ProcessName))
                            using(p) if(p.Id!=current.Id && p.SessionId==current.SessionId) {
                                try { if(p.MainModule.FileName==Application.ExecutablePath) AllowSetForegroundWindow(p.Id); } catch { }
                            }
                    activate.Set();
                    return 0;
                }
                try {
                    using(var w=new DeskWindow(activate)) {
                        if(!trayStart) Application.Run(w);
                        else {
                            using(var context=new ApplicationContext()) {
                                w.FormClosed+=delegate {context.ExitThread();};
                                w.StartInTray();
                                Application.Run(context);
                            }
                        }
                    }
                    return Environment.ExitCode;
                } catch(Exception) {
#if !DESK_TEST
                    MessageBox.Show("桌面版未能启动。请检查本机 WebView2 运行环境和程序文件。","美股工作台",MessageBoxButtons.OK,MessageBoxIcon.Error);
#endif
                    return 1;
                }
            }
        }
    }

    sealed partial class DeskWindow : Form {
        [DllImport("dwmapi")] static extern int DwmSetWindowAttribute(IntPtr hwnd,int attr,ref int value,int size);
        readonly Host host=new Host();
        readonly EventWaitHandle activation;
        readonly NotifyIcon tray=new NotifyIcon();
        readonly ContextMenuStrip menu=new ContextMenuStrip();
        readonly ToolStripMenuItem status=new ToolStripMenuItem("正在连接本机服务…");
        readonly ToolStripMenuItem quit=new ToolStripMenuItem("退出桌面版");
        readonly Timer pulse=new Timer { Interval=350 };
        readonly Panel cover=new Panel {Dock=DockStyle.Fill};
        readonly Label message=new Label { Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter };
        readonly Button retry=new Button { Text="重新连接",Width=132,Height=38,Visible=false,FlatStyle=FlatStyle.Flat };
        WebView2 view;
        bool exiting,checking,ready,navigating,restarting,initialized,asking,restoring;
#if !DESK_TEST
        bool showedTip;
#endif
        DateTime next=DateTime.MinValue,started=DateTime.MinValue;
        int misses;
        FormWindowState lastWindow=FormWindowState.Normal;
        string target="#desk";
        DeskState last;
        const string Title="美股工作台  ·  Self-Evolving Trader";

        public DeskWindow(EventWaitHandle signal) {
            activation=signal;
            Text="正在连接 · "+Title;
            Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            BackColor=Color.FromArgb(10,16,24);
            ForeColor=Color.FromArgb(227,234,243);
            Font=new Font("Microsoft YaHei UI",10f);
            StartPosition=FormStartPosition.CenterScreen;
            AutoScaleMode=AutoScaleMode.None;
            var rect=Screen.FromPoint(Cursor.Position).WorkingArea;
            MinimumSize=new Size(Math.Min(840,rect.Width),Math.Min(560,rect.Height));
            Size=new Size(Math.Min(1580,(int)(rect.Width*.92)),Math.Min(1080,(int)(rect.Height*.92)));
            if(rect.Width<=1440 || rect.Height<=850) WindowState=FormWindowState.Maximized;
            lastWindow=WindowState;
            var splash=new Panel {Width=640,Height=210};
            var logo=new PictureBox {Image=new Icon(Icon,64,64).ToBitmap(),SizeMode=PictureBoxSizeMode.Zoom,Bounds=new Rectangle(290,0,60,60)};
            var caption=new Label {Bounds=new Rectangle(0,74,640,43),Text=Title,TextAlign=ContentAlignment.MiddleCenter,Font=new Font(Font.FontFamily,16,FontStyle.Bold)};
            message.Dock=DockStyle.None;
            message.Bounds=new Rectangle(0,120,640,47);
            message.ForeColor=Color.FromArgb(172,192,209);
            message.Text="正在连接本机工作台…";
            retry.ForeColor=Color.FromArgb(105,229,191);
            retry.Location=new Point(254,170);
            retry.Click+=delegate { Restart(); };
            splash.Controls.AddRange(new Control[]{logo,caption,message,retry});
            cover.Resize+=delegate { splash.Left=(cover.Width-splash.Width)/2; splash.Top=(cover.Height-splash.Height)/2; };
            cover.Controls.Add(splash);
            Controls.Add(cover);
            ConfigureTray();
            Shown+=delegate { InitializeWindow(); };
            pulse.Tick+=delegate {
                if(activation.WaitOne(0)) {
#if DESK_TEST
                    Pass("Activation received");
#endif
                    Present(null);
                }
                if(DateTime.UtcNow>=next) Poll();
            };
        }
        internal void StartInTray() {
            // A message loop with a non-visible main form avoids a flash at sign-in.
            IntPtr handle=Handle;
            BeginInvoke((Action)InitializeWindow);
        }
        void InitializeWindow() {
                if(initialized) return;
                int dark=1;
                try { DwmSetWindowAttribute(Handle,20,ref dark,4); } catch { }
                initialized=true;
                pulse.Start();
                Poll();
#if DESK_TEST
                TestWindow();
#endif
        }
        void ConfigureTray() {
            menu.Font=new Font("Microsoft YaHei UI",9.5f);
            menu.ShowImageMargin=false;
            status.Enabled=false;
            menu.Items.Add(status);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("打开工作台",null,(s,e)=>Present(null));
            menu.Items.Add("美股行情",null,(s,e)=>Present("#desk"));
            menu.Items.Add("AI 模拟",null,(s,e)=>Present("#ai-sim"));
            menu.Items.Add("AI 学习",null,(s,e)=>Present("#ai-learning"));
            menu.Items.Add("收益统计",null,(s,e)=>Present("#performance"));
            menu.Items.Add("设置",null,(s,e)=>Present("#settings"));
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add("重新加载界面",null,(s,e)=>{ Present(null); Restart(); });
            menu.Items.Add(quit);
            quit.Click+=delegate { ExitDesk(); };
            tray.Icon=Icon;
            tray.Text="美股工作台 · 正在连接";
            tray.ContextMenuStrip=menu;
            try { ChangeLanguage(File.ReadAllText(LangFile),false); } catch { }
            tray.MouseClick+=(s,e)=>{if(e.Button==MouseButtons.Left) Present(null);};
            tray.Visible=true;
        }
        void Collapse() {
            if(exiting || !Visible) return;
            Hide();
#if !DESK_TEST
            if(!showedTip) {
                showedTip=true;
                tray.ShowBalloonTip(3000,"美股工作台已收至托盘","后台任务继续运行。单击图标恢复窗口，右键打开菜单或退出。",ToolTipIcon.Info);
            }
#endif
        }
        void Present(string hash) {
            if(exiting) return;
            if(hash!=null) target=hash;
            restoring=true;
            try {
                if(!Visible) Show();
                if(WindowState==FormWindowState.Minimized || IsIconic(Handle))
                    ShowWindow(Handle,lastWindow==FormWindowState.Maximized ? 3 : 9);
                if(WindowState==FormWindowState.Minimized) WindowState=lastWindow;
            } finally { restoring=false; }
            BringToFront();
            Activate();
            if(ready && view!=null && view.CoreWebView2!=null) {
                if(hash!=null) view.CoreWebView2.Navigate(Host.Url+target);
                view.Focus();
            }
            next=DateTime.MinValue;
        }
        [DllImport("user32")] static extern bool ShowWindow(IntPtr hwnd,int cmd);
        [DllImport("user32")] static extern bool IsIconic(IntPtr hwnd);
        protected override void OnResize(EventArgs e) {
            base.OnResize(e);
            if(!initialized || exiting || restoring) return;
            if(WindowState==FormWindowState.Minimized) Collapse();
            else if(Visible) lastWindow=WindowState;
        }
        void ExitDesk() {
            if(asking || exiting) return;
            asking=true;
            string detail=host.Owned ?
                "退出会停止本次由桌面版启动的行情更新和模拟任务，已保存的设置及账本保留。" :
                "桌面版正在复用独立启动的工作台服务。退出窗口会保留原服务和它的模拟任务。";
            if(last!=null && last.Running) detail+="\n当前有模拟任务正在处理。";
            if(last!=null && last.Live.Active) detail+="\n独立实盘窗口仍需单独管理。";
            var result=MessageBox.Show(detail+"\n\n如需继续在托盘运行，请选「取消」。确定退出桌面版吗？",
                "退出美股工作台",MessageBoxButtons.OKCancel,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2);
            asking=false;
            if(result==DialogResult.OK) { exiting=true; Close(); }
        }
        protected override void OnFormClosing(FormClosingEventArgs e) {
            if(!exiting && e.CloseReason==CloseReason.UserClosing) {
                e.Cancel=true;
                Collapse();
                return;
            }
            exiting=true;
            pulse.Stop();
            tray.Visible=false;
            base.OnFormClosing(e);
        }
        protected override void Dispose(bool disposing) {
            if(disposing && !IsDisposed) {
                exiting=true;
                pulse.Dispose();
                tray.Visible=false;
                tray.Dispose();
                menu.Dispose();
                host.Stop();
            }
            base.Dispose(disposing);
        }
        void Banner(string text,bool allowRetry) {
            ready=false;
            message.Text=text;
            retry.Visible=allowRetry;
            cover.Show();
            cover.BringToFront();
        }
        readonly string LangFile=Path.Combine(Host.Profile,"desk-language.txt");
        string language="zh-CN";
        string L(string cn,string tw,string en,string ja) {
            return language=="en"?en:language=="ja"?ja:language=="zh-TW"?tw:cn;
        }
        void ChangeLanguage(string id,bool save) {
            if(id!="zh-CN" && id!="zh-TW" && id!="en" && id!="ja") return;
            language=id;
            var labels=L("打开工作台|美股行情|AI 模拟|AI 学习|收益统计|设置|重新加载界面",
                "打開工作台|美股行情|AI 模擬|AI 學習|收益統計|設定|重新載入介面",
                "Open desk|Markets|AI Paper|AI Learning|Performance|Settings|Reload",
                "開く|米国株|AI 模擬|AI 学習|運用成績|設定|再読み込み").Split('|');
            for(int i=0;i<6;i++)menu.Items[i+2].Text=labels[i];
            menu.Items[9].Text=labels[6];
            if(save)try{File.WriteAllText(LangFile,id);}catch{}
            next=DateTime.MinValue;
        }
        void TrayState(string text) {
            if(last!=null && ready)text=(last.Connected?L("行情已连接","行情已連線","Connected","接続中"):L("行情未连接","行情未連線","Offline","未接続"))+" · "+
                (last.Running?L("模拟处理中","模擬處理中","Running","処理中"):last.Enabled?L("定时模拟已开","定時模擬已開","Scans on","定期オン"):L("定时模拟已关","定時模擬已關","Scans off","定期オフ"))+" · "+
                (last.Live.Active?L("实盘授权中","實盤已授權","Live enabled","実取引許可中"):L("实盘锁定","實盤鎖定","Live locked","実取引ロック"));
            status.Text=text;
            Text=ready ? L(Title,"美股工作台  ·  Self-Evolving Trader","US Desk  ·  Self-Evolving Trader","米国株  ·  Self-Evolving Trader")+"   |   "+text : "正在连接 · "+Title;
            tray.Text=L("美股工作台","美股工作台","US Desk","米国株")+" · "+text;
            quit.Text=host.Owned ? L("退出并停止桌面后台","結束並停止桌面背景服務","Quit and stop desk service","終了してサービスを停止") : L("退出桌面版（保留独立后台）","結束桌面版（保留獨立背景服務）","Quit (keep external service)","終了（外部サービスを維持）");
        }
        void Restart() {
            if(exiting) return;
            restarting=false;
            started=DateTime.MinValue;
            next=DateTime.MinValue;
            misses=0;
            if(view!=null) {
                var old=view;
                view=null;
                old.Dispose();
            }
            navigating=false;
            Banner("正在重新连接…",false);
            Poll();
        }
        async void Poll() {
            if(checking || exiting) return;
            checking=true;
            try {
                var probed=await Task.Run(()=>Host.Probe());
                if(exiting) return;
                next=DateTime.UtcNow.AddSeconds(ready || (!Visible && last!=null)?12:1);
                if(probed.Result==Health.Ready) {
                    misses=0;
                    last=probed.State;
                    restarting=false;
                    TrayState((last.Connected?"行情已连接":"行情未连接")+" · "+
                      (last.Running?"模拟处理中":last.Enabled?"定时模拟已开":"定时模拟已关")+" · "+
                      (last.Live.Active?"实盘授权中":"实盘锁定"));
                    if(Visible && !ready && !navigating && !retry.Visible) await OpenView();
                    return;
                }
                if(ready && probed.Result!=Health.Different && ++misses<2) {
                    next=DateTime.UtcNow.AddSeconds(2);
                    return;
                }
                TrayState("等待本机服务");
                if(probed.Result==Health.Different) {
                    Banner("本机端口的内容与工作台不符，已停止加载。请检查端口占用和程序文件。",true);
                    return;
                }
                if(retry.Visible) return;
                bool timedOut=(DateTime.UtcNow-started).TotalSeconds>50;
                if(probed.Result==Health.Offline && !host.Owned && !restarting) {
                    started=DateTime.UtcNow;
                    restarting=true;
                    host.Start();
                    Banner("正在启动本机服务，准备行情和模拟账本…",false);
                } else if((restarting && timedOut) || (probed.Result==Health.Unavailable && ++misses>8)) {
                    Banner("暂时无法连接本机服务。请检查程序目录及端口占用，再重新连接。",true);
                } else {
                    Banner("正在等待工作台就绪…",false);
                }
            } catch(FileNotFoundException) {
                Banner("缺少本机运行环境。请从项目目录运行 start_us_trader.bat。",true);
            } catch(Exception) {
                if(!exiting) Banner("桌面组件未能加载，请检查 WebView2 运行环境和程序文件。",true);
            } finally { checking=false; }
        }
        static bool Local(string raw) {
            Uri u;
            return Uri.TryCreate(raw,UriKind.Absolute,out u) && u.Scheme=="http" &&
                u.Host=="127.0.0.1" && u.Port==Host.Port && u.UserInfo=="" && u.AbsolutePath=="/";
        }
        static void Link(string raw,bool initiated) {
            Uri u;
            if(!initiated || !Uri.TryCreate(raw,UriKind.Absolute,out u) || u.Scheme!="https" || !u.IsDefaultPort || u.UserInfo!="") return;
            if(u.Host=="www.tradingview.com" || u.Host=="platform.claude.com" || u.Host=="www.interactivebrokers.com") {
                try { Process.Start(new ProcessStartInfo(u.AbsoluteUri){UseShellExecute=true}); } catch { }
            }
        }
        async Task OpenView() {
            navigating=true;
            if(view==null) {
                var w=new WebView2 {Dock=DockStyle.Fill,DefaultBackgroundColor=BackColor,AllowExternalDrop=false};
                view=w;
                Controls.Add(w);
                cover.BringToFront();
                var env=await CoreWebView2Environment.CreateAsync(null,Host.Profile);
                if(exiting || w!=view) return;
                await w.EnsureCoreWebView2Async(env);
                if(exiting || w!=view) return;
                var core=w.CoreWebView2;
                var opts=core.Settings;
                opts.AreDevToolsEnabled=false;
                opts.IsStatusBarEnabled=false;
                opts.AreDefaultContextMenusEnabled=false;
                opts.IsGeneralAutofillEnabled=false;
                opts.IsPasswordAutosaveEnabled=false;
                BindStartup(core);
                opts.AreHostObjectsAllowed=false;
                core.NewWindowRequested+=(s,e)=>{ e.Handled=true; Link(e.Uri,e.IsUserInitiated); };
                core.NavigationStarting+=(s,e)=>{
                    if(!Local(e.Uri)) { e.Cancel=true; Link(e.Uri,e.IsUserInitiated); }
                };
                core.SourceChanged+=(s,e)=>{
                    if(!Local(core.Source)) return;
                    string f=new Uri(core.Source).Fragment;
                    if(f=="#desk" || f=="#settings" || f=="#ai-sim" || f=="#ai-learning" || f=="#performance") target=f;
                };
                core.NavigationCompleted+=(s,e)=>{
                    if(exiting || view!=w) return;
                    navigating=false;
                    if(e.IsSuccess && Local(core.Source)) {
                        ready=true;
                        cover.Hide();
                        if(last!=null) TrayState(status.Text);
                        if(Visible) w.Focus();
                    } else if(e.WebErrorStatus!=CoreWebView2WebErrorStatus.OperationCanceled) {
                        Banner("未能加载工作台。请重新连接。",true);
                    }
                };
                core.ProcessFailed+=(s,e)=>{
                    if(!exiting && view==w && (e.ProcessFailedKind==CoreWebView2ProcessFailedKind.BrowserProcessExited ||
                       e.ProcessFailedKind==CoreWebView2ProcessFailedKind.RenderProcessExited)) {
                        navigating=false;
                        Banner("显示组件已停止。重新连接即可恢复界面。",true);
                    }
                };
            }
            view.CoreWebView2.Navigate(Host.Url+target);
        }
    }
}
