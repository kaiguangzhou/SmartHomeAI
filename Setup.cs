using System;
using System.IO;
using System.IO.Compression;
using System.Windows.Forms;
using System.Threading.Tasks;

class Setup {
    [STAThread]
    static void Main(string[] args) {
        if (args.Length == 1 && args[0] == "/verify") {
            using (var zip = ZipFile.OpenRead(Application.ExecutablePath)) {
                if (zip.GetEntry("SmartHomeAI.exe") == null) Environment.Exit(2);
                foreach (var file in zip.Entries)
                    using (var stream = file.Open()) stream.CopyTo(Stream.Null);
            }
            return;
        }
        Application.EnableVisualStyles();
        var form = new Form { Text="SmartHome AI · Pixel V3", Width=480, Height=170,
            MaximizeBox=false, StartPosition=FormStartPosition.CenterScreen,
            Icon=System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath) };
        string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","SmartHomeAI");
        var label=new Label { Left=16, Top=12, Width=430, Height=46, Text="Cài đặt cho tài khoản Windows hiện tại\n"+root };
        var bar=new ProgressBar { Left=16, Top=60, Width=422 };
        var button=new Button { Left=260, Top=92, Width=180, Text="Cài đặt và tạo lối tắt" };
        form.Controls.AddRange(new Control[]{label,bar,button});
        button.Click += async (s,e) => {
            button.Enabled=false;
            form.ControlBox=false;
            try {
                string folder=Path.Combine(root,"V3-"+DateTime.Now.ToString("yyyyMMddHHmmss"));
                label.Text="Đang cài đặt SmartHome AI…";
                var progress=new Progress<int>(v=>bar.Value=v);
                await Task.Run(()=>Extract(folder,progress));
                string exe=Path.Combine(folder,"SmartHomeAI.exe");
                foreach (var loc in new[]{Environment.SpecialFolder.DesktopDirectory,Environment.SpecialFolder.Programs}) {
                    dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
                    dynamic shortcut=shell.CreateShortcut(Path.Combine(Environment.GetFolderPath(loc),"SmartHome AI.lnk"));
                    shortcut.TargetPath=exe;
                    shortcut.WorkingDirectory=folder;
                    shortcut.Arguments="";
                    shortcut.IconLocation=exe+",0";
                    shortcut.Save();
                }
                MessageBox.Show("Đã cài đặt. Mở SmartHome AI từ Desktop hoặc Start Menu.");
                form.Close();
            } catch(Exception error) {
                MessageBox.Show(error.Message);
                form.ControlBox=true;
                button.Enabled=true;
            }
        };
        Application.Run(form);
    }
    static void Extract(string folder,IProgress<int> progress) {
        Directory.CreateDirectory(folder);
        using (var zip=ZipFile.OpenRead(Application.ExecutablePath)) {
            int i=0;
            foreach (var item in zip.Entries) {
                string dest=Path.GetFullPath(Path.Combine(folder,item.FullName));
                if (!dest.StartsWith(folder+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException();
                Directory.CreateDirectory(Path.GetDirectoryName(dest));
                item.ExtractToFile(dest,false);
                progress.Report(100*++i/zip.Entries.Count);
            }
        }
    }
}
