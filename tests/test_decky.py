"""Decky's mapping pages use the same preferences and mappings as the Manager."""
from contextlib import nullcontext
import runpy
import unittest
from unittest.mock import Mock, patch

from build_release import SRC_DIR


class DeckyMappingsTests(unittest.TestCase):
    def test_picker_returns_after_saving_selection(self):
        try:
            import gi
            gi.require_version('JavaScriptCore','6.0')
            from gi.repository import JavaScriptCore
        except (ImportError, ValueError):
            self.skipTest('JavaScriptCore is unavailable')
        js = (SRC_DIR/'decky/bazzitecompanionmanager/dist/index.js').read_text()
        picker = js[js.index('const chooseMapping ='):js.index('const add =')]
        context = JavaScriptCore.Context()
        result = context.evaluate("""
            let editorCache, activePicker, picker, selected=0, back=0, pickerRoute=false;
            const data={}, which='steam', dirty=true, drafts=new Map(), copy=x=>({...x}),
              setPicker=x=>picker=x, setSelected=x=>selected=x, setConfirmRemove=()=>{},
              setSearch=()=>{}, setPage=()=>{}, setError=()=>{}, PICKER_ROUTE='/picker',
              UI={Navigation:{Navigate:path=>pickerRoute=path===PICKER_ROUTE,
                NavigateBack:()=>{if(editorCache.selected===2&&!activePicker&&!picker)back++;}}};
        """ + picker + """
            openPicker('mapping'); picker=activePicker; chooseMapping(2);
            selected===2 && drafts.get(which).selected===2 && back===1
        """,-1)
        self.assertIsNone(context.get_exception())
        self.assertTrue(result.to_boolean())

    def test_initial_preference_and_manual_navigation_leave_mappings_untouched(self):
        bridge = runpy.run_path(str(SRC_DIR/'decky/bazzitecompanionmanager/bridge.py'))
        kinds = bridge['KINDS']
        manager = Mock()
        manager.core.controller_config_lock.side_effect = nullcontext
        manager.manager_controllers.preferred_controller.return_value = 'dualshock4'
        manager.manager_controllers.CONTROLLER_LABELS = dict(zip(kinds,kinds))
        manager.manager_controllers.controller_order.return_value = ['dualshock4','steam','xbox','dualsense']
        bindings = {kind:[{'name':kind,'action':'fixture'}] for kind in kinds}
        manager.manager_controllers.controller_bindings.side_effect = bindings.__getitem__
        manager.manager_controllers.get_controller.side_effect = lambda kind: {
            'actions':[], 'bindings':bindings[kind], 'buttons':[], 'installed':True,
            'reader':True, 'service':'active', 'syncControllers':False,
        }
        manager.core.CONTROLLER.minimum_hold_ms.return_value = 100
        manager.core.ALIASES.alias_listing.return_value = {}
        manager.manager_actions.selectable_actions.return_value = []
        manager.manager_reference.controller_reference_entries.side_effect = lambda kind,*args,**kwargs: bindings[kind]
        namespace = bridge['run'].__globals__
        with patch.dict(namespace,{'manager_module':lambda:manager}):
            editor = bridge['run']('get',{})
            reference = bridge['run']('reference',{})
            self.assertFalse(editor['syncControllers'])
            self.assertEqual(editor['which'],'dualshock4')
            self.assertEqual(reference['preferredController'],'dualshock4')
            self.assertEqual(reference['controllerOrder'][0],'dualshock4')
            self.assertEqual(reference['sections']['dualshock4']['entries'],bindings['dualshock4'])
            self.assertEqual(bridge['run']('get',{'which':'xbox'})['bindings'],bindings['xbox'])
            manager.manager_controllers.preferred_controller.return_value = 'dualsense'
            self.assertEqual(bridge['run']('get',{})['which'],'dualsense')
            self.assertEqual(bridge['run']('reference',{})['preferredController'],'dualsense')
            with self.assertRaisesRegex(ValueError,'Unsupported controller'):
                bridge['run']('get',{'which':'auto'})
        manager.manager_controllers.save_controller.assert_not_called()
        manager.manager_controllers.set_preferred_controller.assert_not_called()


class DeckyPackageTests(unittest.TestCase):
    def test_isolated_plugin_install_upgrade_and_removal(self):
        import os
        from pathlib import Path
        import subprocess
        import sys
        import tempfile
        from build_release import build_pyz, current_version

        if os.getuid()==0:
            self.skipTest('Requires a non-root desktop user')
        with tempfile.TemporaryDirectory() as root:
            home=Path(root)
            pyz=build_pyz(current_version(),home)
            env=dict(HOME=root,PATH='/usr/bin:/bin',XDG_RUNTIME_DIR=root,
                     XDG_CONFIG_HOME=root+'/.config',XDG_DATA_HOME=root+'/.local/share')
            subprocess.run([sys.executable,'-I','-B','-c',"""
import sys, shutil
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import release_manager
release_manager.extract_payload(Path(sys.argv[2]),Path.home()/'payload')
""",str(SRC_DIR),str(pyz)],env=env,check=True)
            subprocess.run([sys.executable,'-I','-B','-c',"""
import sys, shutil
from pathlib import Path
payload=Path.home()/'payload'
sys.path.insert(0,str(payload))
import decky_installer as d
import manager_components as inventory
import components
import release_manager
assert d.APP.is_relative_to(Path.home()) and d.PLUGINS.is_relative_to(Path.home())
d.restart_loader=lambda **kwargs: 'Isolated Loader'
(d.CONF/'controllers').mkdir(parents=True)
for name in ('steam.json','generic.json'):
    (d.CONF/'controllers'/name).write_text('preserve')
(d.CONF/'version').write_text(d.VERSION)
(d.APP/'backend').mkdir(parents=True)
(d.APP/'bin').mkdir()
for name in (*components.SHARED_BACKEND,'wake_on_controller.py','controller_bt_audio.py','wake_on_lan.py'):
    shutil.copyfile(payload/name,d.APP/'backend'/name)
for name in ('steam_hid.py','bcm-controller-gamepads.py'):
    shutil.copyfile(payload/'BCM-Components/BCM-Controller-Shortcuts/src'/name,d.APP/'bin'/name)
d.validate_package()
assert d.ready_backend()[0]
other=d.PLUGINS/'Unrelated'
other.mkdir(parents=True)
assert not inventory.decky_plugin_installed()
d.install(strict=True)
assert inventory.decky_plugin_installed()
(d.DEST/'dist/index.js').write_text('previous')
d.install(upgrade=True,strict=True)
assert 'steamAdapter' in (d.DEST/'dist/index.js').read_text()
assert 'save_mappings' in (d.DEST/'main.py').read_text()
d.remove_plugin(Path.home())
assert other.exists() and not inventory.decky_plugin_installed()
assert (d.CONF/'controllers/steam.json').read_text()=='preserve'
"""],env=env,cwd=home,check=True)
