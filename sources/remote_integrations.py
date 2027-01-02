"""Scoped HTTPS automation grants. Execution stays in the Remote action gate."""
from user_errors import UserError
import hmac
import re
import secrets
import time
import uuid

import remote_access as access

FILE = access.INTEGRATIONS
AUTOMATIONS = 'automations.json'
PATH = '/bcm/v1/integrations/'
ADMIN = {'configuration', 'control', 'integrations'}


def action_binding(target,component,command,confirmation):
    return access.digest(ascii((target,component,command,confirmation)))


def registry(scopes, *, automation=False, reviewed_cec=False, include_aliases=True):
    import remote_sync
    import manager_actions
    import manager_components
    import manager_core
    catalog = remote_sync.catalog(reviewed_cec=True) if automation and reviewed_cec else remote_sync.catalog()
    aliases = {a['name']:a['target'] for a in catalog['aliases']}
    result = {}
    installed = manager_components.installed_components()
    import component_state
    disabled = set(component_state.read(manager_core.HOME)['disabled'])
    automations = None
    for group in catalog['groups']:
        if not include_aliases and group['id']=='aliases':
            continue
        for item in group['entries']:
            if (not item['runnable'] or item['component']=='clipboard' or not item.get('installed', True)
                    or item['custom'] and 'custom' not in scopes or not manager_components.component_enabled(item['component'],installed,disabled)):
                continue
            if item.get('steamCommand') and not {'steam-view','steam-downloads'}.issubset(scopes):
                continue
            if automation and not item.get('automatable',True):
                continue
            target = aliases.get(item['name']) if group['id']=='aliases' else None
            if group['id']=='aliases' and not target:
                continue
            # An alias may be reassigned without changing its public ID.
            binding = action_binding(target,item['component'],item['command'],item['confirm'])
            wrapper = False
            if item['custom']:
                name = target.removeprefix('custom:') if target else item.get('customAction','')
                argv = manager_actions.custom_script_command(name)
                if not argv:
                    continue
                wrapper = argv[0]==str(manager_core.CUSTOM_BIN/'bcm-automation.py')
                if automation:
                    binding = access.digest(ascii((binding,argv)))
                if wrapper:
                    if automations is None:
                        automations = access.read(access.ROOT/AUTOMATIONS,{})
                    row = automations.get(argv[1],{}) if len(argv)==3 else {}
                    # Explicit edits and new registrations require renewed grants.
                    if row.get('registration'):
                        binding = access.digest(ascii((binding,row['revision'])))
            apply = group['id']=='displays' and item['name'].startswith('Apply: ')
            name = 'Apply Display Profile · '+item['name'][7:] if apply else item['name']
            title = {'audio':'Audio','displays':'Display'}.get(group['id'],group['title'])
            short = item.get('shortCommand') or ''
            result[item['id']] = dict(id=item['id'], name=name, group=title,profileApply=apply,
                                      risk=bool(item['confirm']), binding=binding,
                                      aliases=[short] if short else [],
                                      transition=({'game':'game','plasma':'desktop'}.get(item['command'].split()[-1])
                                                  if item['component']=='session' and not item['custom']
                                                  and group['id']=='sessions' else None),
                                      safeAudio=item['component']=='audio' and not item['custom'] and not item['confirm'],
                                      cancelTimer=item.get('cancelTimer',False),
                                      power=item['component']=='power',wrapper=wrapper, alias=group['id']=='aliases')
    return result


def authority(owner):
    if not owner:
        return ['control','custom']
    device = access.devices().get(owner, {})
    scopes = device.get('scopes', [])
    if device.get('realm','https')!='https' or not ADMIN.issubset(scopes):
        raise PermissionError
    return scopes


def manage(data, owner=None, origin=None):
    operation = data.get('op','list')
    endpoints = [entry['endpoint'] for kind,entry in access.connections().items()
                 if kind in ('https','tailscale') and entry.get('enabled') and entry.get('app')
                 and entry.get('endpoint','').startswith('https://')]
    if origin:
        endpoints = [url for url in endpoints if url==origin]
    if operation=='probe' and not owner:
        from http.client import HTTPSConnection, HTTPException
        from urllib.parse import urlsplit
        if data.get('endpoint') not in endpoints or not isinstance(data.get('credential'),str) or not re.fullmatch(
                r'bcm_[a-f0-9]{32}\.[A-Za-z0-9_-]{43}',data['credential']):
            raise UserError('Select a configured HTTPS connection.')
        url = urlsplit(data['endpoint'])
        connection = HTTPSConnection(url.hostname,url.port or 443,timeout=6)
        try:
            connection.request('POST',PATH+'test',b'{}',{'Content-Type':'application/json',
                               'Authorization':'Bearer '+data['credential']})
            response = connection.getresponse()
            if response.status!=200 or response.read(64)!=b'{"ok": true}':
                raise UserError('Check whether this integration is enabled.')
        except (OSError,HTTPException):
            raise UserError('Check HTTPS reachability and certificate trust.') from None
        finally:
            connection.close()
        return {'ok':True}
    scopes = authority(owner)
    choices = registry(scopes) if operation in ('create','edit','list') else None
    secret = None
    with access.pairing_lock():
        authority(owner)
        path = access.ROOT / FILE
        state = access.read(path, {'enabled':False,'items':{}})
        items = state['items']
        key = data.get('id')
        if operation=='global' and owner is not None:
            raise PermissionError
        if operation=='global' and type(data.get('enabled')) is bool:
            if data['enabled'] and not endpoints:
                raise UserError('Enable HTTPS first.')
            state['enabled'] = data['enabled']
        elif operation not in ('list','global'):
            if operation=='create':
                if len(items)>=32:
                    raise UserError('Revoke an integration first.')
                key = uuid.uuid4().hex
                items[key] = dict(owner=owner,created=int(time.time()),enabled=True)
            if not isinstance(key,str) or key not in items or owner and items[key]['owner']!=owner:
                raise PermissionError
            row = items[key]
            if operation in ('create','edit'):
                actions = data.get('actions')
                platform = data.get('platform')
                name = data.get('name')
                if (not isinstance(name,str) or not name.strip() or len(name)>64 or not name.isprintable()
                        or platform not in ('Apple Shortcuts','Tasker','Generic HTTP')
                        or not isinstance(actions,list) or not 1<=len(actions)<=256
                        or any(not isinstance(a,str) or a not in choices for a in actions)):
                    raise UserError('Choose a name and available actions.')
                if any(choices[a]['risk'] for a in actions) and data.get('confirm') is not True:
                    raise UserError('Confirm disruptive actions.')
                row.update(name=name.strip(),platform=platform,actions={a:choices[a]['binding'] for a in actions})
            if operation in ('create','rotate'):
                if not state['enabled'] or not endpoints:
                    raise UserError('Enable HTTPS and integrations first.')
                secret = 'bcm_'+key+'.'+secrets.token_urlsafe(32)
                row['digest'] = access.digest(secret)
            elif operation=='revoke':
                del items[key]
            elif operation=='toggle' and type(data.get('enabled')) is bool:
                row['enabled'] = data['enabled']
            elif operation!='edit':
                raise UserError('Invalid integration operation.')
        elif operation!='list':
            raise UserError('Invalid integration operation.')
        if operation!='list':
            access.write(path,state)
        public = [dict(id=k,actions=list(r['actions']), **{f:r.get(f) for f in
                  ('name','platform','created','used','enabled')}) for k,r in items.items()
                  if not owner or r['owner']==owner]
    if choices is None:
        choices = registry(scopes)
    return dict(localManager=owner is None,enabled=state['enabled'], items=public, endpoints=endpoints, key=key, secret=secret,
                choices=[{k:v for k,v in c.items() if k not in ('binding','safeAudio','wrapper')} for c in choices.values()])


def authorize(header, operation, data):
    match = re.fullmatch(r'Bearer (bcm_([a-f0-9]{32})\.[A-Za-z0-9_-]{43})',header)
    if not match:
        raise PermissionError
    path = access.ROOT / FILE
    def validate():
        state = access.read(path,{})
        row = state.get('items',{}).get(match[2])
        if not state.get('enabled') or not row or not row['enabled'] or not hmac.compare_digest(
                row['digest'],access.digest(match[1])):
            raise PermissionError
        return state,row,authority(row['owner'])
    _,_,scopes = validate()
    choices = registry(scopes) if operation!='test' else {}
    with access.pairing_lock():
        state,row,scopes = validate()
        allowed = {key:choices[key] for key,binding in row['actions'].items()
                   if key in choices and choices[key]['binding']==binding}
        if operation=='execute':
            if set(data)-{'action','requestId'} or not isinstance(data.get('action'),str):
                raise ValueError
            if data['action'] not in row['actions']:
                raise PermissionError
            if data['action'] not in allowed:
                raise LookupError
            if 'requestId' in data:
                request = data['requestId']
                if not isinstance(request,str) or not re.fullmatch('[a-zA-Z0-9_-]{8,64}',request):
                    raise ValueError
                recent = row.setdefault('recent',[])
                fingerprint = access.digest(request)
                if fingerprint in recent:
                    raise LookupError
                row['recent'] = recent[-63:]+[fingerprint]
        elif data or operation not in ('test','actions'):
            raise ValueError
        row['used'] = int(time.time())
        access.write(path,state)
    return allowed,scopes
