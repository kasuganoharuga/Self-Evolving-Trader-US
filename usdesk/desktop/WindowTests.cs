// Compiled only in the isolated QA executable. Test service has no workers or write routes.
using System;
using System.Diagnostics;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace USDesk {
    sealed partial class DeskWindow {
        static readonly string Report=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"result.txt");
        static void Pass(string text) { File.AppendAllText(Report,text+Environment.NewLine); }
        static void Verify(bool state,string text) {
            if(!state) throw new Exception("Failed: "+text);
            Pass(text);
        }
        async Task WaitFor(string js) {
            for(int i=0;i<100;i++) {
                if(ready && view!=null && await view.CoreWebView2.ExecuteScriptAsync("!!("+js+")")=="true") return;
                if(retry.Visible) throw new Exception(message.Text);
                await Task.Delay(125);
            }
            throw new Exception("Not ready: "+js+" / "+message.Text);
        }
        async void TestWindow() {
            try {
                File.WriteAllText(Report,"");
                Pass("At startup: Visible="+Visible+" Tray="+tray.Visible+" Browser="+(view!=null));
                Verify(!Visible && tray.Visible && view==null,"Tray startup creates no visible main window");
                for(int i=0;i<110 && last==null;i++) await Task.Delay(150);
                Verify(host.Owned && last!=null && !Visible && view==null,"Background service is ready before opening the UI");
                Present("#desk");
                Verify(!Local("https://example.org/") && !Local(Host.Url+"api/state") && Local(Host.Url+"#settings"),"Loopback navigation policy");
                await WaitFor("document.querySelector('#ticker').textContent==='AAPL' && document.querySelector('#chart canvas')");
                Verify(tray.Visible && host.Owned && ready,"Native view and tray using isolated server");
                var borrower=new Host();
                borrower.Start();
                borrower.Stop();
                Verify(!borrower.Owned && host.Owned && Host.Probe().Result==Health.Ready,"Reuses existing service without taking ownership");
                Present("#ai-sim");
                await WaitFor("!document.getElementById('autoPage').hidden && document.getElementById('practice')");
                Verify(!last.Enabled && !last.Live.Active,"No activation on launch");
                WindowState=FormWindowState.Minimized;
                await Task.Delay(450);
                Verify(!Visible && tray.Visible && host.Owned,"Minimize to tray, backend remains active");
                var second=new ProcessStartInfo(Application.ExecutablePath) {
                    WorkingDirectory=Host.Root,UseShellExecute=false,WindowStyle=ProcessWindowStyle.Hidden
                };
                using(var process=Process.Start(second)) {
                    for(int i=0;i<40 && (!Visible || !process.HasExited);i++) await Task.Delay(125);
                    Pass("Visible="+Visible+" Window="+WindowState+" second="+(process.HasExited ? process.ExitCode.ToString() : "running"));
                    Verify(Visible && WindowState!=FormWindowState.Minimized && process.HasExited && process.ExitCode==0,
                           "Second launch restores the first instance");
                }
                Close();
                await Task.Delay(350);
                Verify(!Visible && tray.Visible && host.Owned,"Close button sends window to tray");
                Present("#settings");
                await WaitFor("!document.getElementById('settingsPage').hidden && document.getElementById('liveStatus').textContent==='已锁定'");
                Verify(Visible && !last.Live.Active,"Settings from tray, live remains locked");
                if(StartupShortcut.State("startup:get")=="startup:on") StartupShortcut.State("startup:off");
                await view.CoreWebView2.ExecuteScriptAsync("setupWindowsStartup()");
                await WaitFor("!document.querySelector('#startupToggle').disabled");
                await view.CoreWebView2.ExecuteScriptAsync("document.querySelector('#startupToggle').click()");
                await WaitFor("document.querySelector('#startupToggle').getAttribute('aria-checked')==='true'");
                Verify(File.Exists(StartupShortcut.FileName) && StartupShortcut.State("startup:get")=="startup:on","Startup shortcut points to this app with --tray (isolated folder)");
                await view.CoreWebView2.ExecuteScriptAsync("document.querySelector('#startupToggle').click()");
                await WaitFor("!document.querySelector('#startupToggle').disabled && document.querySelector('#startupToggle').getAttribute('aria-checked')==='false'");
                Verify(!File.Exists(StartupShortcut.FileName),"Switch removes only the isolated shortcut");
                Present("#ai-learning");
                await WaitFor("!document.getElementById('journalPage').hidden && document.getElementById('journalRows')");
                Verify(!last.Live.Active,"Learning history opens from tray");
                Present("#performance");
                await WaitFor("!document.getElementById('performancePage').hidden && document.querySelector('#pMetrics strong')");
                Verify(!last.Live.Active,"Performance opens from tray with live locked");
                Present("#desk");
                await WaitFor("!document.querySelector('#deskPage').hidden && document.querySelector('#ticker').textContent==='AAPL'");
                Verify(Host.Probe().Result==Health.Ready,"Return to quotes");
                WindowState=FormWindowState.Maximized;
                await Task.Delay(250);
                WindowState=FormWindowState.Minimized;
                await Task.Delay(250);
                Verify(!Visible && tray.Visible && Host.Probe().Result==Health.Ready,"Tray hides a maximized window without stopping the service");
                Present(null);
                await Task.Delay(300);
                Verify(Visible && WindowState==FormWindowState.Maximized,"Restore a maximized window");
                pulse.Stop();
                host.Stop();
                await Task.Delay(350);
                Verify(Host.Probe().Result==Health.Offline,"Only owned backend stops at explicit exit");
                Environment.ExitCode=0;
            } catch(Exception e) {
                Pass(e.ToString());
                Environment.ExitCode=2;
            } finally {
                exiting=true;
                Close();
            }
        }
    }
}
