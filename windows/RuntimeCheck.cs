using System;
using System.IO;

class RuntimeCheck
{
    static void Check(bool value)
    {
        if (!value) throw new InvalidOperationException("Runtime check failed");
    }

    static void Main(string[] args)
    {
        Check(RuntimeLauncher.Supported("v14.51.36231.00"));
        Check(!RuntimeLauncher.Supported("v14.44.35211.0"));
        Check(!RuntimeLauncher.Supported(null));
        Check(RuntimeLauncher.Quote(@"C:\data folder\") == "\"C:\\data folder\\\\\"");
        Check(RuntimeLauncher.Quote("") == "\"\"");
        Check(!RuntimeLauncher.TrustedInstaller(typeof(RuntimeCheck).Assembly.Location));
        bool ready = true;
        int requests = 0, notices = 0;
        Action<string> note = text => notices++;
        Check(RuntimeLauncher.Ensure(() => ready, () => ++requests, note));
        Check(requests == 0);
        ready = false;
        Check(!RuntimeLauncher.Ensure(() => ready, () => 1602, note));
        Check(notices == 0);
        Check(!RuntimeLauncher.Ensure(() => ready, () => 3010, note));
        Check(!RuntimeLauncher.Ensure(() => ready, () => 0, note));
        Check(notices == 2);
        Check(RuntimeLauncher.Ensure(() => ready, () => { ready = true; return 0; }, note));
        if (args.Length != 0)
        {
            Console.WriteLine("System runtime: " + RuntimeLauncher.Ready());
            using (var locked = File.OpenRead(args[0]))
                Check(RuntimeLauncher.TrustedInstaller(args[0]));
            Console.WriteLine("Microsoft installer verified");
        }
        Console.WriteLine("Runtime tests passed");
    }
}
