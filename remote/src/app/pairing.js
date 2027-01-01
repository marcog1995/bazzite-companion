function decodeInvite(value) {
  let url;
  try { url = new URL(value); } catch { throw Error('Paste a pairing link created in the Manager.'); }
  const sameLocalPort = location.protocol === 'http:' && url.protocol === 'http:' && url.port && url.port === location.port;
  if ((url.origin !== location.origin && !sameLocalPort) || url.username || url.password ||
      url.pathname !== '/' || url.search || !/^#pair=[A-Za-z0-9_-]{1,2294}$/.test(url.hash)) {
    throw Error('Use a pairing link created for this Remote address.');
  }
  const encoded = url.hash.slice(6).replaceAll('-', '+').replaceAll('_','/');
  try {
    const data = JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.from(atob(encoded),char=>char.charCodeAt(0))));
    if (typeof data.name !== 'string' || !data.name.trim() || Array.from(data.name).length > 64 ||
        (data.code !== undefined && !/^[A-Za-z0-9_-]{43}$/.test(data.code))) throw Error();
    const endpoint = connectionAddress(data.endpoint,url.origin);
    if (endpoint !== url.origin) throw Error();
    return {name:data.name, endpoint:sameLocalPort ? location.origin : endpoint, code:data.code};
  } catch { throw Error('The pairing link is invalid. Create a fresh invitation in the Manager.'); }
}

async function pair(fields) {
  if (pairing) return;
  if (!fields.name || !fields.deviceName || !/^[A-Za-z0-9_-]{43}$/.test(fields.code)) {
    throw Error('Enter the PC name, device name and one-time code.');
  }
  const endpoint = connectionAddress(fields.endpoint);
  const old = paired.find(pc => pc.endpoint === endpoint);
  if(old?.ruleQueue?.length&&!await bcmCompanion.ask('Replacing the pairing will discard pending automation edits. Continue?'))return;
  if (old && !await bcmCompanion.ask('Replace the pairing for this PC? Its local configuration and preferences will be kept.')) return;
  pairing = true;
  try {
    let reply;
    try { reply = await request({endpoint}, 'pair', {code:fields.code, deviceName:fields.deviceName}); }
    catch (error) {
      if (error.status === 403) throw Error('The pairing code is invalid, expired or already used. Create a new code in the Manager.');
      if (!error.status) throw Error('Could not reach this PC to pair. Check the connection and try again.');
      throw error;
    }
    if (!/^[0-9a-f]{32}$/.test(reply.device) || !/^[\w-]{43}$/.test(reply.token) || !Array.isArray(reply.scopes)) {
      throw Error('The Manager returned invalid pairing data.');
    }
    const saved = await save({...old, id:old?.id ?? localId(), name:fields.name, endpoint,
      device:reply.device, token:reply.token, scopes:reply.scopes,ruleCache:undefined,ruleQueue:undefined,ruleError:undefined,
      autoSync:old?.autoSync ?? true,
      ...(!reply.scopes.includes('configuration') ? {snapshot:undefined,base:undefined,draft:undefined,
        pendingPush:undefined,wakeOnLan:undefined,lastSync:undefined} : {})});
    invitation = null;
    selected = saved.id;
    if(!state(saved.id).streamUI){
      state(saved.id).streamUI=streamingPreferences();
      await putSetting('streaming-ui:'+saved.id,state(saved.id).streamUI).catch(()=>{});
    }
    await putSetting('selected', saved.id);
    if (!launch) go('dashboard');
    draw(true);
    if (saved.scopes.includes('configuration')) await synchronize(saved.id);
    else await foreground();
    scheduleRefresh(saved.id,45_000);
  } finally { pairing = false; }
}
