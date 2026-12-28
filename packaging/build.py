"""Build only from source files. Never walk the user's installation or model cache."""
from pathlib import Path
import hashlib,os,subprocess,zipfile
ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
dest=ROOT/'downloads'
dest.mkdir(exist_ok=True)
required=['START.cmd','README.md','MODELS.md','LTXV-LICENSE.txt']
files=[Path(s) for s in required]
for path in (Path('studio'),Path('studio/data')):
    files.extend(sorted(f for f in path.iterdir() if f.is_file() and f.suffix in {'.txt','.cmd','.json','.js','.css','.py','.svg','.html'}))
assert not any(f.is_symlink() for f in files)
lines=['Delete "$INSTDIR\\'+str(f).replace('/','\\')+'"' for f in files+[Path('saki.ico')]]
Path('packaging/remove.nsh').write_text('\n'.join(lines)+'\n')
subprocess.run([os.environ.get('MAKENSIS','makensis'),'-V2','installer.nsi'],cwd=ROOT/'packaging',check=True)
installer=dest/'Saki-Setup.exe'
assert installer.open('rb').read(2)==b'MZ'
portable=dest/'Saki-Portable.zip'
with zipfile.ZipFile(portable,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for f in files:z.write(f,'Saki/'+f.as_posix())
with zipfile.ZipFile(portable) as z:assert z.testzip() is None
(dest/'SHA256SUMS.txt').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in (installer,portable)))
print((dest/'SHA256SUMS.txt').read_text())
