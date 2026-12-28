"""Exercise resources used by the installed and portable Manager backends."""

from pathlib import Path
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile
from unittest.mock import patch

import build_release
import manager_fixture
from build_release import SRC_DIR, build_pyz, current_version
from remote.build import site_files

sys.path.insert(0, str(SRC_DIR))
import release_manager


class BackendPackagingTests(unittest.TestCase):
    def test_partial_install_plans_share_only_real_dependencies(self):
        self.enterContext(patch('host_dependencies.deployment_snapshot', return_value={'available':False}))
        planner = runpy.run_path(str(SRC_DIR/'bcm-components/bcm-toolkit/install-components.py'))
        with patch.dict(planner['plan'].__globals__,{'command_available':lambda _: False}):
            selected, scripts, packages = planner['plan'](['bcm-remote'])
            self.assertEqual(selected,['bcm-remote','clipboard'])
            self.assertIn('clipboard-ssh',scripts)
            self.assertTrue({'wl-clipboard','xclip','ydotool'}.issubset(packages))
            selected, scripts, packages = planner['plan'](['clipboard'])
            self.assertEqual(selected,['clipboard'])
            self.assertIn('clipboard-ssh',scripts)
            self.assertIn('wl-clipboard',packages)
            selected, scripts, packages = planner['plan'](['remote-input'])
            self.assertEqual(selected,['bcm-remote','clipboard','remote-input'])
            self.assertIn('remote-input',scripts)
            self.assertIn('clipboard-ssh',scripts)
            self.assertIn('wl-clipboard',packages)
            self.assertIn('ydotool',packages)
        self.assertEqual(planner['expand'](['display-manager']),['display-manager','system'])
        self.assertEqual(planner['expand'](['decky']),['controller-runtime','decky'])

    def test_xclip_plan_includes_fallback_even_when_wayland_tools_exist(self):
        self.enterContext(patch('host_dependencies.deployment_snapshot', return_value={'available':False}))
        planner = runpy.run_path(str(SRC_DIR/'bcm-components/bcm-toolkit/install-components.py'))
        with patch.dict(planner['plan'].__globals__,{'command_available':
                lambda name: name in ('wl-copy','wl-paste')}):
            _, _, packages = planner['plan'](['clipboard'])
            self.assertIn('xclip', packages)
        with patch.dict(planner['plan'].__globals__,{'command_available':lambda _: False}):
            _, _, packages = planner['plan'](['clipboard'])
            self.assertIn('xclip', packages)

    def test_existing_local_https_configuration_keeps_lego_required(self):
        self.enterContext(patch('host_dependencies.deployment_snapshot', return_value={'available':False}))
        planner = runpy.run_path(str(SRC_DIR/'bcm-components/bcm-toolkit/install-components.py'))
        with patch.dict(planner['plan'].__globals__,{
                'command_available':lambda name: name != 'lego'}), \
             patch.object(planner['host_dependencies'],'automatic_https_configured',
                          return_value=True):
            _, _, packages = planner['plan'](['bcm-remote'])
            self.assertIn('lego', packages)

    def test_component_plans_install_all_associated_optional_dependencies_automatically(self):
        import host_dependencies
        import streaming_provider
        self.enterContext(patch('host_dependencies.deployment_snapshot', return_value={'available':False}))
        planner = runpy.run_path(str(SRC_DIR/'bcm-components/bcm-toolkit/install-components.py'))
        system_modules = ['clipboard','audio','displays','session','steam','power','system','display-manager']
        remote_modules = ['bcm-remote','remote-streaming','remote-input']
        missing = Path(self.enterContext(tempfile.TemporaryDirectory()))/'missing'
        with patch.object(streaming_provider,'provider',return_value=(None,'',[])), \
             patch.object(host_dependencies,'PORTABLE',missing), \
             patch.object(streaming_provider,'NATIVE',missing), \
             patch.object(streaming_provider,'settings',return_value={}), \
             patch.object(planner['host_dependencies'],'sunshine_rpm',
                          return_value=('Sunshine-2026.914.233613-1.fc45.x86_64','sha')), \
             patch.object(planner['host_dependencies'],'_run_probe',return_value=(False,'')), \
             patch.dict(planner['plan'].__globals__,{'command_available':lambda _: False}):
            _, _, system_packages, _, _ = planner['plan_details'](system_modules)
            self.assertTrue({'xclip','wl-clipboard','playerctl'}.issubset(system_packages))
            _, _, remote_packages, _, _ = planner['plan_details'](remote_modules)
            self.assertNotIn('lego',remote_packages)
            self.assertTrue({'Sunshine','qrencode-libs',
                             'wl-clipboard','xclip'}.issubset(remote_packages))
            expanded, _, input_packages, _, _ = planner['plan_details'](['controller-runtime'])
            self.assertIn('controller-runtime',expanded)
            self.assertTrue({'bluez','opus','pulseaudio-utils'}.issubset(input_packages))
            _, _, all_packages, _, _ = planner['plan_details'](
                system_modules + remote_modules + ['controller-runtime','keyboard','ssh'])
            self.assertTrue({'xclip','wl-clipboard','playerctl','Sunshine'}.issubset(all_packages))

    def test_upgrade_installer_reconciles_missing_and_pending_removal_dependencies(self):
        source = (SRC_DIR/'bcm-components/bcm-toolkit/install-components.py').read_text()
        self.assertNotIn("optional host packages not present", source)
        self.assertIn('stage_packages(pkgs, idempotent=a.upgrade, components=expanded)', source)

    def test_remote_input_staged_package_enables_socket_for_next_boot(self):
        installer=runpy.run_path(str(SRC_DIR/'bcm-components/bcm-toolkit/install-components.py'))
        setup=installer['setup_ydotool']
        calls=[]
        class NoSocketPath:
            def __init__(self,value):self.value=value
            def is_socket(self):return False
            def exists(self):return False
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with (patch.dict(setup.__globals__,{'Path':NoSocketPath,'SYSTEM_UNITS':directory,
                                         'command_available':lambda _:False,
                                         'sudo':lambda *args,**kwargs:calls.append(args)}),
              patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],1))):
            setup()
        self.assertIn(('systemctl','daemon-reload'),calls)
        self.assertIn(('systemctl','enable','bcm-ydotoold.service'),calls)
        self.assertNotIn(('systemctl','enable','--now','bcm-ydotoold.service'),calls)

    def test_ydotool_setup_never_enables_a_replacement_unit(self):
        installer = runpy.run_path(str(SRC_DIR/'bcm-components/bcm-toolkit/install-components.py'))
        setup = installer['setup_ydotool']
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (directory/'bcm-ydotoold.service').write_text('[Service]\nExecStart=/usr/bin/false\n')
        with (patch.dict(setup.__globals__,{'SYSTEM_UNITS':directory}),
              patch.object(Path,'is_socket',return_value=False),
              patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],1)),
              patch.dict(setup.__globals__,{'sudo':lambda *args,**kwargs:self.fail('Unexpected privilege use')})):
            with self.assertRaisesRegex(ValueError,'unverified Bazzite Companion input service'):
                setup()

    def test_keyboard_service_reads_only_bounded_regular_user_configuration(self):
        source = SRC_DIR/'bcm-components/bcm-toolkit/root/keyboard_hotkeys.py'
        read_config = runpy.run_path(str(source))['user_config']
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = directory/'hotkeys.json'
        path.write_text('{}')
        self.assertEqual(read_config(path, os.getuid(), 16), {})
        with self.assertRaises(ValueError):
            read_config(path, os.getuid()+1, 16)
        with self.assertRaises(ValueError):
            read_config(path, os.getuid(), 1)
        link = directory/'link'
        link.symlink_to(path)
        with self.assertRaises(OSError):
            read_config(link, os.getuid(), 16)
        fifo = directory/'pipe'
        os.mkfifo(fifo)
        with self.assertRaises(ValueError):
            read_config(fifo, os.getuid(), 16)

    def test_release_zip_excludes_local_notes_and_private_profiles(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ('readme.md', 'changelog.md', 'LICENSE',
                     *(f'documentation/{doc}.md' for doc in build_release.RELEASE_DOCS),
                     'profiles/controller-defaults.json', 'documentation/private.env', 'profiles/device.json'):
            path = directory / name
            path.parent.mkdir(exist_ok=True)
            path.write_text('fixture')
        app = directory / 'app.pyz'
        app.touch()
        with patch.object(build_release, 'HERE', directory):
            output = build_release.build_release_zip(current_version(), app, directory)
        with ZipFile(output) as package:
            self.assertNotIn('documentation/private.env', package.namelist())
            self.assertNotIn('profiles/device.json', package.namelist())
            self.assertIn('profiles/controller-defaults.json', package.namelist())
            executables = [name for name in package.namelist() if name.lower().endswith('.pyz')]
            self.assertEqual(executables, [f'Bazzite-Companion-{current_version()}.pyz'])

    def test_updater_requires_one_manager_pyz_at_zip_root(self):
        from update_install import inspect_package

        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        version = current_version()
        pyz = build_pyz(version, directory)
        payload = pyz.read_bytes()
        archive = directory / 'release.zip'
        member = f'Bazzite-Companion-{version}.pyz'
        with ZipFile(archive, 'w') as package:
            package.writestr(member, payload)
            package.writestr('documentation/guide.md', 'Guide')
        self.assertEqual(inspect_package(archive)['member'], member)
        self.assertEqual(inspect_package(pyz)['kind'], 'pyz')

        # Exercise the picker upload path, including legacy ZIP requests.
        import io
        import threading
        from types import SimpleNamespace
        from urllib.parse import urlparse
        from unittest.mock import Mock
        release_manager.extract_payload(pyz, directory / 'payload')
        manager_http = manager_fixture.load_manager(directory / 'payload').manager_http
        handler_class = manager_http.Handler
        # A ZIP matches through the PYZ inside it when only the PYZ is published.
        digest = 'sha256:' + inspect_package(pyz)['sha256']
        release = [{'tag_name':'v'+version, 'draft':False,
                    'prerelease':release_manager.version_channel(version) == 'experimental',
                    'assets':[{'name':'manager.pyz', 'digest':digest}]}]
        with ZipFile(directory / 'unrelated.zip', 'w'):
            pass
        server = SimpleNamespace(update_dir=directory, update_lock=threading.Lock(), pending_update=None)
        for query, source in [('', archive), ('&kind=pyz', pyz)]:
            handler = SimpleNamespace(server=server, _json=Mock(), rfile=io.BytesIO(source.read_bytes()),
                                      headers={'Content-Type':'application/zip','Content-Length':source.stat().st_size})
            with patch('update_install.release.check_update_version', return_value=version), \
                 patch.object(manager_http.release_feed, 'fetch', return_value=release), \
                 patch('update_install.installed_components', return_value=[]):
                handler_class._upload_release(handler, urlparse('/api/update/upload?scope=manager'+query))
            status, result = handler._json.call_args.args
            self.assertEqual(status, 200, result)
            self.assertEqual(result['kind'], source.suffix[1:])
            self.assertEqual(result['origin']['state'], 'published')
            self.assertEqual(Path(server.pending_update['path']).read_bytes(), source.read_bytes())

        for entries in ([], [f'wrapper/{member}'], [member, 'extras/other.PYZ']):
            with self.subTest(entries=entries):
                with ZipFile(archive, 'w') as package:
                    for entry in entries:
                        package.writestr(entry, payload)
                with self.assertRaisesRegex(ValueError, 'exactly one Manager .pyz at the top level'):
                    inspect_package(archive)

        with ZipFile(pyz, 'w'):
            pass
        with self.assertRaisesRegex(ValueError, 'Not a compatible Manager payload'):
            inspect_package(pyz)

    def test_bundled_remote_assets_are_required_and_checked(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        archive = build_pyz(current_version(), directory)
        for asset, error in (('index.html','Missing Remote'), ('app-update.js','Missing Remote'),
                             ('app.js','integrity mismatch'),
                             ('scanner.js','integrity mismatch'), ('vendor/jsQR-1.4.0.js','integrity mismatch')):
            with self.subTest(asset=asset), ZipFile(archive) as source:
                candidate=directory/(Path(asset).name+'.pyz')
                with ZipFile(candidate,'w') as target:
                    for member in source.infolist():
                        if member.filename == 'BCM-Remote/'+asset:
                            if error == 'integrity mismatch':
                                target.writestr(member,b'Invalid web app bytes')
                        else:
                            target.writestr(member,source.read(member))
                with self.assertRaisesRegex(ValueError,error):
                    release_manager.inspect_pyz(candidate)

    def test_updater_accepts_installed_release_before_automatic_remote_updates(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        stable = current_version().partition('-')[0]
        archive = build_pyz(stable, directory)
        previous = directory / 'installed.pyz'
        site = site_files('1.0.1')
        metadata = {'release.json','release_manager.py','Decky/BazziteCompanionManager/package.json'}
        with ZipFile(archive) as source, ZipFile(previous,'w') as package:
            for entry in source.namelist():
                if entry == 'BCM-Remote/app-update.js':
                    continue
                data = source.read(entry)
                if entry in metadata:
                    data = data.replace(stable.encode(), b'1.0.1')
                if entry.endswith('/package.json'):
                    data = data.replace(b'bazzite-companion-decky', b'bazzite-companion-manager-decky')
                if entry.endswith('/plugin.json'):
                    data = data.replace(b'"Bazzite Companion"', b'"Bazzite Companion Manager"')
                if entry.startswith('BCM-Remote/'):
                    data = site[entry.removeprefix('BCM-Remote/')]
                package.writestr(entry,data)
        with (patch.object(release_manager, 'CHANNEL', 'stable'),
              patch.object(release_manager, 'APP_FILE', previous),
              patch.object(release_manager.bcm_paths,'data_dir',return_value=directory),
              patch.object(release_manager.bcm_paths,'config_dir',return_value=directory)):
            self.assertEqual(release_manager.check_update_version(release_manager.inspect_pyz(archive)), '1.0.1')

    def test_release_requires_both_wake_helpers(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        archive = build_pyz(current_version(), directory)
        for helper, label in (('wake_on_controller.py','Wake-on-Controller'),
                              ('wake_on_lan.py','Wake-on-LAN')):
            with self.subTest(helper=helper):
                candidate = directory / ('missing-'+helper+'.pyz')
                with ZipFile(archive) as source, ZipFile(candidate, 'w') as package:
                    self.assertIn(helper,source.namelist())
                    for member in source.infolist():
                        if member.filename != helper:
                            package.writestr(member,source.read(member))
                with self.assertRaisesRegex(ValueError,'missing required'):
                    release_manager.inspect_pyz(candidate)

    def test_controller_bt_audio_required_from_1_2_10_while_1_2_9_remains_valid(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        stable = current_version().partition('-')[0]
        archive = build_pyz(stable, directory)
        older = directory / 'older-1.2.9.pyz'
        site = site_files('1.2.9')
        metadata = {'release.json', 'release_manager.py', 'guides.json', 'Decky/BazziteCompanionManager/package.json'}
        with ZipFile(archive) as source, ZipFile(older, 'w') as package:
            for member in source.namelist():
                if member == 'controller_bt_audio.py':
                    continue
                data = source.read(member)
                if member in metadata:
                    data = data.replace(stable.encode(), b'1.2.9')
                if member.startswith('BCM-Remote/'):
                    data = site[member.removeprefix('BCM-Remote/')]
                package.writestr(member, data)
        self.assertEqual(release_manager.inspect_pyz(older)['version'], '1.2.9')
        if release_manager.version_tuple(current_version()) >= (1, 2, 10):
            with (patch.object(release_manager, 'CHANNEL', 'stable'),
                  patch.object(release_manager, 'APP_FILE', older),
                  patch.object(release_manager.bcm_paths, 'data_dir', return_value=directory),
                  patch.object(release_manager.bcm_paths, 'config_dir', return_value=directory)):
                self.assertEqual(
                    release_manager.check_update_version(release_manager.inspect_pyz(archive)),
                    '1.2.9')
            broken = directory / 'missing-controller-bt-audio.pyz'
            with ZipFile(archive) as source, ZipFile(broken, 'w') as package:
                for member in source.infolist():
                    if member.filename != 'controller_bt_audio.py':
                        package.writestr(member, source.read(member))
            with self.assertRaisesRegex(ValueError, 'missing required'):
                release_manager.inspect_pyz(broken)

    def test_config_backup_required_from_1_2_3_while_1_2_2_remains_valid(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        stable = current_version().partition('-')[0]
        archive = build_pyz(stable, directory)
        # Validate that a 1.2.2 launcher without config_backup.py stays valid for maintenance updates.
        older = directory / 'older-1.2.2.pyz'
        site = site_files('1.2.2')
        metadata = {'release.json', 'release_manager.py', 'guides.json', 'Decky/BazziteCompanionManager/package.json'}
        with ZipFile(archive) as source, ZipFile(older, 'w') as package:
            for member in source.namelist():
                if member == 'config_backup.py':
                    continue
                data = source.read(member)
                if member in metadata:
                    data = data.replace(stable.encode(), b'1.2.2')
                if member.startswith('BCM-Remote/'):
                    data = site[member.removeprefix('BCM-Remote/')]
                package.writestr(member, data)
        self.assertEqual(release_manager.inspect_pyz(older)['version'], '1.2.2')
        if release_manager.version_tuple(current_version()) >= (1, 2, 3):
            broken = directory / 'missing-config-backup.pyz'
            with ZipFile(archive) as source, ZipFile(broken, 'w') as package:
                for member in source.infolist():
                    if member.filename != 'config_backup.py':
                        package.writestr(member, source.read(member))
            with self.assertRaisesRegex(ValueError, 'missing required'):
                release_manager.inspect_pyz(broken)

    def test_zip_launcher_runs_dns_and_wake_helpers(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        archive = build_pyz(current_version(), directory)
        home = directory / 'home'
        home.mkdir()
        subprocess.run([
            sys.executable, '-I', '-B', '-c', '''
import os
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch

archive, home = sys.argv[1:]
sys.path.insert(0, archive)
bootstrap = runpy.run_path(archive, run_name='test_bootstrap')
run_path = runpy.run_path

def exercise_manager(filename, *, run_name):
    run_path(filename)
    import manager_core, manager_wake, remote_acme as acme
    # The extracted payload holds the toolkit files, so it must precede the archive.
    payload = str(Path(filename).parent)
    assert manager_core.__file__.startswith(payload + '/')
    assert acme.__file__.startswith(payload + '/')
    # Both requests must reach the worker and stop before any provider call.
    for check, expected in [
        (lambda: acme.resolve_address('127.0.0.1'), 'The DNS name must point'),
        (lambda: acme.configure_dns('duckdns','example.duckdns.org','127.0.0.1','fixture'),
         'Choose this PC’s private LAN IPv4 address.'),
    ]:
        try:
            check()
        except acme.SetupError as error:
            assert str(error).startswith(expected), error
        else:
            raise AssertionError('The DNS worker accepted a loopback address')
    import wake_on_controller as wake
    assert wake.__file__.startswith(payload + '/')
    key = 'adapter-' + '0' * 32

    def controller_terminal(args):
        assert Path(args[1]).is_file(), args
        assert args[2:] == ['--desktop-usb', key, 'enable'], args
        subprocess.run([*args[:2], '--help'], check=True, capture_output=True)
        return {'jobToken': 'test'}

    with patch.dict(vars(manager_wake), {
        'wake_inventory': lambda: {'adapters': [{'id': key, 'canEnable': True}]},
        'wake_terminal': controller_terminal,
    }):
        assert manager_wake.wake_change(key, 'enable', True) == {'jobToken': 'test'}

with patch.dict(os.environ, {'HOME': home}), patch.object(runpy, 'run_path', exercise_manager):
    bootstrap['launch'](Path(archive))
''', str(archive), str(home),
        ], check=True)

    def test_core_install_and_targeted_repair_in_private_home(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        payload = directory / 'payload'
        release_manager.extract_payload(build_pyz(current_version(), directory),payload)
        home = directory / 'home'
        home.mkdir()
        # Real packaged file operations, with system changes and hardware probes isolated.
        subprocess.run([sys.executable,'-I','-B','-c',r'''
from pathlib import Path
import json, os, runpy, sys
from unittest.mock import patch, Mock
sys.path.insert(0,sys.argv[1])
home = Path(sys.argv[2])
os.environ.update(HOME=str(home),PATH='/usr/bin:/usr/sbin')
for key in list(os.environ):
    if key.startswith('XDG_'):
        del os.environ[key]
from components import SYSTEM_FEATURES,repair_inventory,installation_changes
installer = Path(sys.argv[1])/'BCM-Components/BCM-Toolkit/install-components.py'
main = runpy.run_path(str(installer))['main']
g = main.__globals__
assert g['HOME'] == home
rc = home/'.bashrc'
rc.write_text('# Keep this line')
def install(*args):
    with patch.object(sys,'argv',[str(installer),'--defer-packages',*args]):
        assert main() == 0

with (patch.dict(g,{'setup_power':Mock(),'setup_display_manager':Mock(),'setup_ssh':Mock(),
                    'setup_ydotool':Mock(),'sudo':Mock(side_effect=AssertionError),
                    'command_available':lambda _:True}),
      patch.object(g['host_dependencies'],'deployment_snapshot',return_value={'available':False}),
      patch.object(g['subprocess'],'run',return_value=g['subprocess'].CompletedProcess([],0)),
      patch.object(os,'geteuid',return_value=1000)):
    install('--components','')
    assert rc.read_text()=='# Keep this line'
    manifest = g['CONF']/'components.json'
    assert set(json.loads(manifest.read_text())['components'])==set(SYSTEM_FEATURES)
    assert not g['setup_ssh'].called
    directory = g['BIN']
    healthy = dict.fromkeys(SYSTEM_FEATURES,True)
    def changes():
        return installation_changes([],repair_inventory(directory,healthy),{})
    assert changes()==[]
    install('--resolved','--components','ssh')
    g['setup_ssh'].assert_called_once()
    (directory/'audio-control').chmod(0o600)
    (directory.parent/'backend/remote_sync.py').unlink()
    assert changes()==['audio','system']
    install('--resolved','--components',','.join(changes()))
    assert changes()==[]
    assert 'ssh' in json.loads(manifest.read_text())['components']
    assert g['setup_power'].call_count==1 and g['setup_ssh'].call_count==1
''',str(payload),str(home)],check=True,stdout=subprocess.DEVNULL)

    def test_remote_backend_imports_after_staging_from_release(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        archive = build_pyz(current_version(), directory)
        payload = directory / 'payload'
        release_manager.extract_payload(archive, payload)
        home = directory / 'home'
        home.mkdir()
        backend = home / '.local/share/bazzite-companion-manager/backend'
        wake_helper = backend / 'wake_on_lan.py'
        backend.mkdir(parents=True)
        wake_helper.write_text('obsolete version')
        installer = payload / 'BCM-Components/BCM-Toolkit/install-components.py'
        subprocess.run([
            sys.executable, '-I', '-B', '-c',
            'from pathlib import Path\n'
            'import runpy, sys\n'
            'from unittest.mock import patch\n'
            'with patch.object(Path, "home", return_value=Path(sys.argv[2])):\n'
            '    runpy.run_path(sys.argv[1])["setup_shared_backend"]()\n',
            str(installer), str(home),
        ], check=True)
        self.assertEqual(wake_helper.read_bytes(), (payload / 'wake_on_lan.py').read_bytes())
        self.assertEqual((backend / 'controller_bt_audio.py').read_bytes(),
                         (payload / 'controller_bt_audio.py').read_bytes())
        subprocess.run([
            sys.executable, '-I', '-B', '-c',
            'import sys; sys.path.insert(0, sys.argv[1]); import remote_server',
            str(backend),
        ], check=True)

    def test_remote_maintenance_protects_partial_repairs_and_unknown_service_state(self):
        import install_selected as installer
        with patch.object(subprocess, 'run') as check:
            installer.check_remote_maintenance({'power', 'clipboard'})
            check.assert_not_called()
            check.return_value.returncode = 0
            for part in ('remote-streaming', 'remote-input', 'bcm-remote'):
                with self.subTest(part=part), self.assertRaisesRegex(ValueError, 'Streaming is active'):
                    installer.check_remote_maintenance({part})
            for code in (3, 4):
                check.return_value.returncode = code
                installer.check_remote_maintenance({'bcm-remote'})
            check.return_value.returncode = 1
            for failure in (None, OSError(), subprocess.TimeoutExpired('systemctl', 5)):
                check.side_effect = failure
                with self.assertRaisesRegex(ValueError, 'Could not check'):
                    installer.check_remote_maintenance({'remote-streaming'})

    def test_update_does_not_restore_remote_from_orphaned_tools(self):
        import update_install as updater
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        app, conf = home/'app', home/'conf'
        conf.mkdir()
        (conf/'components.json').write_text('{"components":["bcm-remote","remote-input","remote-streaming"]}')
        for tool in (app/'bin/remote-input', updater.bcm_paths.streaming_dir(app)/'fixture/web-server'):
            tool.parent.mkdir(parents=True)
            tool.touch()
        remote = {'bcm-remote', 'remote-input', 'remote-streaming'}
        with (patch.multiple(updater, HOME=home, APP=app, CONF=conf),
              patch.object(updater.release, 'managed_ssh_installed', return_value=False),
              patch.object(updater, 'inspect_package', return_value={'version':'1.3.0', 'channel':'stable', 'sha256':'fixture'}),
              patch.object(updater.release, 'check_update_version', return_value='1.3.0')):
            self.assertTrue(remote.isdisjoint(updater.preview(None, 'manager')['components']))
            for marker in (app/'remote-app/index.html', home/'.config/systemd/user'/updater.bcm_paths.REMOTE_UNIT):
                marker.parent.mkdir(parents=True)
                marker.touch()
                self.assertTrue(remote.issubset(updater.preview(None, 'manager')['components']))
                marker.unlink()

    def test_channel_switch_roundtrip_with_isolated_launcher_and_restore(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        stable = build_pyz('1.5.2', directory)
        experimental = build_pyz('1.5.3-experimental.33', directory)
        home = directory / 'home'
        home.mkdir()
        runtime = directory / 'runtime'
        runtime.mkdir(mode=0o700)
        for previous, incoming in ((experimental, stable), (stable, experimental)):
            source = directory / previous.stem
            release_manager.extract_payload(previous, source)
            subprocess.run([sys.executable, '-I', '-B', '-c', """
from pathlib import Path
import json, shutil, subprocess, sys
from unittest.mock import patch
source, previous, incoming = map(Path, sys.argv[1:])
sys.path.insert(0,str(source))
import manager, config_backup, release_manager as release, update_install as updater
from install_selected import snapshot_paths
import install_selected, release_feed
launcher=release.APP_FILE
if not launcher.exists():
    launcher.parent.mkdir(parents=True)
    shutil.copyfile(previous,launcher)
assert release.installed_version()==release.VERSION
conf=updater.CONF
conf.mkdir(parents=True,exist_ok=True)
stamp=conf/'version'
stamp.write_text(release.VERSION)
backend=updater.APP/'backend'
backend.mkdir(parents=True,exist_ok=True)
(backend/'release.json').write_bytes((source/'release.json').read_bytes())
backup=conf/'portable.json'
backup.write_text(json.dumps(config_backup.export_backup()))
pair=conf/'remote-devices.json'
pair.write_text('{}')
pair.chmod(0o600)
target=release.inspect_pyz(incoming)
options=dict(switch_from=release.VERSION,backup=backup,expected_sha256=target['sha256'],newer_only=True)
try:
    updater.preview(incoming,'manager',newer_only=True)
except ValueError:
    pass
else:
    raise AssertionError('Cross-channel update without explicit switch')
run=subprocess.run
def simulate(argv,**kwargs):
    if len(argv)>1 and str(argv[1]).endswith('install-components.py'):
        assert argv[argv.index('--switch-from')+1]==release.VERSION
        stamp.write_text(target['version'])
        shutil.copytree(Path(argv[1]).parents[2]/'BCM-Remote',updater.APP/'remote-app',dirs_exist_ok=True)
        (backend/'release.json').write_bytes((Path(argv[1]).parents[2]/'release.json').read_bytes())
        if fail:
            raise subprocess.CalledProcessError(1,argv)
        return subprocess.CompletedProcess(argv,0)
    return run(argv,**kwargs)
with (patch.object(release_feed,'fetch',return_value=[]),
      patch.object(release_feed,'newest',return_value=target),
      patch.object(updater,'installed_components',return_value=['bcm-remote']),
      patch.object(updater,'check_remote_maintenance'),
      patch.object(install_selected,'snapshot_paths',side_effect=lambda parts,*a,**kw:snapshot_paths({'bcm-remote'},*a,**kw)),
      patch.object(install_selected,'snapshot_services',return_value=[]),
      patch.object(subprocess,'run',side_effect=simulate),
      patch.object(release,'refresh_kde_menu',return_value={'refreshed':True,'message':''})):
    for fail in (True,False):
        try:
            updater.apply_locked(incoming,'manager',**options)
        except subprocess.CalledProcessError:
            assert fail
        else:
            assert not fail
        expected=release.VERSION if fail else target['version']
        assert set(release.installed_versions())=={expected}
        assert release_feed.status(False)['channel']==release.version_channel(expected)
        assert pair.read_text()=='{}'
    assert json.loads((backend/'channel-switch.json').read_text())=={'from':release.VERSION,'to':target['version']}
""", str(source), str(previous), str(incoming)], check=True,
                env={**os.environ, 'HOME':str(home), 'XDG_RUNTIME_DIR':str(runtime),
                     **{'XDG_'+key+'_HOME':str(home/key.lower()) for key in ('DATA','STATE','CONFIG','CACHE')}})

    def test_staged_manager_update_preserves_pairing_and_active_streams(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        archive = build_pyz(current_version(), directory)
        payload = directory / 'payload'
        release_manager.extract_payload(archive, payload)
        subprocess.run([
            sys.executable, '-I', '-B', '-c', '''
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import threading
from unittest.mock import patch

payload, archive = sys.argv[1:]
sys.path.insert(0,payload)
import manager_jobs
import manager_updates

script = """
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

staged, package, home = map(Path,sys.argv[1:])
sys.path.insert(0,str(staged))
with patch.object(Path,'home',return_value=home):
    import install_selected
    import update_install

    assert not (staged/'remote_access.py').exists()
    assert 'remote_access' not in sys.modules
    conf = install_selected.CONF
    conf.mkdir(parents=True)
    (conf/'version').write_text('1.4.9')
    options = {'allow_legacy': update_install.release.CHANNEL == 'experimental'}
    sys.path.append(str(package))
    import remote_access as access
    credentials = {'1'*32:'a'*43, '2'*32:'b'*43}
    access.write(access.DEVICES,{key:{'name':'Fixture','digest':access.digest(token),
        'scopes':['control'],'realm':'https'} for key,token in credentials.items()})
    access.write(access.INVITE,{'fixture':'pending'})
    state = {path:path.read_bytes() for path in (access.DEVICES,access.INVITE)}
    app = install_selected.APP/'remote-app/index.html'
    app.parent.mkdir(parents=True)
    app.write_text('old release')
    (home/'homebrew/plugins').mkdir(parents=True)
    run = subprocess.run
    applied = []
    def run_update(argv, **kwargs):
        if argv == ['systemctl','--user','is-active','--quiet',update_install.bcm_paths.REMOTE_STREAMING_UNIT,update_install.bcm_paths.LEGACY_STREAM_UNIT]:
            return subprocess.CompletedProcess(argv,0 if active else 3)
        name = Path(argv[1]).name
        if name in ('install-components.py','decky_installer.py','install.sh'):
            applied.append(name)
            if name == 'install-components.py':
                parts = set(argv[argv.index('--components')+1].split(','))
                assert set(update_install.SYSTEM_FEATURES) | {'remote-input','remote-streaming','bcm-remote'} <= parts
            if name == 'install-components.py' and fail:
                # An independent backend write during maintenance must survive rollback.
                access.revoke('2'*32)
                access.INVITE.unlink()
                app.write_text('broken release')
                raise subprocess.CalledProcessError(1,argv)
            return subprocess.CompletedProcess(argv,0)
        return run(argv,**kwargs)

    snapshot_paths = install_selected.snapshot_paths
    def isolated_snapshot(parts,*args,**kwargs):
        return snapshot_paths(set(parts)-{'power','display-manager','clipboard','remote-input'},*args,**kwargs)

    parts = ['bcm-remote','decky','remote-streaming']
    with (patch.object(update_install,'installed_components',return_value=parts),
          patch.object(install_selected,'snapshot_paths',side_effect=isolated_snapshot),
          patch.object(update_install,'stop_controller_audio'),
          patch.object(install_selected,'snapshot_services',return_value=[]),
          patch.object(subprocess,'run',side_effect=run_update),
          patch.object(update_install.release,'install_launcher',return_value={'path':str(home/'application')}) as install):
        active = True
        try:
            update_install.apply_locked(package, 'manager', **options)
        except ValueError as error:
            assert 'Streaming is active' in str(error)
        else:
            raise AssertionError('The updater proceeded during a viewing lease')
        assert not applied and not install.called and app.read_text() == 'old release'
        active = False
        for fail in (False,True):
            applied.clear()
            install.reset_mock()
            try:
                assert update_install.apply_locked(package, 'manager', **options) == 0
            except subprocess.CalledProcessError:
                assert fail
            assert applied == (['install-components.py'] if fail else
                ['install-components.py','install.sh','decky_installer.py'])
            assert install.called is not fail
            header = 'Bearer ' + '1'*32 + '.' + credentials['1'*32]
            assert access.authorize(header) == ('1'*32,['control'])
            if fail:
                assert not access.INVITE.exists()
                assert set(access.devices()) == {'1'*32}
                assert app.read_text() == 'old release'
            else:
                for path, original in state.items():
                    assert path.read_bytes() == original
                    assert path.stat().st_mode & 0o777 == 0o600
"""

def verify_staged(launcher, title, *, on_completion):
    staged = launcher.parent
    try:
        assert {file.name for file in staged.iterdir()} == {
            'release.pyz','release_manager.py','bcm_paths.py','update_install.py','install_selected.py',
            'decky_installer.py','components.py','run-update.sh',
        }
        subprocess.run([sys.executable,'-I','-B','-c',script,str(staged),str(staged/'release.pyz'),
                        str(Path(payload).parent/'home')],check=True)
    finally:
        # The real terminal removes the staging directory after exit.
        from shutil import rmtree
        rmtree(staged)
    return {'jobToken':'fixture'}

http=SimpleNamespace(update_job_token=None,update_report=None,update_lock=threading.Lock())
with patch.object(manager_jobs,'terminal',side_effect=verify_staged):
    from update_install import inspect_package
    plan = {**inspect_package(archive), 'scope':'manager'}
    result=manager_updates.launch_manager_update(http,Path(archive),plan)
    assert result['jobToken'] == 'fixture'
''', str(payload), str(archive)
        ], check=True)

    def test_manager_update_terminal_closes_and_log_survives_restart(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        archive = build_pyz(current_version(), directory)
        payload = directory / 'payload'
        release_manager.extract_payload(archive, payload)
        subprocess.run([
            sys.executable, '-I', '-B', '-c', '''
import os
from pathlib import Path
import subprocess
import sys
import threading
from types import SimpleNamespace
from unittest.mock import patch

root = Path(sys.argv[1])
sys.path.insert(0,str(root))
import manager_jobs
import manager_updates
import release_manager

start = subprocess.Popen
def launch_shell(command, **options):
    assert '--separate' in command and '--hold' not in command
    return start(command[command.index('-e')+1:], **options)

for code in (0, 7):
    script = root / 'fixture.sh'
    script.write_text(f'echo update-output; exit {code}\\n')
    finished = threading.Event()
    stopped = threading.Event()
    http = SimpleNamespace(update_lock=threading.Lock(), update_job_token=None, update_report=None,
                           stop_requested=False, restart_after_shutdown=False, shutdown=stopped.set)
    def on_completion(status):
        manager_updates.finish_manager_update(http, status)
        finished.set()
    with patch.object(release_manager, 'APP_FILE', script), \\
         patch.object(manager_jobs.shutil, 'which', return_value='/fixture/konsole'), \\
         patch.object(manager_jobs.subprocess, 'Popen', side_effect=launch_shell):
        with http.update_lock:
            job = manager_jobs.terminal(script, 'Fixture update', on_completion=on_completion)
            http.update_job_token = job['jobToken']
        assert finished.wait(5)
    report = manager_updates.manager_update_status(http)
    assert manager_jobs.component_job_status(job['jobToken'])['success'] == (code == 0)
    assert report['success'] == (code == 0)
    assert report['exitCode'] == code and report['output'] == 'update-output\\n'
    assert stopped.is_set() == (code == 0)

    def inspect_handoff(command, **options):
        descriptor = int(options['env']['BCM_UPDATE_REPORT_FD'])
        assert descriptor in options['pass_fds']
        with patch.dict(os.environ, {'BCM_UPDATE_REPORT_FD':str(os.dup(descriptor))}):
            assert manager_updates.inherit_update_report() == http.update_report
    if report['success']:
        with patch.object(manager_jobs.subprocess,'Popen',side_effect=inspect_handoff):
            manager_updates.restart_installed_manager(http,dedicated_window=True)
    http.update_report['expires'] = 0
    assert manager_updates.manager_update_status(http) == {}

finished=threading.Event()
results=[]
def closed_launcher(command,**options):
    return start(['bash','-c','exit 0'],**options)
with patch.object(manager_jobs.shutil,'which',return_value='/fixture/konsole'), \
     patch.object(manager_jobs.subprocess,'Popen',side_effect=closed_launcher), \
     patch.object(manager_jobs,'_maintenance_still_running',return_value=False):
    manager_jobs.terminal(script,'Cancelled install',on_completion=lambda status:(results.append(status),finished.set()))
    assert finished.wait(6)
assert results[0]['cancelled'] and not results[0]['success']
''', str(payload),
        ], check=True)
