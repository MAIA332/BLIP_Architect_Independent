"""Run once in the plugin root. Only exact legacy files are eligible."""
from pathlib import Path
import hashlib,sys
ROOT=Path(__file__).resolve().parent
expected=['3a75cacaadcb6223c94bb3c894c2fe7b2f7eb9950e3668320bc7ba9b60ea989a', '512beed1e7808fbbe9c37e5d4857519b682e08f357dc1a3d3b89201e3fcdf51d', '704da7092d44eafb0129a502b027a7a23598c8fef9cfc1576f3a874026eaad55', '7730c7b112a0f7361f68e481b490c7ed9b15c3ebfed72974506eca3f36e33eb2', '8385f54cac9aafa7d20ffa908c59d1e7423d69d09ddbafd03a3474219b0d1054', 'd83e49fdf2918b3033dc70e20a03f6522ae53a0c3e34703dad2ada2078d7fa03']
if not (ROOT/"manifest.json").is_file():raise SystemExit("Use a raiz do plugin.")
seen=set()
for folder in (".","docs/history","tests","evaluations"):
 d=ROOT/folder
 if d.resolve()!=d:continue
 for f in d.glob("*"):
    if f.is_symlink() or not f.is_file() or f.suffix not in (".md",".py",".json") or f.stat().st_size>2000000:continue
    digest=hashlib.sha256(f.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    if digest not in expected:continue
    print(f.relative_to(ROOT))
    seen.add(digest)
    if sys.argv[1:]==["--apply"]:f.unlink()
print(len(seen),"de",len(expected),"arquivos legados reconhecidos. Alterações locais foram preservadas.")
