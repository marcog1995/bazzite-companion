"""Viewer cookie and WebRTC offer and ICE validation."""
from __future__ import annotations

import re
import base64
import hashlib
from urllib.parse import urlsplit, parse_qs

import remote_access as access

PREFIX = '/bcm-streaming/'
WEBRTC = 'api/host/stream/webrtc'
STATIC = re.compile(r'(?:stream\.html|config\.js|stream\.js|common\.js|[0-9]+\.js|moonlight\.svg|[a-f0-9]{20}\.(?:js|png|svg|wasm))')
STREAM = re.compile(WEBRTC + r'/[0-9]{1,10}')

COOKIE_TOKEN = re.compile(r'[A-Za-z0-9_-]{43}')



PRESETS = {'720p':(1280,720),'1080p':(1920,1080),'1440p':(2560,1440),'4k':(3840,2160)}


def video_size(size):
    if isinstance(size,str):
        if size in PRESETS:
            return PRESETS[size]
        match = re.fullmatch(r'([1-9][0-9]{2,4})x([1-9][0-9]{2,4})',size)
        if match:
            width,height = map(int,match.groups())
            if min(width,height)>=128 and not (width%2 or height%2):
                return width,height
    raise ValueError('Enter an even width and height of at least 128 pixels.')


def display_dimensions(size, display=None):
    width, height = video_size(size)
    # Explicit encoder dimensions are independent of the output. Sunshine
    # supplies aspect padding. Only the presets follow the capture orientation.
    if size not in PRESETS:
        return width,height
    if not display or not (mode := re.match(r'^([0-9]{3,5})x([0-9]{3,5})(?:@|$)',display.get('mode',''))):
        return width,height
    physical_width, physical_height = map(int,mode.groups())
    if display.get('orientation') in ('left','right'):
        physical_width,physical_height = physical_height,physical_width
    if min(physical_width,physical_height) < 128:
        return width,height
    if physical_height > physical_width:
        width,height = height,width
    scale = min(width/physical_width,height/physical_height)
    dimensions = tuple(round(side*scale/2)*2 for side in (physical_width,physical_height))
    return dimensions if min(dimensions) >= 128 else (width,height)


def cookie_name(kind):
    return 'bcmStreamingHttp' if kind == 'http' else 'bcmStreaming'


def cookie_token(header, kind='https'):
    name = cookie_name(kind)
    values = [value.strip().partition('=')[2] for value in header.split(';')
              if value.strip().partition('=')[0] == name]
    return values[0] if len(values) == 1 and COOKIE_TOKEN.fullmatch(values[0]) else None


def check_offer(body, config, stream_quality, dimensions=None):
    size, fps, bitrate = stream_quality
    width, height = dimensions or display_dimensions(size)
    expected = {'host-id': str(config['hostId']), 'app-id': str(config['appId']),
                'mode': f'{width}x{height}x{fps}', 'bitrate': str(bitrate), 'hdr': '0'}
    fields = {}
    for key, value in re.findall(r'^a=x-moonlight-([a-z-]+):([^\r\n]+)', body.decode(), re.M):
        if key in fields:
            raise PermissionError('Duplicate stream option.')
        fields[key] = value
    if any(fields.get(key) != value for key, value in expected.items()):
        raise PermissionError('Stream does not match the authorized streaming session.')


def local_ice(body, peer, *, replace_mdns=False):
    # The LAN signaling socket already identifies the approved client. Chrome
    # can advertise its host candidate as a .local name even when multicast
    # between client and bridge fails. Use that socket's peer IP and keep the
    # browser's UDP port. The answer and the tailnet path require exact IPs.
    output = []
    for line in body.decode().splitlines(keepends=True):
        if line.startswith('a=candidate:'):
            candidate = line.rstrip('\r\n')
            parts = candidate.split()
            if len(parts) < 8 or parts[2].lower() != 'udp':
                continue
            if parts[4] != peer:
                if not (replace_mdns and parts[6:8] == ['typ', 'host']
                        and re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\.local', parts[4], re.I)
                        and re.fullmatch(r'[1-9][0-9]{0,4}', parts[5]) and int(parts[5]) <= 65535):
                    continue
                parts[4] = peer
                line = ' '.join(parts) + line[len(candidate):]
        output.append(line)
    return ''.join(output).encode()


def forward_viewer(lease, client, method, path, headers, body, *, bridge, stop_bridge):
    """Forward a validated viewer request while the session owner holds its lease lock."""
    config = lease['config']
    tailnet = access.mode(lease['remote']) == 'tailscale'
    url = urlsplit(path)
    route = url.path.removeprefix(PREFIX)
    query = parse_qs(url.query, max_num_fields=24)
    static = method == 'GET' and STATIC.fullmatch(route)
    mime = headers.get('Content-Type','').split(';',1)[0]
    if static:
        upstream = route
    elif method == 'GET' and route in ('api/authenticate','api/user','api/role',
                                       'api/settings/default','api/settings/permissions'):
        if query:
            raise PermissionError
        upstream = route
    elif method == 'OPTIONS' and route == WEBRTC:
        upstream = WEBRTC
    elif method == 'POST' and route == WEBRTC and mime == 'application/sdp':
        if lease['resource']:
            raise PermissionError
        check_offer(body,config,lease['quality'],lease['dimensions'])
        body = local_ice(body, client, replace_mdns=not tailnet)
        upstream = WEBRTC
    elif method in ('PATCH','DELETE') and route == lease['resource'] and STREAM.fullmatch(route):
        if method == 'PATCH':
            if mime != 'application/trickle-ice-sdpfrag':
                raise PermissionError
            body = local_ice(body, client, replace_mdns=not tailnet)
        upstream = route
    else:
        raise PermissionError
    etag = headers.get('If-Match') if method == 'PATCH' else None
    if etag and (len(etag) > 160 or '\r' in etag or '\n' in etag):
        raise PermissionError
    with bridge(config, method, upstream, body=body or None, mime=mime or None, etag=etag) as response:
        if response.status >= 400:
            return response.status,b'Local streaming request failed.','text/plain',{}
        result = response.read(6_000_001)
        if len(result) > 6_000_000:
            raise ValueError('Streaming response is too large.')
        code = response.status
        extra = {}
        if method == 'POST' and code == 201:
            location = response.getheader('Location','')
            if not location.startswith(PREFIX) or not STREAM.fullmatch(location[len(PREFIX):]):
                stop_bridge()
                raise ValueError('Moonlight Web Stream returned an invalid session path.')
            lease['resource'] = location[len(PREFIX):]
            extra['Location'] = location
            result = local_ice(result, lease['remote']['bind'])
        if method == 'DELETE' and code < 400:
            lease['resource'] = None
        for header in ('Accept-Post','ETag'):
            if value := response.getheader(header):
                extra[header] = value
        for value in response.headers.get_all('Link', []):
            if 'ice-server' in value:
                raise ValueError('External ICE services are disabled.')
        if route == 'stream.html':
            # The upstream viewer logs keyboard events and clipboard payloads via console.debug.
            result = result.replace(b'<script src=stream.js>', (
                # Keep the iframe dark before first paint,
                # and let the parent sample standard pads once over the authenticated control stream.
                b'<style>html,body,#root,video,canvas,.video-stream{background:var(--bg,#090a0f)!important}</style>'
                b'<script>try{const p=window.parent&&window.parent!==window?window.parent.document.documentElement:null;'
                b'const s=p&&getComputedStyle(p);const bg="#090a0f";'
                b'if(bg){document.documentElement.style.setProperty("--bg",bg);'
                b'document.documentElement.style.background=bg;}'
                b'if(s&&s.colorScheme)document.documentElement.style.colorScheme=s.colorScheme;}catch{}'
                b'console.debug=()=>{};'
                b'Object.defineProperty(navigator,"getGamepads",{value:()=>[]});'
                b'for(const t of ["gamepadconnected","gamepaddisconnected"])'
                b'window.addEventListener(t,e=>e.stopImmediatePropagation(),true);'
                b'if(window.RTCPeerConnection){'
                b'window.RTCPeerConnection=new Proxy(window.RTCPeerConnection,{construct(target,args){'
                b'return window.bcmStreamingPeer=new target(...args);}});}</script><script src=stream.js>'),1)
            extra['Content-Security-Policy'] = stream_csp(result)
        return code,result,response.getheader('Content-Type','application/octet-stream'),extra


def stream_csp(html):
    scripts = re.findall(rb'<script>(.*?)</script>', html, re.S)
    hashes = ' '.join("'sha256-"+base64.b64encode(hashlib.sha256(script).digest()).decode()+"'" for script in scripts)
    return ("default-src 'none'; script-src 'self' 'wasm-unsafe-eval' " + hashes + "; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; connect-src 'self'; media-src 'self' blob:; worker-src 'self' blob:; "
            "frame-ancestors 'self'; base-uri 'none'; form-action 'none'")
