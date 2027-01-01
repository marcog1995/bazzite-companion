#!/usr/bin/env python3
"""Build the Remote site embedded in the Manager release."""
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import tempfile
import subprocess

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / 'public'
VERSION = json.loads((ROOT.parent / 'sources/release.json').read_text())['version']
ICON = ROOT.parent / 'assets/bcm-icon.png'


# Only the source launcher opts in. Release and test assembly always render cleanly.
source_icon_cache = None


def render_icon(args, svg=None):
    def convert():
        return subprocess.check_output(['magick', *args], input=svg)

    folder = source_icon_cache
    if folder is None:
        return convert()
    key = sha256(json.dumps(args).encode() + (svg if svg is not None else ICON.read_bytes())).hexdigest()
    path = folder / (key + '.png')
    try:
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        if folder.is_symlink() or folder.stat().st_mode & 0o077:
            return convert()
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 2**22:
            data = path.read_bytes()
            if data.startswith(b'\x89PNG\r\n\x1a\n') and data.endswith(b'IEND\xaeB`\x82'):
                return data
    except OSError:
        return convert()
    data = convert()
    try:
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(path)
    except OSError:
        # A read-only cache must not prevent startup.
        pass
    return data


def icon(size, *, apple=False, maskable=False):
    background = ['-background','#191548','-alpha','remove','-alpha','off'] if apple or maskable else []
    # Fit the entire square mark inside the maskable icon's 80% safe circle.
    edge = int(size * 0.56) if maskable else size
    padding = ['-gravity','center','-extent',f'{size}x{size}'] if maskable else []
    return render_icon([str(ICON), '-strip', '-resize', f'{edge}x{edge}',
                                    *background, *padding, 'PNG:-'])


def source_text(name, included=None):
    # Source fragments share the original ES module scope and asset URL.
    def include(match):
        path = ROOT/'src'/match[1]
        if path.is_symlink() or path.parent.is_symlink() or path.suffix != Path(name).suffix:
            raise ValueError(f'Invalid Remote source fragment: {path.name}')
        if included is not None:
            if path in included:
                raise ValueError(f'Duplicate Remote source fragment: {path.name}')
            included.add(path)
        return path.read_text(encoding='utf-8')
    return re.sub(r'^/\* include ([a-z-]+/[a-z-]+\.(?:js|css)) \*/$',
                  include, (PUBLIC/name).read_text(encoding='utf-8'), flags=re.M)


def site_files(version=VERSION):
    from guide_build import render, slug

    files = {}
    for path in sorted(PUBLIC.rglob('*')):
        if path.is_file():
            if path.is_symlink():
                raise ValueError('The PWA bundle must contain regular files')
            files[path.relative_to(PUBLIC).as_posix()] = path.read_bytes()
    included = set()
    for name in ('app.js', 'ui.js', 'styles.css'):
        files[name] = source_text(name, included).encode()
    if included != {path for path in (ROOT/'src').rglob('*') if path.suffix in ('.js','.css')}:
        raise ValueError('Remote source fragments must be included exactly once')
    # The published 1.6.2 experimental launcher still requires these integrity entries.
    for module in ('viewer','keyboard','audio'):
        files[f'desktop-{module}.js'] = f"export * from './streaming-{module}.js';\n".encode()
    guide_path = 'documentation/remote_app.md'
    guide = (ROOT.parent / guide_path).read_text(encoding='utf-8')
    # Keep a working Markdown link on GitHub and inline the same section offline.
    desktop = (ROOT.parent/'documentation/automation.md').read_text(encoding='utf-8')
    shared = desktop.split('### Sequence settings and Preview\n',1)[1].split('\n### ',1)[0].strip()
    guide = guide.replace('[Sequence settings and Preview](automation.md#sequence-settings-and-preview)',shared)
    steam = (ROOT.parent/'documentation/steam.md').read_text(encoding='utf-8')
    guide = guide.replace('[Steam guide](steam.md)',steam.partition('\n')[2].strip().replace('## ','### '))
    files['guide.txt'] = guide.encode()
    topics = []
    anchors = set()
    for section in re.split(r'^## ', guide, flags=re.M)[1:]:
        topic = render('## ' + section, guide_path, {guide_path:'remote-app'})
        key = slug(topic['title'])
        headings = [key, *(heading['anchor'] for heading in topic['headings'])]
        if anchors.intersection(headings):
            raise ValueError(f'Ambiguous Remote guide heading in {key}')
        anchors.update(headings)
        topics.append(dict(id=key, title=topic['title'], html=topic['html'], anchors=headings))
    for topic in topics:
        for anchor in re.findall(r'data-anchor="([^"]*)"', topic['html']):
            if anchor not in anchors:
                raise ValueError(f'Unknown Remote guide heading: {anchor}')
    if files['ui.js'].count(b'/* guide topics */ []') != 1 or not topics:
        raise ValueError('Remote guide must be embedded exactly once')
    files['ui.js'] = files['ui.js'].replace(b'/* guide topics */ []',json.dumps(topics,ensure_ascii=False).encode())
    for name, size in (('icon-192.png',192), ('icon-512.png',512),
                       ('apple-touch-icon.png',180), ('favicon.png',32)):
        files['icons/' + name] = icon(size, apple=name == 'apple-touch-icon.png')
    files['icons/maskable-512.png'] = icon(512,maskable=True)
    # Reuse the Remote toolbar artwork on launcher tiles.
    symbols, _ = json.JSONDecoder().raw_decode(files['companion.js'].decode().split('/* shared icons */ ',1)[1])
    for shortcut in json.loads(files['manifest.webmanifest'])['shortcuts']:
        key = shortcut['url'].split('/')[-1]
        symbol = 'controllers' if key=='virtual-pad' else key
        path = symbols[symbol]
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 32 32">'
               '<rect width="32" height="32" rx="10" fill="#10121b"/><circle cx="16" cy="16" r="15" fill="#6545be"/>'
               '<path transform="translate(5 5) scale(.917)" stroke="white" fill="none" stroke-width="2.2" '
               'stroke-linecap="round" stroke-linejoin="round" d="'+path+'"/></svg>')
        files['icons/'+key+'.png'] = render_icon(['svg:-','-strip','PNG:-'],svg.encode())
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
