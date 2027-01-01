from contextlib import nullcontext
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'sources'))
import host_dependencies as dependencies


def snapshot(*, booted=(), booted_local=(), booted_removals=(), next_layers=None,
             next_local=None, next_removals=(), replacements=None, next_replacements=None,
             available=True, staged=False, base_removals=None):
    if next_layers is None:
        next_layers = booted
    if next_local is None:
        next_local = booted_local
    if next_removals is None:
        next_removals = booted_removals
    def raw(layers, local, removals, base=None, replacement_values=None):
        return dependencies._deployment_info({
            'requested-packages': list(layers),
            'packages': list(layers),
            'requested-local-packages': list(local),
            'requested-base-removals': list(removals),
            'base-removals': list(base if base is not None else removals),
            'base-local-replacements': list(replacement_values or []),
        })
    return {'available': available, 'staged': staged,
            'booted': raw(booted, booted_local, booted_removals, base_removals, replacements),
            'next': raw(next_layers, next_local, next_removals, None,
                        next_replacements if next_replacements is not None else replacements)}


class HostDependencyTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path,'home',return_value=self.home))

    def test_rpm_ostree_deployments_compare_booted_and_staged_inventories(self):
        staged = {
            'booted': False, 'staged': True, 'osname': 'bazzite',
            'requested-packages': ['playerctl', 'lego', 'unrelated-package'],
            'packages': ['playerctl', 'lego', 'unrelated-package'],
            'requested-local-packages': ['Sunshine-2026.914.233613-1.fc45.x86_64'],
            'requested-base-removals': ['bluez'],
            'base-local-replacements': [],
        }
        booted = {
            'booted': True, 'osname': 'bazzite',
            'requested-packages': ['xclip', 'playerctl'],
            'packages': ['xclip', 'playerctl'],
            'requested-local-packages': ['Sunshine-2026.914.233613-1.fc45.x86_64'],
            'requested-base-removals': [], 'base-removals': [],
            'base-local-replacements': [],
        }
        result = subprocess.CompletedProcess(['rpm-ostree'], 0,
                                             stdout=json.dumps({'deployments': [staged, booted]}))
        with patch.object(dependencies.subprocess, 'run', return_value=result):
            state = dependencies.rpm_ostree_state()
        self.assertTrue(state['available'])
        self.assertTrue(state['staged'])
        self.assertIn('xclip', state['booted']['layers'])
        self.assertIn('Sunshine', state['booted']['local'])
        self.assertIn('lego', state['next']['layers'])
        self.assertIn('unrelated-package', state['next']['layers'])
        self.assertIn('Sunshine', state['next']['local'])
        self.assertIn('bluez', state['next']['removals'])
        self.assertEqual(dependencies.package_deployment_state(
            'lego', available=False, snapshot=state), 'pending-install')
        self.assertEqual(dependencies.package_deployment_state(
            'bluez', available=True, snapshot=state), 'pending-removal')
        self.assertEqual(dependencies.package_deployment_state(
            'playerctl', available=True, snapshot=state), 'installed')
        self.assertEqual(dependencies._local_rpm_name(
            'digest:Sunshine-2026.914.233613-1.fc45.x86_64.rpm'), 'Sunshine')

    def test_only_new_layer_requests_become_owned(self):
        run = Mock()
        before = snapshot(booted=['ydotool'], next_layers=['ydotool'])
        after = snapshot(booted=['ydotool'], next_layers=['lego', 'wl-clipboard', 'ydotool'],
                         staged=True)
        with (patch.object(dependencies,'rpm_ostree_state',side_effect=[before,after]),
              patch.object(dependencies,'rpm_present',side_effect=lambda name:name=='wl-clipboard')):
            result = dependencies.stage(self.home,['lego','wl-clipboard','ydotool'],run)
        self.assertEqual(dependencies.read(self.home)['packages'],['lego'])
        self.assertEqual(dependencies.read(self.home)['preexisting'],['wl-clipboard'])
        self.assertEqual(result['staged'],['lego'])
        self.assertTrue(result['rebootRequired'])
        self.assertEqual(dependencies.ledger_path(self.home).stat().st_mode & 0o777,0o600)
        run.assert_called_once_with(['sudo','rpm-ostree','install','--idempotent','lego'])

    def test_fresh_install_stages_missing_packages_and_records_ownership(self):
        run = Mock()
        before = snapshot()
        after = snapshot(booted=[], next_layers=['lego','playerctl'], staged=True)
        with (patch.object(dependencies,'rpm_ostree_state',side_effect=[before,after]),
              patch.object(dependencies,'rpm_present',return_value=False)):
            result = dependencies.stage(self.home,['lego','playerctl'],run)
        self.assertEqual(dependencies.read(self.home)['packages'],['lego','playerctl'])
        run.assert_called_once_with(['sudo','rpm-ostree','install','--idempotent','lego','playerctl'])
        self.assertEqual(result['pendingInstall'],[])
        self.assertTrue(result['rebootRequired'])

    def test_managed_sunshine_layer_is_shared_and_reused(self):
        run = Mock()
        before = snapshot()
        after = snapshot(next_layers=['xclip'], next_local=['Sunshine'], staged=True)
        installed = snapshot(booted=['xclip'], booted_local=['Sunshine'],
                             next_layers=['xclip'], next_local=['Sunshine'])
        with (patch.object(dependencies,'rpm_ostree_state',
                           side_effect=[before,after,installed]),
              patch.object(dependencies,'rpm_present',return_value=False),
              patch.object(dependencies,'verified_sunshine',
                           return_value=nullcontext('/verified/Sunshine.rpm')) as rpm):
            dependencies.stage(self.home,['Sunshine','xclip'],run)
            dependencies.stage(self.home,['Sunshine'],run)
        rpm.assert_called_once()
        run.assert_called_once_with(['sudo','rpm-ostree','install','--idempotent','xclip','/verified/Sunshine.rpm'])
        self.assertEqual(dependencies.read(self.home)['packages'],['Sunshine','xclip'])

    def test_complete_cleanup_followed_by_reboot_reports_missing_dependencies(self):
        after_reboot = snapshot(booted=[], next_layers=[], next_local=[])
        probes = {'playerctl': False, 'pactl': False, 'ydotool': False,
                  'wl-copy': True, 'wl-paste': True, 'xclip': True,
                  'lego': False, 'openssl': True, 'qrencode': True, 'ip': True}
        entries = dependencies.evaluate_dependencies(
            {'clipboard': True, 'audio': True, 'bcm-remote': True},
            {'clipboard': True, 'system-audio': True, 'bcm-remote': True},
            probes=probes, deployment=after_reboot)
        by_id = {entry['id']: entry for entry in entries}
        self.assertEqual((by_id['playerctl']['status'], by_id['playerctl']['requirement']),
                         ('missing', 'required'))
        self.assertEqual((by_id['pactl']['status'], by_id['pactl']['requirement']),
                         ('missing', 'required'))
        self.assertEqual((by_id['lego']['status'], by_id['lego']['requirement']),
                         ('not-required', 'optional'))
        self.assertEqual(by_id['xclip']['requirement'], 'required')

    def test_complete_cleanup_immediate_reinstall_repairs_next_deployment_safely(self):
        dependencies.record_reboot_state(self.home, pending_removal=['Sunshine','playerctl'],
                                         reason='Dependency removal')
        run = Mock()
        before = snapshot(
            booted=['xclip', 'playerctl'],
            booted_local=['Sunshine-2026.914.233613-1.fc45.x86_64'],
            next_layers=['unrelated-staged-package'],
            next_local=[],
            next_removals=['bluez'],
            staged=True)
        after = snapshot(
            booted=['xclip', 'playerctl'],
            booted_local=['Sunshine-2026.914.233613-1.fc45.x86_64'],
            next_layers=['unrelated-staged-package', 'playerctl'],
            next_local=['Sunshine-2026.914.233613-1.fc45.x86_64'],
            next_removals=[],
            staged=True)
        entries = dependencies.evaluate_dependencies(
            {'audio': True, 'remote-streaming': True, 'controller-input': True},
            {'system-audio': True, 'remote-streaming': True, 'controller-input': True},
            probes={'playerctl': True, 'xprop': True, 'pgrep': True, 'ip': True,
                    'systemctl': True, 'systemd-run': True, 'loginctl': True,
                    'streaming-bridge': True, 'sunshine': True, 'bluez': True},
            deployment=before)
        by_id = {entry['id']: entry for entry in entries}
        self.assertEqual(by_id['playerctl']['status'], 'pending-removal')
        self.assertEqual(by_id['sunshine']['status'], 'pending-removal')
        self.assertEqual(by_id['bluez']['status'], 'pending-removal')
        self.assertTrue(by_id['playerctl']['rebootRequired'])
        with (patch.object(dependencies,'rpm_ostree_state',side_effect=[before,after]),
              patch.object(dependencies,'rpm_present',side_effect=lambda name:name=='bluez'),
              patch.object(dependencies,'verified_sunshine',
                           return_value=nullcontext('/verified/Sunshine.rpm')) as rpm):
            result = dependencies.stage(self.home,['bluez','playerctl','Sunshine'],run)
        rpm.assert_called_once()
        calls = [call.args[0] for call in run.call_args_list]
        self.assertIn(['sudo','rpm-ostree','override','reset','bluez'], calls)
        self.assertIn(['sudo','rpm-ostree','install','--idempotent','playerctl',
                       '/verified/Sunshine.rpm'], calls)
        self.assertFalse(any('unrelated-staged-package' in ' '.join(map(str, command))
                             for command in calls))
        self.assertFalse(any('cleanup' in command or
                             any('reset' == part for part in command)
                             and command[2:4] != ['override','reset']
                             for command in calls))
        owned = dependencies.read(self.home)['packages']
        self.assertEqual(owned,['Sunshine','playerctl'])
        self.assertEqual(result['repaired'],['Sunshine','bluez','playerctl'])
        self.assertFalse(any('unrelated-staged-package' in package for package in owned))

    def test_pending_install_dependencies_are_not_reinstalled(self):
        run = Mock()
        before = snapshot(booted=[], next_layers=['lego','playerctl'],
                          next_local=['Sunshine'], staged=True)
        with (patch.object(dependencies,'rpm_ostree_state',return_value=before),
              patch.object(dependencies,'rpm_present',return_value=False)):
            result = dependencies.stage(self.home,['lego','playerctl','Sunshine'],run)
        run.assert_not_called()
        self.assertEqual(result['pendingInstall'],['Sunshine','lego','playerctl'])
        self.assertTrue(result['rebootRequired'])
        self.assertEqual(dependencies.read(self.home)['packages'],[])
        with patch.object(dependencies, 'lego_required', return_value=True):
            entries = dependencies.evaluate_dependencies(
                {'audio': True, 'bcm-remote': True, 'remote-streaming': True},
                {'system-audio': True, 'bcm-remote': True, 'remote-streaming': True},
                probes={'lego': False, 'playerctl': False, 'xprop': True, 'pgrep': True, 'ip': True,
                        'systemctl': True, 'systemd-run': True, 'loginctl': True,
                        'streaming-bridge': True, 'sunshine': False,
                        'openssl': True, 'qrencode': True},
                deployment=before)
        by_id = {entry['id']: entry for entry in entries}
        self.assertEqual(by_id['playerctl']['status'], 'pending-install')
        self.assertEqual(by_id['lego']['status'], 'pending-install')
        self.assertEqual(by_id['sunshine']['status'], 'pending-install')

    def test_base_package_pending_removal_uses_override_reset(self):
        run = Mock()
        before = snapshot(booted=[], next_layers=[], next_removals=['bluez'], staged=True)
        after = snapshot(booted=[], next_layers=['unrelated-package'], next_removals=[],
                         staged=True)
        with (patch.object(dependencies,'rpm_ostree_state',side_effect=[before,after]),
              patch.object(dependencies,'rpm_present',return_value=True)):
            result = dependencies.stage(self.home,['bluez'],run)
        run.assert_called_once_with(['sudo','rpm-ostree','override','reset','bluez'])
        self.assertEqual(result['repaired'],['bluez'])
        self.assertEqual(dependencies.read(self.home)['packages'],[])

    def test_replacements_mark_replaced_base_packages_pending_removal(self):
        state = snapshot(booted=[], next_layers=[], next_local=[],
                         next_replacements=[{'from':'playerctl','to':'playerctl-local'}])
        self.assertEqual(dependencies.package_deployment_state(
            'playerctl', available=True, snapshot=state), 'pending-removal')
        self.assertEqual(dependencies.package_deployment_state(
            'playerctl-local', available=False, snapshot=state), 'pending-install')

    def test_existing_local_https_requires_lego_when_configured(self):
        with patch.dict(sys.modules, {'remote_access': SimpleNamespace(
                connection=lambda kind: {'acmeProvider':'duckdns'} if kind=='https' else {})}):
            self.assertTrue(dependencies.automatic_https_configured())
            self.assertTrue(dependencies.lego_required())
        with patch.dict(sys.modules, {'remote_access': SimpleNamespace(
                connection=lambda kind: {'enabled':True} if kind=='https' else {})}):
            self.assertFalse(dependencies.lego_required())
        state = snapshot(available=False)
        with patch.object(dependencies,'automatic_https_configured',return_value=True):
            entries = dependencies.evaluate_dependencies(
                {'bcm-remote': True}, {'bcm-remote': True},
                probes={'openssl':True,'qrencode':True,'ip':True,'lego':False},
                deployment=state)
            lego = next(entry for entry in entries if entry['id']=='lego')
            self.assertEqual((lego['status'],lego['requirement']),('missing','required'))
            pending_state = snapshot(next_layers=['lego'], staged=True)
            entries = dependencies.evaluate_dependencies(
                {'bcm-remote': True}, {'bcm-remote': True},
                probes={'openssl':True,'qrencode':True,'ip':True,'lego':False},
                deployment=pending_state)
            lego = next(entry for entry in entries if entry['id']=='lego')
            self.assertEqual((lego['status'],lego['requirement']),('pending-install','required'))

    def test_xclip_required_for_game_mode_even_with_wayland_clipboard(self):
        base_probes = {'ydotool':True,'ydotoold':True,'wl-copy':True,'wl-paste':True,
                       'xclip':True,'sg':True}
        entries = dependencies.evaluate_dependencies(
            {'clipboard':True}, {'clipboard':True}, probes=base_probes,
            deployment=snapshot(available=False))
        xclip = next(entry for entry in entries if entry['id']=='xclip')
        self.assertEqual((xclip['status'],xclip['requirement'],xclip['required']),
                         ('installed','required',True))
        absent = dependencies.evaluate_dependencies(
            {'clipboard':True}, {'clipboard':True},
            probes={**base_probes,'xclip':False}, deployment=snapshot(available=False))
        xclip = next(entry for entry in absent if entry['id']=='xclip')
        self.assertEqual((xclip['status'],xclip['requirement']),
                         ('missing','required'))
        no_wayland = dependencies.evaluate_dependencies(
            {'clipboard':True}, {'clipboard':True},
            probes={**base_probes,'wl-copy':False,'xclip':False},
            deployment=snapshot(available=False))
        xclip = next(entry for entry in no_wayland if entry['id']=='xclip')
        self.assertEqual((xclip['status'],xclip['requirement'],xclip['required']),
                         ('missing','required',True))
        with patch.dict(os.environ, {'XDG_SESSION_TYPE':'x11'}):
            x11 = dependencies.evaluate_dependencies(
                {'clipboard':True}, {'clipboard':True},
                probes={**base_probes,'xclip':False}, deployment=snapshot(available=False))
        xclip = next(entry for entry in x11 if entry['id']=='xclip')
        self.assertEqual((xclip['status'],xclip['requirement']),
                         ('missing','required'))

    def test_only_the_exact_local_sunshine_release_is_a_cleanup_candidate(self):
        release = 'Sunshine-1-1.fc45.x86_64'
        deployment = {'booted':True,'osname':'bazzite','requested-packages':['Sunshine','lego']}
        with (patch.object(dependencies,'sunshine_rpm',return_value=(release,'checksum')),
              patch.object(subprocess,'run') as command):
            for package in (release, 'digest:'+release, release+'-other'):
                deployment['requested-local-packages'] = [package]
                command.return_value.stdout = json.dumps({'deployments':[deployment]})
                self.assertEqual(dependencies.requested_layers(),
                                 {'lego','Sunshine'} if package.endswith(release) else {'lego'})
            self.assertEqual(dependencies.references(['remote-streaming'])['Sunshine'],['remote-streaming'])
            self.assertNotIn('Sunshine',dependencies.references(['clipboard']))

    def test_external_sunshine_and_failed_installs_are_never_claimed(self):
        run = Mock()
        empty = snapshot()
        with (patch.object(dependencies,'rpm_ostree_state',return_value=empty),
              patch.object(dependencies,'rpm_present',return_value=True),
              patch.object(dependencies,'verified_sunshine') as rpm):
            dependencies.stage(self.home,['Sunshine'],run)
            rpm.assert_not_called()
        run.assert_not_called()
        self.assertIn('Sunshine',dependencies.read(self.home)['preexisting'])
        self.assertNotIn('Sunshine',dependencies.read(self.home)['packages'])
        with (patch.object(dependencies,'rpm_ostree_state',return_value=empty),
              patch.object(dependencies,'rpm_present',return_value=False),
              patch.object(dependencies,'verified_sunshine',
                           return_value=nullcontext('/verified/Sunshine.rpm')),
              self.assertRaises(subprocess.CalledProcessError)):
            dependencies.stage(self.home,['Sunshine'],
                               Mock(side_effect=subprocess.CalledProcessError(1,'rpm-ostree')))
        self.assertNotIn('Sunshine',dependencies.read(self.home)['packages'])

    def test_reference_model_counts_shared_input_tools_once_per_module(self):
        self.assertEqual(dependencies.references(['clipboard','remote-input'])['ydotool'],
                         ['clipboard','remote-input'])
        self.assertEqual(dependencies.references(['clipboard'])['ydotool'], ['clipboard'])
        self.assertNotIn('ydotool',dependencies.references(['decky']))
        self.assertEqual(dependencies.references(['remote-streaming','steam'])['xprop'],
                         ['clipboard','remote-streaming','steam'])

    def test_central_inventory_covers_sunshine_and_recent_features(self):
        specs = {spec['id']: spec for spec in dependencies.DEPENDENCIES}
        required = {
            'sunshine', 'streaming-bridge', 'flatpak', 'ydotool', 'ydotoold',
            'wl-copy', 'wl-paste', 'xclip', 'xprop', 'bluez', 'bluetoothctl',
            'busctl', 'udevadm', 'btmgmt', 'ethtool', 'nmcli', 'pactl',
            'parec', 'libopus', 'playerctl', 'wpctl', 'kscreen-doctor', 'sshd',
            'lego', 'tailscale', 'openssl', 'qrencode', 'python3', 'systemctl',
            'systemd-run', 'steamos-session', 'power-supply-sysfs',
        }
        self.assertTrue(required <= set(specs), sorted(required - set(specs)))
        self.assertIn('Power Timer', specs['systemd-run']['note'])
        self.assertIn('controller audio', specs['systemd-run']['note'])
        self.assertIn('controller audio', specs['pactl']['note'])
        self.assertIn('Bluetooth', specs['pactl']['note'])
        self.assertIn('headphone', specs['parec']['note'])
        self.assertIn('Opus', specs['libopus']['note'])
        self.assertIn('battery', specs['power-supply-sysfs']['note'])
        self.assertIn('configuration backup', specs['python3']['note'])
        self.assertIn('Wayland', specs['xclip']['note'])
        self.assertIn('clipboard', specs['xclip']['required_by'])
        self.assertEqual(dependencies.COMMANDS['clipboard']['ydotool'], 'ydotool')
        self.assertEqual(dependencies.COMMANDS['remote-streaming'], {'xprop':'xprop'})

    def test_installed_missing_required_and_optional_classification(self):
        state = snapshot(available=False)
        entries = dependencies.evaluate_dependencies(
            {'clipboard': True, 'audio': True},
            {'clipboard': True, 'system-audio': True},
            probes={'ydotool': False, 'wl-copy': True, 'pactl': False, 'playerctl': True},
            deployment=state)
        by_id = {entry['id']: entry for entry in entries}
        self.assertEqual((by_id['ydotool']['status'], by_id['ydotool']['requirement']),
                         ('missing', 'required'))
        self.assertEqual((by_id['wl-copy']['status'], by_id['wl-copy']['requirement']),
                         ('installed', 'required'))
        self.assertEqual((by_id['pactl']['status'], by_id['pactl']['requirement']),
                         ('missing', 'required'))
        self.assertEqual((by_id['playerctl']['status'], by_id['playerctl']['requirement']),
                         ('installed', 'required'))
        report = dependencies.dependency_report(
            {'clipboard': True, 'audio': True},
            {'clipboard': True, 'system-audio': True},
            probes={'ydotool': False, 'wl-copy': True, 'pactl': False, 'playerctl': True},
            deployment=state)
        missing = {entry['id'] for entry in report['missingRequired']}
        self.assertIn('ydotool', missing)
        self.assertIn('pactl', missing)
        self.assertNotIn('wl-copy', missing)
        self.assertGreaterEqual(report['summary']['missingRequired'], 2)

    def test_disabled_features_never_report_their_dependencies_missing(self):
        state = snapshot(available=False)
        probes={'ydotool': True, 'pactl': False, 'parec': False, 'libopus': False,
                'playerctl': False, 'ethtool': False, 'lego': False, 'bluez': False}
        entries = dependencies.evaluate_dependencies(
            {'clipboard': True},
            {'clipboard': True, 'system-audio': False, 'bcm-remote': False,
             'controller-input': False},
            probes=probes, deployment=state)
        by_id = {entry['id']: entry for entry in entries}
        for identifier in ('pactl', 'parec', 'libopus', 'playerctl', 'ethtool', 'lego', 'bluez'):
            with self.subTest(identifier=identifier):
                self.assertEqual(by_id[identifier]['requirement'], 'optional')
                self.assertEqual(by_id[identifier]['status'], 'not-required')
                self.assertFalse(by_id[identifier]['required'])
        report = dependencies.dependency_report(
            {'clipboard': True},
            {'clipboard': True, 'system-audio': False, 'bcm-remote': False,
             'controller-input': False},
            probes=probes, deployment=state)
        missing = {entry['id'] for entry in report['missingRequired']}
        self.assertFalse(missing & {'pactl', 'playerctl', 'ethtool', 'lego', 'bluez'})
        statuses = {entry['id']: entry['status'] for entry in report['entries']}
        for identifier in ('pactl', 'playerctl', 'ethtool', 'lego', 'bluez'):
            self.assertEqual(statuses[identifier], 'not-required')

    def test_optional_dependency_can_be_missing_without_becoming_required(self):
        state = snapshot(available=False)
        probes = {spec['id']: True for spec in dependencies.DEPENDENCIES if spec['always_required']}
        probes.update({'openssl': True, 'qrencode': True, 'ip': True, 'ethtool': False,
                       'lego': False, 'tailscale': True})
        self.enterContext(patch.object(dependencies,'lego_required',return_value=False))
        self.enterContext(patch.object(dependencies,'tailscale_configured',return_value=False))
        entries = dependencies.evaluate_dependencies(
            {'bcm-remote': True},
            {'bcm-remote': True},
            probes=probes,
            deployment=state)
        by_id = {entry['id']: entry for entry in entries}
        self.assertEqual((by_id['ethtool']['status'], by_id['ethtool']['requirement']),
                         ('missing', 'optional'))
        self.assertEqual((by_id['lego']['status'], by_id['lego']['requirement']),
                         ('not-required', 'optional'))
        self.assertEqual((by_id['tailscale']['status'], by_id['tailscale']['requirement']),
                         ('optional-available', 'optional'))
        report = dependencies.dependency_report(
            {'bcm-remote': True}, {'bcm-remote': True},
            probes=probes,
            deployment=state)
        self.assertEqual(report['missingRequired'], [])
        optional_missing = {entry['id'] for entry in report['entries']
                            if entry['status'] == 'missing' and entry['requirement'] == 'optional'}
        self.assertIn('ethtool', optional_missing)
        self.assertNotIn('lego', optional_missing)

    def test_sunshine_probe_uses_shared_streaming_provider_detection(self):
        import streaming_provider
        absent = snapshot(available=False)
        for provider, detail in (
                (('flatpak', '--user', []), 'Flatpak Sunshine detected (user).'),
                (('native', '/usr/bin/sunshine', ['sunshine.service']), 'Native or external Sunshine installation detected.')):
            with self.subTest(provider=provider), \
                    patch.object(streaming_provider, 'provider', return_value=provider), \
                    patch.object(streaming_provider, 'settings', return_value={}):
                entries = dependencies.evaluate_dependencies(
                    {'remote-streaming': True, 'bcm-remote': True},
                    {'remote-streaming': True},
                    probes={'xprop': True, 'streaming-bridge': True, 'openssl': True,
                            'qrencode': True, 'ip': True},
                    cache={}, deployment=absent)
                sunshine = next(entry for entry in entries if entry['id'] == 'sunshine')
                self.assertEqual((sunshine['status'], sunshine['requirement']),
                                 ('installed', 'required'))
                self.assertEqual(sunshine['detail'], detail)
                self.assertIn('remote-streaming', sunshine['features'])
        with patch.object(streaming_provider, 'provider', return_value=(None, '', [])), \
                patch.object(streaming_provider, 'settings', return_value={}), \
                patch.object(dependencies, 'PORTABLE', self.home/'missing-portable'), \
                patch.object(streaming_provider, 'NATIVE', self.home/'missing-sunshine'), \
                patch.object(dependencies, 'sunshine_rpm', return_value=None):
            entries = dependencies.evaluate_dependencies(
                {'remote-streaming': True, 'bcm-remote': True},
                {'remote-streaming': True},
                probes={'xprop': True, 'streaming-bridge': True, 'openssl': True,
                        'qrencode': True, 'ip': True}, cache={}, deployment=absent)
            sunshine = next(entry for entry in entries if entry['id'] == 'sunshine')
            self.assertEqual((sunshine['status'], sunshine['requirement']),
                             ('missing', 'required'))
            self.assertIn('No Sunshine installation detected.', sunshine['detail'])

    def test_report_summary_marks_pending_states_and_reboot(self):
        state = snapshot(booted=['playerctl'], next_layers=[], next_removals=['bluez'],
                         staged=True)
        entries = dependencies.evaluate_dependencies(
            {'audio': True, 'controller-input': True},
            {'system-audio': True, 'controller-input': True},
            probes={'playerctl': True, 'pactl': False, 'bluez': True, 'busctl': True,
                    'udevadm': True},
            deployment=state)
        by_id = {entry['id']: entry for entry in entries}
        self.assertEqual(by_id['playerctl']['status'], 'pending-removal')
        self.assertEqual(by_id['pactl']['status'], 'missing')
        self.assertEqual(by_id['bluez']['status'], 'pending-removal')
        report = dependencies.dependency_report(
            {'audio': True, 'controller-input': True},
            {'system-audio': True, 'controller-input': True},
            probes={'playerctl': True, 'pactl': False, 'bluez': True, 'busctl': True,
                    'udevadm': True},
            deployment=state)
        self.assertTrue(report['summary']['rebootRequired'])
        self.assertTrue(report['summary']['repairRequired'])
        self.assertGreaterEqual(report['summary']['pendingRemovalRequired'], 2)
        self.assertTrue(report['blockingRequired'])
        self.assertEqual({entry['id'] for entry in report['pendingRemovalRequired']},
                         {'playerctl','bluez'})

    def test_uninstall_preserves_native_and_unconfirmed_layers(self):
        dependencies.write(self.home,{'packages':['lego','native-example'],'preexisting':['bluez']})
        run = Mock()
        with (patch.object(dependencies,'requested_layers',return_value={'lego','xclip','bluez'}),
              patch.object(dependencies,'rpm_present',side_effect=lambda name:name=='openssh-server')):
            shown = dependencies.plan(self.home)
            self.assertEqual(shown['known'],['lego'])
            self.assertEqual(shown['unknown'],['xclip'])
            self.assertEqual(shown['preserved'],['bluez','openssh-server'])
            dependencies.remove(self.home,shown,runner=run,tailscale_in_use=lambda: False)
        run.assert_called_once_with(['sudo','rpm-ostree','uninstall','lego'],check=True)

    def test_remove_owned_ssh_changes_only(self):
        dependencies.remember_ssh(self.home,started=True,zone='public',permanent=True)
        run = Mock(return_value=subprocess.CompletedProcess([],0,stdout=b'loaded\n'))
        with (patch.object(dependencies,'requested_layers',return_value=set()),
              patch.object(dependencies,'rpm_present',return_value=False)):
            shown = dependencies.plan(self.home)
            dependencies.remove(self.home,shown,runner=run,tailscale_in_use=lambda: False)
        commands = [args[0] for args,_ in run.call_args_list]
        self.assertIn(['sudo','firewall-cmd','--zone=public','--permanent','--remove-service=ssh'],commands)
        self.assertIn(['sudo','systemctl','stop','sshd.service'],commands)
        self.assertNotIn(['sudo','systemctl','disable','sshd.service'],commands)
        self.assertEqual(dependencies.read(self.home)['firewall'],[])

    def test_changed_installation_requires_a_new_preview(self):
        run = Mock()
        with (patch.object(dependencies,'requested_layers',side_effect=[set(),{'xclip'}]),
              patch.object(dependencies,'rpm_present',return_value=False)):
            shown = dependencies.plan(self.home)
            with self.assertRaisesRegex(ValueError,'changed'):
                dependencies.remove(self.home,shown,runner=run,tailscale_in_use=lambda: False)
        run.assert_not_called()

    def test_shared_ydotool_survives_legacy_activation_record(self):
        dependencies.write(self.home,{'packages':['ydotool'],
                                      'services':{'ydotool.service':{'started':True}}})
        run = Mock()
        with (patch.object(dependencies,'requested_layers',return_value={'ydotool'}),
              patch.object(dependencies,'rpm_present',return_value=False)):
            shown = dependencies.plan(self.home)
            self.assertEqual(shown['known'],[])
            self.assertEqual(shown['preserved'],['ydotool'])
            self.assertEqual(shown['services'],{})
            dependencies.remove(self.home,shown,runner=run,tailscale_in_use=lambda: False)
        run.assert_not_called()

    def test_shared_tailscale_survives_external_cleanup(self):
        dependencies.write(self.home,{'packages':['tailscale']})
        dependencies.remember_service(self.home,'tailscaled.service',enabled=True,started=True)
        run = Mock()
        with (patch.object(dependencies,'requested_layers',return_value={'tailscale'}),
              patch.object(dependencies,'rpm_present',return_value=False)):
            dependencies.remove(self.home,dependencies.plan(self.home),runner=run,tailscale_in_use=lambda: True)
        run.assert_not_called()
        self.assertIn('tailscale',dependencies.read(self.home)['packages'])

    def test_tailscale_required_only_for_configured_listener(self):
        for configured in (True, False):
            with patch.object(dependencies,'tailscale_configured',return_value=configured):
                self.assertEqual('tailscale' in dependencies.packages_for_modules(['bcm-remote']),configured)
                missing = dependencies.missing_by_feature(['bcm-remote'],probes={'tailscale':False},
                                                          deployment={'available':False})
                self.assertEqual('tailscale' in missing['bcm-remote'],configured)
                self.assertEqual('tailscale' in dependencies.references(['bcm-remote']),configured)

    def test_component_package_resolution_includes_optional_and_fallback_capabilities(self):
        import streaming_provider
        with patch.object(streaming_provider,'provider',return_value=(None,'',[])), \
             patch.object(dependencies,'tailscale_configured',return_value=False), \
             patch.object(dependencies,'lego_required',return_value=False), \
             patch.object(dependencies,'sunshine_rpm',return_value=('Sunshine-1.fc45.x86_64','sha')):
            clipboard = dependencies.packages_for_modules(['clipboard'])
            self.assertTrue({'xclip','wl-clipboard','ydotool','xprop'}.issubset(clipboard))
            self.assertTrue({'xclip','wl-clipboard','playerctl'}.issubset(
                dependencies.packages_for_modules(['clipboard','audio','displays','session',
                                                   'steam','power','system','display-manager'])))
            remote = dependencies.packages_for_modules(['bcm-remote','remote-streaming','remote-input'])
            self.assertFalse({'lego','tailscale','flatpak'} & remote)
            self.assertTrue({'Sunshine','ethtool','qrencode-libs',
                             'openssl','iproute'}.issubset(remote))
            controllers = dependencies.packages_for_modules(['controller-runtime'])
            self.assertTrue({'bluez','opus','pulseaudio-utils'}.issubset(controllers))

    def test_fresh_install_staged_dependencies_never_report_missing(self):
        packages = ['xclip','wl-clipboard','playerctl','lego','lego','qrencode-libs','bluez']
        state = snapshot(booted=[], next_layers=sorted(set(packages)),
                         next_local=['Sunshine'], staged=True)
        probes = {name: False for name in (
            'xclip','wl-copy','wl-paste','playerctl','lego','qrencode','bluez',
            'pactl','openssl','ip','xprop','pgrep','systemctl','systemd-run','loginctl',
            'sunshine','streaming-bridge')}
        entries = dependencies.evaluate_dependencies(
            {'clipboard':True,'audio':True,'bcm-remote':True,'remote-streaming':True,
             'remote-input':True,'controller-input':True},
            {'clipboard':True,'system-audio':True,'bcm-remote':True,
             'remote-streaming':True,'remote-input':True,'controller-input':True},
            probes=probes, deployment=state)
        by_id = {entry['id']: entry for entry in entries}
        for identifier in ('xclip','wl-copy','playerctl','lego','sunshine','qrencode'):
            with self.subTest(identifier=identifier):
                self.assertEqual(by_id[identifier]['status'],'pending-install')
                self.assertEqual(by_id[identifier]['state'],'pending-install')
                self.assertEqual(by_id[identifier]['stateLabel'],
                                 'Pending installation — reboot required')

    def test_layer_recorded_before_override_failure(self):
        before = snapshot(next_removals=['bluez'],staged=True)
        run = Mock(side_effect=[None,RuntimeError('reset failed')])
        with (patch.object(dependencies,'rpm_ostree_state',return_value=before),
              patch.object(dependencies,'rpm_present',side_effect=lambda name:name=='bluez'),
              self.assertRaises(RuntimeError)):
            dependencies.stage(self.home,['bluez','qrencode-libs'],run)
        self.assertEqual(dependencies.read(self.home)['packages'],['qrencode-libs'])

    def test_batched_reconciliation_repairs_layers_and_base_removals_in_two_transactions(self):
        run = Mock()
        before = snapshot(
            booted=['xclip','playerctl','lego'],
            booted_local=['Sunshine-2026.914.233613-1.fc45.x86_64'],
            next_layers=['unrelated-staged-package'],
            next_local=[], next_removals=['bluez','tailscale'], staged=True)
        after = snapshot(
            booted=['xclip','playerctl','lego'],
            booted_local=['Sunshine-2026.914.233613-1.fc45.x86_64'],
            next_layers=['unrelated-staged-package','lego','playerctl','xclip','qrencode-libs'],
            next_local=['Sunshine-2026.914.233613-1.fc45.x86_64'],
            next_removals=[], staged=True)
        with (patch.object(dependencies,'rpm_ostree_state',side_effect=[before,after]),
              patch.object(dependencies,'rpm_present',
                           side_effect=lambda name:name in ('bluez','tailscale')),
              patch.object(dependencies,'verified_sunshine',
                           return_value=nullcontext('/verified/Sunshine.rpm'))):
            dependencies.stage(
                self.home,['bluez','tailscale','xclip','playerctl','lego',
                           'Sunshine','qrencode-libs'],
                run, components=('bcm-remote',))
        calls = [call.args[0] for call in run.call_args_list]
        self.assertEqual(len(calls),2)
        self.assertIn(['sudo','rpm-ostree','install','--idempotent',
                       'lego','playerctl','qrencode-libs','xclip','/verified/Sunshine.rpm'],calls)
        self.assertIn(['sudo','rpm-ostree','override','reset','bluez','tailscale'],calls)
        self.assertTrue(all('unrelated-staged-package' not in ' '.join(call) for call in calls))
        saved = dependencies.read_reboot_state(self.home)
        self.assertEqual(saved['components'],['bcm-remote'])
        self.assertIn('qrencode-libs',saved['pendingInstall'])
        self.assertFalse(any(item == 'bluez' for item in saved['pendingInstall']))

    def test_cleanup_preview_preserves_unknown_and_preexisting_layers(self):
        owned=['Sunshine','playerctl','xclip']
        external=['ydotool','tailscale','openssh-server']
        dependencies.write(self.home,{'packages':owned,'preexisting':external})
        with patch.object(dependencies,'requested_layers',return_value=set(owned+external+['lego'])), \
                patch.object(dependencies,'rpm_present',return_value=False):
            plan=dependencies.plan(self.home)
            self.assertEqual(plan['known'],owned)
            self.assertEqual(plan['unknown'],['lego'])
            self.assertTrue(set(external)<=set(plan['preserved']))
            self.assertIn('reboot required',dependencies.description(plan))

    def test_remove_batches_owned_layers_and_keeps_ledger_when_uninstall_fails(self):
        dependencies.write(self.home,{'packages':['lego','xclip','playerctl'],
                                      'preexisting':['bluez']})
        with (patch.object(dependencies,'requested_layers',return_value={'lego','xclip','playerctl','bluez','external'}),
              patch.object(dependencies,'rpm_present',side_effect=lambda name:name in ('bluez','openssh-server'))):
            shown = dependencies.plan(self.home)
            self.assertEqual(shown['known'],['lego','playerctl','xclip'])
            failing = Mock(side_effect=subprocess.CalledProcessError(1,'rpm-ostree'))
            with self.assertRaises(ValueError):
                dependencies.remove(self.home,shown,runner=failing,tailscale_in_use=lambda: False)
        self.assertEqual(dependencies.read(self.home)['packages'],
                         ['lego','xclip','playerctl'])
        run = Mock()
        with (patch.object(dependencies,'requested_layers',return_value={'lego','xclip','playerctl','bluez','external'}),
              patch.object(dependencies,'rpm_present',side_effect=lambda name:name in ('bluez','openssh-server'))):
            shown = dependencies.plan(self.home)
            dependencies.remove(self.home,shown,runner=run,tailscale_in_use=lambda: False)
        run.assert_called_once_with(['sudo','rpm-ostree','uninstall',
                                     'lego','playerctl','xclip'],check=True)
        self.assertEqual(dependencies.read(self.home)['packages'],[])
        self.assertTrue(dependencies.live_reboot_status(
            self.home, snapshot=snapshot(booted=['lego'], next_layers=[], next_removals=[],
                                         staged=True))['required'])

    def test_repair_does_not_claim_an_external_layer(self):
        before = snapshot(booted=['playerctl'], next_layers=[], staged=True)
        after = snapshot(booted=['playerctl'])
        with patch.object(dependencies,'rpm_ostree_state',side_effect=[before,after]):
            result = dependencies.stage(self.home,['playerctl'],Mock())
        self.assertFalse(result['rebootRequired'])
        self.assertEqual(dependencies.read(self.home)['packages'],[])
        self.assertEqual(dependencies.read(self.home)['preexisting'],['playerctl'])

    def test_restore_already_removed_base_package_is_pending_once(self):
        before = snapshot(booted_removals=['playerctl'],next_removals=['playerctl'])
        after = snapshot(booted_removals=['playerctl'],next_removals=[],staged=True)
        run = Mock()
        with (patch.object(dependencies,'rpm_ostree_state',side_effect=[before,after,after]),
              patch.object(dependencies,'rpm_present',return_value=False)):
            self.assertTrue(dependencies.stage(self.home,['playerctl'],run)['rebootRequired'])
            self.assertEqual(dependencies.stage(self.home,['playerctl'],run)['pendingInstall'],['playerctl'])
        run.assert_called_once_with(['sudo','rpm-ostree','override','reset','playerctl'])
        self.assertEqual(dependencies.read(self.home)['packages'],[])
        self.assertEqual(dependencies.pending_package_changes(after)['pendingInstall'],['playerctl'])

    def test_applied_removal_is_not_a_permanent_restart_request(self):
        state = snapshot(next_removals=['playerctl'])
        state['booted']['removals'] = {'playerctl'}
        self.assertFalse(dependencies.live_reboot_status(self.home, snapshot=state)['required'])
        self.assertEqual(dependencies.package_deployment_state(
            'playerctl', available=False, snapshot=state), 'missing')
        dependencies.write_reboot_state(self.home, {'bootId':'previous','pendingInstall':['xclip']})
        self.assertFalse(dependencies.live_reboot_status(self.home, snapshot={'available':False})['required'])

    def test_live_reboot_status_detects_pending_and_clears_obsolete_saved_state(self):
        pending = snapshot(booted=['xclip'], next_layers=['lego'],
                           next_removals=['bluez'], staged=True)
        dependencies.write_reboot_state(self.home, {
            'bootId':'old','pendingInstall':['lego'],'pendingRemoval':['bluez'],
            'components':['bcm-remote']})
        status = dependencies.live_reboot_status(self.home, snapshot=pending)
        self.assertTrue(status['required'])
        self.assertEqual(status['pendingInstall'],['lego'])
        self.assertIn('bluez',status['pendingRemoval'])
        self.assertFalse(status['obsoleteState'])
        clean = snapshot(booted=['xclip','lego'], next_layers=['xclip','lego'],
                         next_removals=[], staged=False)
        status = dependencies.live_reboot_status(self.home, snapshot=clean)
        self.assertFalse(status['required'])
        self.assertTrue(status['obsoleteState'])

    def test_all_seven_dependency_states_have_exact_user_visible_labels(self):
        probes = {
            'python3':{'available':True,'state':'installed'},
            'bash':{'available':False,'state':'pending-install'},
            'systemctl':{'available':False,'state':'pending-removal'},
            'systemd-run':{'available':False,'state':'configuration-required'},
            'loginctl':{'available':False,'state':'disabled'},
            'sudo':{'available':False,'state':'missing'},
            'visudo':{'available':False,'state':'failed'},
        }
        entries = dependencies.evaluate_dependencies(
            {}, {}, probes=probes, deployment=snapshot(available=False))
        labels = {entry['stateLabel'] for entry in entries
                  if entry['id'] in probes}
        self.assertTrue({
            'Installed',
            'Pending installation — reboot required',
            'Pending removal — reboot required',
            'Configuration required',
            'Disabled',
            'Missing',
            'Failed',
        } <= labels)
