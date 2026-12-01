"""Monta o ZIP instalável no SO atual usando o bootloader nativo do PyInstaller."""
from pathlib import Path
import json
from importlib import metadata
import os
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
platform = 'windows' if sys.platform == 'win32' else 'linux'
binary = 'star-cockpit.exe' if platform == 'windows' else 'star-cockpit'
if '--archive-only' not in sys.argv:
    subprocess.run([
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--console',
        '--name', 'star-cockpit',
        '--add-data', 'icons:icons', '--add-data', 'fonts:fonts',
        '--add-data', 'bindings.json:.', '--add-data', 'live.desc:.',
        '--exclude-module', 'tkinter', '--exclude-module', 'matplotlib', '--exclude-module', 'cv2',
        'plugin.py',
    ], check=True)
build = (ROOT / 'dist/star-cockpit')
if not (build / binary).is_file():
    raise SystemExit('Binário ausente em dist/star-cockpit')
archive = ROOT / f'go-deck-plugin-{platform}-amd64.zip'
with ZipFile(archive, 'w', ZIP_DEFLATED, compresslevel=6) as out:
    manifest = json.loads(Path('go-deck-plugin.json').read_text(encoding='utf-8'))
    for name in ['go-deck-plugin.json', 'README.md', 'LICENSE', 'icons/LICENSE', manifest['image'],
                 *(action['icon'] for action in manifest['actions'])]:
        out.write(name)
    packages = ['Pillow', 'numpy', 'protobuf', 'grpcio', 'pyinstaller', 'typing_extensions']
    if platform == 'linux':
        packages += ['evdev', 'python-xlib', 'six']
    for package in packages:
        dist = metadata.distribution(package)
        for file in dist.files:
            parts = file.parts
            if not parts[0].endswith('.dist-info'):
                continue
            if (parts[1] == 'licenses' or Path(parts[-1]).name.lower().startswith(('license','copying','notice'))):
                out.write(dist.locate_file(file), 'licenses/' + package + '/' + '/'.join(parts[1:]))
    for license_file in [Path(sys.base_prefix) / 'LICENSE.txt', Path(os.__file__).parent / 'LICENSE.txt']:
        if license_file.is_file():
            out.write(license_file, 'licenses/Python/LICENSE.txt')
            break
    for path in sorted(build.rglob('*')):
        if path.is_file():
            out.write(path, 'bin/' + path.relative_to(build).as_posix())
print(archive)
