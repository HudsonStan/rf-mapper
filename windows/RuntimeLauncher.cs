// RF-mapper | MIT | see LICENSE
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Runtime.InteropServices;
using System.Security.Cryptography.X509Certificates;
using System.Text.RegularExpressions;
using System.Windows.Forms;
using Microsoft.Win32;

internal static class RuntimeLauncher
{
    const string Preferences = @"HKEY_CURRENT_USER\Software\RF-mapper\Preferences";
    static bool czech = (Registry.GetValue(Preferences, "language", "en") as string) == "cs";

    static string Local(string english, string cs)
    {
        return czech ? cs : english;
    }

    const string Title = "RF-mapper";
    const string Url = "https://aka.ms/vc14/vc_redist.x64.exe";
    const string RegistryPath = @"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64";
    static readonly Version Minimum = new Version(14, 51);
    static readonly string[] Required = {
        "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "vcruntime140.dll", "vcruntime140_1.dll"
    };

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr LoadLibraryEx(string name, IntPtr file, uint flags);
    [DllImport("kernel32.dll")]
    static extern bool FreeLibrary(IntPtr module);

    internal static bool Supported(string version)
    {
        Version parsed;
        return Version.TryParse((version ?? "").TrimStart('v', 'V'), out parsed)
            && parsed.Major == 14 && parsed >= Minimum;
    }

    static bool Registered(RegistryView view)
    {
        using (var machine = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, view))
        using (var key = machine.OpenSubKey(RegistryPath))
            return key != null && Object.Equals(key.GetValue("Installed"), 1)
                && Supported(key.GetValue("Version") as string);
    }

    internal static bool Ready()
    {
        if (!Registered(RegistryView.Registry32) && !Registered(RegistryView.Registry64)) return false;
        foreach (var name in Required)
        {
            string path = Path.Combine(Environment.SystemDirectory, name);
            if (!File.Exists(path) || !Supported(FileVersionInfo.GetVersionInfo(path).FileVersion)) return false;
            IntPtr module = LoadLibraryEx(path, IntPtr.Zero, 0x800); // LOAD_LIBRARY_SEARCH_SYSTEM32
            if (module == IntPtr.Zero) return false;
            FreeLibrary(module);
        }
        return true;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct TrustFile
    {
        public uint Size;
        public string Path;
        public IntPtr Handle, Subject;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct TrustData
    {
        public uint Size;
        public IntPtr Policy, Client;
        public uint UI, Revocation, Choice;
        public IntPtr File;
        public uint StateAction;
        public IntPtr StateData, UrlReference;
        public uint Flags, Context;
        public IntPtr SignatureSettings;
    }

    [DllImport("wintrust.dll", ExactSpelling = true)]
    static extern int WinVerifyTrust(IntPtr window, ref Guid action, ref TrustData data);

    internal static bool TrustedInstaller(string path)
    {
        var file = new TrustFile { Size = (uint)Marshal.SizeOf(typeof(TrustFile)), Path = path };
        var data = new TrustData {
            Size = (uint)Marshal.SizeOf(typeof(TrustData)), UI = 2, Choice = 1,
            Flags = 0x1000, // WTD_CACHE_ONLY_URL_RETRIEVAL for offline media
            File = Marshal.AllocHGlobal((int)file.Size)
        };
        var action = new Guid("00AAC56B-CD44-11D0-8CC2-00C04FC295EE");
        Marshal.StructureToPtr(file, data.File, false);
        try
        {
            if (WinVerifyTrust(new IntPtr(-1), ref action, ref data) != 0) return false;
        }
        finally
        {
            Marshal.DestroyStructure(data.File, typeof(TrustFile));
            Marshal.FreeHGlobal(data.File);
        }
        using (var cert = new X509Certificate2(X509Certificate.CreateFromSignedFile(path)))
        {
            var info = FileVersionInfo.GetVersionInfo(path);
            return cert.GetNameInfo(X509NameType.SimpleName, false) == "Microsoft Corporation"
                && String.Equals(info.OriginalFilename, "vc_redist.x64.exe", StringComparison.OrdinalIgnoreCase)
                && Supported(info.ProductVersion);
        }
    }

    static bool Download(string path)
    {
        using (var client = new WebClient())
        using (var form = new Form { Text = Title, Width = 480, Height = 145,
                    StartPosition = FormStartPosition.CenterScreen, MaximizeBox = false })
        {
            var bar = new ProgressBar { Dock = DockStyle.Top, Style = ProgressBarStyle.Marquee };
            var cancel = new Button { Dock = DockStyle.Bottom, Text = Local("Cancel", "Zrušit") };
            form.Controls.Add(bar);
            form.Controls.Add(new Label { Text = Local("Downloading Microsoft Visual C++ Redistributable x64…", "Stahuji Microsoft Visual C++ Redistributable x64…"),
                Dock = DockStyle.Top, Height = 32 });
            form.Controls.Add(cancel);
            bool done = false;
            Exception error = null;
            cancel.Click += delegate { client.CancelAsync(); };
            form.FormClosing += (s,e) => {
                if (!done) { e.Cancel = true; client.CancelAsync(); }
            };
            client.DownloadProgressChanged += (s,e) => {
                if (e.TotalBytesToReceive > 0) {
                    bar.Style = ProgressBarStyle.Continuous;
                    bar.Value = e.ProgressPercentage;
                }
            };
            client.DownloadFileCompleted += (s,e) => {
                done = true;
                error = e.Error;
                form.DialogResult = e.Cancelled ? DialogResult.Cancel : DialogResult.OK;
            };
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            form.Shown += delegate { client.DownloadFileAsync(new Uri(Url), path); };
            if (form.ShowDialog() != DialogResult.OK) return false;
            if (error != null) throw new IOException(Local("Download failed. You can select a local installer.\n", "Stažení se nezdařilo. Můžete použít místní instalátor.\n") + Url, error);
            return true;
        }
    }

    static DialogResult ChooseInstaller()
    {
        using (var form = new Form { Text = Title, StartPosition = FormStartPosition.CenterScreen,
                FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false,
                AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(14) })
        {
            var layout = new TableLayoutPanel { AutoSize = true, ColumnCount = 1, Dock = DockStyle.Fill };
            var language = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList };
            language.Items.AddRange(new[] { "English", "Čeština" });
            language.SelectedIndex = czech ? 1 : 0;
            language.SelectionChangeCommitted += delegate {
                czech = language.SelectedIndex == 1;
                Registry.SetValue(Preferences, "language", czech ? "cs" : "en");
                form.DialogResult = DialogResult.Retry;
            };
            layout.Controls.Add(language);
            layout.Controls.Add(new Label { AutoSize = true, Text =
                Local("RF-mapper requires Microsoft Visual C++ Redistributable v14 x64.\n", "RF-mapper potřebuje Microsoft Visual C++ Redistributable v14 x64.\n") +
                Local("Version 14.51 or newer is missing or not working.\n\n", "Verze 14.51 nebo novější chybí nebo nefunguje.\n\n") +
                Local("Download the installer from Microsoft or select a file on disk or USB.\n", "Instalátor můžete stáhnout od Microsoftu nebo vybrat z disku či USB.\n") +
                Url + Local("\n\nThe Microsoft setup wizard will open after signature verification.\n", "\n\nPo ověření podpisu se otevře průvodce instalací Microsoftu.\n") });
            var buttons = new FlowLayoutPanel { AutoSize = true, WrapContents = false };
            var cancel = new Button { AutoSize = true, Text = Local("Cancel", "Zrušit"), DialogResult = DialogResult.Cancel };
            buttons.Controls.Add(new Button { AutoSize = true, Text = Local("Download and install", "Stáhnout a nainstalovat"), DialogResult = DialogResult.Yes });
            buttons.Controls.Add(new Button { AutoSize = true, Text = Local("Select installer…", "Vybrat instalátor…"), DialogResult = DialogResult.No });
            buttons.Controls.Add(cancel);
            layout.Controls.Add(buttons);
            form.Controls.Add(layout);
            form.CancelButton = cancel;
            return form.ShowDialog();
        }
    }

    static int Install()
    {
        DialogResult choice;
        do { choice = ChooseInstaller(); } while (choice == DialogResult.Retry);
        if (choice == DialogResult.Cancel) return 1602;
        string folder = Path.Combine(Path.GetTempPath(), "RF-mapper-" + Guid.NewGuid().ToString("N"));
        string path = Path.Combine(folder, "vc_redist.x64.exe");
        Directory.CreateDirectory(folder);
        try
        {
            if (choice == DialogResult.Yes)
            {
                if (!Download(path)) return 1602;
            }
            else
            {
                using (var dialog = new OpenFileDialog { Title = Local("Select the Microsoft Visual C++ x64 installer", "Vyberte instalátor Microsoft Visual C++ x64"),
                        Filter = Local("Installer (*.exe)|*.exe", "Instalátor (*.exe)|*.exe"), RestoreDirectory = true })
                {
                    if (dialog.ShowDialog() != DialogResult.OK) return 1602;
                    File.Copy(dialog.FileName, path);
                }
            }
            using (var locked = File.Open(path, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                if (!TrustedInstaller(path))
                    throw new InvalidDataException(Local("Cannot verify the Microsoft signature or the x64 installer version. The file was not run.\n", "Nelze ověřit podpis Microsoftu nebo verzi instalátoru x64. Soubor nebyl spuštěn.\n") + Url);
                var start = new ProcessStartInfo(path, "/install /norestart") {
                    WorkingDirectory = folder, UseShellExecute = true
                };
                using (var process = Process.Start(start))
                {
                    process.WaitForExit();
                    return process.ExitCode;
                }
            }
        }
        finally
        {
            try { File.Delete(path); Directory.Delete(folder); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }

    internal static bool Ensure(Func<bool> ready, Func<int> install, Action<string> notify)
    {
        if (ready()) return true;
        int code = install();
        if (code == 1602 || code == 1223 || code == unchecked((int)0x80070642)) return false;
        if (code == 3010 || code == 1641) {
            notify(Local("Setup requires a Windows restart. Restart Windows and open RF-mapper again.", "Instalace vyžaduje restart Windows. Poté spusťte RF-mapper znovu."));
            return false;
        }
        if (ready()) return true;
        notify(Local("Microsoft Visual C++ x64 is still unavailable. Repair the installation and open RF-mapper again.\nInstaller code ", "Microsoft Visual C++ x64 stále není dostupný. Zkuste opravu instalace a poté spusťte RF-mapper znovu.\nKód instalátoru ") + code + "\n" + Url);
        return false;
    }

    internal static string Quote(string arg)
    {
        return "\"" + Regex.Replace(arg, @"(\\*)(""|\z)", m =>
            new string('\\', 2 * m.Groups[1].Length) + (m.Groups[2].Length == 0 ? "" : "\\\"")) + "\"";
    }

    [STAThread]
    static int Main(string[] args)
    {
        try
        {
            string editor = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "RF-mapper-editor.exe");
            if (!File.Exists(editor)) throw new FileNotFoundException(Local("RF-mapper-editor.exe is missing. Extract the entire archive.", "Chybí RF-mapper-editor.exe. Rozbalte celý archiv aplikace."));
            Application.EnableVisualStyles();
            if (!Ensure(Ready, Install, message => MessageBox.Show(message, Title))) return 1;
            var start = new ProcessStartInfo(editor, String.Join(" ", Array.ConvertAll(args, Quote))) {
                UseShellExecute = false
            };
            using (var child = Process.Start(start))
            {
                child.WaitForExit();
                return child.ExitCode;
            }
        }
        catch (Win32Exception ex)
        {
            if (ex.NativeErrorCode != 1223) MessageBox.Show(ex.Message, Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
        catch (Exception ex) { MessageBox.Show(ex.Message, Title, MessageBoxButtons.OK, MessageBoxIcon.Error); }
        return 1;
    }
}
