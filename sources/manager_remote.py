"""Remote connections: status, HTTP, HTTPS and Tailscale setup."""
from __future__ import annotations

import secrets
import threading
import time
from urllib.parse import urlparse

import bcm_log
import manager_core as core
import release_manager
import remote_acme


def connection_statuses(entries=None, tailscale=None):
    import remote_access as access
    import remote_tailscale
    from http.client import HTTPException
    import ssl

    entries = access.connections() if entries is None else entries
    installed = access.addon_installed()
    backend = core._fresh_status(access.UNIT,user=True) if installed else 'not-installed'
    compatible = not installed or core.connections_backend_ready()
    routes = {}
    for kind in access.CONNECTIONS:
        config = entries.get(kind,{})
        enabled = config.get('enabled') is True
        endpoint = config.get('endpoint','')
        state, message, certificate = 'Not Configured', '', ''
        if config:
            state = 'Disabled' if endpoint else 'Not Configured'
        if kind == 'tailscale':
            tailscale = remote_tailscale.status(config) if tailscale is None else tailscale
            message = tailscale['message']
            if endpoint and tailscale['serving']:
                certificate = 'Managed by Tailscale Serve'
        if kind == 'https' and endpoint:
            import remote_acme
            renewal = 'Automatic renewal' if config.get('acmeProvider') else 'Provided certificate'
            cert_info = remote_acme.renewal_status(config) or {}
            expiry = cert_info.get('expires') or access.certificate_expiry(config)
            certificate = renewal + (f' · Expires {expiry}' if expiry else '')
            if cert_info.get('outcome') == 'failed' and cert_info.get('message'):
                certificate += ' · Last renewal failed: ' + cert_info['message']
        if enabled:
            if backend == 'activating':
                state = 'Starting'
            elif backend == 'deactivating':
                state = 'Stopping'
            elif backend != 'active' or not endpoint:
                state, message = 'Unavailable', 'The shared backend or configured network is unavailable.'
            elif kind == 'tailscale' and not (
                    tailscale['ready'] and tailscale['serving'] and
                    urlparse(endpoint).hostname == tailscale['domain']):
                state = 'Unavailable'
            else:
                try:
                    healthy = access.probe(config,timeout=.7)
                    state = 'Active' if healthy else 'Unavailable'
                    if kind == 'https' and healthy:
                        certificate = 'Trusted · ' + certificate
                    if not healthy:
                        message = 'The configured address did not respond as this connection.'
                except ssl.SSLCertVerificationError:
                    state, message = 'Error', 'The certificate could not be verified for this address.'
                    certificate = 'Certificate verification failed'
                except (OSError,ValueError,TypeError,KeyError,HTTPException):
                    state, message = 'Unavailable', 'The configured address did not respond on this PC.'
        routes[kind] = {'enabled':enabled,'configured':bool(endpoint),'state':state,
                        'address':config.get('app',''),'interface':config.get('interface',''),'certificate':certificate,
                        'message':message}
    return {'status':routes,'backend':backend,'installed':installed,'compatible':compatible,'tailscale':tailscale}


def interface_states(tailscale=None):
    import remote_access as access
    if not access.addon_installed():
        return {'bcm-remote':'Not installed'}
    try:
        enabled = any(config.get('enabled') for config in access.connections().values())
        backend = core._fresh_status(access.UNIT,user=True)
        return {'bcm-remote':('Disabled' if not enabled else 'Running' if backend == 'active'
                              else 'Starting' if backend == 'activating' else 'Unavailable')}
    except (OSError,ValueError,TypeError,KeyError):
        return {'bcm-remote':'Error'}


def apply_remote_config(config, *, verify_https=False):
    import remote_access as access
    core.require_connections_backend()
    kind = access.mode(config)
    entries = access.connections()
    if config.get('enabled'):
        for other, saved in entries.items():
            if other != kind and saved.get('enabled') and saved.get('endpoint') and access.listener(saved) == access.listener(config):
                raise ValueError('Two Remote connections cannot listen on the same address and port.')
    access.save_connections({**entries,kind:config})
    try:
        from service_maintenance import remote_paused
        if remote_paused(core.HOME):
            if config.get('enabled'):
                raise ValueError('Enable Remote in System Management → Settings before changing its connections.')
        elif core._fresh_status(access.UNIT,user=True) != 'active':
            result = core.script_check(['systemctl','--user','enable','--now',access.UNIT],12)
            if result['code']:
                raise ValueError('Could not start the shared Remote backend.')
        if verify_https:
            verify_remote_https(config)
    except Exception:
        current = access.connections()
        if current.get(kind) == config:
            if kind in entries:
                current[kind] = entries[kind]
            else:
                current.pop(kind,None)
            access.save_connections(current)
        raise
    old = entries.get(kind,{})
    if old.get('endpoint') != config.get('endpoint') or not config.get('enabled'):
        access.clear_invite('endpoint',old.get('endpoint'))
    return config


def change_remote_https(data, *, enabled, acme_provider=None):
    import remote_access as access
    old = access.connection('https')
    if not enabled:
        return apply_remote_config({**old,'mode':'https','enabled':False})
    config = access.configure(data)
    if acme_provider:
        config['acmeProvider'] = acme_provider
        for key in ('interface','manageDns'):
            if key in data:
                config[key] = data[key]
    elif old.get('acmeProvider') and all(config[key] == old.get(key) for key in ('certificate','key','endpoint')):
        config = {**old,**config}
    return apply_remote_config(config,verify_https=True)


def apply_tailscale_connection(*, interactive=False):
    import remote_access as access
    import remote_tailscale
    old = access.connection('tailscale')
    created = False
    try:
        config, created = remote_tailscale.configuration(old,interactive=interactive)
        apply_remote_config(config,verify_https=True)
    except Exception:
        if created:
            remote_tailscale.remove(config,interactive=interactive)
        raise
    return config


def configure_tailscale(*, reconfigure=False):
    import remote_access as access
    import remote_tailscale
    core.require_connections_backend()
    if reconfigure:
        with release_manager.installation_lock():
            saved = access.connection('tailscale')
            remote_tailscale.prepare_reauthentication(saved,lambda: apply_remote_config({**saved,'enabled':False}))
    remote_tailscale.enable_service(sign_in=reconfigure)
    remote_tailscale.enable_https()
    with release_manager.installation_lock():
        config = apply_tailscale_connection(interactive=True)
    print('Remote is available at '+config['app'],flush=True)


def select_remote_connection(operation, interface='', *, interactive=False):
    import remote_access as access
    import remote_tailscale
    with release_manager.installation_lock():
        if operation.startswith('disable-'):
            kind = operation.removeprefix('disable-')
            old = access.connection(kind)
            if not old or not old.get('enabled'):
                return old
            disabled = apply_remote_config({**old,'enabled':False})
            if kind == 'tailscale':
                try:
                    remote_tailscale.remove(old,interactive=interactive)
                except ValueError as error:
                    raise ValueError(f'Tailscale access is disabled in Remote. Its Serve route could not be removed: {error}') from None
            return disabled
        if operation == 'connection-http':
            old = access.connection('http')
            network = access.network_for(interface or old.get('interface',''))
            if not network:
                raise ValueError('Choose an active Ethernet or Wi-Fi connection with a private IPv4 address.')
            return apply_remote_config(access.http_config(network,old=old))
        if operation == 'connection-https':
            saved = access.connection('https')
            if not saved:
                raise ValueError('Configure Local HTTPS first.')
            access.tls_context(saved)
            return apply_remote_config({**saved,'enabled':True},verify_https=True)
        raise ValueError('Choose a Remote connection.')


def verify_remote_https(config):
    import remote_access as access
    from http.client import HTTPException
    tail = access.mode(config) == 'tailscale'
    deadline = time.monotonic()+(35 if tail else 9)
    while time.monotonic() < deadline:
        try:
            if access.probe(config):
                return
        except (OSError, HTTPException):
            pass
        time.sleep(.25)
    if tail:
        raise ValueError('Tailscale Serve did not deliver the Remote listener over trusted HTTPS.')
    raise ValueError('The Local HTTPS listener did not respond with a trusted certificate. Check the address and port.')


_REMOTE_SETUP_LOCK = threading.Lock()
_REMOTE_SETUP = {}


def remote_setup_status():
    with _REMOTE_SETUP_LOCK:
        return dict(_REMOTE_SETUP)


def enable_remote_certificate(provider, hostname, bind, certificate, network=None):
    """Enable the LAN listener for a certificate already obtained by the Manager."""
    import remote_access

    defaults, _ = remote_access.setup_defaults(bind)
    endpoint = f'https://{hostname}:{remote_access.https_port(bind)}'
    fields = {'name':remote_access.connection('https').get('name') or defaults['name'],
              'bind':bind,'endpoint':endpoint,'app':endpoint+'/',
              'staticDirectory':str(remote_access.app_directory()),
              'certificate':str(certificate),'key':str(certificate)}
    if network:
        fields.update(interface=network['interface'],manageDns=True)
    return change_remote_https(fields,enabled=True,acme_provider=provider)


def start_remote_setup(data):
    import remote_access
    provider, hostname, token=remote_acme.request(data)
    core.require_connections_backend()
    with _REMOTE_SETUP_LOCK:
        if _REMOTE_SETUP.get('running'):
            raise ValueError('HTTPS setup is already running.')
        remote_acme.save_setup_draft({**data,'hostname':hostname,'requested':True})
        support=remote_acme.status()
        if not support['available']:
            raise ValueError(support['message'])
        first = 'Checking the local DNS address…'
        _REMOTE_SETUP.update(running=True,success=False,message=first,output=first,
                             operation=secrets.token_urlsafe(12),timeout=remote_acme.SETUP_STATUS_TIMEOUT)

    def complete():
        def progress(message):
            with _REMOTE_SETUP_LOCK:
                if _REMOTE_SETUP['message'] != message:
                    _REMOTE_SETUP['message']=message
                    _REMOTE_SETUP['output']+='\n'+message
        try:
            with release_manager.installation_lock():
                network = None
                if data.get('manageDns') is True:
                    network = remote_access.network_for(data.get('interface',''))
                    if not network:
                        raise ValueError('Choose an active Ethernet or Wi-Fi interface with a private IPv4 address.')
                    bind = network['address']
                    progress('Publishing this PC’s private IPv4 address through the DNS provider…')
                    remote_acme.configure_dns(provider,hostname,bind,token,progress)
                else:
                    bind=remote_acme.resolve_address(hostname)
                pem=remote_acme.provision(provider,hostname,token,progress=progress)
                progress('Enabling HTTPS and checking the connection…')
                enable_remote_certificate(provider,hostname,bind,pem,network)
                (remote_access.ROOT/'https-setup-draft.json').unlink(missing_ok=True)
            message = 'Local HTTPS is ready. Open the access address in a browser and create a pairing code.'
            result={'success':True,'message':message}
        except ValueError as exc:
            result={'success':False,'message':str(exc)}
        except Exception as error:
            bcm_log.record('remote','https-setup-failed',error)
            result={'success':False,'message':'HTTPS setup could not finish. Check the local certificate files and LAN service, then retry.'}
        with _REMOTE_SETUP_LOCK:
            _REMOTE_SETUP['output']+='\n'+result['message']
            _REMOTE_SETUP.update(running=False,**result)

    threading.Thread(target=complete,daemon=True).start()
    return remote_setup_status()
