using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;

namespace USDesk {
    // Only this user's shortcut to this application may be changed.
    static class StartupShortcut {
        internal const string Argument="--tray";
        internal static string FileName {
            get {
#if DESK_TEST
                string location=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"TestStartup");
                Directory.CreateDirectory(location);
#else
                string location=Environment.GetFolderPath(Environment.SpecialFolder.Startup);
#endif
                if(String.IsNullOrWhiteSpace(location)) throw new DirectoryNotFoundException();
                return Path.Combine(location,"Self-Evolving Trader.lnk");
            }
        }
        static bool Inspect(bool create) {
            string path=FileName;
            if(!create && !File.Exists(path)) return false;
            dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell",true));
            dynamic link=null;
            try {
                link=shell.CreateShortcut(path);
                if(File.Exists(path)) {
                    if(!String.Equals((string)link.TargetPath,Application.ExecutablePath,StringComparison.OrdinalIgnoreCase)
                       || (string)link.Arguments!=Argument) throw new InvalidOperationException("Unrelated shortcut");
                } else if(create) {
                    link.TargetPath=Application.ExecutablePath;
                    link.WorkingDirectory=Host.Root;
                    link.Arguments=Argument;
                    link.IconLocation=Application.ExecutablePath+",0";
                    link.Description="美股工作台 · 登录 Windows 后启动到托盘";
                    link.WindowStyle=1;
                    link.Save();
                }
                return true;
            } finally {
                if(link!=null) Marshal.FinalReleaseComObject(link);
                Marshal.FinalReleaseComObject(shell);
            }
        }
        internal static string State(string command) {
            try {
                if(command=="startup:on") Inspect(true);
                if(command=="startup:off" && Inspect(false)) File.Delete(FileName);
                bool enabled=Inspect(false);
                if(command!="startup:get" && enabled!=(command=="startup:on")) return "startup:error";
                return enabled?"startup:on":"startup:off";
            } catch(InvalidOperationException) { return "startup:conflict"; }
              catch(Exception) { return "startup:error"; }
        }
    }

    sealed partial class DeskWindow {
        void BindStartup(CoreWebView2 core) {
            // No host object, shell, URL or file path can be supplied from the UI.
            core.Settings.IsWebMessageEnabled=true;
            core.WebMessageReceived+=(sender,args)=>{
                if(exiting || view==null || core!=view.CoreWebView2 || !Local(args.Source) || !Local(core.Source)) return;
                string command;
                try { command=args.TryGetWebMessageAsString(); } catch { return; }
                if(command!=null && command.StartsWith("language:",StringComparison.Ordinal)) {
                    ChangeLanguage(command.Substring(9),true);
                    return;
                }
                if(command!="startup:get" && command!="startup:on" && command!="startup:off") return;
                if(command!="startup:get" && (!Visible || new Uri(core.Source).Fragment!="#settings")) return;
                core.PostWebMessageAsString(StartupShortcut.State(command));
            };
        }
    }
}
