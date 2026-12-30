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
