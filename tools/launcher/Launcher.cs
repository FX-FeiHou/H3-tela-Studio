// 小肥猴 H3-tela Studio · 启动器
// 双击：起后台（webui/server.py）→ 在自己的窗口里打开工作台；关窗口 = 后台和 tela 一起停。
// 带 --install <job.json>：当更新安装器用（由后台把本 exe 复制一份到 .updates/workers 再启动）。
using System;
using System.IO;
using System.Net;
using System.Text;
using System.Linq;
using System.Drawing;
using System.Diagnostics;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Collections.Generic;
using System.Globalization;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

static class Entry {
    public static string Root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    public static string Lib { get { return Path.Combine(Root, "desktop", "lib"); } }
    public static EventWaitHandle Activate;
    [DllImport("kernel32", CharSet = CharSet.Unicode)] static extern bool SetDllDirectory(string path);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    [STAThread] static void Main(string[] args) {
        Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
        if (args.Length == 2 && args[0] == "--install") { Installer.Run(args[1]); return; }
        AppDomain.CurrentDomain.AssemblyResolve += delegate(object sender, ResolveEventArgs a) {
            string p = Path.Combine(Lib, new AssemblyName(a.Name).Name + ".dll");
            // UnsafeLoadFrom：从网上下载再解压的 DLL 带「来自 Internet」标记，LoadFrom 会拒绝加载
            return File.Exists(p) ? Assembly.UnsafeLoadFrom(p) : null;
        };
        SetDllDirectory(Lib);
        string hash = UpdateCore.MutexName(Root).Substring("Local\\FeiHouTela-".Length);
        bool first;
        using (var mutex = new Mutex(true, "Local\\FeiHouTela-" + hash, out first)) {
            Activate = new EventWaitHandle(false, EventResetMode.AutoReset, "Local\\FeiHouTela-Activate-" + hash);
            if (!first) { Activate.Set(); return; }       // 已经开着：把那个窗口叫到前面
            try {
                try { UpdateCore.Recover(Root); } catch (Exception ex) { MessageBox.Show("上次更新没装完，恢复时出错：\n" + ex.Message, UpdateCore.AppTitle); }
                Run();
            } catch (Exception ex) { MessageBox.Show("启动器无法启动：\n" + ex.Message, UpdateCore.AppTitle); }
            finally { Activate.Dispose(); mutex.ReleaseMutex(); }
        }
    }
    [MethodImpl(MethodImplOptions.NoInlining)] static void Run() { Application.Run(new Shell()); }
}

// ---------------------------------------------------------------- 更新安装器（--install）
static class Installer {
    static void EndProcess(int pid, bool polite, int waitMs) {
        if (pid <= 0) return;
        try {
            using (var p = Process.GetProcessById(pid)) {
                if (polite) { try { p.CloseMainWindow(); } catch { } }
                if (p.WaitForExit(waitMs)) return;
                // 连同它起的 tela 一起结束
                var k = Process.Start(new ProcessStartInfo("taskkill", "/PID " + pid + " /T /F") { CreateNoWindow = true, UseShellExecute = false });
                if (k != null) k.WaitForExit(15000);
                p.WaitForExit(15000);
            }
        } catch (ArgumentException) { }      // 已经退出了
    }
    public static void Run(string jobFile) {
        UpdateJob job = null; string error = null; string version = null;
        var form = new Form { Text = UpdateCore.AppTitle + " · 软件更新", Width = 440, Height = 150, FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false, StartPosition = FormStartPosition.CenterScreen, ControlBox = false, BackColor = Color.FromArgb(18, 30, 32), ForeColor = Color.White, TopMost = true };
        try { form.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
        var label = new Label { Text = "正在安装更新，请稍等…", AutoSize = false, Left = 24, Top = 26, Width = 380, Height = 28, Font = new Font("Microsoft YaHei UI", 10.5f) };
        var bar = new ProgressBar { Left = 24, Top = 62, Width = 380, Height = 10, Style = ProgressBarStyle.Marquee, MarqueeAnimationSpeed = 28 };
        form.Controls.Add(label); form.Controls.Add(bar);
        form.Shown += delegate {
            Task.Run(delegate {
                try {
                    job = UpdateCore.Json().Deserialize<UpdateJob>(File.ReadAllText(jobFile));
                    string root = Path.GetFullPath(job.root);
                    if (!File.Exists(Path.Combine(root, "webui", "server.py"))) throw new Exception("找不到完整的程序目录。");
                    int self = Process.GetCurrentProcess().Id;
                    if (job.launcherPid == self || job.serverPid == self) throw new Exception("更新进程参数不正确。");
                    EndProcess(job.launcherPid, true, 20000);
                    EndProcess(job.serverPid, false, 12000);
                    bool first; using (var mutex = new Mutex(true, UpdateCore.MutexName(root), out first)) {
                        if (!first) throw new Exception("程序仍在运行，请完全退出后重试。");
                        try {
                            if (UpdateCore.Installed(root) != job.expectedVersion) throw new Exception("安装期间程序版本发生变化，请重新检查更新。");
                            var plan = UpdateCore.Install(root, job.package, delegate(int done, int all) {
                                try { form.BeginInvoke((Action)delegate { bar.Style = ProgressBarStyle.Continuous; bar.Maximum = all; bar.Value = Math.Min(done, all); label.Text = "正在安装更新… " + done + " / " + all; }); } catch { }
                            });
                            version = plan.version;
                            try { File.Delete(Path.Combine(root, ".updates", "pending.json")); File.Delete(job.package); } catch { }
                        } finally { mutex.ReleaseMutex(); }
                    }
                } catch (Exception ex) { error = ex.Message; }
                try { form.BeginInvoke((Action)delegate { form.Close(); }); } catch { }
            });
        };
        Application.Run(form);
        if (job == null) { MessageBox.Show("更新未完成：\n" + (error ?? "参数不正确") , UpdateCore.AppTitle + " · 软件更新", MessageBoxButtons.OK, MessageBoxIcon.Warning); return; }
        try {
            UpdateCore.AtomicText(Path.Combine(job.root, ".updates", "result.json"), UpdateCore.Json().Serialize(error == null
                ? (object)new { success = true, message = "更新安装完成。", version = version }
                : new { success = false, message = error }));
        } catch { }
        try { File.Delete(jobFile); } catch { }
        if (error != null) MessageBox.Show("更新未完成：\n" + error + "\n\n程序文件已恢复成更新前的样子。", UpdateCore.AppTitle + " · 软件更新", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        if (job.restart) {
            try { Process.Start(new ProcessStartInfo(Path.Combine(job.root, UpdateCore.ExeName)) { UseShellExecute = true, WorkingDirectory = job.root }); } catch { }
        }
    }
}

// ---------------------------------------------------------------- 后台进程（python webui/server.py）
sealed class Service : IDisposable {
    public Process Child;
    public int Port = 8770;
    public bool Attached;          // 后台本来就开着（比如用 启动.bat 开的）：只连上去，关窗口不停它
    public string LogFile;
    public string Url { get { return "http://127.0.0.1:" + Port + "/"; } }
    public bool Running { get { try { return Child != null && !Child.HasExited; } catch { return false; } } }
    IntPtr job;
    StreamWriter log;
    readonly object gate = new object();
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr CreateJobObject(IntPtr attrs, string name);
    [DllImport("kernel32.dll")] static extern bool SetInformationJobObject(IntPtr job, int cls, IntPtr info, uint length);
    [DllImport("kernel32.dll")] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr process);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    [StructLayout(LayoutKind.Sequential)] struct Basic { public long a, b; public uint flags; public UIntPtr c, d; public uint e; public UIntPtr f; public uint g, h; }
    [StructLayout(LayoutKind.Sequential)] struct Counters { public ulong a, b, c, d, e, f; }
    [StructLayout(LayoutKind.Sequential)] struct Extended { public Basic basic; public Counters io; public UIntPtr a, b, c, d; }

    public Service(string root) {
        LogFile = Path.Combine(root, "webui", "data", "launcher.log");
        try {
            var s = UpdateCore.Json().Deserialize<Dictionary<string, object>>(File.ReadAllText(Path.Combine(root, "webui", "data", "settings.json")));
            if (s.ContainsKey("webui_port")) Port = Convert.ToInt32(s["webui_port"]);
        } catch { }
    }
    public bool Healthy(int timeoutMs = 1500) {
        try {
            var req = (HttpWebRequest)WebRequest.Create(Url + "api/settings"); req.Timeout = timeoutMs; req.ReadWriteTimeout = timeoutMs; req.Proxy = null;
            using (var res = (HttpWebResponse)req.GetResponse()) using (var r = new StreamReader(res.GetResponseStream())) return res.StatusCode == HttpStatusCode.OK && r.ReadToEnd().Contains("webui_port");
        } catch { return false; }
    }
    void Write(string line) { lock (gate) { try { if (log != null) { log.WriteLine(line); log.Flush(); } } catch { } } }
    public void Start(string root) {
        if (Healthy()) { Attached = true; return; }
        string py = Path.Combine(root, "python", "python.exe"); if (!File.Exists(py)) py = "python";
        Directory.CreateDirectory(Path.GetDirectoryName(LogFile));
        try { if (File.Exists(LogFile) && new FileInfo(LogFile).Length > 2 * 1024 * 1024) File.Delete(LogFile); } catch { }
        try { log = new StreamWriter(new FileStream(LogFile, FileMode.Append, FileAccess.Write, FileShare.ReadWrite), new UTF8Encoding(false)); } catch { }
        Write("---- " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " 启动后台：" + py);
        var info = new ProcessStartInfo(py, "-X utf8 -B \"" + Path.Combine(root, "webui", "server.py") + "\" --no-browser") {
            WorkingDirectory = Path.Combine(root, "webui"), UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
        info.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        info.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
        info.EnvironmentVariables["TELA_STUDIO_LAUNCHER_PID"] = Process.GetCurrentProcess().Id.ToString();
        try { Child = Process.Start(info); }
        catch (Exception ex) { throw new Exception("后台起不来：找不到 Python。\n完整包里应该有 python 文件夹；自己搭的环境请先装 Python 3.10 以上。\n\n" + ex.Message); }
        Child.OutputDataReceived += delegate(object s, DataReceivedEventArgs e) { if (e.Data != null) Write(e.Data); };
        Child.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e) { if (e.Data != null) Write(e.Data); };
        Child.BeginOutputReadLine(); Child.BeginErrorReadLine();
        // 作业对象：启动器不管怎么没的（包括被任务管理器结束），后台和 tela 都跟着停，不留着占显存。
        // 允许脱离（0x800）：更新安装器要活过启动器。
        try {
            job = CreateJobObject(IntPtr.Zero, null);
            var ext = new Extended(); ext.basic.flags = 0x2000 | 0x800;
            int size = Marshal.SizeOf(typeof(Extended)); IntPtr mem = Marshal.AllocHGlobal(size);
            try { Marshal.StructureToPtr(ext, mem, false); SetInformationJobObject(job, 9, mem, (uint)size); } finally { Marshal.FreeHGlobal(mem); }
            AssignProcessToJobObject(job, Child.Handle);
        } catch { }
    }
    public string Tail(int lines = 12) {
        try { using (var f = new FileStream(LogFile, FileMode.Open, FileAccess.Read, FileShare.ReadWrite)) using (var r = new StreamReader(f, Encoding.UTF8)) return String.Join("\n", r.ReadToEnd().Split('\n').Reverse().Take(lines).Reverse()).Trim(); } catch { return ""; }
    }
    // 还有没有任务在跑或排队
    public bool Busy() {
        try {
            var req = (HttpWebRequest)WebRequest.Create(Url + "api/busy"); req.Timeout = 1200; req.Proxy = null;
            using (var res = (HttpWebResponse)req.GetResponse()) using (var r = new StreamReader(res.GetResponseStream())) return r.ReadToEnd().Replace(" ", "").Contains("\"busy\":true");
        } catch { return false; }
    }
    public void Dispose() {
        if (Attached) return;
        try { if (Running) { Child.Kill(); Child.WaitForExit(3000); } } catch { }
        try { if (job != IntPtr.Zero) { CloseHandle(job); job = IntPtr.Zero; } } catch { }
        lock (gate) { try { if (log != null) log.Dispose(); } catch { } log = null; }
    }
}

// ---------------------------------------------------------------- 启动画面
// 深色底 + 紫色光晕，头像（不带图标的方块底），渐变字标 H3-tela Studio。全部自己画，窗口多大都居中。
// 动效「星光汇聚」：星点从四周飞向中心汇成光晕，头像淡入，字标逐字浮现；之后星点闪烁、头像周围不时闪出小星星，直到工作台加载好。
sealed class Splash : Control {
    readonly Image mascot;
    readonly string version;
    string note = "正在启动工作台…"; bool long_, error;
    const float MascotBody = 360f, MascotPad = 144f;          // splash-mascot.png：头像本体高 360，四周留 144 的柔光边
    readonly Stopwatch clock = Stopwatch.StartNew();
    readonly System.Windows.Forms.Timer tick = new System.Windows.Forms.Timer { Interval = 33 };
    struct Star { public float A, D, S, Delay, Tw, R; public Color C; }
    readonly Star[] stars;
    static readonly Color[] StarColors = { Color.FromArgb(255, 227, 163), Color.FromArgb(196, 160, 255), Color.FromArgb(255, 159, 200), Color.FromArgb(95, 212, 255) };

    public Splash() {
        SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
        try { using (var st = typeof(Splash).Assembly.GetManifestResourceStream("splash-mascot.png")) if (st != null) mascot = Image.FromStream(st); } catch { }
        try { version = "v" + System.Text.RegularExpressions.Regex.Replace(UpdateCore.Installed(Entry.Root), @"^(\d+\.\d+)\.0$", "$1"); } catch { version = ""; }
        var rnd = new Random(7);
        stars = new Star[140];
        for (int i = 0; i < stars.Length; i++)
            stars[i] = new Star { A = (float)(rnd.NextDouble() * 7), D = 600 + (float)rnd.NextDouble() * 500, S = .8f + (float)rnd.NextDouble() * 2,
                                  Delay = (float)rnd.NextDouble() * .5f, Tw = (float)(rnd.NextDouble() * 7), R = 40 + (float)rnd.NextDouble() * 230, C = StarColors[i % 4] };
        tick.Tick += delegate { Invalidate(); };
        tick.Start();
    }
    protected override void OnVisibleChanged(EventArgs e) {
        base.OnVisibleChanged(e);
        if (Visible) tick.Start(); else tick.Stop();               // 工作台出来后启动画面藏起来，动画也停掉
    }
    protected override void Dispose(bool disposing) { if (disposing) tick.Dispose(); base.Dispose(disposing); }
    // 换底下那行字。多行的说明（报错、没有 WebView2）改放到字标下面，能折行
    public void Say(string text, bool isError) { note = text ?? ""; error = isError; long_ = true; Invalidate(); }

    static float Cl(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
    static float P(float t, float a, float b) { return Cl((t - a) / (b - a)); }
    static float Out(float x) { return 1 - (float)Math.Pow(1 - x, 3); }
    static int A255(float a) { return (int)Math.Round(Cl(a) * 255); }
    static Font F(string family, float px, FontStyle st) { return new Font(family, Math.Max(1f, px), st, GraphicsUnit.Pixel); }
    static void Glow(Graphics g, float cx, float cy, float r, Color c) {
        if (r < 1 || c.A == 0) return;
        using (var path = new System.Drawing.Drawing2D.GraphicsPath()) {
            path.AddEllipse(cx - r, cy - r, r * 2, r * 2);
            using (var b = new System.Drawing.Drawing2D.PathGradientBrush(path)) {
                b.CenterPoint = new PointF(cx, cy); b.CenterColor = c; b.SurroundColors = new[] { Color.FromArgb(0, c) };
                b.Blend = new System.Drawing.Drawing2D.Blend { Positions = new[] { 0f, .25f, .5f, .75f, 1f }, Factors = new[] { 0f, .08f, .35f, .75f, 1f } };
                g.FillEllipse(b, cx - r, cy - r, r * 2, r * 2);
            }
        }
    }
    // 四角小星星（和头像图里的一样），s = 半径
    static void Sparkle(Graphics g, float x, float y, float s, Color c, float a) {
        if (a <= 0 || s <= 0) return;
        var pts = new PointF[] { new PointF(x, y - s), new PointF(x + s * .32f, y), new PointF(x, y + s), new PointF(x - s * .32f, y) };
        using (var path = new System.Drawing.Drawing2D.GraphicsPath()) {
            for (int i = 0; i < 4; i++) {                             // 每段向中心凹的曲线（二次曲线换成三次）
                PointF p0 = pts[i], p2 = pts[(i + 1) % 4];
                path.AddBezier(p0, new PointF(p0.X + (x - p0.X) * 2 / 3f, p0.Y + (y - p0.Y) * 2 / 3f),
                               new PointF(p2.X + (x - p2.X) * 2 / 3f, p2.Y + (y - p2.Y) * 2 / 3f), p2);
            }
            using (var b = new SolidBrush(Color.FromArgb(A255(a), c))) g.FillPath(b, path);
        }
        using (var path = new System.Drawing.Drawing2D.GraphicsPath()) {
            float h = s * .8f, w = s * .3f;
            var q = new PointF[] { new PointF(x - h, y), new PointF(x, y - w), new PointF(x + h, y), new PointF(x, y + w) };
            for (int i = 0; i < 4; i++) {
                PointF p0 = q[i], p2 = q[(i + 1) % 4];
                path.AddBezier(p0, new PointF(p0.X + (x - p0.X) * 2 / 3f, p0.Y + (y - p0.Y) * 2 / 3f),
                               new PointF(p2.X + (x - p2.X) * 2 / 3f, p2.Y + (y - p2.Y) * 2 / 3f), p2);
            }
            using (var b = new SolidBrush(Color.FromArgb(A255(a), c))) g.FillPath(b, path);
        }
    }
    protected override void OnPaintBackground(PaintEventArgs e) { }
    protected override void OnPaint(PaintEventArgs e) {
        var g = e.Graphics; int W = ClientSize.Width, H = ClientSize.Height;
        g.Clear(Color.FromArgb(9, 7, 15));
        if (W < 10 || H < 10) return;
        float t = (float)clock.Elapsed.TotalSeconds;
        g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
        g.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
        g.PixelOffsetMode = System.Drawing.Drawing2D.PixelOffsetMode.HighQuality;
        g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAlias;
        float k = Math.Max(.8f, Math.Min(1.6f, Math.Min(W / 1440f, H / 860f) * 1.05f)) * Math.Max(1f, g.DpiX / 96f) / (g.DpiX > 96 ? 1.1f : 1f);
        float cx = W / 2f, cy = H / 2f, my = cy - 92 * k;

        // 光晕：随星点汇聚变亮、变大
        float ga = .3f + .7f * Out(P(t, .5f, 1.2f)), gs = .7f + .3f * Out(P(t, .5f, 1.3f));
        Glow(g, cx, cy - 40 * k, 560 * k * gs, Color.FromArgb(A255(.92f * ga), 58, 30, 112));
        Glow(g, cx, cy - 60 * k, 260 * k * gs, Color.FromArgb(A255(.5f * ga), 118, 62, 190));

        // 星点：从远处飞到头像周围，到位后闪烁、缓缓公转
        foreach (var s in stars) {
            float q = Out(P(t, s.Delay, s.Delay + .9f)), d = (s.D + (s.R - s.D) * q) * k, ang = s.A + q * .6f + t * .05f;
            float x = cx + (float)Math.Cos(ang) * d * 1.25f, y = my + (float)Math.Sin(ang) * d * .8f;
            float tw = q >= 1 ? .35f + .65f * (float)Math.Pow(Math.Abs(Math.Sin(t * 1.5f + s.Tw)), 3) : q;
            float r = s.S * k;
            using (var b = new SolidBrush(Color.FromArgb(A255(tw * .9f), s.C))) g.FillEllipse(b, x - r, y - r, r * 2, r * 2);
        }

        if (mascot != null) {
            float ma = P(t, .8f, 1.1f), ms = .85f + .15f * Out(P(t, .8f, 1.3f));
            if (ma > 0) {
                float body = 150 * k * ms, sc = body / MascotBody, iw = mascot.Width * sc, ih = mascot.Height * sc;
                var cm = new System.Drawing.Imaging.ColorMatrix { Matrix33 = ma };
                using (var ia = new System.Drawing.Imaging.ImageAttributes()) {
                    ia.SetColorMatrix(cm);
                    g.DrawImage(mascot, new Rectangle((int)(cx - iw / 2), (int)(my - ih / 2), (int)iw, (int)ih), 0, 0, mascot.Width, mascot.Height, GraphicsUnit.Pixel, ia);
                }
            }
        }
        // 头像周围的小星星，轮流闪一下
        if (t > 1.2f) {
            float[][] sp = { new[] { -118f, -40f, 0f }, new[] { 112f, -64f, .9f }, new[] { -86f, 62f, 1.7f }, new[] { 128f, 40f, 2.5f } };
            foreach (var v in sp) {
                float q = ((t - 1.2f + v[2]) % 3.2f) / .7f;
                if (q > 1) continue;
                float a = (float)Math.Sin(q * Math.PI);
                Sparkle(g, cx + v[0] * k, my + v[1] * k, (9 + 7 * a) * k, v[2] > 1.5f ? Color.FromArgb(255, 204, 102) : Color.FromArgb(230, 216, 255), a);
            }
        }

        var fmt = System.Drawing.StringFormat.GenericTypographic;
        using (var f1 = F("Segoe UI Semibold", 38 * k, FontStyle.Regular)) using (var f2 = F("Segoe UI Light", 22 * k, FontStyle.Regular)) {
            const string word = "H3-tela";
            SizeF a = g.MeasureString(word, f1, 4000, fmt), b = g.MeasureString("Studio", f2, 4000, fmt);
            float gap = 10 * k, x = cx - (a.Width + gap + b.Width) / 2, baseY = cy + 50 * k;
            float asc1 = f1.Size * f1.FontFamily.GetCellAscent(f1.Style) / f1.FontFamily.GetEmHeight(f1.Style);
            float asc2 = f2.Size * f2.FontFamily.GetCellAscent(f2.Style) / f2.FontFamily.GetEmHeight(f2.Style);
            var box = new RectangleF(x - 1, baseY - asc1, a.Width + 2, a.Height);
            float px = x;
            for (int i = 0; i < word.Length; i++) {                   // 逐字浮现
                float la = Out(P(t, 1.0f + i * .06f, 1.35f + i * .06f));
                string ch = word.Substring(i, 1);
                float cw = g.MeasureString(word.Substring(0, i + 1), f1, 4000, fmt).Width - g.MeasureString(word.Substring(0, i), f1, 4000, fmt).Width;
                if (la > 0)
                    using (var gb = new System.Drawing.Drawing2D.LinearGradientBrush(box, Color.FromArgb(A255(la), 255, 255, 255), Color.FromArgb(A255(la), 196, 160, 255), 0f))
                        g.DrawString(ch, f1, gb, px, baseY - asc1 + (1 - la) * 18 * k, fmt);
                px += cw;
            }
            float sa = P(t, 1.3f, 1.6f);
            if (sa > 0) using (var sb = new SolidBrush(Color.FromArgb(A255(sa), 150, 132, 190))) g.DrawString("Studio", f2, sb, x + a.Width + gap, baseY - asc2, fmt);
        }
        var mid = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center };
        float ta = P(t, 1.4f, 1.7f);
        using (var f = F("Microsoft YaHei UI", 12 * k, FontStyle.Regular)) using (var b = new SolidBrush(Color.FromArgb(A255(ta), 190, 170, 228)))
            g.DrawString("小  肥  猴", f, b, cx, cy + 82 * k, mid);
        if (long_) {
            var top = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Near };
            float w = Math.Min(W - 80, 980 * k);
            using (var f = F("Microsoft YaHei UI", 13 * k, FontStyle.Regular)) using (var b = new SolidBrush(error ? Color.FromArgb(255, 190, 170) : Color.FromArgb(200, 188, 228)))
                g.DrawString(note, f, b, new RectangleF(cx - w / 2, cy + 118 * k, w, Math.Max(20, H - (cy + 118 * k) - 24)), top);
        } else {
            using (var f = F("Microsoft YaHei UI", 12 * k, FontStyle.Regular)) using (var b = new SolidBrush(Color.FromArgb(A255(ta), 150, 135, 185)))
                g.DrawString(note, f, b, cx, H - 58 * k, mid);
        }
        var right = new StringFormat { Alignment = StringAlignment.Far, LineAlignment = StringAlignment.Center };
        using (var f = F("Segoe UI", 11 * k, FontStyle.Regular)) using (var b = new SolidBrush(Color.FromArgb(95, 84, 125)))
            g.DrawString(version, f, b, W - 36 * k, H - 34 * k, right);
    }
}

// ---------------------------------------------------------------- 主窗口
sealed class Shell : Form {
    readonly Service service;
    readonly Splash splash;
    WebView2 view;
    bool full; FormBorderStyle oldBorder; FormWindowState oldState; Rectangle oldBounds;
    bool quitting;
    readonly string boundsFile;
    static readonly Color Dark = Color.FromArgb(9, 7, 15);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr hwnd);
    // 界面缩放：设置里的 ui_zoom，"auto" 或 0.7~1.3。自动 = Windows 缩放 150% 及以上、窗口又放不下整个界面时缩小，最小 75%
    string uiZoom = "auto";
    readonly System.Windows.Forms.Timer zoomTimer = new System.Windows.Forms.Timer { Interval = 150 };

    public Shell() {
        Text = UpdateCore.AppTitle; BackColor = Dark; ForeColor = Color.White; MinimumSize = new Size(1100, 700);
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
        boundsFile = Path.Combine(Entry.Root, "webui", "data", "window.json");
        LoadBounds();
        uiZoom = ReadUiZoom();
        zoomTimer.Tick += delegate { zoomTimer.Stop(); ApplyZoom(); };
        Resize += delegate { zoomTimer.Stop(); zoomTimer.Start(); };
        splash = new Splash { Dock = DockStyle.Fill };
        Controls.Add(splash);
        service = new Service(Entry.Root);
        Shown += async delegate { await Boot(); };
        FormClosing += OnClosing;
        // 第二次双击 exe：把这个窗口叫到前面
        var t = new Thread(delegate() { try { while (Entry.Activate.WaitOne()) { try { BeginInvoke((Action)delegate { if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal; Activate(); }); } catch { } } } catch { } }) { IsBackground = true };
        t.Start();
    }
    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e);
        try { int on = 1; if (DwmSetWindowAttribute(Handle, 20, ref on, 4) != 0) DwmSetWindowAttribute(Handle, 19, ref on, 4); } catch { }   // 深色标题栏
    }
    const int WM_DPICHANGED = 0x02E0;
    protected override void WndProc(ref Message m) {
        base.WndProc(ref m);
        if (m.Msg == WM_DPICHANGED) { zoomTimer.Stop(); zoomTimer.Start(); }     // 拖到缩放比例不同的另一块屏上
    }
    static string ReadUiZoom() {
        try {
            var d = UpdateCore.Json().Deserialize<Dictionary<string, object>>(File.ReadAllText(Path.Combine(Entry.Root, "webui", "data", "settings.json")));
            object v; return d.TryGetValue("ui_zoom", out v) && v != null ? Convert.ToString(v, CultureInfo.InvariantCulture) : "auto";
        } catch { return "auto"; }
    }
    double DpiScale() {
        try { uint d = GetDpiForWindow(Handle); if (d > 0) return d / 96.0; } catch { }
        try { using (var g = CreateGraphics()) return g.DpiX / 96.0; } catch { return 1; }
    }
    double ZoomWanted() {
        double v;
        if (uiZoom != "auto" && Double.TryParse(uiZoom, NumberStyles.Float, CultureInfo.InvariantCulture, out v) && v >= 0.5 && v <= 2) return v;
        double s = DpiScale();
        if (s < 1.5) return 1;
        double w = ClientSize.Width / s, h = ClientSize.Height / s;          // 换算成 100% 缩放下的大小
        return Math.Max(0.75, Math.Min(1, Math.Min(w / 1700, h / 940)));
    }
    void ApplyZoom() {
        if (view == null || view.CoreWebView2 == null || WindowState == FormWindowState.Minimized || ClientSize.Width < 50) return;
        double z = Math.Round(ZoomWanted(), 2);
        try {
            if (Math.Abs(view.ZoomFactor - z) > 0.005) view.ZoomFactor = z;
            view.CoreWebView2.PostWebMessageAsJson("{\"ui_zoom_now\":" + z.ToString(CultureInfo.InvariantCulture) + "}");   // 设置页显示「自动 · 85%」
        } catch { }
    }
    void LoadBounds() {
        var area = Screen.PrimaryScreen.WorkingArea;
        int w = Math.Min(1680, area.Width - 60), h = Math.Min(1020, area.Height - 60);
        StartPosition = FormStartPosition.Manual; Bounds = new Rectangle(area.Left + (area.Width - w) / 2, area.Top + (area.Height - h) / 2, w, h);
        try {
            var d = UpdateCore.Json().Deserialize<Dictionary<string, object>>(File.ReadAllText(boundsFile));
            var r = new Rectangle(Convert.ToInt32(d["x"]), Convert.ToInt32(d["y"]), Convert.ToInt32(d["w"]), Convert.ToInt32(d["h"]));
            if (r.Width >= 900 && r.Height >= 600 && Screen.AllScreens.Any(s => s.WorkingArea.IntersectsWith(r))) Bounds = r;
            if (Convert.ToBoolean(d["max"])) WindowState = FormWindowState.Maximized;
        } catch { }
    }
    void SaveBounds() {
        try {
            if (full) return;
            var r = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds_();
            UpdateCore.AtomicText(boundsFile, UpdateCore.Json().Serialize(new { x = r.X, y = r.Y, w = r.Width, h = r.Height, max = WindowState == FormWindowState.Maximized }));
        } catch { }
    }
    Rectangle RestoreBounds_() { return base.RestoreBounds; }

    async Task Boot() {
        try {
            await Task.Run(delegate { service.Start(Entry.Root); });
            if (!service.Attached) {
                var clock = Stopwatch.StartNew(); bool ok = false;
                while (clock.ElapsedMilliseconds < 60000) {
                    if (!service.Running) break;
                    if (await Task.Run(delegate { return service.Healthy(1000); })) { ok = true; break; }
                    await Task.Delay(250);
                }
                if (!ok) throw new Exception((service.Running ? "后台 60 秒内没有响应。" : "后台刚启动就退出了。") + "\n\n" + service.Tail() + "\n\n完整日志：" + service.LogFile);
            }
            await OpenView();
        } catch (Exception ex) {
            splash.Say("没能启动：\n" + ex.Message, true);
        }
    }
    [MethodImpl(MethodImplOptions.NoInlining)]
    async Task OpenView() {
        string data = Path.Combine(Entry.Root, "webui", "data", "webview2");
        CoreWebView2Environment env;
        try {
            CoreWebView2Environment.SetLoaderDllFolderPath(Entry.Lib);
            // 允许带声音自动播放：鼠标移到成片上就出声，不用先点一下页面
            env = await CoreWebView2Environment.CreateAsync(null, data, new CoreWebView2EnvironmentOptions("--autoplay-policy=no-user-gesture-required --disable-features=msSmartScreenProtection"));
        } catch (Exception ex) {
            // 没装 WebView2 运行库（Win10 老系统可能没有）：退回用默认浏览器打开
            Process.Start(new ProcessStartInfo(service.Url) { UseShellExecute = true });
            splash.Say("这台电脑没有 WebView2 运行库，已改用浏览器打开工作台。\n关闭这个窗口会同时停止后台。\n\n（装上 Microsoft Edge WebView2 Runtime 后，工作台会直接显示在这个窗口里）\n" + ex.Message, false);
            return;
        }
        view = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = Dark, Visible = false };
        Controls.Add(view);
        await view.EnsureCoreWebView2Async(env);
        var core = view.CoreWebView2;
        core.Settings.IsStatusBarEnabled = false;
        core.Settings.AreDefaultContextMenusEnabled = true;
        core.Settings.IsPasswordAutosaveEnabled = false; core.Settings.IsGeneralAutofillEnabled = false;
        core.DocumentTitleChanged += delegate { try { string t = core.DocumentTitle; Text = String.IsNullOrWhiteSpace(t) ? UpdateCore.AppTitle : t; } catch { } };
        // 页面里点「打开链接」之类：交给系统默认浏览器，不在这里另开小窗
        core.NewWindowRequested += delegate(object s, CoreWebView2NewWindowRequestedEventArgs e) {
            e.Handled = true;
            try { Uri u; if (Uri.TryCreate(e.Uri, UriKind.Absolute, out u) && (u.Scheme == "http" || u.Scheme == "https")) Process.Start(new ProcessStartInfo(e.Uri) { UseShellExecute = true }); } catch { }
        };
        core.PermissionRequested += delegate(object s, CoreWebView2PermissionRequestedEventArgs e) {
            if (e.PermissionKind == CoreWebView2PermissionKind.Notifications || e.PermissionKind == CoreWebView2PermissionKind.ClipboardRead) e.State = CoreWebView2PermissionState.Allow;
        };
        core.ContainsFullScreenElementChanged += delegate { SetFull(core.ContainsFullScreenElement); };
        // 页面发来的界面缩放设置（打开页面时和改设置时各发一次）
        core.WebMessageReceived += delegate(object s, CoreWebView2WebMessageReceivedEventArgs e) {
            try {
                var d = UpdateCore.Json().Deserialize<Dictionary<string, object>>(e.WebMessageAsJson);
                object v; if (d != null && d.TryGetValue("ui_zoom", out v)) { uiZoom = v == null ? "auto" : Convert.ToString(v, CultureInfo.InvariantCulture); ApplyZoom(); }
            } catch { }
        };
        core.ProcessFailed += delegate { try { BeginInvoke((Action)delegate { try { core.Reload(); } catch { } }); } catch { } };
        bool shown = false;
        core.NavigationCompleted += delegate { ApplyZoom(); if (shown) return; shown = true; view.Visible = true; view.BringToFront(); splash.Visible = false; view.Focus(); };
        core.Navigate(service.Url);
        // 后台自己没了（崩了、被结束）：说清楚，别留一个白窗口
        if (!service.Attached) {
            var watch = new System.Windows.Forms.Timer { Interval = 1500 };
            watch.Tick += delegate {
                if (quitting || service.Running) return; watch.Stop();
                if (File.Exists(Path.Combine(Entry.Root, ".updates", "job.json"))) { quitting = true; Close(); return; }   // 正在装更新
                MessageBox.Show(this, "后台已经停止运行。\n\n" + service.Tail() + "\n\n完整日志：" + service.LogFile, UpdateCore.AppTitle, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                quitting = true; Close();
            };
            watch.Start();
        }
    }
    void SetFull(bool on) {
        if (on == full) return;
        if (on) { oldBorder = FormBorderStyle; oldState = WindowState; oldBounds = Bounds; full = true; WindowState = FormWindowState.Normal; FormBorderStyle = FormBorderStyle.None; Bounds = Screen.FromControl(this).Bounds; }
        else { FormBorderStyle = oldBorder; Bounds = oldBounds; WindowState = oldState; full = false; }
    }
    void OnClosing(object sender, FormClosingEventArgs e) {
        if (!quitting && !service.Attached && e.CloseReason == CloseReason.UserClosing
            && !File.Exists(Path.Combine(Entry.Root, ".updates", "job.json")) && service.Running && service.Busy()) {
            if (MessageBox.Show(this, "还有任务在生成或排队。\n现在关掉会中断它们，确定要退出吗？", UpdateCore.AppTitle, MessageBoxButtons.OKCancel, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) != DialogResult.OK) { e.Cancel = true; return; }
        }
        quitting = true; SaveBounds();
        try { if (view != null) view.Dispose(); } catch { }
        service.Dispose();
    }
}
