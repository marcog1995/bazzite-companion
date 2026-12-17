#!/usr/bin/env python3
"""Build the Remote site embedded in the Manager release."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / 'public'
VERSION = json.loads((ROOT.parent / 'sources/release.json').read_text())['version']
ICON = ROOT.parent / 'assets/bcm-icon.png'


def icon(size, *, apple=False, maskable=False):
    background = ['-background','#191548','-alpha','remove','-alpha','off'] if apple or maskable else []
    # Fit the entire square mark inside the maskable icon's 80% safe circle.
    edge = int(size * 0.56) if maskable else size
    padding = ['-gravity','center','-extent',f'{size}x{size}'] if maskable else []
    return subprocess.check_output(['magick', str(ICON), '-strip', '-resize', f'{edge}x{edge}',
                                    *background, *padding, 'PNG:-'])


def site_files(version=VERSION):
    from guide_build import render, slug

    files = {}
    for path in sorted(PUBLIC.rglob('*')):
        if path.is_file():
            if path.is_symlink():
                raise ValueError('The PWA bundle must contain regular files')
            files[path.relative_to(PUBLIC).as_posix()] = path.read_bytes()
    # Pre-1.0.14 launchers check these module names against the integrity map.
    for module in ('viewer','keyboard','audio'):
        files[f'desktop-{module}.js'] = f"export * from './streaming-{module}.js';\n".encode()
    guide_path = 'documentation/remote_app.md'
    guide = (ROOT.parent / guide_path).read_text(encoding='utf-8')
    files['guide.txt'] = guide.encode()
    topics = []
    sections = re.split(r'^## ',guide,flags=re.M)[1:]
    # Reuse the same offline instructions at both Virtual Pad entry points.
    pad = next(part for section in sections for part in re.split(r'(?=^### )',section,flags=re.M)
               if part.startswith('### Virtual Pad\n'))
    for section in sections:
        if section.startswith('Controllers and shortcuts\n'):
            section += pad
        topic = render('## '+section,guide_path,{})
        topics.append({'id':slug(topic['title']),'title':topic['title'],'html':topic['html']})
    files['ui.js'] = files['ui.js'].replace(b'/* guide topics */ []',json.dumps(topics,ensure_ascii=False).encode())
    for name, size in (('icon-192.png',192), ('icon-512.png',512),
                       ('apple-touch-icon.png',180), ('favicon.png',32)):
        files['icons/' + name] = icon(size, apple=name == 'apple-touch-icon.png')
    files['icons/maskable-512.png'] = icon(512,maskable=True)
    # Reuse the Remote toolbar artwork on launcher tiles.
    for shortcut in json.loads(files['manifest.webmanifest'])['shortcuts']:
        key = shortcut['url'].split('/')[-1]
        symbol = 'controllers' if key=='virtual-pad' else key
        path = re.search(r"^  '?"+re.escape(symbol)+r"'?:'([^']+)'",files['ui.js'].decode(),re.M)[1]
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 32 32">'
               '<rect width="32" height="32" rx="8" fill="#5737a5"/>'
               '<path transform="translate(4 4)" stroke="white" fill="none" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round" d="'+path+'"/></svg>')
        files['icons/'+key+'.png'] = subprocess.check_output(['magick','svg:-','-strip','PNG:-'],input=svg.encode())
    icon_version = sha256(b''.join(data for name,data in files.items() if name.startswith('icons/'))).hexdigest()[:16].encode('ascii')
    for name in ('index.html','manifest.webmanifest','sw.js'):
        files[name] = files[name].replace(b'__ICON_VERSION__',icon_version)
    for name in ('index.html','ui.js','sw.js'):
        files[name] = files[name].replace(b'__REMOTE_VERSION__', version.encode('ascii'))
    # Keep every module edge, including the QR worker and its lazy imports, on
    # the same build as the document that loaded it.
    for name in files:
        if name.endswith('.js') and '/' not in name and name != 'sw.js':
            files[name] = re.sub(rb"(['\"])(\./[a-zA-Z0-9_./-]+\.js)\1",
                                 rb'\1\2?b=__BUILD_ID__\1', files[name])
    digest = sha256()
    for name, data in files.items():
        digest.update(name.encode() + b'\0')
        digest.update(data)
    build_id = digest.hexdigest()[:16]
    for name in files:
        if name.endswith(('.html','.js')) and not name.startswith('vendor/'):
            files[name] = files[name].replace(b'__BUILD_ID__', build_id.encode('ascii'))
    integrity = {name: 'sha256-' + b64encode(sha256(data).digest()).decode()
                 for name, data in files.items() if name != 'sw.js'}
    files['sw.js'] = files['sw.js'].replace(
        b'/* build integrity */ {}', json.dumps(integrity, separators=(',',':')).encode())
    files['remote-worker.js'] = files['sw.js']
    files['LICENSE'] = (ROOT / 'LICENSE').read_bytes()
    return files


def build():
    """Stage a site for local development and browser tests."""
    target = ROOT / 'dist/site'
    files = site_files()
    if target.exists():
        shutil.rmtree(target)
    for name, data in files.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(target.relative_to(ROOT))


if __name__ == '__main__':
    import sys
    sys.path.insert(0,str(ROOT.parent))
    build()
