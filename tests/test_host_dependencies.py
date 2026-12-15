from contextlib import nullcontext
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'sources'))
import host_dependencies as dependencies


class HostDependencyTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path,'home',return_value=self.home))

    def test_only_new_layer_requests_become_owned(self):
        run = Mock()
        with (patch.object(dependencies,'requested_layers',side_effect=[
                {'ydotool'},{'ydotool','lego','wl-clipboard'}]),
              patch.object(dependencies,'rpm_present',side_effect=lambda name:name=='wl-clipboard')):
            dependencies.stage(self.home,['lego','wl-clipboard','ydotool'],run)
        self.assertEqual(dependencies.read(self.home)['packages'],['lego'])
        self.assertEqual(dependencies.read(self.home)['preexisting'],['wl-clipboard'])
        self.assertEqual(dependencies.ledger_path(self.home).stat().st_mode & 0o777,0o600)
        run.assert_called_once_with(['sudo','rpm-ostree','install','lego'])

    def test_managed_sunshine_layer_is_shared_and_reused(self):
        run = Mock()
        with (patch.object(dependencies,'requested_layers',side_effect=[
                set(),{'Sunshine','xclip'},{'Sunshine','xclip'}]),
              patch.object(dependencies,'rpm_present',return_value=False),
              patch.object(dependencies,'verified_sunshine',return_value=nullcontext('/verified/Sunshine.rpm')) as rpm):
            dependencies.stage(self.home,['Sunshine','xclip'],run)
            dependencies.stage(self.home,['Sunshine'],run)
        rpm.assert_called_once()
        run.assert_called_once_with(['sudo','rpm-ostree','install','xclip','/verified/Sunshine.rpm'])
        self.assertEqual(dependencies.read(self.home)['packages'],['Sunshine','xclip'])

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
        with (patch.object(dependencies,'requested_layers',return_value=set()),
              patch.object(dependencies,'rpm_present',return_value=True),
              patch.object(dependencies,'verified_sunshine') as rpm):
            dependencies.stage(self.home,['Sunshine'],Mock())
            rpm.assert_not_called()
        self.assertIn('Sunshine',dependencies.read(self.home)['preexisting'])
        self.assertNotIn('Sunshine',dependencies.read(self.home)['packages'])
        with (patch.object(dependencies,'requested_layers',return_value=set()),
              patch.object(dependencies,'rpm_present',return_value=False),
              patch.object(dependencies,'verified_sunshine',return_value=nullcontext('/verified/Sunshine.rpm')),
              self.assertRaises(subprocess.CalledProcessError)):
            dependencies.stage(self.home,['Sunshine'],Mock(side_effect=subprocess.CalledProcessError(1,'rpm-ostree')))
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
        self.assertIn('sleep timer', specs['systemd-run']['note'])
        self.assertIn('controller audio', specs['systemd-run']['note'])
        self.assertIn('controller audio', specs['pactl']['note'])
        self.assertIn('Bluetooth', specs['pactl']['note'])
        self.assertIn('headphone', specs['parec']['note'])
        self.assertIn('Opus', specs['libopus']['note'])
        self.assertIn('battery', specs['power-supply-sysfs']['note'])
        self.assertIn('configuration backup', specs['python3']['note'])
        self.assertEqual(dependencies.COMMANDS['clipboard']['ydotool'], 'ydotool')
        self.assertEqual(dependencies.COMMANDS['remote-streaming'], {'xprop':'xprop'})

    def test_installed_missing_required_and_optional_classification(self):
        entries = dependencies.evaluate_dependencies(
            {'clipboard': True, 'audio': True},
            {'clipboard': True, 'system-audio': True},
            probes={'ydotool': False, 'wl-copy': True, 'pactl': False, 'playerctl': True})
        by_id = {entry['id']: entry for entry in entries}
        self.assertEqual((by_id['ydotool']['status'], by_id['ydotool']['requirement']),
                         ('missing', 'required'))
        self.assertEqual((by_id['wl-copy']['status'], by_id['wl-copy']['requirement']),
                         ('installed', 'required'))
        self.assertEqual((by_id['pactl']['status'], by_id['pactl']['requirement']),
                         ('missing', 'required'))
        report = dependencies.dependency_report(
            {'clipboard': True, 'audio': True},
            {'clipboard': True, 'system-audio': True},
            probes={'ydotool': False, 'wl-copy': True, 'pactl': False, 'playerctl': True})
        missing = {entry['id'] for entry in report['missingRequired']}
        self.assertIn('ydotool', missing)
        self.assertIn('pactl', missing)
        self.assertNotIn('wl-copy', missing)
        self.assertGreaterEqual(report['summary']['missingRequired'], 2)

    def test_disabled_features_never_report_their_dependencies_missing(self):
        entries = dependencies.evaluate_dependencies(
            {'clipboard': True},
            {'clipboard': True, 'system-audio': False, 'bcm-remote': False,
             'controller-input': False},
            probes={'ydotool': True, 'pactl': False, 'parec': False, 'libopus': False,
                    'playerctl': False, 'ethtool': False, 'lego': False, 'bluez': False})
        by_id = {entry['id']: entry for entry in entries}
        for identifier in ('pactl', 'parec', 'libopus', 'playerctl', 'ethtool', 'lego', 'bluez'):
            with self.subTest(identifier=identifier):
                self.assertEqual(by_id[identifier]['requirement'], 'optional')
                self.assertEqual(by_id[identifier]['status'], 'not-needed')
                self.assertFalse(by_id[identifier]['required'])
        report = dependencies.dependency_report(
            {'clipboard': True},
            {'clipboard': True, 'system-audio': False, 'bcm-remote': False,
             'controller-input': False},
            probes={'ydotool': True, 'pactl': False, 'parec': False, 'libopus': False,
                    'playerctl': False, 'ethtool': False, 'lego': False, 'bluez': False})
        missing = {entry['id'] for entry in report['missingRequired']}
        self.assertFalse(missing & {'pactl', 'playerctl', 'ethtool', 'lego', 'bluez'})
        statuses = {entry['id']: entry['status'] for entry in report['entries']}
        for identifier in ('pactl', 'playerctl', 'ethtool', 'lego', 'bluez'):
            self.assertEqual(statuses[identifier], 'not-needed')

    def test_optional_dependency_can_be_missing_without_becoming_required(self):
        entries = dependencies.evaluate_dependencies(
            {'bcm-remote': True},
            {'bcm-remote': True},
            probes={'openssl': True, 'qrencode': True, 'ip': True, 'ethtool': False,
                    'lego': False, 'tailscale': True})
        by_id = {entry['id']: entry for entry in entries}
        self.assertEqual((by_id['ethtool']['status'], by_id['ethtool']['requirement']),
                         ('missing', 'optional'))
        self.assertEqual((by_id['lego']['status'], by_id['lego']['requirement']),
                         ('missing', 'optional'))
        self.assertEqual((by_id['tailscale']['status'], by_id['tailscale']['requirement']),
                         ('installed', 'optional'))
        report = dependencies.dependency_report(
            {'bcm-remote': True}, {'bcm-remote': True},
            probes={'openssl': True, 'qrencode': True, 'ip': True, 'ethtool': False,
                    'lego': False, 'tailscale': True})
        self.assertEqual(report['missingRequired'], [])
        optional_missing = {entry['id'] for entry in report['entries']
                            if entry['status'] == 'missing' and entry['requirement'] == 'optional'}
        self.assertTrue({'ethtool', 'lego'} <= optional_missing)

    def test_sunshine_probe_uses_shared_remote_streaming_detection(self):
        import remote_streaming
        for provider, detail in (
                (('flatpak', '--user', []), 'Flatpak Sunshine detected (user).'),
                (('native', '/usr/bin/sunshine', ['sunshine.service']), 'Native or external Sunshine installation detected.')):
            with self.subTest(provider=provider), \
                    patch.object(remote_streaming, 'provider', return_value=provider), \
                    patch.object(remote_streaming, 'settings', return_value={}):
                entries = dependencies.evaluate_dependencies(
                    {'remote-streaming': True, 'bcm-remote': True},
                    {'remote-streaming': True},
                    probes={'xprop': True, 'streaming-bridge': True, 'openssl': True,
                            'qrencode': True, 'ip': True},
                    cache={})
                sunshine = next(entry for entry in entries if entry['id'] == 'sunshine')
                self.assertEqual((sunshine['status'], sunshine['requirement']),
                                 ('installed', 'required'))
                self.assertEqual(sunshine['detail'], detail)
                self.assertIn('remote-streaming', sunshine['features'])
        with patch.object(remote_streaming, 'provider', return_value=(None, '', [])), \
                patch.object(remote_streaming, 'settings', return_value={}), \
                patch.object(remote_streaming, 'PORTABLE', self.home/'missing-portable'), \
                patch.object(remote_streaming, 'NATIVE', self.home/'missing-sunshine'), \
                patch.object(dependencies, 'sunshine_rpm', return_value=None):
            entries = dependencies.evaluate_dependencies(
                {'remote-streaming': True, 'bcm-remote': True},
                {'remote-streaming': True},
                probes={'xprop': True, 'streaming-bridge': True, 'openssl': True,
                        'qrencode': True, 'ip': True}, cache={})
            sunshine = next(entry for entry in entries if entry['id'] == 'sunshine')
            self.assertEqual((sunshine['status'], sunshine['requirement']),
                             ('missing', 'required'))
            self.assertIn('No Sunshine installation detected.', sunshine['detail'])

    def test_uninstall_preserves_native_and_unconfirmed_layers(self):
        dependencies.write(self.home,{'packages':['lego','native-example'],'preexisting':['bluez']})
        run = Mock()
        with (patch.object(dependencies,'requested_layers',return_value={'lego','xclip','bluez'}),
              patch.object(dependencies,'rpm_present',side_effect=lambda name:name=='openssh-server')):
            shown = dependencies.plan(self.home)
            self.assertEqual(shown['known'],['lego'])
            self.assertEqual(shown['unknown'],['xclip'])
            self.assertEqual(shown['preserved'],['bluez','openssh-server'])
            dependencies.remove(self.home,shown,runner=run)
        run.assert_called_once_with(['sudo','rpm-ostree','uninstall','lego'],check=True)

    def test_remove_owned_ssh_changes_only(self):
        dependencies.remember_ssh(self.home,started=True,zone='public',permanent=True)
        run = Mock(return_value=subprocess.CompletedProcess([],0,stdout=b'loaded\n'))
        with (patch.object(dependencies,'requested_layers',return_value=set()),
              patch.object(dependencies,'rpm_present',return_value=False)):
            shown = dependencies.plan(self.home)
            dependencies.remove(self.home,shown,runner=run)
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
                dependencies.remove(self.home,shown,runner=run)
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
            dependencies.remove(self.home,shown,runner=run)
        run.assert_not_called()

    def test_shared_tailscale_survives_external_cleanup(self):
        dependencies.write(self.home,{'packages':['tailscale']})
        dependencies.remember_service(self.home,'tailscaled.service',enabled=True,started=True)
        run = Mock()
        with (patch.object(dependencies,'requested_layers',return_value={'tailscale'}),
              patch.object(dependencies,'rpm_present',return_value=False),
              patch.dict(sys.modules,{'remote_tailscale':SimpleNamespace(other_uses=lambda: True)})):
            dependencies.remove(self.home,dependencies.plan(self.home),runner=run)
        run.assert_not_called()
        self.assertIn('tailscale',dependencies.read(self.home)['packages'])
