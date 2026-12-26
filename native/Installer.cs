using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Diagnostics;
using System.Windows.Forms;
using System.Threading;
using System.Drawing;
using System.Text;
[assembly: AssemblyTitle("安装开赛路 · 本机备赛助手")]
[assembly: AssemblyProduct("开赛路")]
[assembly: AssemblyVersion("1.1.0.0")]
[assembly: AssemblyFileVersion("1.1.0.0")]

internal static class Installer {
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)]
    static extern bool SetDllDirectory(string path);
    [DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();
    static string Extract(string parent) {
        string root=Path.GetFullPath(parent);
        Directory.CreateDirectory(root);
        string build=Path.Combine(root,"1.1.0");
        for (int i=2; Directory.Exists(build)||File.Exists(build); i++) build=Path.Combine(root,"1.1.0-"+i.ToString());
        string scratch=Path.Combine(root,"install-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(scratch);
        string prefix=Path.GetFullPath(scratch)+Path.DirectorySeparatorChar;
        using(var input=Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
        using(var archive=new ZipArchive(input,ZipArchiveMode.Read)) {
            foreach(var entry in archive.Entries) {
                if (!entry.FullName.StartsWith("Kaisailu/",StringComparison.Ordinal)) throw new InvalidDataException();
                string name=entry.FullName.Substring(9);
                if (String.IsNullOrEmpty(name)) continue;
                string dest=Path.GetFullPath(Path.Combine(scratch,name.Replace('/','\\')));
                if (!dest.StartsWith(prefix,StringComparison.OrdinalIgnoreCase) || name.Contains(":")) throw new InvalidDataException();
                Directory.CreateDirectory(Path.GetDirectoryName(dest));
                if (!String.IsNullOrEmpty(entry.Name)) entry.ExtractToFile(dest,false);
            }
        }
        if (!File.Exists(Path.Combine(scratch,"开赛路.exe")) || !File.Exists(Path.Combine(scratch,"app","desktop.py"))) throw new InvalidDataException();
        if (!Path.GetFullPath(build).StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException();
        Directory.Move(scratch,build);
        return Path.Combine(build,"开赛路.exe");
    }

    static bool Link(string path) {
        try {
            Type t=Type.GetTypeFromProgID("WScript.Shell");
            dynamic shell=Activator.CreateInstance(t);
            string dir=Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
            string shortcut=Path.Combine(dir,"开赛路 · 本机备赛助手.lnk");
            for(int n=2;File.Exists(shortcut);n++) shortcut=Path.Combine(dir,"开赛路 · 本机备赛助手 ("+n+").lnk");
            dynamic item=shell.CreateShortcut(shortcut);
            item.TargetPath=path;
            item.WorkingDirectory=Path.GetDirectoryName(path);
            item.IconLocation=path+",0";
            item.Description="开赛路 · 个人备赛与赛事追踪";
            item.Save();
            return File.Exists(shortcut);
        } catch {return false;}
    }

    [STAThread]
    static int Main(string[] args) {
        SetDllDirectory("");
        SetProcessDPIAware();
        bool test=args.Length==2 && args[0]=="--verify-extract";
        try {
            if (test) {Extract(args[1]);return 0;}
            Application.EnableVisualStyles();
            string local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string folder=Path.Combine(local,"Programs","Kaisailu");
            string info="将开赛路安装到当前 Windows 用户目录，并创建桌面快捷方式。\r\n\r\n程序位置\r\n"+folder+"\r\n\r\n个人数据单独保存在\r\n"+Path.Combine(local,"Kaisailu","数据")+"\r\n\r\n不需要管理员权限，默认不开机启动。";
            if(MessageBox.Show(info,"开赛路 · 安装本机版",MessageBoxButtons.OKCancel,MessageBoxIcon.Information)!=DialogResult.OK)return 0;
            string path=Extract(folder);
            bool linked=Link(path);
            string next=linked?"已创建桌面快捷方式。":"可从下方位置打开\r\n"+path;
            if(MessageBox.Show(next+"\r\n\r\n现在打开开赛路？","安装完成",MessageBoxButtons.YesNo,MessageBoxIcon.Information)==DialogResult.Yes)
                Process.Start(new ProcessStartInfo(path){WorkingDirectory=Path.GetDirectoryName(path),UseShellExecute=false});
            return 0;
        } catch(Exception error) {
            if (!test)MessageBox.Show("请确认磁盘有足够空间并允许写入当前用户目录。原有档案未被覆盖。\r\n"+error.GetType().Name,"开赛路安装未完成",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1;
        }
    }
}
