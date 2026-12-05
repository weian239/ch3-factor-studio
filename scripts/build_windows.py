"""Build a Windows portable ZIP and a checksum, without private input files."""
import hashlib
import importlib.metadata as md
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from paths import VERSION


def main():
    if sys.platform!='win32':raise SystemExit('Build the Windows executable on Windows.')
    subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir','--windowed',
        '--name','CH3FactorStudio','--distpath',str(ROOT/'dist'),'--workpath',str(ROOT/'build'),
        '--specpath',str(ROOT/'build'),'--exclude-module','webbrowser','--exclude-module','tkinter',
        '--exclude-module','PySide6.QtWebEngineCore','--exclude-module','PySide6.QtWebEngineWidgets',
        '--add-data',str(ROOT/'data')+':data',str(ROOT/'desktop.py')],cwd=ROOT,check=True)
    bundle=ROOT/'dist/CH3FactorStudio'
    for filename in ['README.md','LICENSE','THIRD_PARTY_NOTICES.md','使用说明.txt']:
        shutil.copyfile(ROOT/filename,bundle/filename)
    (bundle/'docs').mkdir(exist_ok=True)
    for screenshot in (ROOT/'docs').glob('native-*.png'):
        shutil.copyfile(screenshot,bundle/'docs'/screenshot.name)
    for package in ['numpy','pandas','scipy','statsmodels','patsy','python-dateutil','pytz','tzdata','packaging','PySide6-Essentials','shiboken6']:
        dist=md.distribution(package)
        for file in dist.files or []:
            if '.dist-info/' in str(file).replace('\\','/') and any(x in file.name.lower() for x in ['license','copying','notice']):
                destination=bundle/'licenses'/package/str(file).replace('\\','/').split('.dist-info/',1)[1]
                destination.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(dist.locate_file(file),destination)
    (bundle/'licenses').mkdir(exist_ok=True)
    shutil.copyfile(Path(sys.base_prefix)/'LICENSE.txt',bundle/'licenses/PYTHON-LICENSE.txt')
    shutil.copytree(ROOT/'third_party/licenses',bundle/'licenses/qt-open-source',dirs_exist_ok=True)
    release=ROOT/'release';release.mkdir(exist_ok=True)
    archive=Path(shutil.make_archive(str(release/f'CH3FactorStudio-{VERSION}-windows-x64'),'zip',ROOT/'dist','CH3FactorStudio'))
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    (release/'SHA256SUMS.txt').write_text(digest+'  '+archive.name+'\n',encoding='ascii')
    print('BUILT',archive,'SIZE',archive.stat().st_size,'SHA256',digest)


if __name__=='__main__':main()
