"""Append a self-contained ZIP to a .NET Windows installer."""
import os
import argparse
from pathlib import Path
import subprocess
from zipfile import ZipFile,ZIP_DEFLATED

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--distpath", default="dist")
dist = root / parser.parse_args().distpath
folder = dist/'SmartHomeAI'
assert (folder/'SmartHomeAI.exe').is_file()
compiler = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
setup = dist/'SmartHomeAI_Setup.exe'
subprocess.run([str(compiler),'/nologo','/target:winexe','/codepage:65001',
                '/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll',
                '/win32icon:assets/app_icon.ico','/out:'+str(setup),'Setup.cs'],cwd=root,check=True)
with ZipFile(setup,'a',compression=ZIP_DEFLATED,compresslevel=6) as archive:
    for p in sorted(folder.rglob('*')):
        if p.is_file():
            archive.write(p,p.relative_to(folder).as_posix())
subprocess.run([str(setup),'/verify'],check=True)
print(setup,setup.stat().st_size)
