using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: AssemblyTitle("MoJing")]
[assembly: AssemblyDescription("MoJing local creative workspace launcher")]
[assembly: AssemblyCompany("MoJing")]
[assembly: AssemblyProduct("MoJing")]
[assembly: AssemblyVersion("7.0.0.0")]
[assembly: AssemblyFileVersion("7.0.0.0")]

namespace MoJing.Launcher
{
    internal static class Program
    {
        private const int PreferredBackendPort = 8000;
        private const int PreferredHelperPort = 39765;
        private const string LauncherVersion = "7.0.0";
        private static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
        private static string _root;
        private static string _dataDirectory;
        private static string _launcherLog;
        private static string _sessionToken;

        [STAThread]
        private static int Main(string[] args)
        {
            try
            {
                _root = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
                if (String.IsNullOrWhiteSpace(_root))
                {
                    throw new InvalidOperationException("无法确定 MoJing 项目目录。");
                }

                bool packaged = File.Exists(PackagedBackendPath());
                bool installedRelease = packaged || File.Exists(Path.Combine(_root, "runtime", "python", "python.exe"));
                _dataDirectory = ResolveDataDirectory(HasArgument(args, "--use-user-data") || installedRelease);
                string logDirectory = Path.Combine(_dataDirectory, "logs");
                Directory.CreateDirectory(logDirectory);
                _launcherLog = Path.Combine(logDirectory, "launcher.log");

                Log("INFO", "Starting from " + _root);
                ValidateReleaseFiles();
                string python = packaged ? null : ResolvePython();
                if (!packaged) ValidatePythonDependencies(python);
                EnsureDesktopHelper(python);

                _sessionToken = Guid.NewGuid().ToString("N") + Guid.NewGuid().ToString("N");
                int port;
                bool existingSession = TryLoadBackendSession(out port);
                if (!existingSession) port = FindAvailablePort(PreferredBackendPort, PreferredBackendPort + 20);
                string baseUrl = "http://127.0.0.1:" + port;
                if (!existingSession)
                {
                    StartBackend(python, port);
                    WaitForBackend(port);
                }
                else
                {
                    Log("INFO", "Using existing backend at " + baseUrl);
                }

                if (!HasArgument(args, "--no-browser"))
                {
                    string bootstrapUrl = baseUrl + "/bootstrap?token=" + Uri.EscapeDataString(_sessionToken);
                    Process.Start(new ProcessStartInfo { FileName = bootstrapUrl, UseShellExecute = true });
                }
                Log("INFO", "MoJing is ready at " + baseUrl);
                return 0;
            }
            catch (Exception exception)
            {
                TryLogError(exception.Message);
                MessageBox.Show(
                    exception.Message + Environment.NewLine + Environment.NewLine +
                    "日志位置：" + (_launcherLog ?? "尚未创建"),
                    "MoJing 启动失败",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error);
                return 1;
            }
        }

        private static bool HasArgument(IEnumerable<string> args, string expected)
        {
            foreach (string argument in args)
            {
                if (String.Equals(argument, expected, StringComparison.OrdinalIgnoreCase)) return true;
            }
            return false;
        }

        private static string ResolveDataDirectory(bool useUserData)
        {
            string configured = Environment.GetEnvironmentVariable("MOJING_DATA_DIR");
            if (!String.IsNullOrWhiteSpace(configured)) return Path.GetFullPath(configured);
            if (useUserData)
            {
                return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MoJing", "data");
            }

            Dictionary<string, object> payload;
            string pointer = Path.Combine(_root, ".mojing-data-location.json");
            if (TryReadJson(pointer, out payload))
            {
                string value;
                if (TryGetString(payload, "dataDir", out value)) return Path.GetFullPath(value);
            }
            return Path.Combine(_root, "data");
        }

        private static void ValidateReleaseFiles()
        {
            if (File.Exists(PackagedBackendPath()))
            {
                if (!File.Exists(PackagedHelperPath())) throw new FileNotFoundException("MoJing desktop helper runtime is missing.");
                return;
            }
            string frontend = Path.Combine(_root, "app", "frontend", "dist", "index.html");
            string backend = Path.Combine(_root, "scripts", "backend-server.py");
            string helper = Path.Combine(_root, "scripts", "desktop-helper.py");
            if (!File.Exists(frontend)) throw new FileNotFoundException("前端构建文件不存在，请先运行发布构建。", frontend);
            if (!File.Exists(backend) || !File.Exists(helper)) throw new FileNotFoundException("MoJing 后端启动文件不完整。");
        }

        private static string ResolvePython()
        {
            string[] candidates =
            {
                Path.Combine(_root, ".venv", "Scripts", "python.exe"),
                Path.Combine(_root, "runtime", "python", "python.exe")
            };
            foreach (string candidate in candidates)
            {
                if (File.Exists(candidate)) return LogPython(candidate);
            }

            string toolsDirectory = Path.Combine(_root, ".tools");
            if (Directory.Exists(toolsDirectory))
            {
                string[] embedded = Directory.GetFiles(toolsDirectory, "python.exe", SearchOption.AllDirectories);
                if (embedded.Length > 0) return LogPython(embedded[0]);
            }

            foreach (string directory in (Environment.GetEnvironmentVariable("PATH") ?? String.Empty).Split(Path.PathSeparator))
            {
                if (String.IsNullOrWhiteSpace(directory)) continue;
                try
                {
                    string candidate = Path.Combine(directory.Trim(), "python.exe");
                    if (File.Exists(candidate)) return LogPython(candidate);
                }
                catch (ArgumentException) { }
            }
            throw new FileNotFoundException("未找到 Python，请先运行项目发布构建。");
        }

        private static string PackagedBackendPath()
        {
            return Path.Combine(_root, "runtime", "MoJingBackend", "MoJingBackend.exe");
        }

        private static string PackagedHelperPath()
        {
            return Path.Combine(_root, "runtime", "MoJingDesktopHelper", "MoJingDesktopHelper.exe");
        }

        private static string LogPython(string python)
        {
            Log("INFO", "Python: " + python);
            return python;
        }

        private static void ValidatePythonDependencies(string python)
        {
            ProcessStartInfo info = HiddenProcess(python, "-B -c \"import fastapi, uvicorn, pydantic, multipart, aiosqlite\"");
            using (Process process = Process.Start(info))
            {
                if (process == null || !process.WaitForExit(15000) || process.ExitCode != 0)
                    throw new InvalidOperationException("Python 依赖不完整，请先运行项目发布构建。");
            }
        }

        private static void EnsureDesktopHelper(string python)
        {
            string metadataPath = Path.Combine(_dataDirectory, "logs", "desktop-helper.json");
            Dictionary<string, object> metadata;
            if (TryReadJson(metadataPath, out metadata) && IsHelperReady(metadata)) return;
            TryDelete(metadataPath);

            int port = FindAvailablePort(PreferredHelperPort, PreferredHelperPort + 20);
            string token = Guid.NewGuid().ToString("N");
            bool packaged = File.Exists(PackagedHelperPath());
            string arguments = String.Join(" ", new[]
            {
                packaged ? String.Empty : Quote(Path.Combine(_root, "scripts", "desktop-helper.py")),
                "--host", "127.0.0.1", "--port", port.ToString(),
                "--data-dir", Quote(_dataDirectory), "--token", token,
                "--metadata-path", Quote(metadataPath)
            });
            ProcessStartInfo info = HiddenProcess(packaged ? PackagedHelperPath() : python, arguments);
            Process process = Process.Start(info);
            if (process == null) throw new InvalidOperationException("无法启动桌面辅助服务。");

            for (int attempt = 0; attempt < 40; attempt++)
            {
                Thread.Sleep(250);
                if (process.HasExited) throw new InvalidOperationException("桌面辅助服务启动失败，请查看日志。");
                if (TryReadJson(metadataPath, out metadata) && IsHelperReady(metadata))
                {
                    Log("INFO", "Desktop helper is ready on 127.0.0.1:" + port);
                    return;
                }
            }
            throw new TimeoutException("桌面辅助服务启动超时，请查看日志。");
        }

        private static bool IsHelperReady(Dictionary<string, object> metadata)
        {
            int port;
            int processId;
            string token;
            if (!TryGetInt(metadata, "port", out port) || !TryGetString(metadata, "token", out token)) return false;
            if (TryGetInt(metadata, "pid", out processId) && !ProcessExists(processId)) return false;
            string ignored;
            return RequestOk("http://127.0.0.1:" + port + "/health", "X-MoJing-Token", token, out ignored);
        }

        private static bool TryLoadBackendSession(out int port)
        {
            port = 0;
            Dictionary<string, object> metadata;
            string metadataPath = Path.Combine(_dataDirectory, "logs", "backend.pid.json");
            int processId;
            string token;
            string appVersion;
            if (!TryReadJson(metadataPath, out metadata) ||
                !TryGetInt(metadata, "port", out port) ||
                !TryGetInt(metadata, "pid", out processId) ||
                !TryGetString(metadata, "session_token", out token) ||
                !TryGetString(metadata, "app_version", out appVersion) ||
                !String.Equals(appVersion, LauncherVersion, StringComparison.OrdinalIgnoreCase) ||
                !ProcessExists(processId)) return false;
            string previousToken = _sessionToken;
            _sessionToken = token;
            if (IsBackendReady(port)) return true;
            _sessionToken = previousToken;
            return false;
        }

        private static void StartBackend(string python, int port)
        {
            bool packaged = File.Exists(PackagedBackendPath());
            string arguments = String.Join(" ", new[]
            {
                packaged ? String.Empty : Quote(Path.Combine(_root, "scripts", "backend-server.py")),
                "--host", "127.0.0.1",
                "--port", port.ToString(),
                "--data-dir", Quote(_dataDirectory)
            });
            ProcessStartInfo info = HiddenProcess(packaged ? PackagedBackendPath() : python, arguments);
            string previousToken = Environment.GetEnvironmentVariable("MOJING_SESSION_TOKEN");
            string previousVersion = Environment.GetEnvironmentVariable("MOJING_APP_VERSION");
            string previousHelper = Environment.GetEnvironmentVariable("MOJING_DESKTOP_HELPER_METADATA");
            Environment.SetEnvironmentVariable("MOJING_SESSION_TOKEN", _sessionToken);
            Environment.SetEnvironmentVariable("MOJING_APP_VERSION", LauncherVersion);
            Environment.SetEnvironmentVariable("MOJING_DESKTOP_HELPER_METADATA", Path.Combine(_dataDirectory, "logs", "desktop-helper.json"));
            if (Process.Start(info) == null) throw new InvalidOperationException("无法启动 MoJing 后端。");
            Log("INFO", "Backend process started on 127.0.0.1:" + port);
            Environment.SetEnvironmentVariable("MOJING_SESSION_TOKEN", previousToken);
            Environment.SetEnvironmentVariable("MOJING_APP_VERSION", previousVersion);
            Environment.SetEnvironmentVariable("MOJING_DESKTOP_HELPER_METADATA", previousHelper);
        }

        private static void WaitForBackend(int port)
        {
            for (int attempt = 0; attempt < 40; attempt++)
            {
                if (IsBackendReady(port)) return;
                Thread.Sleep(500);
            }
            throw new TimeoutException("MoJing 后端启动超时，请查看后端日志。");
        }

        private static bool IsBackendReady(int port)
        {
            string response;
            return RequestOk("http://127.0.0.1:" + port + "/api/health", "X-MoJing-Token", _sessionToken, out response) &&
                   response.IndexOf("MoJing", StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private static int FindAvailablePort(int first, int last)
        {
            for (int port = first; port <= last; port++)
            {
                TcpListener listener = new TcpListener(IPAddress.Loopback, port);
                try { listener.Start(); return port; }
                catch (SocketException) { }
                finally { listener.Stop(); }
            }
            throw new InvalidOperationException("没有可用的本地端口：" + first + "-" + last);
        }

        private static ProcessStartInfo HiddenProcess(string fileName, string arguments)
        {
            return new ProcessStartInfo
            {
                FileName = fileName,
                Arguments = arguments,
                WorkingDirectory = _root,
                UseShellExecute = false,
                CreateNoWindow = true,
                WindowStyle = ProcessWindowStyle.Hidden
            };
        }

        private static bool RequestOk(string url, string headerName, string headerValue, out string body)
        {
            body = String.Empty;
            try
            {
                HttpWebRequest request = (HttpWebRequest)WebRequest.Create(url);
                request.Method = "GET";
                request.Timeout = 1500;
                request.ReadWriteTimeout = 1500;
                request.Proxy = null;
                if (!String.IsNullOrEmpty(headerName)) request.Headers[headerName] = headerValue;
                using (HttpWebResponse response = (HttpWebResponse)request.GetResponse())
                using (StreamReader reader = new StreamReader(response.GetResponseStream()))
                {
                    body = reader.ReadToEnd();
                    return response.StatusCode == HttpStatusCode.OK;
                }
            }
            catch (WebException) { return false; }
        }

        private static bool TryReadJson(string path, out Dictionary<string, object> payload)
        {
            payload = null;
            if (!File.Exists(path)) return false;
            try
            {
                payload = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(path, Encoding.UTF8));
                return payload != null;
            }
            catch (Exception) { return false; }
        }

        private static bool TryGetString(Dictionary<string, object> payload, string key, out string value)
        {
            value = null;
            object raw;
            if (!payload.TryGetValue(key, out raw) || raw == null) return false;
            value = raw.ToString();
            return !String.IsNullOrWhiteSpace(value);
        }

        private static bool TryGetInt(Dictionary<string, object> payload, string key, out int value)
        {
            value = 0;
            object raw;
            return payload.TryGetValue(key, out raw) && raw != null && Int32.TryParse(raw.ToString(), out value);
        }

        private static bool ProcessExists(int processId)
        {
            try { Process.GetProcessById(processId); return true; }
            catch (ArgumentException) { return false; }
        }

        private static void TryDelete(string path)
        {
            try { if (File.Exists(path)) File.Delete(path); }
            catch (IOException) { }
        }

        private static string Quote(string value)
        {
            return "\"" + value.Replace("\"", "\\\"") + "\"";
        }

        private static void Log(string level, string message)
        {
            string line = String.Format("[{0:yyyy-MM-dd HH:mm:ss}] [{1}] {2}{3}", DateTime.Now, level, message, Environment.NewLine);
            File.AppendAllText(_launcherLog, line, new UTF8Encoding(false));
        }

        private static void TryLogError(string message)
        {
            try { if (!String.IsNullOrEmpty(_launcherLog)) Log("ERROR", message); }
            catch (Exception) { }
        }
    }
}
