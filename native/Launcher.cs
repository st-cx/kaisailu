using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Diagnostics;
using System.Windows.Forms;
[assembly: AssemblyTitle("开赛路 · 本机备赛助手")]
[assembly: AssemblyProduct("开赛路")]
[assembly: AssemblyCompany("开赛路")]
[assembly: AssemblyVersion("1.1.0.0")]
[assembly: AssemblyFileVersion("1.1.0.0")]

internal static class Launcher {
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode)]
    static extern bool SetDllDirectory(string path);

    [STAThread]
    static int Main(string[] args) {
        SetDllDirectory("");
        string root = Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory);
        bool background = Array.IndexOf(args, "--background") >= 0;
        string python = Path.Combine(root, "runtime", "pythonw.exe");
        string code = Path.Combine(root, "app", "desktop.py");
        try {
            if (!File.Exists(code) || !File.Exists(python)) throw new FileNotFoundException();
            var cfg = new ProcessStartInfo(python, "-B -X utf8 \""+code+"\"" + (background ? " --background" : ""));
            cfg.WorkingDirectory = root;
            cfg.UseShellExecute = false;
            cfg.CreateNoWindow = true;
            cfg.WindowStyle = ProcessWindowStyle.Hidden;
            cfg.EnvironmentVariables.Remove("PYTHONPATH");
            cfg.EnvironmentVariables.Remove("PYTHONHOME");
            cfg.EnvironmentVariables.Remove("PYTHONSTARTUP");
            using (var p = Process.Start(cfg)) {
                if (!p.WaitForExit(2800) || p.ExitCode == 0) return 0;
                throw new Exception();
            }
        } catch {
            if (!background) MessageBox.Show("请先将整个压缩包解压到可写文件夹，并让开赛路与 app、runtime 两个文件夹放在一起。\r\n若文件齐全，请检查数据目录中的启动诊断。", "开赛路启动失败", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
    }
}
