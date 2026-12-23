"""Exercise the shared Manager component dialog using isolated API fixtures."""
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
    view = WebKit.WebView(network_session=WebKit.NetworkSession.new_ephemeral())
    window = Gtk.Window(default_width=1180,default_height=820,child=view)
    window.present()
    view.load_html(html.replace('__SESSION_TOKEN__','fixture').replace('__CONTROLLER_GLYPHS__','{}').replace('<head>','<head>'+FIXTURE,1),
                   'http://127.0.0.1:9/')
    js = browser_script(view)
    wait_for(lambda:js("return !!document.querySelector('#componentInventory [data-installed=\"system-features\"]')")=='true')
    js('''
      window.componentCalls=[];window.operationOutcome='success';window.componentJob=null;
      window.setInstalled=(id,present,partial=false)=>{Object.assign(fixturePackages[id],{installed:present,partial,health:present?'healthy':'not-installed'});if(id==='bcm-remote')fixtureModules[id]=present;};
      let setupChoices={connection:'',streaming:'ask',pairingSkipped:false,dismissed:false,remindAfter:0};
      setInstalled('bcm-remote',true);setInstalled('decky',true);setInstalled('input-controller',true);
      setInstalled('input-keyboard',false,true);setInstalled('input-ssh',false);
      const original=window.fetch;
      window.fetch=async(path,options={})=>{
        const body=JSON.parse(options.body||'{}');
        if(path==='/api/manager/remote-setup'){if(options.body)setupChoices=body;return Response.json(setupChoices);}
        if(['/api/install/preview','/api/install/start','/api/install/uninstall/preview','/api/install/uninstall/start'].includes(path)){
          componentCalls.push({path,body});
          const removing=path.includes('/uninstall/');
          if(body.components.includes('system-features'))throw Error('Required core cannot be selected');
          if(removing&&body.components.includes('input-controller')&&fixturePackages.decky.installed&&!body.components.includes('decky'))
            return Response.json({error:'Controller Input is required by Decky Plugin. Select the dependent component too.'},{status:400});
          if(path.endsWith('/preview'))return Response.json({components:body.components,removalToken:'reviewed',output:'Fixture operation plan',dependencies:[],services:[]});
          if(!body.confirmed||removing&&body.removalToken!=='reviewed')throw Error('Missing confirmation');
          componentJob={removing,components:body.components,outcome:operationOutcome};
          return Response.json({jobToken:'component-fixture',message:'Working'});
        }
        if(path==='/api/install/job?token=component-fixture'){
          const {removing,components,outcome}=componentJob;
          if(outcome!=='cancelled')for(const [index,id] of components.entries()){
            if(outcome==='partial'&&index>0)continue;
            setInstalled(id,!removing);
          }
          componentJob=null;
          return Response.json({finished:true,success:outcome==='success',cancelled:outcome==='cancelled',exitCode:outcome==='success'?0:1,output:outcome});
        }
        if(path==='/api/launcher/install'){fixtureApplication=true;return Response.json({message:'Installed'})}
        return original(path,options);
      };
      document.querySelector('[data-tab=install]').click();return true;
    ''')

    def click(selector):
        js(f'document.querySelector({selector!r}).click();return true;')

    def open_dialog():
        click('#manageComponents')
        wait_for(lambda:js('return wizard.open&&!wizardLoading&&wizardStep===2')=='true')
        assert js("return wizardMode==='install' && !selectedComponents().length && $('installPreview').disabled")=='true'

    def close_dialog():
        click('#wizardDone' if js('return wizardStep')=='5' else '#wizardCancel')
        wait_for(lambda:js('return !wizard.open&&!wizardLoading')=='true')
        js('await new Promise(r=>setTimeout(r,80));return true;')

    def capture(name):
        if not screenshots:
            return
        done=[]
        view.get_snapshot(WebKit.SnapshotRegion.VISIBLE,WebKit.SnapshotOptions.NONE,None,
            lambda widget,reply:done.append(widget.get_snapshot_finish(reply).save_to_png(str(screenshots/(name+'.png')))))
        wait_for(lambda:done)
        assert done[0]

    def select(*ids):
        for id in ids:
            assert js(f"return !document.querySelector('[data-package={id}]').disabled")=='true'
            click(f'[data-package={id}]')

    def review():
        click('#installPreview')
        wait_for(lambda:js('return wizardStep===3')=='true')

    def apply(outcome='success'):
        js(f"operationOutcome='{outcome}';return true;")
        click('#installNow')
        wait_for(lambda:js('return wizardStep===5&&!wizardBusy')=='true')

    open_dialog()
    assert js("return $('requiredPackage').textContent.includes('Required') && !$('requiredPackage').querySelector('input') && wizard.querySelectorAll('[data-package]').length===5")=='true'
    assert js("return document.querySelector('[data-package=bcm-remote]').disabled && document.querySelector('[data-installed=input-keyboard]')?.textContent.includes('Partially installed')")=='true'
    click('#installAll')
    assert js("return selectedComponents().join(',')==='input-keyboard,input-ssh'")=='true'
    capture('manager-install')
    click('[data-component-mode=remove]')
    assert js("return !selectedComponents().length && $('installPreview').disabled && document.querySelector('[data-package=input-ssh]').disabled")=='true'
    click('#installAll')
    assert js("return selectedComponents().join(',')==='bcm-remote,decky,input-controller,input-keyboard'")=='true'
    capture('manager-remove')
    click('[data-component-mode=install]')
    assert js("return !selectedComponents().length && !componentCalls.length")=='true'
    select('input-ssh');review();apply()
    assert js("return fixturePackages['input-ssh'].installed && fixturePackages.decky.installed && $('wizardResultTitle').textContent==='Installation completed'")=='true'
    close_dialog()
    open_dialog()
    select('input-keyboard');review();apply()
    assert js("return fixturePackages['input-keyboard'].installed && !fixturePackages['input-keyboard'].partial")=='true'
    close_dialog()
    open_dialog();click('[data-component-mode=remove]')
    select('input-controller');click('#installPreview')
    wait_for(lambda:js("return !$('wizardError').hidden && $('wizardError').textContent.includes('required by Decky')")=='true')
    assert js('return wizardStep===2 && !componentJob')=='true'
    click('#clearPackages');select('input-ssh');review()
    assert js("return $('wizardReview').textContent==='SSH Commands' && $('installNow').textContent==='Confirm Removal'")=='true'
    capture('manager-confirm-removal')
    apply();assert js("return !fixturePackages['input-ssh'].installed && fixturePackages['input-keyboard'].installed && $('wizardResults').textContent.includes('Removed')")=='true'
    close_dialog()
    open_dialog();click('[data-component-mode=remove]');select('decky','input-controller');review();apply('cancelled')
    assert js("return $('wizardResultTitle').textContent==='Removal cancelled' && fixturePackages.decky.installed && fixturePackages['input-controller'].installed")=='true'
    close_dialog()
    open_dialog();click('[data-component-mode=remove]');select('decky','input-controller');review();apply('partial')
    assert js("return !fixturePackages.decky.installed && fixturePackages['input-controller'].installed && $('wizardResults').textContent.includes('Removed') && $('wizardResults').textContent.includes('Removal incomplete')")=='true'
    close_dialog()
    open_dialog();click('[data-component-mode=remove]');select('input-controller','input-keyboard');review();apply()
    assert js("return !fixturePackages['input-controller'].installed && !fixturePackages['input-keyboard'].installed && fixturePackages['bcm-remote'].installed")=='true'
    close_dialog()
    open_dialog();select('input-controller','input-keyboard','input-ssh');review();apply('partial')
    assert js("return fixturePackages['input-controller'].installed && !fixturePackages['input-keyboard'].installed && $('wizardResults').textContent.includes('Failed')")=='true'
    close_dialog()
    open_dialog();select('input-keyboard','input-ssh');review();apply()
    assert js("return fixturePackages['input-keyboard'].installed && fixturePackages['input-ssh'].installed && fixturePackages['system-features'].installed")=='true'
    close_dialog()
    # The current state is fetched on every opening, even if an external change
    # occurred while the dialog was closed.
    js("setInstalled('input-ssh',false);fixtureDeckyLoader=false;return true")
    open_dialog()
    assert js("return !document.querySelector('[data-package=input-ssh]').disabled && document.querySelector('[data-package=decky]').disabled")=='true'
    close_dialog()
    js("fixtureApplication=false;setInstalled('bcm-remote',false);await loadState();return true")
    click('#installKdeLauncher')
    wait_for(lambda:js('return wizard.open&&!wizardLoading&&wizardFresh&&wizardStep===1')=='true')
    click('#wizardNext')
    assert js("return $('componentMode').hidden && !$('installPreview').disabled && $('installPreview').textContent==='Review'")=='true'
    select('bcm-remote');review();apply()
    assert js("return !$('wizardStartRemote').hidden && $('wizardDone').textContent==='Configure Later' && fixtureApplication && $('wizardResultTitle').textContent==='Installation completed' && !!$('resetPanel') && !$('removeComponentsPanel') && !window.__pageErrors.length")=='true'
    click('#wizardStartRemote')
    wait_for(lambda:js('return !wizard.open&&guidedDialog.open')=='true')
    click('#guidedClose')
    wait_for(lambda:js('return !guidedDialog.open&&guidedMounts.length===0')=='true')
    print('WebKitGTK verified component modes, single and multiple install/removal, dependency refusal, cancellation, partial results, fresh state and first-run installation.')
    window.destroy()


if __name__=='__main__':
    Gtk.init()
    output=Path(sys.argv[1]) if len(sys.argv)>1 else None
    if output:
        output.mkdir(parents=True,exist_ok=True)
    run(output)
