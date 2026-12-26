using System;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Net;
using System.Net.NetworkInformation;
using System.Diagnostics;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;

namespace USDesk {
    [DataContract] sealed class DeskState {
        [DataMember(Name="enabled",IsRequired=true)] public bool Enabled { get; set; }
        [DataMember(Name="running",IsRequired=true)] public bool Running { get; set; }
        [DataMember(Name="connected",IsRequired=true)] public bool Connected { get; set; }
        [DataMember(Name="live",IsRequired=true)] public LiveState Live { get; set; }
    }
    [DataContract] sealed class LiveState {
        [DataMember(Name="active",IsRequired=true)] public bool Active { get; set; }
    }
    enum Health { Offline, Unavailable, Ready, Different }
    sealed class Check {
        public Health Result;
        public DeskState State;
    }
    sealed class Host {
#if DESK_TEST
        public const int Port=18778;
        public const string Module="usdesk.tests.desktop_fixture";
        public const string Identity="USDesk.Test.18778";
#else
        public const int Port=8778;
        public const string Module="usdesk.desktop_service";
        public const string Identity="SelfEvolvingTrader.USDesk.8778";
#endif
        public static readonly string Url="http://127.0.0.1:"+Port+"/";
        public static readonly string Root=Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"..","..",".."));
        public static readonly string Profile=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),Identity,"WebView2");
        Process worker;
        public bool Owned { get { return worker!=null && !worker.HasExited; } }
        static byte[] Get(string endpoint) {
            var request=(HttpWebRequest)WebRequest.Create(Url+endpoint);
            request.Proxy=null;
            request.Timeout=3000;
            request.ReadWriteTimeout=3000;
            request.AllowAutoRedirect=false;
            request.KeepAlive=false;
            using(var reply=(HttpWebResponse)request.GetResponse())
            using(var data=reply.GetResponseStream())
            using(var output=new MemoryStream()) {
                if(reply.StatusCode!=HttpStatusCode.OK) throw new InvalidDataException();
                byte[] bytes=new byte[16384];
                int n;
                while((n=data.Read(bytes,0,bytes.Length))>0) {
                    if(output.Length+n>2097152) throw new InvalidDataException();
                    output.Write(bytes,0,n);
                }
                return output.ToArray();
            }
        }
        static bool Listening() {
            return IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners().Any(e=>
              e.Port==Port && (IPAddress.IsLoopback(e.Address) || e.Address.Equals(IPAddress.Any) || e.Address.Equals(IPAddress.IPv6Any)));
        }
        public static Check Probe() {
            try {
                byte[] html=File.ReadAllBytes(Path.Combine(Root,"usdesk","static","index.html"));
                if(!html.SequenceEqual(Get(""))) return new Check {Result=Health.Different};
                using(var input=new MemoryStream(Get("api/ai-sim"))) {
                    var snapshot=(DeskState)new DataContractJsonSerializer(typeof(DeskState)).ReadObject(input);
                    if(snapshot==null || snapshot.Live==null) throw new InvalidDataException();
                    return new Check {Result=Health.Ready, State=snapshot};
                }
            } catch(WebException) {
                try { if(!Listening()) return new Check {Result=Health.Offline}; } catch { }
                return new Check {Result=Health.Unavailable};
            } catch { return new Check {Result=Health.Different}; }
        }
        public void Start() {
            if(Owned || Listening()) return;
            if(worker!=null) { worker.Dispose(); worker=null; }
            string exe=Path.Combine(Root,"usdesk","local","venv","Scripts","python.exe");
            if(!File.Exists(exe)) throw new FileNotFoundException();
            var info=new ProcessStartInfo(exe,"-m "+Module) {
                WorkingDirectory=Root, UseShellExecute=false, CreateNoWindow=true,
                WindowStyle=ProcessWindowStyle.Hidden, RedirectStandardInput=true,
                RedirectStandardOutput=true, RedirectStandardError=true
            };
            info.EnvironmentVariables["PYTHONUTF8"]="1";
            info.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
            worker=Process.Start(info);
            // Drain the pipes, never export or persist account or API details.
            worker.BeginErrorReadLine();
            worker.BeginOutputReadLine();
        }
        public void Stop() {
            if(worker==null) return;
            try {
                if(!worker.HasExited) {
                    worker.StandardInput.Close();
                    worker.WaitForExit(6000);
                }
            } catch { }
            worker.Dispose();
            worker=null;
        }
    }
}
