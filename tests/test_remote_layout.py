"""Regression coverage for temporary display configuration and recovery."""
from copy import deepcopy
from importlib import import_module
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import ANY, Mock, patch

def output(mode,position,priority,**values):
    return {'enabled':True,'mode':mode,'position':position,'scale':1,'rotation':'none',
            'priority':priority,'mirror':'','hdr':False,'wcg':False,'vrr':2,**values}


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global layout
        directory = str(Path(__file__).resolve().parents[1]/'sources')
        sys.path.append(directory)
        cls.addClassCleanup(sys.path.remove,directory)
        layout = import_module('remote_layout')

    def setUp(self):
        self.current = {
            'DP-1':output([3840,2160,60],[0,0],1),
            'DP-2':output([1920,1080,144],[1920,0],2),
            'HDMI-A-1':{**output([1920,1080,60],[0,0],3),'mirror':'DP-1'},
        }
        self.modes = {
            'DP-1':{'1':[3840,2160,60],'2':[2560,1440,60],'3':[1920,1080,60],'4':[1280,720,60]},
            'DP-2':{'5':[1920,1080,144]},
            'HDMI-A-1':{'6':[1920,1080,60]},
        }

    def streaming_fixture(self):
        with patch.object(sys,'path',[str(Path(layout.__file__).parent/'bcm-components'/'bcm-toolkit'/'bin'),*sys.path]):
            profiles = import_module('display_profiles')
        screen = output([1920,1080,60],[0,0],1,modeId='a',edid='example')
        key = layout.discovery.monitor_key('DP-1','example',None)
        profile = dict(name='Couch',outputs={'DP-1':dict(enabled=True,position='0,0',mode='1920x1080@60')},
                       identities={'DP-1':key},virtualPrimary=True,
                       anchor=dict(reference='DP-1',side='left',align='end',offset=0))
        virtual = output([1112,2160,120],[1920,0],2,scale=1.5,modeId='b')
        return profiles,profile,screen,virtual

    def test_legacy_mirror_without_vrr_policy_matches_current_profile(self):
        profiles,profile,base,virtual = self.streaming_fixture()
        follower = dict(base,priority=2,mirror='DP-1',vrr=None,edid='second')
        profile['identities']['HDMI'] = layout.discovery.monitor_key('HDMI','second',None)
        profile['outputs']['HDMI'] = dict(profile['outputs']['DP-1'],mirror='DP-1',vrr='automatic')
        def plan(p):
            profiles.validate_streaming({'a'*32:p})
            return layout.streaming_plan({'DP-1':base,'HDMI':follower},
                {'DP-1':{'a':base['mode']},'HDMI':{'a':base['mode']}},p,profiles.output_positions,'Virtual',virtual)
        current = deepcopy(profile)
        del current['outputs']['HDMI']['vrr']
        self.assertEqual(plan(profile),plan(current))
        self.assertEqual(profile['outputs']['HDMI']['vrr'],'automatic')
        self.assertIsNone(plan(profile)['HDMI']['vrr'])

    def test_streaming_profile_schema_and_separate_desktop_targets(self):
        profiles,p,_,_ = self.streaming_fixture()
        standard = {'Couch':{'outputs':{'DP-1':{'enabled':True}}}}
        doc = dict(version=1,profiles=standard,streamingProfiles={'a'*32:p})
        self.assertEqual(profiles.canonical_document(doc),doc)
        self.assertEqual(profiles.validate({'profiles':standard})['profiles'],standard)
        for invalid in [dict(p,virtualPrimary=False),dict(p,scale=1),
                        dict(p,anchor=dict(p['anchor'],reference='unknown')),
                        dict(p,outputs={'DP-1':{'enabled':True,'primary':True}}),
                        dict(p,outputs={'DP-1':{'enabled':True,'mode':'1'}})]:
            with self.assertRaises(ValueError):
                profiles.validate_streaming({'a'*32:invalid})
        with self.assertRaises(ValueError):
            profiles.validate_streaming({'a'*32:p,'b'*32:p})

    def test_streaming_anchor_rotation_identity_and_preflight(self):
        profiles,p,screen,v = self.streaming_fixture()
        before = {'DP-1':screen}
        modes = {'DP-1':{'a':screen['mode']}}
        def plan():
            return layout.streaming_plan(before,modes,p,profiles.output_positions,'Virtual-test',v)
        self.assertEqual(plan()['DP-1']['position'],[741,360])
        self.assertEqual(plan()['Virtual-test']['priority'],1)
        v['mode'] = [2160,1112,120]
        self.assertEqual(plan()['DP-1']['position'],[1440,0])
        self.assertEqual(plan()['Virtual-test']['position'],[0,339])
        v.update(logicalSize=[1440,742],logicalFor=[[2160,1112],1.5,'none'])
        self.assertEqual(plan()['Virtual-test']['position'],[0,338])
        self.assertEqual(screen['position'],[0,0])
        before['DP-2']=output([1920,1080,60],[1920,0],2)
        p['anchor']['side']='right'
        with self.assertRaisesRegex(ValueError,'overlap'):
            plan()
        p['anchor']['side']='top'
        self.assertEqual(plan()['DP-2']['position'],[1920,742])
        screen['edid']='replacement'
        controller=layout.Layout(profiles,lambda:'wayland')
        with (patch.object(controller,'snapshot',return_value=({},before,modes)),
              patch.object(controller,'settled',return_value=({},before,modes)),
              patch.object(layout,'journal_path',return_value=Path.home()/'absent-journal'),
              patch.object(layout,'write_journal') as write,patch.object(layout.kwin_virtual,'connect') as connect,
              patch.object(controller,'invoke') as invoke):
            with self.assertRaisesRegex(ValueError,'missing or has changed'):
                controller.open_virtual('test',(1280,720),custom=p)
            invoke.assert_not_called()
            write.assert_not_called()
            connect.assert_not_called()

    def test_streaming_custom_apply_resize_and_restore(self):
        profiles,p,screen,v = self.streaming_fixture()
        controller=layout.Layout(profiles,lambda:'wayland')
        name='Virtual-BCM123456789abc'
        original={'DP-1':deepcopy(screen)}
        live={'DP-1':screen,name:v}
        modes={'DP-1':{'a':screen['mode']},name:{'b':v['mode'],'c':[2160,1112,120]}}
        def snapshot(*_):
            return {},deepcopy(live),modes
        def apply(_,argv,fd):
            for arg in argv:
                _,key,field,value=arg.split('.',3)
                if field=='position':
                    live[key][field]=list(map(int,value.split(',')))
                elif field=='priority':
                    live[key][field]=int(value)
                elif field=='mode':
                    live[key].update(modeId=value,mode=modes[key][value])
                else:
                    self.fail(arg)
        def close():
            self.assertEqual(live['DP-1'],original['DP-1'])
            del live[name]
        controller.virtual_socket=Mock(close=Mock(side_effect=close))
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            path=Path(work)/'journal'
            layout.write_journal(path,dict(version=4,session='test',boot=layout.boot_identity(),original=original,
                                          planned=original,virtual='BCM123456789abc',streamingProfile=p,virtualPhase='extended'))
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(controller,'snapshot',side_effect=snapshot),
                  patch.object(layout.time,'sleep'),patch.object(layout.kwin_virtual,'alive',return_value=True),
                  patch.object(layout,'saved_kwin_setups',return_value=[]),
                  patch.object(controller,'invoke',side_effect=apply) as invoke):
                self.assertTrue(controller.change_virtual('test',{'id':name}))
                self.assertFalse(controller.change_virtual('test',{'id':name}))
                self.assertEqual(invoke.call_count,1)
                controller.change_virtual('test',{'id':name},(2160,1112),120,1.5)
                self.assertEqual(live[name]['position'],[0,339])
                before_keep = deepcopy(live)
                self.assertFalse(controller.update_virtual_layout('test',{'id':name},'keep')['realign'])
                self.assertEqual(live,before_keep)
                self.assertEqual(layout.access.read(path,{})['original'],original)
                self.assertTrue(controller.restore())
                self.assertFalse(path.exists())
                self.assertEqual(live,original)

    def test_virtual_display_releases_only_after_capture_and_physical_checks(self):
        controller = layout.Layout(None,lambda:'wayland')
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            path = Path(work)/'journal'
            path.touch()
            original = deepcopy(self.current)
            record = dict(version=4,virtual='BCM123456789abc',original=original,planned=original)
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(layout.access,'read',return_value=record),
                  patch.object(controller,'snapshot',return_value=({},self.current,self.modes)),
                  patch.object(controller,'settled',return_value=({},self.current,self.modes)),
                  patch.object(controller,'invoke') as invoke,
                  patch.object(controller,'virtual_socket') as sock):
                for row in self.current.values():
                    row['enabled'] = False
                with self.assertRaisesRegex(ValueError,'Reconnect'):
                    controller.restore()
                sock.close.assert_not_called()
                self.current.update(original)
                with self.assertRaises(TimeoutError):
                    controller.restore(self.fail_capture_shutdown)
                sock.close.assert_not_called()
                self.assertTrue(path.exists())
                self.assertTrue(controller.restore())
                sock.close.assert_called_once()
                self.assertFalse(path.exists())
                invoke.assert_not_called()

    def test_virtual_start_reconciles_saved_kwin_setup_against_each_fresh_baseline(self):
        controller=layout.Layout(None,lambda:'wayland')
        baseline=deepcopy(self.current)
        baseline['HDMI-A-1']['mirror']=''
        baseline['HDMI-A-1']['position']=baseline['DP-1']['position'][:]
        for name,row in baseline.items():
            row['modeId']=layout.mode_id(self.modes[name],row['mode'])
        old=deepcopy(baseline)
        old['HDMI-A-1']['mirror']='DP-1'
        saved={**old,'Virtual-BCM111111111111':output([1280,720,60],[3840,0],4)}
        live=deepcopy(baseline)
        modes=deepcopy(self.modes)
        sock=Mock()

        def snapshot(*_):
            return {},deepcopy(live),deepcopy(modes)

        def create(_,label,width,height):
            name='Virtual-'+label
            live.clear()
            live.update(deepcopy(old))
            live[name]=output([width,height,60],[3840,0],4,modeId='virtual')
            modes[name]={'virtual':[width,height,60]}

        def correct(_,argv,__):
            self.assertIn('output.HDMI-A-1.mirror.none',argv)
            self.assertFalse(any(arg.endswith('.disable') for arg in argv))
            live.update(deepcopy(baseline))

        def close():
            live.clear()
            live.update(deepcopy(baseline))

        sock.close.side_effect=close
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            path=Path(work)/'journal'
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(controller,'snapshot',side_effect=snapshot),
                  patch.object(layout.time,'sleep'),
                  patch.object(layout,'saved_kwin_setups',return_value=[saved]),
                  patch.object(layout.kwin_virtual,'connect',return_value=sock),
                  patch.object(layout.kwin_virtual,'create',side_effect=create),
                  patch.object(layout.kwin_virtual,'alive',return_value=True),
                  patch.object(controller,'invoke',side_effect=correct) as invoke):
                invoke.side_effect=ValueError('KDE rejected the layout')
                with self.assertRaisesRegex(ValueError,'KDE rejected'):
                    controller.open_virtual('failed',(1280,720))
                self.assertEqual(layout.access.read(path,{})['applied'],old)
                self.assertTrue(controller.restore())
                self.assertFalse(path.exists())
                invoke.side_effect=correct
                for position in ([1080,290],[200,100]):
                    baseline['DP-1']['position']=position
                    baseline['DP-1']['scale']=1.5
                    baseline['HDMI-A-1']['position']=position
                    live.update(deepcopy(baseline))
                    result=controller.open_virtual('lease',(1280,720))
                    journal=layout.access.read(path,{})
                    self.assertEqual(journal['original'],baseline)
                    self.assertEqual(journal['virtualPhase'],'extended')
                    self.assertTrue(layout.verified_layout({k:v for k,v in live.items() if k!=result['id']},baseline,
                                                          restoring=True,equivalent_modes=True))
                    self.assertTrue(controller.restore())
                    self.assertFalse(path.exists())
                    self.assertIsNone(controller.virtual_socket)
                self.assertEqual(invoke.call_count,3)
                self.assertEqual(sock.close.call_count,3)

    def test_kwin_saved_topology_uses_output_indices_and_mirror_uuids(self):
        baseline=deepcopy(self.current)
        baseline['HDMI-A-1']['mirror']=''
        baseline['HDMI-A-1']['position']=baseline['DP-1']['position'][:]
        old=deepcopy(baseline)
        old['HDMI-A-1']['mirror']='DP-1'
        old['Virtual-BCM111111111111']=output([1280,720,60],[3840,0],4)
        ids={name:'uuid-'+str(index) for index,name in enumerate(old)}
        outputs=[dict(connectorName=name,uuid=ids[name]) for name in old]
        setups=[{'outputs':[dict(outputIndex=index,enabled=row['enabled'],priority=row['priority'],
                                 position=dict(zip(('x','y'),row['position'])),
                                 replicationSource=ids.get(row['mirror'],'')) for index,row in enumerate(old.values())]}]
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/'kwinoutputconfig.json'
            path.write_text(json.dumps([{'name':'outputs','data':outputs},{'name':'setups','data':setups}]))
            saved=layout.saved_kwin_setups({'XDG_CONFIG_HOME':work})
        observed={name:row for name,row in old.items() if name in baseline}
        self.assertTrue(layout.saved_setup_matches(saved,observed,added='Virtual-BCM222222222222',previous=baseline))
        observed['DP-2']['position']=[100,200]
        self.assertFalse(layout.saved_setup_matches(saved,observed,added='Virtual-BCM222222222222',previous=baseline))

    def test_physical_change_before_virtual_creation_is_never_rolled_back(self):
        controller=layout.Layout(None,lambda:'wayland')
        original=deepcopy(self.current)
        current=deepcopy(original)
        sock=Mock()
        def snapshot(*_):
            return {},deepcopy(current),self.modes
        def connect(_):
            current['DP-1']['scale']=1.5
            return sock
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            path=Path(work)/'journal'
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(controller,'snapshot',side_effect=snapshot),
                  patch.object(layout.time,'sleep'),
                  patch.object(layout,'saved_kwin_setups',return_value=[]),
                  patch.object(layout.kwin_virtual,'connect',side_effect=connect),
                  patch.object(layout.kwin_virtual,'create') as create,
                  patch.object(controller,'invoke') as invoke):
                with self.assertRaisesRegex(ValueError,'changed while preparing'):
                    controller.open_virtual('race',(1280,720))
                create.assert_not_called()
                self.assertTrue(controller.restore())
                self.assertEqual(current['DP-1']['scale'],1.5)
                self.assertFalse(path.exists())
                invoke.assert_not_called()

    def test_failed_virtual_start_preserves_external_layout_and_allows_next_attempt(self):
        controller=layout.Layout(None,lambda:'wayland')
        baseline=deepcopy(self.current)
        live=deepcopy(baseline)
        modes=deepcopy(self.modes)
        sock=Mock()
        def snapshot(*_):
            return {},deepcopy(live),deepcopy(modes)
        def create(_,label,width,height):
            name='Virtual-'+label
            live[name]=output([width,height,60],[3840,0],4,modeId='virtual')
            modes[name]={'virtual':[width,height,60]}
            if baseline['DP-1']['scale']==1:
                # This does not match any pre-existing KWin setup.
                live['DP-1']['position']=[100,200]
        def close():
            live.clear()
            live.update(deepcopy(baseline))
        sock.close.side_effect=close
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            path=Path(work)/'journal'
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(controller,'snapshot',side_effect=snapshot),
                  patch.object(layout.time,'sleep'),
                  patch.object(layout,'saved_kwin_setups',return_value=[]),
                  patch.object(layout.kwin_virtual,'connect',return_value=sock),
                  patch.object(layout.kwin_virtual,'create',side_effect=create),
                  patch.object(layout.kwin_virtual,'alive',return_value=True),
                  patch.object(controller,'invoke') as invoke):
                with self.assertRaisesRegex(ValueError,'KDE changed the physical layout'):
                    controller.open_virtual('failed',(1280,720))
                # A profile selected outside streaming is now the physical-only setup.
                baseline['DP-1']['scale']=1.75
                baseline['DP-1']['position']=[500,100]
                self.assertTrue(controller.restore())
                self.assertFalse(path.exists())
                self.assertIsNone(controller.virtual_socket)
                controller.open_virtual('next',(1280,720))
                self.assertEqual(layout.access.read(path,{})['original'],baseline)
                self.assertTrue(controller.restore())
                invoke.assert_not_called()

    def test_virtual_removal_preserves_an_external_edit_even_if_kwin_replays_old_layout(self):
        controller=layout.Layout(None,lambda:'wayland')
        original=deepcopy(self.current)
        for name,row in original.items():
            row['modeId']=layout.mode_id(self.modes[name],row['mode'])
        desired=deepcopy(original)
        desired['DP-1'].update(scale=1.5,position=[1200,0])
        name='Virtual-BCM123456789abc'
        live={**deepcopy(desired),name:output([1280,720,60],[3840,0],4,modeId='v')}
        modes={**self.modes,name:{'v':[1280,720,60]}}
        def snapshot(*_):
            return {},deepcopy(live),modes
        def close():
            live.clear()
            live.update(deepcopy(original))
        def correction(_,argv,__):
            self.assertIn('output.DP-1.scale.1.5',argv)
            self.assertIn('output.DP-1.position.1200,0',argv)
            live.update(deepcopy(desired))
        controller.virtual_socket=Mock(close=Mock(side_effect=close))
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            path=Path(work)/'journal'
            layout.write_journal(path,dict(version=4,session='lease',original=original,planned=original,
                                          virtual='BCM123456789abc',virtualPhase='extended'))
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(controller,'snapshot',side_effect=snapshot),
                  patch.object(layout.time,'sleep'),
                  patch.object(layout,'saved_kwin_setups',return_value=[]),
                  patch.object(controller,'invoke',side_effect=correction) as invoke):
                self.assertTrue(controller.restore())
                self.assertEqual(live,desired)
                self.assertFalse(path.exists())
                invoke.assert_called_once()

    def test_isolated_virtual_removal_keeps_a_reenabled_physical_layout(self):
        controller=layout.Layout(None,lambda:'wayland')
        original=deepcopy(self.current)
        for key,row in original.items():
            row['modeId']=layout.mode_id(self.modes[key],row['mode'])
        name='Virtual-BCM123456789abc'
        isolated={**deepcopy(original),name:output([1280,720,60],[0,0],1,modeId='v')}
        for key in original:
            isolated[key].update(enabled=False,priority=0,mirror='')
        desired={key:deepcopy(isolated[key]) for key in original}
        desired['DP-2'].update(enabled=True,priority=1,scale=1.5,position=[0,0])
        live={**deepcopy(desired),name:deepcopy(isolated[name])}
        modes={**self.modes,name:{'v':[1280,720,60]}}
        def snapshot(*_):
            return {},deepcopy(live),modes
        def close():
            live.clear()
            live.update(deepcopy(original))
        def correct(_,argv,__):
            self.assertIn('output.DP-1.disable',argv)
            self.assertIn('output.DP-2.scale.1.5',argv)
            live.update(deepcopy(desired))
        controller.virtual_socket=Mock(close=Mock(side_effect=close))
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            path=Path(work)/'journal'
            layout.write_journal(path,dict(version=4,session='lease',original=original,planned=isolated,
                                          applied=isolated,virtual='BCM123456789abc',exclusive=name,virtualPhase='isolated'))
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(controller,'snapshot',side_effect=snapshot),
                  patch.object(layout.time,'sleep'),
                  patch.object(layout,'saved_kwin_setups',return_value=[]),
                  patch.object(controller,'invoke',side_effect=correct) as invoke):
                self.assertTrue(controller.restore())
                self.assertFalse(path.exists())
                self.assertEqual(live,desired)
                invoke.assert_called_once()

    def test_isolated_virtual_removal_restores_owned_disables_before_releasing_output(self):
        controller=layout.Layout(None,lambda:'wayland')
        original=deepcopy(self.current)
        name='Virtual-BCM123456789abc'
        for key,row in original.items():
            row['modeId']=layout.mode_id(self.modes[key],row['mode'])
        extended=output([1280,720,60],[3840,0],4,modeId='v')
        isolated={**deepcopy(original),name:{**extended,'position':[0,0],'priority':1}}
        for key in original:
            isolated[key].update(enabled=False,priority=0,mirror='')
        live=deepcopy(isolated)
        modes={**self.modes,name:{'v':[1280,720,60]}}
        def snapshot(*_):
            return {},deepcopy(live),modes
        def restore(_,argv,__):
            self.assertTrue(all('output.'+key+'.enable' in argv for key in original))
            live.update(deepcopy(original))
            live[name]=deepcopy(extended)
        def close():
            self.assertTrue(all(live[key]['enabled'] for key in original))
            del live[name]
        controller.virtual_socket=Mock(close=Mock(side_effect=close))
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            path=Path(work)/'journal'
            layout.write_journal(path,dict(version=4,session='lease',boot=layout.boot_identity(),original=original,
                                          planned=isolated,applied=isolated,extended=extended,virtual='BCM123456789abc',
                                          exclusive=name,virtualPhase='isolated'))
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(controller,'snapshot',side_effect=snapshot),
                  patch.object(layout.time,'sleep'),
                  patch.object(layout,'saved_kwin_setups',return_value=[]),
                  patch.object(controller,'invoke',side_effect=restore) as invoke):
                self.assertTrue(controller.restore())
                self.assertFalse(path.exists())
                self.assertEqual(live,original)
                invoke.assert_called_once()

    def test_failed_release_correction_keeps_budget_and_accepts_subsequent_external_edit(self):
        controller=layout.Layout(None,lambda:'wayland')
        original=deepcopy(self.current)
        desired=deepcopy(original)
        desired['DP-1']['scale']=1.5
        current=deepcopy(original)
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            path=Path(work)/'journal'
            generation=[layout.boot_identity(),'']
            layout.write_journal(path,dict(version=4,virtual='BCM123456789abc',virtualPhase='extended',
                                          original=original,planned=original,releaseTarget=desired,
                                          releaseGeneration=generation,releaseAttempted=original))
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(controller,'snapshot',return_value=({},current,self.modes)),
                  patch.object(controller,'settled',return_value=({},current,self.modes)),
                  patch.object(controller,'invoke') as invoke):
                for _ in range(2):
                    with self.assertRaises(layout.RecoveryBudgetExhausted):
                        controller.restore()
                current['DP-1']['scale']=2
                self.assertTrue(controller.restore())
                self.assertFalse(path.exists())
                invoke.assert_not_called()

    def test_reboot_retires_stale_virtual_journal_without_overwriting_new_physical_configuration(self):
        original=deepcopy(self.current)
        current=deepcopy(original)
        current['DP-1'].update(scale=1.5,position=[864,0])
        name='Virtual-BCM123456789abc'
        isolated={**deepcopy(original),name:output([1280,720,60],[0,0],1)}
        for key in original:
            isolated[key].update(enabled=False,priority=0,mirror='')
        for record in (
                dict(version=4,virtual='BCM123456789abc',original=original,planned=original),
                dict(version=4,virtual='BCM123456789abc',original=original,planned=original,
                     virtualPhase='extended',releaseTarget=original,releaseGeneration=['old','old']),
                dict(version=4,virtual='BCM123456789abc',original=original,planned=isolated,applied=isolated,
                     virtualPhase='isolated',exclusive=name)):
            with self.subTest(record=record.get('virtualPhase')), tempfile.TemporaryDirectory(dir=Path.home()) as work:
                path=Path(work)/'journal'
                layout.write_journal(path,{**record,'boot':'old-boot','compositor':'old-session'})
                controller=layout.Layout(None,lambda:'wayland')
                with (patch.object(layout,'journal_path',return_value=path),
                      patch.object(layout,'boot_identity',return_value='new-boot'),
                      patch.object(controller,'snapshot',return_value=({},current,self.modes)),
                      patch.object(controller,'settled',return_value=({},current,self.modes)),
                      patch.object(controller,'invoke') as invoke):
                    self.assertTrue(controller.restore())
                    self.assertFalse(path.exists())
                    invoke.assert_not_called()

    def test_direct_physical_selection_stages_and_verifies_before_disabling(self):
        controller=layout.Layout(None,lambda:'wayland')
        original=deepcopy(self.current)
        original['DP-2'].update(enabled=False,priority=0)
        staged=deepcopy(original)
        staged['DP-2'].update(enabled=True,position=[3840,0])
        layout.order_outputs(staged,original)
        target=deepcopy(staged)
        target['DP-2'].update(priority=1,position=[0,0],mirror='')
        for name in ('DP-1','HDMI-A-1'):
            target[name].update(enabled=False,priority=0,mirror='')
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            journal=Path(work)/'journal'
            with (patch.object(layout,'journal_path',return_value=journal),
                  patch.object(layout,'boot_identity',return_value='boot'),
                  patch.object(layout,'compositor_identity',return_value='comp'),
                  patch.object(controller,'snapshot',return_value=({},original,self.modes)),
                  patch.object(controller,'settled',side_effect=[({},original,self.modes),({},staged,self.modes),({},target,self.modes)]),
                  patch.object(controller,'invoke') as invoke):
                controller.select_physical('DP-2',set(original),lambda:None)
                first,second=[call.args[1] for call in invoke.call_args_list]
                self.assertIn('output.DP-2.enable',first)
                self.assertFalse(any(arg.endswith('.disable') for arg in first))
                self.assertIn('output.DP-1.disable',second)
                self.assertIn('output.HDMI-A-1.disable',second)
                self.assertFalse(journal.exists())
            with (patch.object(layout,'journal_path',return_value=journal),
                  patch.object(layout,'boot_identity',return_value='boot'),
                  patch.object(layout,'compositor_identity',return_value='comp'),
                  patch.object(controller,'snapshot',return_value=({},original,self.modes)),
                  patch.object(controller,'settled',return_value=({},original,self.modes)),
                  patch.object(controller,'invoke',side_effect=ValueError('Rejected')),
                  patch.object(controller,'_restore',return_value=False)):
                with self.assertRaisesRegex(ValueError,'saved for recovery'):
                    controller.select_physical('DP-2',set(original),lambda:None)
                self.assertTrue(journal.exists())

    def test_virtual_isolation_realigns_only_when_capture_geometry_changes(self):
        name = 'Virtual-BCMfixture'
        controller = layout.Layout(None, lambda: 'wayland')
        for position, physical_position, expected in (
                ([0,0], [0,0], False), ([1920,0], [0,0], True), ([0,0], [3840,0], True)):
            with self.subTest(position=position, physical=physical_position), tempfile.TemporaryDirectory(dir=Path.home()) as work:
                journal = Path(work)/'journal'
                original = {'DP-1': output([1920,1080,60], physical_position, 1, modeId='1')}
                before = {**original, name: output([2560,1440,60], position, 2, modeId='2')}
                record = dict(version=4, session='lease', virtual='BCMfixture', original=original, planned=original)
                layout.write_journal(journal, record)
                after = deepcopy(before)
                after['DP-1'].update(enabled=False, priority=0)
                after[name].update(position=[0,0], priority=1)
                modes = {'DP-1': {'1':[1920,1080,60]}, name: {'2':[2560,1440,60]}}
                with (patch.object(layout,'journal_path',return_value=journal),
                      patch.object(layout.kwin_virtual,'alive',return_value=True),
                      patch.object(controller,'snapshot',return_value=({},before,modes)),
                      patch.object(controller,'settled',return_value=({},after,modes)),
                      patch.object(controller,'invoke') as invoke):
                    self.assertIs(controller.change_virtual('lease',{'id':name}), expected)
                    self.assertEqual(layout.access.read(journal,{})['original'], original)
                    self.assertIn('output.DP-1.disable',invoke.call_args.args[1])
                    self.assertIs(controller.change_virtual('lease',{'id':name}), False)
                    invoke.assert_called_once()

    def test_virtual_refresh_requires_the_effective_fractional_mode(self):
        controller=layout.Layout(None,lambda:'wayland')
        name='Virtual-BCMfixture'
        before={**self.current,name:output([992,2160,60],[0,2160],4,modeId='7')}
        modes={**self.modes,name:{'7':[992,2160,60]}}
        advertised={**modes,name:{**modes[name],'8':[992,2160,119.926]}}
        applied=deepcopy(before)
        applied[name].update(mode=[992,2160,119.926],modeId='8')
        with (patch.object(controller,'invoke') as invoke,
              patch.object(controller,'settled',side_effect=[({},before,advertised),({},applied,advertised)])):
            result=controller._virtual_mode({},name,(992,2160),120,before,modes,None)
            self.assertEqual(result[name]['mode'][2],119.926)
            self.assertEqual([call.args[1] for call in invoke.call_args_list],
                             [[f'output.{name}.addCustomMode.992.2160.120000.reduced'],[f'output.{name}.mode.8']])
        with (patch.object(controller,'invoke'),
              patch.object(controller,'settled',side_effect=[({},before,advertised),({},before,advertised)])):
            with self.assertRaisesRegex(ValueError,'did not confirm'):
                controller._virtual_mode({},name,(992,2160),120,before,modes,None)

    def test_virtual_scale_changes_only_the_owned_output_and_checks_readback(self):
        controller=layout.Layout(None,lambda:'wayland')
        name='Virtual-BCMfixture'
        physical=deepcopy(self.current)
        physical['DP-1']['scale']=1.5
        before={**physical,name:output([1920,1080,60],[4000,0],4,modeId='7')}
        modes={**self.modes,name:{'7':[1920,1080,60]}}
        with tempfile.TemporaryDirectory(dir=Path.home()) as work:
            journal=Path(work)/'journal'
            record=dict(version=4,session='lease',virtual='BCMfixture',original=physical,planned=physical)
            layout.write_journal(journal,record)
            with (patch.object(layout,'journal_path',return_value=journal),
                  patch.object(layout.kwin_virtual,'alive',return_value=True),
                  patch.object(controller,'snapshot',return_value=({},before,modes)),
                  patch.object(controller,'invoke') as invoke):
                for scale in (.5,1.25,1.75,3):
                    after=deepcopy(before)
                    after[name]['scale']=scale
                    with patch.object(controller,'settled',return_value=({},after,modes)):
                        display=controller.change_virtual('lease',{'id':name},(1920,1080),60,scale)
                    self.assertEqual(display['scale'],scale)
                    invoke.assert_called_with({},[f'output.{name}.scale.{scale:g}'],ANY)
                    self.assertEqual(layout.access.read(journal,{}),record)
                with patch.object(controller,'settled',return_value=({},before,modes)):
                    with self.assertRaisesRegex(ValueError,'scale'):
                        controller.change_virtual('lease',{'id':name},(1920,1080),60,1.25)
                after[name]['scale']=1.25
                after['DP-1']['scale']=1
                with patch.object(controller,'settled',return_value=({},after,modes)):
                    with self.assertRaisesRegex(ValueError,'physical layout'):
                        controller.change_virtual('lease',{'id':name},(1920,1080),60,1.25)

    def fail_capture_shutdown(self):
        raise TimeoutError

    def test_physical_adaptive_and_virtual_fixtures(self):
        streaming = import_module('remote_streaming')
        tv = [3840,2160,120]
        full = [1920,1080,60]
        fast = [1920,1080,165]
        small = [1280,720,60]
        options = dict(bitrate=20000,fps=60,resolution='1080p')
        preset = streaming.quality(options)
        cases = [
            ((1920,1080,1,False,False),[tv,full],full,1,(1920,1080)),
            ((1024,768,2,True,True),[fast,full,small],fast,1.5,(2048,1536)),
            ((390,844,3,True,True),[full,small],small,1.25,(992,2160)),
            ((844,390,3,True,True),[full,small],small,1.25,(2528,1168)),
        ]
        for viewport,modes,expected,scale,virtual in cases:
            with self.subTest(viewport=viewport):
                before = {'P':output(modes[0],[0,0],1,hdr=True)}
                plan = layout.adaptive_plan(before,{'P':dict(enumerate(modes))},viewport)
                self.assertEqual((plan['P']['mode'],plan['P']['scale']),(expected,scale))
                self.assertEqual((before['P']['mode'],before['P']['scale']),(modes[0],1))
                self.assertTrue(plan['P']['hdr'])
                for row in (before['P'],plan['P']):
                    display = dict(mode='%dx%d@%d'%tuple(row['mode']))
                    self.assertEqual(streaming.stream_dimensions(options,preset,False,display,None)[0],(1920,1080))
                w,h,dpr,coarse,touch = viewport
                data = dict(width=w,height=h,screenWidth=w,screenHeight=h,dpr=dpr,coarse=coarse,touch=touch)
                self.assertEqual(streaming.virtual_dimensions('1080p',True,data),virtual)
                self.assertEqual(streaming.stream_dimensions(options,preset,True,None,(virtual,True,True))[0],virtual)
        self.current['DP-2']['rotation'] = 'left'
        original = deepcopy(self.current)
        plan = layout.adaptive_plan(self.current,self.modes,cases[0][0])
        self.assertEqual([k for k,v in plan.items() if v['enabled']],['DP-1'])
        self.assertEqual(plan['DP-2']['rotation'],'left')
        self.assertEqual(self.current,original)
        for session in ('game','x11'):
            instance = layout.Layout(None,lambda:session)
            with patch.object(instance,'snapshot',side_effect=AssertionError):
                self.assertIn('current configuration',instance._apply('adaptive',{},None))
                self.assertEqual(instance._apply('current',{},None),'')

    def test_phone_tablet_and_desktop_choose_an_advertised_mode(self):
        configs = [
            layout.adaptive_plan(self.current,self.modes,data) for data in (
                (390,844,3,True,True),(820,1180,2,True,True),(1440,900,1,False,False),
            )
        ]
        for config in configs:
            self.assertEqual([name for name,row in config.items() if row['enabled']],['DP-1'])
            self.assertIn(config['DP-1']['mode'],self.modes['DP-1'].values())
            self.assertFalse(any(row['mirror'] for row in config.values()))
            self.assertIn('output.HDMI-A-1.mirror.none',layout.changes(self.current,config,self.modes))
        self.assertNotEqual(configs[0]['DP-1']['scale'],configs[-1]['DP-1']['scale'])
        self.assertEqual(self.current['DP-1']['mode'],[3840,2160,60])

    def test_profile_validates_connected_outputs_and_supported_modes(self):
        saved = {'outputs':{'DP-1':{'enabled':False},'DP-2':{
            'enabled':True,'primary':True,'mode':'1920x1080@144','scale':1.5,'hdr':True}}}
        plan = layout.profile_plan(self.current,self.modes,saved,lambda *_: {'DP-2':(0,0)})
        self.assertEqual(plan['DP-2']['position'],[0,0])
        self.assertTrue(plan['DP-2']['hdr'])
        self.assertEqual(plan['DP-2']['priority'],1)
        self.assertFalse(plan['HDMI-A-1']['mirror'])
        self.assertNotIn('priority',saved['outputs']['DP-2'])
        saved['outputs']['DP-2']['mode'] = '1920x1080@67'
        with self.assertRaisesRegex(ValueError,'no longer available'):
            layout.profile_plan(self.current,self.modes,saved,lambda *_: {})
        del self.current['DP-2']
        saved['outputs']['DP-2']['enabled'] = False
        saved['outputs']['HDMI-A-1'] = {'enabled':True}
        plan = layout.profile_plan(self.current,self.modes,saved,lambda *_: {})
        self.assertNotIn('DP-2',plan)
        self.assertIn('DP-2',saved['outputs'])
        saved['outputs']['DP-2']['enabled'] = True
        with self.assertRaisesRegex(ValueError,'disconnected'):
            layout.profile_plan(self.current,self.modes,saved,lambda *_: {})

    def test_rollback_preserves_user_changes_and_handles_disconnected_outputs(self):
        applied = layout.adaptive_plan(self.current,self.modes,(390,844,3,True,True))
        live = deepcopy(applied)
        live['DP-1']['scale'] = 1.75
        live.pop('DP-2')
        fields = layout.restore_fields(live,self.current,applied)
        result,pending = layout.recovery_target(live,self.modes,self.current,fields)
        self.assertEqual(result['DP-1']['scale'],1.75)
        self.assertEqual(result['DP-1']['mode'],self.current['DP-1']['mode'])
        self.assertTrue(result['HDMI-A-1']['enabled'])
        self.assertEqual(result['HDMI-A-1']['mirror'],'DP-1')
        self.assertNotIn('DP-2',result)
        self.assertEqual(pending,{'DP-2'})

    def test_recovery_keeps_token_when_kde_cannot_apply(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal.json'
            controller = layout.Layout(None,lambda: 'wayland')
            applied = layout.adaptive_plan(self.current,self.modes,(390,844,3,True,True))
            record = {'version':1,'original':self.current,'applied':applied}
            path.touch()
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(layout.access,'read',return_value=record),
                  patch.object(layout,'write_journal'),
                  patch.object(controller,'snapshot',return_value=({},applied,self.modes)),
                  patch.object(controller,'settled',return_value=({},applied,self.modes)),
                  patch.object(controller,'invoke',side_effect=ValueError('KDE not ready'))):
                with self.assertRaisesRegex(ValueError,'KDE not ready'):
                    controller.restore()
                self.assertTrue(path.exists())

    def test_new_boot_reconciles_equivalent_original_without_modeset(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal.json'
            path.touch()
            original = deepcopy(self.current)
            original['DP-1']['modeId'] = 'old'
            observed = deepcopy(original)
            observed['DP-1'].update(mode=[3840,2160,60.0004],scale=1.0001,modeId='new')
            for row in observed.values():
                row['priority'] += 10
            observed = dict(reversed(list(observed.items())))
            controller = layout.Layout(None,lambda: 'wayland')
            record = {'version':4,'boot':'previous-boot','original':original,'attempts':{'old':['attempt']}}
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(layout.access,'read',return_value=record),
                  patch.object(controller,'snapshot',return_value=({},observed,self.modes)),
                  patch.object(controller,'settled',return_value=({},observed,self.modes)),
                  patch.object(controller,'invoke') as invoke):
                self.assertTrue(controller.restore(reconcile_only=True))
                self.assertFalse(path.exists())
                invoke.assert_not_called()
            observed['DP-1']['hdr'] = True
            self.assertFalse(layout.original_is_active(observed,original))

    def test_reboot_restores_original_even_after_kwin_loads_different_geometry(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal.json'
            path.touch()
            observed = deepcopy(self.current)
            observed['DP-1']['scale'] = 1.5
            observed['DP-2']['position'] = [0,200]
            observed['HDMI-A-1']['vrr'] = None
            restored = deepcopy(self.current)
            restored['HDMI-A-1']['vrr'] = None
            temporary = layout.adaptive_plan(self.current,self.modes,(390,844,3,True,True))
            record = {'version':4,'boot':'previous-boot','original':self.current,'applied':temporary,
                      'attempts':{'previous-boot':['old']}}
            controller = layout.Layout(None,lambda: 'wayland')
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(layout.access,'read',return_value=record),
                  patch.object(layout,'write_journal'),
                  patch.object(controller,'snapshot',return_value=({},observed,self.modes)),
                  patch.object(controller,'settled',side_effect=[
                      ({},observed,self.modes),({},restored,self.modes)]),
                  patch.object(controller,'invoke') as invoke):
                self.assertTrue(controller.restore())
                self.assertFalse(path.exists())
                self.assertIn('output.DP-1.scale.1',invoke.call_args.args[1])
                self.assertIn('output.DP-2.position.1920,0',invoke.call_args.args[1])
                self.assertFalse(any('HDMI-A-1.vrrpolicy' in arg for arg in invoke.call_args.args[1]))
                self.assertNotIn('previous-boot',record['attempts'])

    def test_verified_manual_profile_retires_journal_only_after_success(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal.json'
            path.touch()
            controller = layout.Layout(None,lambda: 'wayland')
            before = ({},self.current,self.modes)
            wanted = {'outputs':{'DP-1':{'enabled':True,'mode':'3840x2160@60','scale':1.5}}}
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(controller,'snapshot',return_value=before),
                  patch.object(controller,'settled',side_effect=[before,ValueError('not verified'),before]),
                  patch.object(controller,'invoke') as invoke):
                with self.assertRaisesRegex(ValueError,'not verified'):
                    controller.apply_profile(wanted,lambda *_: {},lambda: None)
                self.assertTrue(path.exists())
                wanted['outputs']['DP-1']['scale'] = 1
                self.assertFalse(controller.apply_profile(wanted,lambda *_: {},lambda: None))
                self.assertFalse(path.exists())
                invoke.assert_called_once()

    def test_explicit_recovery_retry_resets_attempt_budget_and_keeps_snapshot(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal.json'
            controller = layout.Layout(None,lambda: 'wayland')
            applied = layout.adaptive_plan(self.current,self.modes,(390,844,3,True,True))
            record = {'version':3,'session':'retry','original':self.current,'applied':applied,
                      'attempts':{'old-topology':['previous-correction']}}
            path.touch()
            journal_writes = []
            def save_journal(target_path, value):
                journal_writes.append(deepcopy(value))
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(layout.access,'read',return_value=record),
                  patch.object(layout,'write_journal',side_effect=save_journal),
                  patch.object(controller,'snapshot',return_value=({},applied,self.modes)),
                  patch.object(controller,'settled',return_value=({},applied,self.modes)),
                  patch.object(controller,'invoke',side_effect=ValueError('KDE not ready'))):
                with self.assertRaisesRegex(ValueError,'KDE not ready'):
                    controller.retry_restore()
                self.assertNotIn('old-topology',record['attempts'])
                self.assertEqual(sum(map(len,record['attempts'].values())),1)
                self.assertTrue(path.exists())
                self.assertTrue(any(value.get('attempts') == {} for value in journal_writes))

    def test_partial_apply_recovers_changes_before_a_stream_can_start(self):
        desired = layout.adaptive_plan(self.current,self.modes,(390,844,3,True,True))
        observed = deepcopy(desired)
        observed['DP-1']['scale'] = 1.75
        fields = layout.restore_fields(observed,self.current,desired,verified=False)
        recovered,pending = layout.recovery_target(observed,self.modes,self.current,fields)
        self.assertEqual(recovered,self.current)
        self.assertFalse(pending)

    def test_missing_output_cannot_confirm_a_rollback(self):
        observed = deepcopy(self.current)
        observed.pop('DP-2')
        self.assertFalse(layout.verified_layout(observed,self.current))
        _,pending = layout.recovery_target(observed,self.modes,self.current,{})
        self.assertEqual(pending,{'DP-2'})
        observed = deepcopy(self.current)
        observed['DP-2']['scale'] = 1.5
        self.assertFalse(layout.verified_layout(observed,self.current))

    def test_recovery_leaves_original_intact_until_capture_stops(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'journal.json'
            path.write_text('saved original')
            controller = layout.Layout(None,lambda: 'wayland')
            def still_capturing():
                raise ValueError('Capture is still active')
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(controller,'snapshot') as snapshot):
                with self.assertRaisesRegex(ValueError,'Capture is still active'):
                    controller.restore(still_capturing)
                snapshot.assert_not_called()
                self.assertEqual(path.read_text(),'saved original')

    def test_new_mode_can_keep_output_active_without_losing_recovery(self):
        live = layout.adaptive_plan(self.current,self.modes,(390,844,3,True,True))
        live['DP-2']['mode'] = None
        modes = deepcopy(self.modes)
        modes['DP-2'] = {'9':[1920,1080,120]}
        fields = layout.restore_fields(live,self.current,live)
        recovered,pending = layout.recovery_target(live,modes,self.current,fields)
        self.assertTrue(recovered['DP-2']['enabled'])
        self.assertEqual(recovered['DP-2']['mode'],[1920,1080,120])
        self.assertEqual(pending,{'DP-2'})

    def test_recovery_can_reenable_original_outputs_if_all_went_inactive(self):
        desired = layout.adaptive_plan(self.current,self.modes,(390,844,3,True,True))
        observed = deepcopy(desired)
        for row in observed.values():
            row.update(enabled=False,priority=0)
        fields = layout.restore_fields(observed,self.current,desired)
        recovered,pending = layout.recovery_target(observed,self.modes,self.current,fields)
        self.assertEqual(recovered,self.current)
        self.assertFalse(pending)

    def test_gamescope_does_not_run_kscreen_commands(self):
        controller = layout.Layout(None,lambda: 'game')
        with patch.object(controller,'snapshot') as snapshot:
            self.assertIn('Using the current configuration',controller.apply('adaptive',{}))
            with self.assertRaisesRegex(ValueError,'KDE Wayland'):
                controller.apply('profile',{})
            self.assertEqual(controller.options(),{'adaptive':False,'profiles':[]})
            snapshot.assert_not_called()

    def test_snapshot_preserves_exact_refresh_scale_and_advertised_mode_id(self):
        row = {'connected':True,'id':1,'name':'DP-1','currentModeId':'8',
               'modes':[{'id':str(index),'size':{'width':1920,'height':1080},'refreshRate':59.940761}
                        for index in (7,8)],
               'enabled':True,'pos':{'x':-1200,'y':0},'scale':1.234567,'rotation':2,
               'priority':3,'hdr':True,'vrrPolicy':1,'edidHash':'fixture'}
        state,modes = layout.screen_state({'outputs':[row]})
        expected = state['DP-1']
        self.assertTrue(layout.valid_snapshot(state))
        self.assertEqual((expected['mode'][2],expected['modeId'],expected['scale'],expected['priority']),
                         (59.940761,'8',1.234567,3))
        changed = deepcopy(state)
        changed['DP-1']['modeId'] = '7'
        self.assertEqual(layout.changes(changed,state,modes),['output.DP-1.mode.8'])
        self.assertFalse(layout.verified_layout(changed,state,restoring=True))

    def test_mixed_mirror_recovery_uses_live_ids_and_checks_colour_policy(self):
        original = deepcopy(self.current)
        original['DP-1'].update(mode=[2560,1440,144],modeId='old',maxBpc=0)
        original['HDMI-A-1'].update(mode=[3840,2160,120],modeId='tv')
        original['DP-2']['rotation']='left'
        modes = {'DP-1':{'old':[1920,1080,60],'new':[2560,1440,144]},
                 'HDMI-A-1':{'newtv':[3840,2160,120]},'DP-2':self.modes['DP-2']}
        active = deepcopy(original)
        active['DP-1'].update(mode=[1920,1080,60])
        active['HDMI-A-1'].update(enabled=False,mode=None,mirror='',priority=0)
        active['DP-2'].update(enabled=False,priority=0)
        fields = layout.restore_fields(active,original,active)
        target,pending = layout.recovery_target(active,modes,original,fields)
        self.assertFalse(pending)
        delta = layout.changes(active,target,modes)
        self.assertIn('output.DP-1.mode.new',delta)
        self.assertLess(delta.index('output.HDMI-A-1.mode.newtv'),delta.index('output.HDMI-A-1.mirror.DP-1'))
        self.assertFalse(any('.rotation.' in arg or '.scale.' in arg for arg in delta))
        observed = deepcopy(target)
        observed['DP-1']['modeId']='renumbered'
        self.assertTrue(layout.original_is_active(observed,original))
        observed['DP-1']['maxBpc']=10
        self.assertFalse(layout.original_is_active(observed,original))
        observed['DP-1'].update(maxBpc=0,mode=[2560,1440,120])
        self.assertFalse(layout.original_is_active(observed,original))

    def test_current_configuration_never_creates_a_display_transaction(self):
        controller = layout.Layout(None,lambda: 'wayland')
        with (patch.object(controller,'snapshot') as snapshot, patch.object(controller,'invoke') as invoke,
              patch.object(layout,'write_journal') as journal):
            self.assertEqual(controller.apply('current',{}),'')
            snapshot.assert_not_called()
            invoke.assert_not_called()
            journal.assert_not_called()

    def test_persistent_recovery_budget_blocks_duplicate_modesets_across_instances(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work)/'config/journal.json'
            temporary = layout.adaptive_plan(self.current,self.modes,(390,844,3,True,True))
            with (patch.object(Path,'home',return_value=Path(work)),
                  patch.object(layout.access,'ROOT',path.parent)):
                layout.write_journal(path,{'version':3,'session':'fixture','original':self.current,'applied':temporary})
            with (patch.object(layout,'journal_path',return_value=path),
                  patch.object(Path,'home',return_value=Path(work)),
                  patch.object(layout.access,'ROOT',path.parent)):
                for attempt in range(2):
                    controller = layout.Layout(None,lambda: 'wayland')
                    with (patch.object(controller,'snapshot',return_value=({},temporary,self.modes)),
                          patch.object(controller,'settled',return_value=({},temporary,self.modes)),
                          patch.object(controller,'invoke') as invoke):
                        with self.assertRaises(ValueError):
                            controller.restore()
                        self.assertEqual(invoke.call_count,1 if attempt == 0 else 0)
                self.assertTrue(path.exists())

    def test_restoration_requires_later_observations_and_rejects_oscillation(self):
        controller = layout.Layout(None,lambda: 'wayland')
        wrong = deepcopy(self.current)
        wrong['DP-1']['scale'] = 1.5
        with (patch.object(layout.time,'sleep'),
              patch.object(controller,'snapshot',side_effect=[({},row,self.modes) for row in
                  (self.current,self.current,wrong,self.current,wrong,self.current,wrong)])):
            with self.assertRaisesRegex(ValueError,'stable'):
                controller.settled({},self.current,restoring=True)


    def test_exact_restore_delta_preserves_hdr_vrr_rotation_priorities_and_disabled_state(self):
        original = deepcopy(self.current)
        original['DP-1'].update(hdr=True,wcg=True,vrr=1,scale=1.375,rotation='left',position=[-810,0])
        original['HDMI-A-1'].update(enabled=False,priority=0,mirror='')
        temporary = deepcopy(original)
        temporary['DP-1'].update(hdr=False,wcg=False,vrr=0,scale=1,rotation='none',position=[0,0],priority=2)
        temporary['DP-2'].update(priority=1)
        temporary['HDMI-A-1'].update(enabled=True,priority=3)
        delta = layout.restore_fields(temporary,original,temporary)
        recovered,pending = layout.recovery_target(temporary,self.modes,original,delta)
        self.assertEqual(recovered,original)
        self.assertFalse(pending)
        commands = layout.changes(temporary,recovered,self.modes)
        for option in ('DP-1.hdr.enable','DP-1.wcg.enable','DP-1.vrrpolicy.always','DP-1.scale.1.375',
                       'DP-1.position.-810,0','DP-1.rotation.left','DP-1.priority.1','HDMI-A-1.disable'):
            self.assertIn('output.'+option,commands)

    def test_update_virtual_layout_switches_modes_preserves_original_and_rolls_back(self):
        profiles,p,screen,v = self.streaming_fixture()
        controller = layout.Layout(profiles,lambda:'wayland')
        name = 'Virtual-BCM123456789abc'
        original = {'DP-1':deepcopy(screen)}
        live = {'DP-1':deepcopy(screen),name:deepcopy(v)}
        live[name]['position'] = [1920,0]
        live[name]['priority'] = 2
        modes = {'DP-1':{'a':screen['mode']},name:{'b':v['mode']}}
        journal = {
            'session':'sess1',
            'virtual':'BCM123456789abc',
            'original':deepcopy(original),
            'virtualPhase':'extended',
        }
        journal_file = Path.home() / '.cache' / 'test-live-layout-journal.json'
        layout.write_journal(journal_file,journal)
        state = {'current':deepcopy(live),'fail_next':False}
        applied_cmds = []

        def fake_snapshot(env=None):
            return {},deepcopy(state['current']),modes

        def fake_invoke(env,cmds,lock_fd):
            if state['fail_next']:
                state['fail_next'] = False
                raise RuntimeError('kscreen failed')
            applied_cmds.append(list(cmds))
            # Apply position/enabled/priority mutations simulated by target
            for cmd in cmds:
                parts = cmd.split('.')
                if parts[0] != 'output' or len(parts) < 3:
                    continue
                out_name,field = parts[1],parts[2]
                if out_name not in state['current']:
                    continue
                if field == 'disable':
                    state['current'][out_name]['enabled'] = False
                elif field == 'enable':
                    state['current'][out_name]['enabled'] = True
                elif field == 'priority' and len(parts) >= 4:
                    state['current'][out_name]['priority'] = int(parts[3])
                elif field == 'position' and len(parts) >= 4:
                    state['current'][out_name]['position'] = [int(n) for n in parts[3].split(',')]

        def fake_settled(env,target,restoring=False):
            return {},deepcopy(target),modes

        try:
            with (patch.object(layout,'journal_path',return_value=journal_file),
                  patch.object(layout.kwin_virtual,'alive',return_value=True),
                  patch.object(controller,'snapshot',side_effect=fake_snapshot),
                  patch.object(controller,'settled',side_effect=fake_settled),
                  patch.object(controller,'invoke',side_effect=fake_invoke)):
                # Switch keep -> custom (with virtualPrimary=True)
                res_custom = controller.update_virtual_layout('sess1',{'id':name},'custom',custom=p)
                self.assertEqual(res_custom['physicalMode'],'custom')
                self.assertEqual(res_custom['virtualPhase'],'custom')
                self.assertTrue(res_custom['realign'])
                saved = layout.access.read(journal_file,{})
                self.assertEqual(saved['original'],original)
                self.assertEqual(saved['exclusive'],name)
                self.assertEqual(saved['streamingProfile'],p)

                # Switch custom -> off
                res_off = controller.update_virtual_layout('sess1',{'id':name},'off')
                self.assertEqual(res_off['physicalMode'],'off')
                self.assertEqual(res_off['virtualPhase'],'isolated')
                saved = layout.access.read(journal_file,{})
                self.assertEqual(saved['original'],original)
                self.assertNotIn('streamingProfile',saved)
                self.assertEqual(saved['exclusive'],name)

                # Keep preserves the live isolated desktop until teardown.
                before_keep = deepcopy(state['current'])
                res_keep = controller.update_virtual_layout('sess1',{'id':name},'keep')
                self.assertEqual(res_keep['physicalMode'],'keep')
                self.assertEqual(res_keep['virtualPhase'],'extended')
                saved = layout.access.read(journal_file,{})
                self.assertEqual(saved['original'],original)
                self.assertEqual(saved['exclusive'],name)
                self.assertEqual(state['current'],before_keep)
                self.assertFalse(res_keep['realign'])

                # Failed KScreen apply rolls back journal to previous state
                prev = deepcopy(saved)
                state['fail_next'] = True
                with self.assertRaises(RuntimeError):
                    controller.update_virtual_layout('sess1',{'id':name},'custom',custom=p)
                self.assertEqual(layout.access.read(journal_file,{}),prev)
                self.assertFalse(controller.update_virtual_layout('sess1',{'id':name},'keep')['realign'])

                # Invalid custom profile rejected before touching journal or KScreen
                bad_p = dict(p,virtualPrimary=False)
                before_cmds = len(applied_cmds)
                with self.assertRaises(ValueError):
                    controller.update_virtual_layout('sess1',{'id':name},'custom',custom=bad_p)
                self.assertEqual(len(applied_cmds),before_cmds)
                self.assertEqual(layout.access.read(journal_file,{}),prev)
        finally:
            journal_file.unlink(missing_ok=True)

    def test_needs_stream_realign_checks_virtual_geometry_and_desktop_bounds(self):
        v = {'enabled': True, 'mirror': '', 'position': [1920, 0], 'mode': [1280, 720, 60.0], 'scale': 1.0, 'rotation': 'none', 'priority': 2}
        d1 = {'enabled': True, 'mirror': '', 'position': [0, 0], 'mode': [1920, 1080, 60.0], 'scale': 1.0, 'rotation': 'none', 'priority': 1}
        name = 'Virtual-BCM1'
        before = {'DP-1': deepcopy(d1), name: deepcopy(v)}

        # Primary/priority/HDR-only change with same virtual position & desktop bounds -> no realign
        after_same = deepcopy(before)
        after_same['DP-1']['priority'] = 2
        after_same[name]['priority'] = 1
        after_same['DP-1']['hdr'] = True
        self.assertFalse(layout._needs_stream_realign(before, after_same, name))

        # Moving virtual display origin -> realign required
        after_moved = deepcopy(before)
        after_moved[name]['position'] = [2560, 0]
        self.assertTrue(layout._needs_stream_realign(before, after_moved, name))

        # Changing physical display bounds (enlarging desktop) -> realign required
        after_bounds = deepcopy(before)
        after_bounds['DP-1']['position'] = [-500, 0]
        self.assertTrue(layout._needs_stream_realign(before, after_bounds, name))

        # Changing virtual scale -> realign required
        after_scale = deepcopy(before)
        after_scale[name]['scale'] = 1.5
        self.assertTrue(layout._needs_stream_realign(before, after_scale, name))
