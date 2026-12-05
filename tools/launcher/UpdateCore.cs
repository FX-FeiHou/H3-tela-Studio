// 小肥猴 H3-tela Studio · 更新安装核心（做法照花果山画布客户端）
// 更新包 = zip：manifest.json（签过名的文件清单）+ payload/<相对路径>。
// 安装：先全部校验，再备份旧文件、逐个原子替换；中途失败按日志回滚。模型、素材、成片、设置一律不碰。
using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Security.Cryptography;
using System.Collections.Generic;
using System.Web.Script.Serialization;

public class UpdateEnvelope { public string manifest, signature; }
public class UpdateFile { public string path, sha256; public long size; }
public class UpdatePlan { public string product, version, minimumVersion; public UpdateFile[] files; }
public class UpdateJob { public string root, package, expectedVersion; public int launcherPid, serverPid; public bool restart; }
public class UpdateJournal { public string version, backup; public string[] paths, existed; }

public static class UpdateCore {
    public const string Product = "h3-tela-studio";
    public const string ExeName = "小肥猴H3-tela Studio.exe";
    public const string AppTitle = "小肥猴 H3-tela Studio";
    public static JavaScriptSerializer Json() { return new JavaScriptSerializer { MaxJsonLength = 8 * 1024 * 1024 }; }
    public static string MutexName(string root) {
        using (var sha = SHA256.Create())
            return "Local\\FeiHouTela-" + BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes((Path.GetFullPath(root).TrimEnd('\\') + "\\").ToLowerInvariant()))).Replace("-", "").Substring(0, 24);
    }
    public static string HashFile(string path) { using (var sha = SHA256.Create()) using (var f = File.OpenRead(path)) return BitConverter.ToString(sha.ComputeHash(f)).Replace("-", "").ToLowerInvariant(); }
    public static T Verify<T>(string envelope) {
        var e = Json().Deserialize<UpdateEnvelope>(envelope);
        byte[] bytes = Convert.FromBase64String(e.manifest), sig = Convert.FromBase64String(e.signature);
        using (var rsa = new RSACryptoServiceProvider()) {
            rsa.PersistKeyInCsp = false; rsa.FromXmlString(UpdateTrust.PublicKey);
            if (!rsa.VerifyData(bytes, CryptoConfig.MapNameToOID("SHA256"), sig)) throw new Exception("更新签名无效，已拒绝安装。");
        }
        return Json().Deserialize<T>(Encoding.UTF8.GetString(bytes));
    }
    public static Version Parse(string version) { Version v; if (!Version.TryParse(version, out v) || v.Build < 0 || v.Revision >= 0) throw new Exception("版本号必须为三段数字。"); return v; }
    static string VersionFile(string root) { return Path.Combine(root, "webui", "version.json"); }
    public static string Installed(string root) {
        string f = VersionFile(root); if (!File.Exists(f)) return "1.0.0";
        return Convert.ToString(Json().Deserialize<Dictionary<string, object>>(File.ReadAllText(f))["version"]);
    }
    public static void CheckVersion(string version, string minimum, string current) {
        if (Parse(version) <= Parse(current)) throw new Exception("这个版本已安装，或比当前版本更旧。");
        if (Parse(current) < Parse(minimum)) throw new Exception("此更新需要先升级到 v" + minimum + "。请下载完整包。");
    }
    static readonly string[] Exact = { ExeName, "使用说明.txt", "webui/启动.bat", "webui/update-sources.json", "webui/update-trust.json" };
    // 只有程序文件能被更新。models、webui/data、webui/inputs、webui/outputs、webui/cache 不在名单里，更新碰不到。
    static readonly string[] Prefix = { "webui/static/", "desktop/lib/", "python/", "bin/", "presets/", "assets/", "lib/", "include/", "ffmpeg/" };
    static readonly string[] Reserved = { "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9" };
    public static void ValidatePath(string path) {
        if (String.IsNullOrWhiteSpace(path) || path.Contains("\\") || path.Contains(":") || path.StartsWith("/") || path.Length > 220) throw new Exception("更新包包含非法路径。");
        foreach (string part in path.Split('/')) {
            string stem = part.Split('.')[0].ToUpperInvariant();
            if (part == "" || part == "." || part == ".." || part.EndsWith(".") || part.EndsWith(" ") || part.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 || Reserved.Contains(stem)) throw new Exception("更新包包含不安全的路径。");
        }
        bool allowed = Exact.Contains(path, StringComparer.OrdinalIgnoreCase)
            || Prefix.Any(p => path.StartsWith(p, StringComparison.OrdinalIgnoreCase))
            || System.Text.RegularExpressions.Regex.IsMatch(path, @"^webui/[^/]+\.py$", System.Text.RegularExpressions.RegexOptions.IgnoreCase);
        if (!allowed || path.Split('/').Any(p => p.StartsWith(".") || p.Equals("__pycache__", StringComparison.OrdinalIgnoreCase))) throw new Exception("更新不允许修改此路径：" + path);
    }
    public static string SafePath(string root, string relative) {
        ValidatePath(relative); string full = Path.GetFullPath(Path.Combine(root, relative.Replace('/', Path.DirectorySeparatorChar)));
        if (!full.StartsWith(Path.GetFullPath(root).TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase)) throw new Exception("更新路径超出程序目录。");
        NoLinks(root, full); return full;
    }
    public static void NoLinks(string root, string path) {
        for (string p = Path.GetFullPath(path); p != null; p = Path.GetDirectoryName(p)) {
            if ((File.Exists(p) || Directory.Exists(p)) && (File.GetAttributes(p) & FileAttributes.ReparsePoint) != 0) throw new Exception("更新路径包含链接或联接目录，已停止。");
            if (String.Equals(p.TrimEnd('\\'), Path.GetFullPath(root).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase)) return;
        }
        throw new Exception("更新路径不在指定目录内。");
    }
    public static UpdatePlan Inspect(string zipPath, string root, bool versionCheck = true) {
        using (var zip = ZipFile.OpenRead(zipPath)) {
            var manifest = zip.GetEntry("manifest.json"); if (manifest == null || manifest.Length > 8 * 1024 * 1024) throw new Exception("不是有效的 H3-tela Studio 更新包。");
            UpdatePlan plan; using (var reader = new StreamReader(manifest.Open())) plan = Verify<UpdatePlan>(reader.ReadToEnd());
            if (plan.product != Product || plan.files == null || plan.files.Length == 0 || plan.files.Length > 30000) throw new Exception("更新包产品或文件清单不正确。");
            if (versionCheck) CheckVersion(plan.version, plan.minimumVersion, Installed(root));
            var names = new HashSet<string>(StringComparer.OrdinalIgnoreCase); long total = 0;
            foreach (var f in plan.files) {
                SafePath(root, f.path); if (!names.Add(f.path)) throw new Exception("更新包包含重复文件。");
                var entry = zip.GetEntry("payload/" + f.path);
                if (f.size < 0 || f.size > 3L * 1024 * 1024 * 1024 || entry == null || entry.Length != f.size) throw new Exception("更新文件大小校验失败：" + f.path);
                total += f.size; if (total > 8L * 1024 * 1024 * 1024) throw new Exception("更新包解压大小超出限制。");
                using (var sha = SHA256.Create()) using (var stream = entry.Open()) if (BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant() != f.sha256) throw new Exception("更新文件校验失败：" + f.path);
            }
            if (zip.Entries.Count != names.Count + 1 || zip.Entries.Select(e => e.FullName).Distinct(StringComparer.OrdinalIgnoreCase).Count() != zip.Entries.Count) throw new Exception("更新包含有清单以外的文件。");
            return plan;
        }
    }
    public static void AtomicText(string path, string text) {
        Directory.CreateDirectory(Path.GetDirectoryName(path)); string tmp = path + ".new-" + Guid.NewGuid().ToString("N"); File.WriteAllText(tmp, text, new UTF8Encoding(false));
        if (File.Exists(path)) File.Replace(tmp, path, null); else File.Move(tmp, path);
    }
    public static void AtomicCopy(string source, string target) {
        Directory.CreateDirectory(Path.GetDirectoryName(target)); string tmp = target + ".update-" + Guid.NewGuid().ToString("N");
        try { File.Copy(source, tmp, true); if (File.Exists(target)) File.Replace(tmp, target, null); else File.Move(tmp, target); } finally { if (File.Exists(tmp)) File.Delete(tmp); }
    }
    static string JournalPath(string root) { return Path.Combine(root, ".updates", "transaction.json"); }
    // 上次安装到一半断了（断电、被杀）：按日志把旧文件放回去
    public static void Recover(string root) {
        string jp = JournalPath(root); if (!File.Exists(jp)) return; NoLinks(root, jp);
        var j = Json().Deserialize<UpdateJournal>(File.ReadAllText(jp));
        Guid id; if (!Guid.TryParseExact(j.backup, "N", out id)) throw new Exception("更新恢复记录无效。");
        string backup = Path.Combine(root, ".updates", "backups", j.backup); NoLinks(root, backup);
        var existed = new HashSet<string>(j.existed, StringComparer.OrdinalIgnoreCase);
        foreach (string rel in j.paths) {
            string target = SafePath(root, rel);
            if (existed.Contains(rel)) {
                string old = SafePath(backup, rel);
                // 还没来得及替换的文件不用动（它可能正被占用，硬去覆盖只会让恢复也失败）
                if (File.Exists(target) && new FileInfo(target).Length == new FileInfo(old).Length && HashFile(target) == HashFile(old)) continue;
                AtomicCopy(old, target);
            } else if (File.Exists(target)) File.Delete(target);
        }
        AtomicText(VersionFile(root), Json().Serialize(new { version = j.version })); File.Delete(jp);
    }
    public static UpdatePlan Install(string root, string zipPath, Action<int, int> progress = null) {
        Recover(root); var plan = Inspect(zipPath, root, true); string session = Guid.NewGuid().ToString("N");
        string backup = Path.Combine(root, ".updates", "backups", session), stage = Path.Combine(root, ".updates", "staging", session); NoLinks(root, backup); NoLinks(root, stage);
        Directory.CreateDirectory(backup); Directory.CreateDirectory(stage);
        var existed = new List<string>();
        using (var zip = ZipFile.OpenRead(zipPath)) foreach (var f in plan.files) {
            string target = SafePath(root, f.path), outFile = SafePath(stage, f.path); Directory.CreateDirectory(Path.GetDirectoryName(outFile));
            zip.GetEntry("payload/" + f.path).ExtractToFile(outFile);
            if (File.Exists(target)) { string old = SafePath(backup, f.path); Directory.CreateDirectory(Path.GetDirectoryName(old)); File.Copy(target, old); existed.Add(f.path); }
        }
        var journal = new UpdateJournal { version = Installed(root), backup = session, paths = plan.files.Select(f => f.path).ToArray(), existed = existed.ToArray() };
        AtomicText(JournalPath(root), Json().Serialize(journal));
        try {
            int count = 0; foreach (var f in plan.files) {
                try { AtomicCopy(SafePath(stage, f.path), SafePath(root, f.path)); }
                catch (IOException ex) { throw new Exception("替换不了 " + f.path + "：" + ex.Message); }
                if (progress != null) progress(++count, plan.files.Length);
            }
            AtomicText(VersionFile(root), Json().Serialize(new { version = plan.version }));
            File.Delete(JournalPath(root));
        } catch { Recover(root); throw; }
        try { Directory.Delete(stage, true); } catch { }
        Prune(Path.Combine(root, ".updates", "backups"), 2);
        return plan;
    }
    // 回滚用的旧文件只留最近几次，免得越攒越多
    static void Prune(string dir, int keep) {
        try { foreach (var d in new DirectoryInfo(dir).GetDirectories().OrderByDescending(d => d.CreationTimeUtc).Skip(keep)) d.Delete(true); } catch { }
    }
}
