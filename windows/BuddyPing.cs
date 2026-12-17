// BuddyPing: lets other agents (Codex, Antigravity, WorkBuddy, ...) make the
// StickS3 desk pet chime. Their hooks run this; it sends one line over BLE:
//   {"ping":"done"|"ask","from":"Codex","text":"...","notes":[1319,1760]}
// The firmware plays the notes, shows a toast, and leaves Claude's state alone.
//
// Usage (from a hook):
//   BuddyPing.exe <done|ask> <From> [--notes 1319,1760] [--text words] [--stdin]
//                 [--addr <12 hex digits>] [--wait] [--inline] [--json-ok]
//   BuddyPing.exe --find      look for the stick and remember its address
//                             (exit 0 = found and paired, 1 = none found,
//                             2 = found but not paired with Windows yet)
//
// The stick only accepts encrypted writes, so it has to be paired with
// Windows once: from the Claude desktop app, or, without Claude, in Windows
// Settings > Bluetooth & devices > Add device, typing the 6-digit code the
// stick shows.
//
// Which device: --addr, else the BUDDYPING_ADDR environment variable, else the
// address remembered in device.txt (%LOCALAPPDATA%\claudebuddy\, or next to
// the exe), else it looks for a Bluetooth LE device named "Claude-XXXX" (the
// name the firmware advertises): first among the devices Windows already
// knows, then by scanning advertisements, and remembers what it found.
//   --stdin  read the hook's JSON payload from stdin and take the hint from it
//            (tool name + command for "ask", working folder for "done")
//   --wait   send in this process (for testing; the result goes to the log
//            %LOCALAPPDATA%\claudebuddy\ping.log like every send); without
//            it the BLE work runs in a detached copy of this program, so the
//            hook returns at once and never delays the agent.
// It never writes to stdout in hook mode, so it can't be read as a decision.
//
// Write-only on the Nordic UART RX characteristic, shared GATT session: safe
// while the Claude desktop app holds its own connection to the device.

using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using Windows.Foundation;
using Windows.Devices.Bluetooth;
using Windows.Devices.Bluetooth.Advertisement;
using Windows.Devices.Bluetooth.GenericAttributeProfile;
using Windows.Devices.Enumeration;
using Windows.Storage.Streams;

public static class BuddyPing {
  static readonly Guid Svc = new Guid("6e400001-b5a3-f393-e0a9-e50e24dcca9e");
  static readonly Guid RxU = new Guid("6e400002-b5a3-f393-e0a9-e50e24dcca9e");
  const string NamePrefix = "Claude-";

  static string DataDir {
    get {
      string dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "claudebuddy");
      Directory.CreateDirectory(dir);
      return dir;
    }
  }

  static string LogPath { get { return Path.Combine(DataDir, "ping.log"); } }

  // Falls back to a log next to the exe: a sandboxed caller (WorkBuddy runs
  // its hooks in a sandbox) may not be allowed to write to %LOCALAPPDATA%.
  static void Log(string msg) {
    if (Debug) Err(msg);
    if (!TryLog(() => LogPath, msg))
      TryLog(() => Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "ping.log"), msg);   // not MainModule: the sandbox denies that query
  }

  static bool TryLog(Func<string> where, string msg) {
    try {
      string p = where();
      if (File.Exists(p) && new FileInfo(p).Length > 64 * 1024) {
        string[] keep = File.ReadAllLines(p);
        int from = Math.Max(0, keep.Length - 200);
        var tail = new string[keep.Length - from];
        Array.Copy(keep, from, tail, 0, tail.Length);
        File.WriteAllLines(p, tail, Encoding.UTF8);
      }
      File.AppendAllText(p, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + "  " + msg + "\r\n", Encoding.UTF8);
      return true;
    } catch { return false; }
  }

  static bool Debug { get { return Environment.GetEnvironmentVariable("BUDDYPING_DEBUG") == "1"; } }

  static void Err(string msg) {
    try { using (var e = Console.OpenStandardError()) { var b = Encoding.UTF8.GetBytes("BuddyPing: " + msg + "\n"); e.Write(b, 0, b.Length); } } catch { }
  }

  public static int Main(string[] args) {
    try { return Run(args); }
    catch (Exception ex) {
      Log("error: " + ex);
      if (Array.IndexOf(args, "--inline") >= 0) { Err("error: " + ex.Message); return 1; }
      return 0;
    }
  }

  static int Run(string[] args) {
    if (args.Length >= 3 && args[0] == "--send") {           // detached child
      return Send(args[1], Encoding.UTF8.GetString(Convert.FromBase64String(args[2])), false);
    }
    if (args.Length >= 1 && args[0] == "--find") return Find();
    if (args.Length < 2) {
      Console.Error.WriteLine("usage: BuddyPing <done|ask> <From> [--notes a,b] [--text t] [--stdin] [--addr hex] [--wait]");
      Console.Error.WriteLine("       BuddyPing --find");
      return 0;
    }
    string kind = args[0] == "ask" ? "ask" : "done";
    string from = Ascii(args[1], 15);
    string addr = "auto", text = "", notes = "";
    bool useStdin = false, wait = false, jsonOk = false, inline = false;
    for (int i = 2; i < args.Length; i++) {
      switch (args[i]) {
        case "--notes": if (i + 1 < args.Length) notes = args[++i]; break;
        case "--text":  if (i + 1 < args.Length) text = args[++i]; break;
        case "--addr":  if (i + 1 < args.Length) addr = args[++i]; break;
        case "--stdin": useStdin = true; break;
        case "--wait":  wait = true; break;
        case "--json-ok": jsonOk = true; break;
        case "--inline": inline = true; break;
      }
    }
    // Antigravity wants a JSON object on stdout ("{}" = no decision); Codex
    // wants nothing. Answer first, so the hook is settled whatever happens next.
    if (jsonOk) {
      try { using (var o = Console.OpenStandardOutput()) { var b = Encoding.ASCII.GetBytes("{}"); o.Write(b, 0, b.Length); } }
      catch { }
    }
    // Always drain stdin in hook mode, so a runner writing a big payload
    // never hits a closed pipe; only use it for the hint with --stdin.
    string payload = wait ? "" : ReadStdin(1500);
    if (Environment.GetEnvironmentVariable("BUDDYPING_DEBUG") == "1")
      Log("payload (" + payload.Length + " chars): " + (payload.Length > 400 ? payload.Substring(0, 400) : payload));
    if (useStdin && Skip(payload)) { if (Debug) Err("skipped (cancelled turn or stop-hook continuation)"); return 0; }
    if (useStdin && text.Length == 0) text = HintFromPayload(payload, kind);
    text = Ascii(text, 43);

    var sb = new StringBuilder();
    sb.Append("{\"ping\":\"").Append(kind).Append("\",\"from\":").Append(Q(from));
    if (text.Length > 0) sb.Append(",\"text\":").Append(Q(text));
    if (notes.Length == 0) notes = DefaultNotes(from, kind);
    var nl = new List<string>();
    // Any non-digit separates notes ("1319,1760", "1319-1760"): a comma list
    // would be split into separate arguments by PowerShell, which Codex uses.
    foreach (string s in System.Text.RegularExpressions.Regex.Split(notes, "[^0-9]+")) {
      int f;
      if (int.TryParse(s, out f) && f >= 200 && f <= 8000 && nl.Count < 4) nl.Add(f.ToString());
    }
    if (nl.Count > 0) sb.Append(",\"notes\":[").Append(string.Join(",", nl.ToArray())).Append("]");
    sb.Append("}");
    string line = sb.ToString();

    if (wait) return Send(addr, line, true);
    if (inline) {
      // For callers that kill a hook's child processes when the hook exits
      // (WorkBuddy): send here, and report a failure on stderr with a
      // non-zero exit so it shows up in the caller's own log.
      string why;
      int rc = Send(addr, line, false, out why);
      if (rc != 0 && !Debug) Err(why);     // in debug mode Log() already echoed it
      return rc;
    }
    if (!SpawnDetached("--send " + addr + " " + Convert.ToBase64String(Encoding.UTF8.GetBytes(line))))
      return Send(addr, line, false);                         // could not detach: send inline
    return 0;
  }

  // ---- hook payload -------------------------------------------------------

  static string ReadStdin(int timeoutMs) {
    string result = "";
    // Raw stream, not Console.In: in a winexe there is no console, and
    // Console.In's encoding lookup fails before reading anything.
    var t = new Thread(() => {
      try { using (var r = new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false))) result = r.ReadToEnd(); }
      catch { }
    });
    t.IsBackground = true;
    t.Start();
    t.Join(timeoutMs);
    return result ?? "";
  }

  static object Get(IDictionary d, params string[] keys) {
    if (d == null) return null;
    foreach (string k in keys) if (d.Contains(k) && d[k] != null) return d[k];
    return null;
  }

  // Each agent gets its own tones, all different from Claude's (1200 Hz
  // chirp for approval, 1568 -> 2093 Hz when a session finishes).
  static string DefaultNotes(string from, string kind) {
    switch (from.ToLowerInvariant()) {
      case "codex":       return kind == "ask" ? "1047-1047" : "1319-1760";
      case "antigravity": return kind == "ask" ? "1397-1397-1397" : "1175-1568-2349";
      case "workbuddy":   return kind == "ask" ? "880-880-880" : "1047-1319-1568-2093";
    }
    return "";                                   // firmware default
  }

  static IDictionary ParseObj(string json) {
    if (string.IsNullOrWhiteSpace(json)) return null;
    try { return new JavaScriptSerializer().DeserializeObject(json) as IDictionary; }
    catch { return null; }
  }

  // Turn ends that need no chime: the user cancelled it themself (Antigravity
  // terminationReason), or Codex is in a Stop-hook continuation.
  static bool Skip(string json) {
    var d = ParseObj(json);
    if (d == null) return false;
    if ((Get(d, "terminationReason") as string ?? "").IndexOf("CANCEL", StringComparison.OrdinalIgnoreCase) >= 0) return true;
    object sha = Get(d, "stop_hook_active");
    return sha is bool && (bool)sha;
  }

  static string HintFromPayload(string json, string kind) {
    var d = ParseObj(json);
    if (d == null) return "";
    if (kind == "ask") {
      // Codex: tool_name + tool_input; Antigravity: toolCall{name,args}
      var call = Get(d, "toolCall") as IDictionary;
      string tool = Get(d, "tool_name", "toolName") as string ?? Get(call, "name") as string ?? "";
      object input = Get(d, "tool_input", "toolInput") ?? Get(call, "args");
      string detail = "";
      var id = input as IDictionary;
      if (id != null) {
        object c = Get(id, "command", "cmd", "commandLine", "CommandLine", "file_path", "path", "url");
        var arr = c as IEnumerable;
        if (c is string) detail = (string)c;
        else if (arr != null) { var parts = new List<string>(); foreach (object o in arr) parts.Add(Convert.ToString(o)); detail = string.Join(" ", parts.ToArray()); }
      } else if (input is string) detail = (string)input;
      if (tool.Length > 0 && detail.Length > 0) return tool + ": " + detail;
      return tool.Length > 0 ? tool : detail;
    }
    string cwd = Get(d, "cwd", "workspace", "workspaceRoot", "project_dir") as string ?? "";
    cwd = cwd.TrimEnd('\\', '/');
    int cut = Math.Max(cwd.LastIndexOf('\\'), cwd.LastIndexOf('/'));
    return cut >= 0 ? cwd.Substring(cut + 1) : cwd;
  }

  // The device font is ASCII only: drop everything else, squeeze spaces.
  static string Ascii(string s, int max) {
    if (s == null) return "";
    var sb = new StringBuilder();
    bool space = false;
    foreach (char ch in s) {
      if (ch >= 0x21 && ch <= 0x7E) { if (space && sb.Length > 0) sb.Append(' '); sb.Append(ch); space = false; }
      else space = true;
      if (sb.Length >= max) break;
    }
    return sb.Length > max ? sb.ToString(0, max) : sb.ToString();
  }

  static string Q(string s) { return "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\""; }

  // ---- detach ---------------------------------------------------------------
  // CreateProcess with bInheritHandles = FALSE so the child never holds the
  // hook runner's stdout/stderr pipes open (the runner would wait for it).

  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
  struct STARTUPINFO {
    public int cb; public string lpReserved, lpDesktop, lpTitle;
    public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
    public short wShowWindow, cbReserved2; public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
  }
  [StructLayout(LayoutKind.Sequential)]
  struct PROCESS_INFORMATION { public IntPtr hProcess, hThread; public int dwProcessId, dwThreadId; }
  [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
  static extern bool CreateProcessW(string app, StringBuilder cmd, IntPtr pa, IntPtr ta, bool inherit,
                                    uint flags, IntPtr env, string dir, ref STARTUPINFO si, out PROCESS_INFORMATION pi);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);

  [DllImport("kernel32.dll")] static extern bool IsProcessInJob(IntPtr process, IntPtr job, out bool result);
  [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();

  static bool SpawnDetached(string argLine) {
    string exe = Process.GetCurrentProcess().MainModule.FileName;
    const uint CREATE_NO_WINDOW = 0x08000000, CREATE_NEW_PROCESS_GROUP = 0x00000200, CREATE_BREAKAWAY_FROM_JOB = 0x01000000;
    // Inside a job that forbids breakaway, a child would be killed along with
    // the hook (WorkBuddy cleans up its hooks' processes this way), so the
    // second try without breakaway only happens outside any job; otherwise
    // the caller sends inline.
    bool inJob;
    bool jobKnown = IsProcessInJob(GetCurrentProcess(), IntPtr.Zero, out inJob);
    uint[] tries = (jobKnown && inJob) ? new uint[] { CREATE_BREAKAWAY_FROM_JOB } : new uint[] { CREATE_BREAKAWAY_FROM_JOB, 0 };
    foreach (uint extra in tries) {
      var si = new STARTUPINFO(); si.cb = Marshal.SizeOf(typeof(STARTUPINFO));
      PROCESS_INFORMATION pi;
      var cmd = new StringBuilder("\"" + exe + "\" " + argLine);
      if (CreateProcessW(exe, cmd, IntPtr.Zero, IntPtr.Zero, false,
                         CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP | extra,
                         IntPtr.Zero, Path.GetDirectoryName(exe), ref si, out pi)) {
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        return true;
      }
    }
    return false;
  }

  // ---- BLE ------------------------------------------------------------------

  static T Wait<T>(IAsyncOperation<T> op, int timeoutMs) {
    var sw = Stopwatch.StartNew();
    while (op.Status == AsyncStatus.Started) {
      if (sw.ElapsedMilliseconds > timeoutMs) { op.Cancel(); throw new TimeoutException("timed out"); }
      Thread.Sleep(10);
    }
    if (op.Status == AsyncStatus.Error) throw op.ErrorCode;
    if (op.Status == AsyncStatus.Canceled) throw new TimeoutException("canceled");
    return op.GetResults();
  }

  static IBuffer ToBuffer(byte[] b) { var w = new DataWriter(); w.WriteBytes(b); return w.DetachBuffer(); }

  static int Send(string addrHex, string line, bool verbose) {
    string why;
    return Send(addrHex, line, verbose, out why);
  }

  // ---- which device ---------------------------------------------------------

  // The remembered address: %LOCALAPPDATA%\claudebuddy\device.txt, or the copy
  // next to the exe (a sandboxed caller such as WorkBuddy may only see that one).
  static string[] CachePaths() {
    var l = new List<string>();
    try { l.Add(Path.Combine(DataDir, "device.txt")); } catch { }
    l.Add(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "device.txt"));
    return l.ToArray();
  }

  static string CleanHex(string s) {
    if (s == null) return null;
    var sb = new StringBuilder();
    foreach (char c in s) if (Uri.IsHexDigit(c)) sb.Append(char.ToUpperInvariant(c));
    return sb.Length == 12 ? sb.ToString() : null;
  }

  static string ReadCache() {
    foreach (string p in CachePaths()) {
      try { if (File.Exists(p)) { string a = CleanHex(File.ReadAllText(p)); if (a != null) return a; } } catch { }
    }
    return null;
  }

  static void WriteCache(string addr, string name) {
    foreach (string p in CachePaths()) {
      try { File.WriteAllText(p, addr + "\r\n" + name + "\r\n", Encoding.ASCII); } catch { }
    }
  }

  // The firmware only accepts encrypted writes, so the stick must be paired
  // with Windows once: by the Claude desktop app, or without it in Windows
  // Settings, typing the 6-digit code the stick shows.
  const string PairHint = "not paired with this PC yet: open Windows Settings > Bluetooth & devices > Add device > Bluetooth, pick the Claude-XXXX stick and type the 6-digit code it shows (or connect it once from the Claude desktop app)";

  // Addresses (X12) that Windows lists as paired, filled in by Discover().
  static readonly HashSet<string> Paired = new HashSet<string>();

  // Bluetooth LE devices named "Claude-XXXX": first the ones Windows already
  // knows (paired, or connected before, e.g. by the Claude desktop app), then
  // advertisements. A stick that is connected to the Claude app may not
  // advertise, but Windows knows it once it has connected. Paired ones come
  // first in the list.
  static List<KeyValuePair<string, string>> Discover(int scanMs) {
    var found = new Dictionary<ulong, string>();
    foreach (bool paired in new[] { true, false }) {
      try {
        var infos = Wait(DeviceInformation.FindAllAsync(BluetoothLEDevice.GetDeviceSelectorFromPairingState(paired)), 8000);
        foreach (DeviceInformation di in infos) {
          if (di.Name == null || !di.Name.StartsWith(NamePrefix, StringComparison.OrdinalIgnoreCase)) continue;
          try {
            using (var d = Wait(BluetoothLEDevice.FromIdAsync(di.Id), 8000))
              if (d != null && !found.ContainsKey(d.BluetoothAddress)) {
                found[d.BluetoothAddress] = di.Name;
                if (paired) Paired.Add(d.BluetoothAddress.ToString("X12"));
              }
          } catch { }
        }
      } catch (Exception ex) { Log("device list: " + ex.Message); }
    }
    if (found.Count == 0 && scanMs > 0) {
      var w = new BluetoothLEAdvertisementWatcher();
      w.ScanningMode = BluetoothLEScanningMode.Active;
      // WinRT event: needs System.Runtime.InteropServices.WindowsRuntime (build.ps1 references it).
      w.Received += (s, e) => {
        string n = e.Advertisement.LocalName;
        if (n != null && n.StartsWith(NamePrefix, StringComparison.OrdinalIgnoreCase))
          lock (found) { if (!found.ContainsKey(e.BluetoothAddress)) found[e.BluetoothAddress] = n; }
      };
      try { w.Start(); Thread.Sleep(scanMs); } catch (Exception ex) { Log("scan: " + ex.Message); }
      finally { try { w.Stop(); } catch { } }
    }
    var list = new List<KeyValuePair<string, string>>();
    lock (found) {
      foreach (bool wantPaired in new[] { true, false })
        foreach (var kv in found) {
          string a = kv.Key.ToString("X12");
          if (Paired.Contains(a) == wantPaired) list.Add(new KeyValuePair<string, string>(a, kv.Value));
        }
    }
    return list;
  }

  // "auto" -> environment, remembered address, or a fresh search.
  static string Resolve(string addr, out bool fromCache) {
    fromCache = false;
    string a = CleanHex(addr);
    if (a != null) return a;
    a = CleanHex(Environment.GetEnvironmentVariable("BUDDYPING_ADDR"));
    if (a != null) return a;
    a = ReadCache();
    if (a != null) { fromCache = true; return a; }
    return FindAndRemember(6000);
  }

  static string FindAndRemember(int scanMs) {
    var list = Discover(scanMs);
    if (list.Count == 0) return null;
    if (list.Count > 1) {
      var names = new List<string>();
      foreach (var kv in list) names.Add(kv.Value + " " + kv.Key);
      Log("several sticks found, using the first (pin one with --addr or BUDDYPING_ADDR): " + string.Join(", ", names.ToArray()));
    }
    WriteCache(list[0].Key, list[0].Value);
    Log("using " + list[0].Value + " " + list[0].Key);
    return list[0].Key;
  }

  static int Find() {
    var list = Discover(10000);
    if (list.Count == 0) {
      string msg = "no device named " + NamePrefix + "XXXX found. Turn the stick on, keep it near, and connect it once from the Claude desktop app (Developer > Open Hardware Buddy) or Windows Bluetooth settings.";
      Log("find: " + msg);
      Console.WriteLine(msg);
      return 1;
    }
    WriteCache(list[0].Key, list[0].Value);
    foreach (var kv in list) {
      string msg = "found " + kv.Value + " " + kv.Key + (Paired.Contains(kv.Key) ? "  paired" : "  NOT paired")
                   + (kv.Key == list[0].Key ? "  (remembered)" : "");
      Log("find: " + msg);
      Console.WriteLine(msg);
    }
    if (!Paired.Contains(list[0].Key)) {
      Log("find: " + PairHint);
      Console.WriteLine(PairHint);
      return 2;
    }
    return 0;
  }

  static int Send(string addrHex, string line, bool verbose, out string outcomeText) {
    var sw = Stopwatch.StartNew();
    bool fromCache;
    string resolved = Resolve(addrHex, out fromCache);
    if (resolved == null) {
      outcomeText = "failed: no device named " + NamePrefix + "XXXX found (run BuddyPing --find)  " + line;
      Log(outcomeText);
      if (verbose) Console.WriteLine(outcomeText);
      return 1;
    }
    ulong addr = Convert.ToUInt64(resolved, 16);
    BluetoothLEDevice dev = null;
    GattDeviceService svc = null;
    string outcome;
    try {
      dev = Wait(BluetoothLEDevice.FromBluetoothAddressAsync(addr), 10000);
      if (dev == null && fromCache) {                        // a different stick now? look again once
        string again = FindAndRemember(6000);
        if (again != null && again != resolved) dev = Wait(BluetoothLEDevice.FromBluetoothAddressAsync(Convert.ToUInt64(again, 16)), 10000);
      }
      if (dev == null) throw new Exception("device not found (Bluetooth off, or the stick never connected to this PC)");
      GattDeviceServicesResult sr = null;
      foreach (var mode in new[] { BluetoothCacheMode.Cached, BluetoothCacheMode.Uncached }) {
        sr = Wait(dev.GetGattServicesForUuidAsync(Svc, mode), 12000);
        if (sr.Status == GattCommunicationStatus.Success && sr.Services.Count > 0) break;
      }
      if (sr == null || sr.Status != GattCommunicationStatus.Success || sr.Services.Count == 0)
        throw new Exception("service lookup: " + (sr == null ? "none" : sr.Status.ToString()));
      svc = sr.Services[0];
      try { Wait(svc.OpenAsync(GattSharingMode.SharedReadAndWrite), 8000); } catch { }
      var cr = Wait(svc.GetCharacteristicsForUuidAsync(RxU, BluetoothCacheMode.Cached), 12000);
      if (cr.Status != GattCommunicationStatus.Success || cr.Characteristics.Count == 0)
        throw new Exception("characteristic lookup: " + cr.Status);
      // Leading newline: if another writer's line is half-way in the device's
      // buffer, it is cut off there instead of swallowing this one.
      var data = Encoding.UTF8.GetBytes("\n" + line + "\n");
      var st = Wait(cr.Characteristics[0].WriteValueAsync(ToBuffer(data), GattWriteOption.WriteWithResponse), 15000);
      outcome = "write " + st;
    } catch (Exception ex) {
      outcome = "failed: " + ex.Message;
    }
    try {
      // An unpaired stick rejects the write (it only takes encrypted ones).
      if (dev != null && !outcome.StartsWith("write Success") && !dev.DeviceInformation.Pairing.IsPaired)
        outcome += " - " + PairHint;
    } catch { }
    finally {
      if (svc != null) svc.Dispose();
      if (dev != null) dev.Dispose();
    }
    string msg = outcome + " (" + sw.ElapsedMilliseconds + " ms)  " + line;
    outcomeText = msg;
    Log(msg);
    if (verbose) Console.WriteLine(msg);
    return outcome.StartsWith("write Success") ? 0 : 1;
  }
}
