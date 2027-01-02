"""Steam bridge protocol and event safety, without a Steam or power command."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
import runpy
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from build_release import SRC_DIR

sys.path.insert(0,str(SRC_DIR))
import steam_bridge as bridge


def row(app=42, working=False, complete=False, error=False):
    return dict(id=app,working=working,complete=complete,error=error,cancelable=False)


def state(*rows, paused=False, idle=False):
    return dict(downloads=list(rows),idle=idle,paused=paused,caps=['pauseAll','uninstall','cancel'])


class SteamTests(unittest.TestCase):
    def test_launch_uses_current_session_once_even_without_bridge(self):
        import pc_status
        import remote_streaming
        for mode in ('game','wayland','x11','transition'):
            with (tempfile.TemporaryDirectory() as home,
                  patch.dict(os.environ,HOME=home,XDG_RUNTIME_DIR=home),
                  patch.object(pc_status,'steam_running',return_value=False) as running,
                  patch.object(remote_streaming,'session_kind',return_value=mode),
                  patch.object(subprocess,'run',return_value=SimpleNamespace(returncode=0)) as run):
                if mode=='transition':
                    with self.assertRaises(bridge.UserError):
                        pc_status.launch_steam()
                    run.assert_not_called()
                    continue
                self.assertTrue(pc_status.launch_steam()['pending'])
                self.assertTrue(pc_status.steam_starting())
                pc_status.launch_steam()
                running.return_value=True
                self.assertNotIn('pending',pc_status.launch_steam())
                run.assert_called_once()
                self.assertEqual(run.call_args.args[0][-1],'/usr/bin/steam')

    def test_completion_requires_a_continuous_observation(self):
        queue = bridge.Queue()
        queue.observe(state(idle=True),set())
        queue.observe(state(row(working=True),row(43)),set())
        queue.observe(state(row(),row(43),paused=True),{42})
        self.assertEqual(len(queue.events['download+']),1)
        self.assertFalse(queue.events['finished+'])
        queue.observe(state(row(working=True),row(43)),{42})
        queue.observe(state(row(complete=True),row(43,working=True)),{42})
        self.assertFalse(queue.events['allFinished+'])
        end = state(row(complete=True),row(43,complete=True),idle=True)
        queue.observe(end,{42})
        self.assertFalse(queue.events['allFinished+'])
        for _ in range(3):
            queue.observe(end,{42,43})
        self.assertEqual([len(queue.events[e]) for e in bridge.EVENTS],[2,2,1])
        self.assertEqual(end['activity'],'inactive')

    def test_missing_failed_cancelled_and_reconnected(self):
        for interruption in (state(row(error=True)), state(idle=True), {'downloads':None}):
            queue = bridge.Queue()
            queue.observe(state(row(working=True)),{42})
            queue.observe(interruption,{42})
            queue.observe(state(row(complete=True),idle=True),{42})
            self.assertFalse(queue.events['finished+'])
            self.assertFalse(queue.events['allFinished+'])
        worker = bridge.Worker()
        worker.update(dict(context='one',state=state(row(working=True)),items=[dict(id=42,installed=True)]))
        worker.update(dict(context='two',state=state(row(complete=True),idle=True),items=[dict(id=42,installed=True)]))
        self.assertFalse(worker.queue.events['allFinished+'])
        worker.updated -= 15
        with self.assertRaises(bridge.UserError):
            worker.handle({})

    def test_license_blocks_completion_and_idle_until_resolved(self):
        queue = bridge.Queue()
        queue.observe(state(row(working=True)),set())
        end = dict(state(row(complete=True),idle=True),awaiting={'id':43})
        queue.observe(end,{42})
        self.assertEqual(end['activity'],'pending')
        queue.observe(state(row(complete=True),idle=True),{42})
        self.assertFalse(queue.events['allFinished+'])

    def test_download_notices_share_queue_and_delivery_state(self):
        import remote_push as push
        self.assertNotIn('steam',push.categories(['control']))
        self.assertIn('steam',push.categories(['steam-view']))
        worker = bridge.Worker()
        subscription = dict(since=time.time()-1,state={})
        def collect(*rows,idle=False,context='a',license=None,paused=False):
            worker.update(dict(context=context,state=dict(state(*rows,idle=idle,paused=paused),
                status='Connected',awaiting=license),items=[dict(id=r['id'],installed=True,ready=True) for r in rows]))
            facts=dict(boot='boot',steam=worker.handle({}))
            self.assertFalse(list(push.events('phone',subscription,set(),time.time(),facts)))
            return [body for _,body,_,_ in push.events('phone',subscription,{'steam'},time.time(),facts)]
        a,b = dict(row(complete=True),name='First'),dict(row(43,complete=True),name='Second')
        self.assertFalse(collect(row(working=True),row(43)))
        self.assertEqual(collect(a,row(43,working=True)),['First downloaded.'])
        self.assertFalse(collect(a,b))
        self.assertEqual(collect(a,b,idle=True),['Second downloaded. Steam queue complete.'])
        self.assertFalse(collect(a,b,idle=True))
        self.assertFalse(collect(a,b,idle=True,context='restart'))
        wizard = dict(id=45,name='Third')
        self.assertEqual(collect(license=wizard),['Third needs license acceptance in Steam.'])
        self.assertFalse(collect(license=wizard,context='restart'))
        for i,interrupted in enumerate(([],[row(error=True)],[row()])):
            self.assertFalse(collect(row(working=True),context=str(i)))
            self.assertFalse(collect(*interrupted,context=str(i),paused=i==2,idle=True))
            self.assertFalse(collect(a,context='restart',idle=True))

    def test_dashboard_defaults_and_visibility(self):
        import desktop_tools
        old = desktop_tools.validate({'metrics':['gpu']})
        self.assertTrue(old['showStatus'] and old['showSteam'])
        saved = desktop_tools.validate(dict(old,showSteam=False))
        self.assertFalse(saved['showSteam'])
        self.assertEqual(saved['metrics'],['gpu'])

    def test_closed_operations_and_scope_matrix(self):
        for command in [dict(action='eval'),dict(action='install',id=1,folder='../'),
                        dict(action='pauseAll',js='code'),dict(action='uninstall',id=1),
                        dict(action='cancel',id=1,confirmed=1),dict(action='pause',id=True),
                        dict(action='move',index=-1,id=3),dict(action='resume',id=2**32)]:
            with self.assertRaises(bridge.UserError):
                bridge.validate(command)
        for action,scopes in [('pauseAll',{'steam-downloads'}),('install',{'steam-install'}),
                              ('uninstall',{'steam-uninstall'}),('cancel',{'steam-downloads','steam-uninstall'})]:
            command = dict(action=action)
            if action!='pauseAll':
                command['id']=42
            if action=='install':
                command['folder']=0
            if action in bridge.DESTRUCTIVE:
                command['confirmed']=True
            scopes.add('steam-view')
            self.assertEqual(bridge.validate(command,scopes),command)
            for grant in scopes:
                with self.assertRaises(PermissionError):
                    bridge.validate(command,scopes-{grant})

    def test_destructive_operations_are_not_generic_removal(self):
        worker=bridge.Worker()
        for running in (True,False):
            worker.update(dict(context='one',state=state(row()),items=[dict(id=42,installed=True,running=running)]))
            for action in ('cancel','uninstall'):
                with self.assertRaises(bridge.UserError):
                    worker.handle(dict(command=dict(action=action,id=42,confirmed=True)))

    def test_real_private_socket_command_reply_and_context_loss(self):
        if not os.getuid():
            self.skipTest('The bridge requires a desktop user')
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ,HOME=home,XDG_RUNTIME_DIR=home):
            with subprocess.Popen([sys.executable,'-B',str(SRC_DIR/'steam_bridge.py'),'worker'],
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as proc:
                def publish(context='a',**kwargs):
                    print(json.dumps(dict(context=context,state=state(paused=True),items=[],**kwargs)),file=proc.stdin,flush=True)
                try:
                    publish()
                    path=bridge.directory()/'bridge'
                    for _ in range(100):
                        if path.is_socket():
                            break
                        time.sleep(.025)
                    self.assertEqual(path.stat().st_mode&0o777,0o600)
                    self.assertEqual(path.parent.stat().st_mode&0o777,0o700)
                    self.assertTrue(bridge.request()['paused'])
                    with ThreadPoolExecutor(1) as pool:
                        for lose in (False,True):
                            future=pool.submit(bridge.request,dict(action='pauseAll'))
                            import select
                            self.assertTrue(select.select([proc.stdout],[],[],3)[0])
                            sent=json.loads(proc.stdout.readline())
                            self.assertFalse(future.done())
                            if lose:
                                publish('b')
                                with self.assertRaises(bridge.UserError):
                                    future.result(timeout=3)
                            else:
                                publish(reply=sent['ticket'],error='')
                                self.assertIn('message',future.result(timeout=3))
                finally:
                    proc.stdin.close()
                    proc.wait(timeout=4)
                self.assertFalse(path.exists())

    def test_decky_worker_identity_and_lifecycle(self):
        plugin=SRC_DIR/'decky/bazzitecompanionmanager/main.py'
        with patch.dict(sys.modules,decky=SimpleNamespace()):
            instance=runpy.run_path(str(plugin))['Plugin']()
        details=SimpleNamespace(pw_dir='/home/test',pw_uid=1234,pw_gid=4321)
        async def run():
            with patch.object(instance,'_target_user',return_value=details), patch.object(os,'geteuid',return_value=0), \
                 patch.object(asyncio,'create_subprocess_exec') as create:
                from unittest.mock import Mock, AsyncMock
                child=Mock(returncode=None,wait=AsyncMock(),stdin=Mock(drain=AsyncMock()))
                create.return_value=child
                for _ in range(2):
                    self.assertTrue(await instance.steam_state({'context':'a','items':[],'state':{}}))
                create.assert_awaited_once()
                self.assertEqual(create.call_args.kwargs['user'],1234)
                self.assertEqual(create.call_args.kwargs['extra_groups'],[])
                self.assertFalse(await instance.steam_next('b'))
                await instance._unload()
                child.stdin.close.assert_called_once()
        asyncio.run(run())

    def test_adapter_local_events_finalization_and_paused_reorder(self):
        try:
            import gi
            gi.require_version('JavaScriptCore','6.0')
            from gi.repository import JavaScriptCore
        except (ValueError,ImportError):
            self.skipTest('JavaScriptCore unavailable')
        source=(SRC_DIR/'decky/bazzitecompanionmanager/dist/index.js').read_text()
        adapter=source[source.index('function steamAdapter()'):source.index('let steam;')]
        ctx=JavaScriptCore.Context()
        ctx.evaluate("""
            const calls=[], packets=[], timers=[];
            let unsubscribed=0, items, overview, receive;
            const setTimeout=(fn,ms)=>{if(ms===240)Promise.resolve().then(fn);else timers.push(fn);return 1};
            const clearTimeout=()=>{}, sub=()=>({unregister:()=>unsubscribed++});
            const api={callable:k=>k==='steam_state'?async packet=>{packets.push(packet);return true;}
              :()=>new Promise(resolve=>receive=resolve)};
            const app={appid:42,display_name:'Test',app_type:1,BIsOwned:()=>true,BIsBorrowed:()=>false,
              per_client_data:[{clientid:'0',installed:true,display_status:23}]};
            const detail={appid:42,active:true,queue_index:1,completed:true,completed_time:0,update_result:0,
              update_type_info:[{progress:[{},{},{bytes_total:800,bytes_in_progress:800}]}]};
            const live={remote_client_id:0,update_appid:42,paused:true,update_state:'Finalizing',overall_percent_complete:100};
            const announce=()=>items(true,[{remote_client_id:88,item_data:[]},{remote_client_id:0,item_data:[detail,{...detail,appid:44,queue_index:detail.queue_index===1?0:1}]}]);
            const window={appStore:{allApps:[app]},SteamClient:{Downloads:{
              RegisterForDownloadItems:fn=>{items=fn;announce();return sub()},
              RegisterForDownloadOverview:fn=>{overview=fn;fn(live);return sub()},
              SetQueueIndex:(id,index,local)=>{calls.push([id,index,local]);detail.queue_index=index;live.paused=false;announce()},
              EnableAllDownloads:(enabled,local)=>{calls.push([enabled,local]);live.paused=!enabled;overview(live)}
            }}};
        """+adapter+"""
            let wizard=14,opened=0,folder=0,show,removals=0;
            window.SteamClient.InstallFolder={GetInstallFolders:()=>[{nFolderIndex:0,bIsMounted:true,strDriveName:'/cef_user_data',bIsDefaultFolder:true,nFreeSpace:'2147483648'}]};
            window.SteamClient.Installs={
              OpenUninstallWizard:(ids,local,confirm)=>{
                if(ids.length!==1||ids[0]!==42||local!=='0'||!confirm)throw Error();
                removals++;app.per_client_data[0].installed=false;
                items(true,[{remote_client_id:0,item_data:[]}]);
              },
              RegisterForShowInstallWizard:fn=>{show=fn;return sub()},
              GetInstallManagerInfo:()=>({eInstallState:wizard,rgApps:[{nAppID:42}],iInstallFolder:folder,
                nDiskSpaceRequired:12,nDiskSpaceAvailable:20}),
              OpenInstallWizard:()=>{opened++;wizard=7},SetInstallFolder:f=>folder=f,
              CancelInstall:()=>wizard=16,ContinueInstall:()=>{wizard=14;announce()}
            };
            const instance=steamAdapter();
        """,-1)
        def run(js):
            result=ctx.evaluate(js,-1)
            self.assertIsNone(ctx.get_exception(),ctx.get_exception() and ctx.get_exception().to_string())
            return result.to_boolean()
        self.assertTrue(run("""packets[0].state.downloads[0].done===800&&
          !packets[0].state.downloads[0].complete&&packets[0].items.length===1"""))
        run("""receive({ticket:'t',context:packets[0].context,expires:Date.now()+1000,
                 command:{action:'move',id:42,index:0}})""")
        self.assertTrue(run("""JSON.stringify(calls)==='[[42,0,"0"],[false,"0"]]'&&
          packets.some(p=>p.reply==='t'&&!p.error&&p.state.paused)"""))
        run("""Object.assign(detail,{active:false,queue_index:-1,completed_time:6});
          Object.assign(live,{paused:false,update_appid:0,update_state:'None'});announce();overview(live);
          while(timers.length)timers.shift()()""")
        self.assertTrue(run('packets.at(-1).state.downloads.find(r=>r.id===42).complete'))
        run("""detail.update_error='disk write failed';announce();while(timers.length)timers.shift()()""")
        self.assertTrue(run('!packets.at(-1).state.downloads.find(r=>r.id===42).complete'))
        for code in (2,4):
            run(f"""Object.assign(detail,{{completed:false,paused:true,update_error:'',update_result:{code}}});
                  announce();while(timers.length)timers.shift()()""")
            self.assertTrue(run("!packets.at(-1).state.downloads.find(r=>r.id===42).error"))
        self.assertTrue(run('packets.at(-1).state.folders.some(f=>f.name==="Library 1"&&f.free===2147483648&&f.primary)'))
        for build,expected in [(0,'true'),(101,'false')]:
            run(f'''Object.assign(detail,{{buildid:{build},target_buildid:102}});
                  announce();while(timers.length)timers.shift()()''')
            self.assertTrue(run(f'packets.at(-1).state.downloads.find(r=>r.id===42).cancelable==={expected}'))
        for build,expected in [(101,0),(0,1)]:
            run(f'''detail.buildid={build};announce();
                receive({{ticket:'cancel',context:packets[0].context,expires:Date.now()+1000,
                         command:{{action:'cancel',id:42,confirmed:true}}}})''')
            self.assertTrue(run(f'removals==={expected}'))
        self.assertTrue(run("packets.at(-1).reply==='cancel'&&!packets.at(-1).error"))
        run('show({eInstallState:8,currentAppID:42});while(timers.length)timers.shift()()')
        self.assertTrue(run('packets.at(-1).state.awaiting.name==="Test"'))
        run('show({eInstallState:0});while(timers.length)timers.shift()()')
        self.assertTrue(run('!packets.at(-1).state.awaiting'))
        for code in (14,15,16,8):
            run(f"""wizard={code};app.per_client_data[0].installed=false;
                items(true,[{{remote_client_id:0,item_data:[]}}]);
                receive({{ticket:'t{code}',context:packets[0].context,expires:Date.now()+1000,
                         command:{{action:'install',id:42,folder:0}}}})""")
            self.assertTrue(run(f"packets.at(-1).reply==='t{code}'&&packets.at(-1).error==='{('busy' if code==8 else '')}'"))
        self.assertTrue(run('instance.stop();opened===3&&unsubscribed===3'))
