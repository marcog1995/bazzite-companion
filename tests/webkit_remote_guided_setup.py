"""Exercise Remote guided setup using the same Manager WebKit API fixtures."""
from pathlib import Path
import sys
from webkit_manager_smoke import FIXTURE, browser_script, wait_for, Gtk, WebKit


def run(screenshots=None):
    root = Path(__file__).resolve().parents[1]
    html = (root/'sources/ui.html').read_text()
    for placeholder, name in (('__DISPLAY_LAYOUT__','display-layout.js'),
                              ('__COMPANION_TOOLS__','companion.js'),('__INTEGRATIONS__','integrations.js')):
        html = html.replace(placeholder,(root/'remote/public'/name).read_text())
    html = html.replace('/* SHARED_UI */',(root/'remote/public/styles.css').read_text().split('/* Shared guide and setup components */')[1])
    fixture = FIXTURE + '''<script>
    let savedSetup={connection:'',streaming:'ask',pairingSkipped:false,dismissed:false,remindAfter:0};
    let guidedDevices=[],sunshinePresent=false,sunshinePending=false,remotePresent=true;
    let guidedReboot=false,nativeSunshineStaged=false;
    for(const kind of Object.keys(remoteStates))remoteStates[kind]={configured:false,enabled:false,state:'Not Configured'};
    const guidedFetch=window.fetch;
    window.fetch=async(path,opts={})=>{
      const body=JSON.parse(opts.body||'{}');
      if(path==='/api/manager/remote-setup'){
        if(opts.body)savedSetup={...body};
        return Response.json(savedSetup);
      }
      if(path==='/api/manager/devices')return Response.json({devices:guidedDevices,fileTransfer:true});
      if(path==='/api/system/reboot'){guidedReboot=body.confirmed;return Response.json({});}
      if(body.operation==='connection-http'){
        remoteStates.http={configured:true,enabled:true,state:'Active',address:'http://192.168.10.2:8765/',interface:'fixture'};
        return Response.json({});
      }
      const res=await guidedFetch(path,opts);
      if(path==='/api/state'){
        const data=await res.json();data.components['bcm-remote']=remotePresent;
        data.systemDependencies.entries.find(entry=>entry.id==='sunshine').status=sunshinePending?'pending-install':sunshinePresent?'installed':'missing';
        data.httpsSetupPending=fixtureHttpsDraft.requested===true;
        if(nativeSunshineStaged)data.reboot={required:true,pendingInstall:['Sunshine']};
        return Response.json(data);
      }
      if(path.startsWith('/api/lan/remote/status')||path==='/api/lan/remote'&&!opts.body){
        const data=await res.json();data.installed=remotePresent;data.devices=guidedDevices;data.guidedSetup=savedSetup;
        if(data.streaming){data.streaming.installed=sunshinePresent;data.streaming.inputReady=true;}
        return Response.json(data);
      }
      return res;
    };
    </script>'''
    view = WebKit.WebView(network_session=WebKit.NetworkSession.new_ephemeral())
    window = Gtk.Window(default_width=1180,default_height=820,child=view)
    window.present()
    view.load_html(html.replace('__SESSION_TOKEN__','fixture').replace('__CONTROLLER_GLYPHS__','{}').replace('<head>','<head>'+fixture,1),'http://127.0.0.1:9/')
    js = browser_script(view)

    def check(expression):
        wait_for(lambda:js("return typeof $!=='undefined'&&Boolean("+expression+')')=='true')

    def click(element):
        js(f'$("{element}").click();return true;')

    def check_summary_layout():
        # Every state label stays on a single line, with consistent badge and detail alignment.
        assert js("""
          const rows=[...$('guidedSummary').children];
          if(rows.length!==4)return false;
          const bounds=$('guidedSummary').getBoundingClientRect();
          const badges=rows.map(row=>row.querySelector('.badge').getBoundingClientRect());
          return rows.every((row,index)=>{
            const badge=row.querySelector('.badge'),name=row.querySelector('strong'),note=row.querySelector('.mini-note');
            const range=document.createRange();range.selectNodeContents(badge);
            const rect=badges[index],title=name.getBoundingClientRect(),detail=note.getBoundingClientRect();
            return range.getClientRects().length===1 && badge.scrollWidth<=badge.clientWidth+1 &&
              title.right<=rect.left+1 && Math.abs(rect.right-badges[0].right)<1 &&
              Math.abs(detail.left-title.left)<1 && detail.top>=Math.max(title.bottom,rect.bottom)-1 &&
              detail.right<=bounds.right && note.scrollWidth<=note.clientWidth+1;
          });
        """)=='true'

    def capture(name):
        if screenshots is None:
            return
        done=[]
        view.get_snapshot(WebKit.SnapshotRegion.VISIBLE,WebKit.SnapshotOptions.NONE,None,
            lambda widget,reply:done.append(widget.get_snapshot_finish(reply).save_to_png(str(screenshots/name))))
        wait_for(lambda:done)

    check("!$('guidedReminder').hidden && $('guidedReminderOpen').textContent==='Set up Remote'")
    click('guidedReminderOpen')
    check("guidedDialog.open&&guidedStep===1&&guidedState.connection==='http'&&guidedDialog.getBoundingClientRect().width>0")
    js("$('guidedConnection').value='tailscale';$('guidedConnection').dispatchEvent(new Event('change'));return true;")
    check("guidedState.connection==='tailscale'&&!document.querySelector('[data-remote-connection=tailscale]').hidden")
    js("$('guidedConnection').value='https';$('guidedConnection').dispatchEvent(new Event('change'));return true;")
    check("guidedState.connection==='https'&&!document.querySelector('[data-remote-connection=https]').hidden&&document.querySelector('[data-remote-connection=http]').hidden")
    js("$('guidedConnection').value='http';$('guidedConnection').dispatchEvent(new Event('change'));return true;")
    check("guidedState.connection==='http'&&!guidedBusy")
    js("document.querySelector('[data-connection-action=connection-http]').click();return true;")
    check("remoteConnection.status.http.state==='Active'&&!remoteConnectionBusy")
    click('guidedNext');check('guidedStep===2&&!guidedBusy')
    click('guidedWantStreaming');check("guidedState.streaming==='requested'&&!$('guidedRepairStreaming').hidden")
    # Simulate staged Sunshine and reopening Manager after losing its UI state.
    js("sunshinePending=true;await loadState();return true;")
    click('guidedRefresh');check("!guidedBusy&&$('guidedStreamingStatus').textContent.includes('Restart')")
    click('guidedNext');check('guidedStep===3&&!guidedBusy')
    click('remoteInvite');check("$('remoteCode').value.length===43")
    js("guidedDevices=[{id:'new',name:'New phone',realm:'http',scopes:['configuration']}];pushLocalChange(['remote-devices.json']);return true;")
    check("$('guidedPairStatus').textContent.includes('paired')&&!$('remoteCode').value")
    click('guidedNext');check("guidedStep===4&&!$('guidedRestart').hidden&&$('guidedSummary').textContent.includes('Restart required')")
    check_summary_layout()
    js("window.confirm=()=>false;$('guidedRestart').click();return true;")
    check("!guidedBusy&&!guidedReboot")
    js("window.confirm=()=>true;$('guidedRestart').click();return true;")
    check("!guidedBusy&&guidedReboot")
    click('guidedNext');check('!guidedDialog.open&&guidedMounts.length===0')
    js("guidedState=null;tab('overview');await refreshConnectionStatus();return true;")
    check("$('guidedReminderOpen').textContent==='Restart Required'&&!$('guidedReminder').hidden")
    js("sunshinePending=false;sunshinePresent=true;nativeSunshineStaged=true;await loadState();return true;")
    check("!$('guidedReminder').hidden&&$('guidedReminderOpen').textContent==='Restart Required'")
    js("nativeSunshineStaged=false;await loadState();return true;")
    click('guidedReminderOpen');check('guidedDialog.open&&guidedStep===2&&!guidedBusy')
    # A failed Sunshine operation can be retried, or skipped explicitly.
    js("streamingFailure=true;$('remoteStreamingSetup').click();return true;")
    check('!!finishStreamingCheck')
    js('finishStreamingCheck();return true;')
    check("!remoteStreamingOperation&&$('guidedStreamingStatus').textContent.includes('denied')")
    click('guidedSkipStreaming');check("guidedStep===3&&savedSetup.streaming==='skipped'&&!guidedBusy")
    click('guidedNext');check('guidedStep===4&&!guidedBusy')
    click('guidedNext');check('!guidedDialog.open&&guidedMounts.length===0')
    js("tab('overview');await refreshConnectionStatus();return true;")
    check("$('guidedReminder').hidden")
    # Temporary network loss retains existing configuration, paired devices and skip choices.
    js("remoteStates.http.state='Unavailable';await refreshConnectionStatus();return true;")
    check("$('guidedReminder').hidden")
    # A separate pairing skip remains effective when no device is connected.
    js("guidedDevices=[];tab('remote-connections');return true;")
    click('guidedOpen');check('guidedDialog.open&&guidedStep===3')
    click('guidedSkipPairing');check("guidedStep===4&&savedSetup.pairingSkipped&&$('guidedSummary').textContent.includes('Skipped')")
    click('guidedNext');check('!guidedDialog.open&&guidedMounts.length===0')
    js("tab('overview');await refreshConnectionStatus();return true;")
    check("$('guidedReminder').hidden")
    # Manual setup compatibility and reminder choices.
    js("guidedDevices=[{id:'manual',name:'Existing phone',realm:'http',scopes:['configuration']}];return true;")
    js("savedSetup={...guidedDefaults};guidedState=null;await refreshConnectionStatus();return true;")
    check("$('guidedReminder').hidden")
    # Reproduce the reported completed Tailscale summary with all four services ready.
    js("""
      remoteStates.tailscale={configured:true,enabled:true,state:'Active',address:'https://fixture-pc.example.ts.net:8443/'};
      remoteStates.http={configured:false,enabled:false,state:'Not Configured'};
      guidedDevices=[{id:'tailnet-phone',name:'Existing phone',realm:'https',scopes:['configuration','streaming']}];
      sunshinePresent=true;streamingConfigured=true;remoteStreamingError='';managedSunshineRunning=false;
      savedSetup={...guidedDefaults,connection:'tailscale',streaming:'requested'};guidedState=null;
      tab('remote-connections');return true;
    """)
    click('guidedOpen');check("guidedDialog.open&&guidedStep===4&&!guidedBusy")
    check("[...$('guidedSummary').querySelectorAll('.badge')].every(badge=>badge.textContent==='Completed')")
    check("$('guidedClose').hidden&&!$('guidedNext').hidden")
    js("document.documentElement.dataset.theme='dark';return true;")
    check_summary_layout();capture('guided-summary-dark.png')
    # Exercise long hostnames and the small native window at enlarged UI scale.
    window.set_default_size(900,680)
    view.set_zoom_level(1.5)
    js("""
      document.documentElement.dataset.theme='light';
      remoteConnection.status.tailscale.address='https://'+('a'.repeat(63))+'.'+('b'.repeat(63))+'.example.ts.net:8443/';
      renderGuidedSetup();return true;
    """)
    check("innerWidth<700")
    check_summary_layout();capture('guided-summary-light-zoomed.png')
    view.set_zoom_level(1)
    window.set_default_size(1180,820)
    click('guidedNext');check('!guidedDialog.open&&guidedMounts.length===0')
    js("savedSetup={...guidedDefaults};guidedState=null;tab('overview');return true;")
    js("guidedDevices=[];await refreshConnectionStatus();return true;")
    check("!$('guidedReminder').hidden")
    click('guidedRemindLater');check("savedSetup.remindAfter>Date.now()/1000&&$('guidedReminder').hidden")
    js("savedSetup.remindAfter=0;guidedState=null;await refreshConnectionStatus();return true;")
    click('guidedDismiss');check("savedSetup.dismissed&&$('guidedReminder').hidden")
    js("tab('remote-connections');return true;")
    click('guidedOpen');check('guidedDialog.open')
    click('guidedClose');check('!guidedDialog.open&&guidedMounts.length===0')
    check("$('remoteConnections').closest('#remote-connections')&&$('remotePairDevice').closest('#remote-paired')&&$('remoteStreamingServices').closest('#remote-streaming')")
    js("remotePresent=false;tab('overview');await loadState();await refreshConnectionStatus();return true;")
    check("$('guidedReminder').hidden&&$('guidedOpen').hidden&&!window.__pageErrors.length")
    print('WebKitGTK verified guided connection selection, interrupted setup, reboot recovery, pairing, optional streaming skip, manual configuration and reminder choices.')
    window.destroy()


if __name__=='__main__':
    Gtk.init()
    output=Path(sys.argv[1]) if len(sys.argv)>1 else None
    if output:
        output.mkdir(parents=True,exist_ok=True)
    run(output)
