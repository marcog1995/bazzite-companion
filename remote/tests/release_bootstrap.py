"""Check the exact packaged or installed Remote site, including the module graph."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from webkit_smoke import exercise_site


def verify(directory, manager=None):
    scripts = {str(path.relative_to(directory)):path.read_text() for path in directory.rglob('*.js')}
    html = (directory/'index.html').read_text()
    build = re.search(r'name="bcm-remote-build" content="([a-f0-9]{16})"', html)[1]
    assert f'app.js?b={build}' in html
    if manager:
        for name,placeholder in [('companion','COMPANION_TOOLS'),('integrations','INTEGRATIONS'),('display-layout','DISPLAY_LAYOUT')]:
            manager=manager.replace('__'+placeholder+'__',scripts[name+'.js'])
        for script in re.findall(r'<script>(.*?)</script>',manager,re.S):
            subprocess.run(['node','--check'],input=script,text=True,check=True)
    for name,source in scripts.items():
        if name.startswith('vendor/'):
            continue
        for path,revision in re.findall(r'''['"](\./[\w/.-]+\.js)(?:\?b=([a-f0-9]+))?['"]''',source):
            assert path[2:] in scripts and revision==build,(name,path,revision)
    subprocess.run(['node','--experimental-vm-modules','--input-type=module','-e',"""
        import {SourceTextModule, Script} from 'node:vm';
        import {readFileSync} from 'node:fs';
        const scripts=JSON.parse(readFileSync(0,'utf8'));
        const modules=new Map();
        for(const [name,source] of Object.entries(scripts)){
          if(['sw.js','remote-worker.js'].includes(name)||name.startsWith('vendor/'))
            new Script(source,{filename:name});
          else modules.set('https://fixture/'+name,new SourceTextModule(source,{identifier:'https://fixture/'+name}));
        }
        const resolve=(spec,parent)=>{
          const url=new URL(spec,parent.identifier);
          if(url.search!=='?b='+process.argv[1])throw Error('Missing build ID in '+spec);
          const dependency=modules.get(url.origin+url.pathname);
          if(!dependency)throw Error('Missing module '+spec);
          return dependency;
        };
        for(const module of modules.values())if(module.status==='unlinked')await module.link(resolve);
    """,build],input=json.dumps(scripts),text=True,check=True)
    exercise_site(directory,bootstrap_only=True)
    print(f'{len(scripts)} scripts verified, WebKit Dashboard ready, build {build}')


if __name__ == '__main__':
    source = Path(sys.argv[1]).resolve()
    if source.is_dir():
        verify(source)
    else:
        with ZipFile(source) as archive, tempfile.TemporaryDirectory() as work:
            for name in archive.namelist():
                if name.startswith('BCM-Remote/'):
                    archive.extract(name,work)
            verify(Path(work)/'BCM-Remote',archive.read('ui.html').decode())
