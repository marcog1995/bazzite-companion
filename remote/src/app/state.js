const states = new Map();
const inFlight = new Map();
const formRoutes = new Set(['clipboard','remote-input','file-transfer','shortcuts','devices-wake','controllers','keyboard','displays','settings','conflict']);
let paired = [];
let selected = '';
let route = 'dashboard', actionCategory, launch;
let currentController = 'steam';
let shortcutsSubtab = 'controllers';
let devicesSubtab = 'devices';
let theme = 'auto';
let invitation = null;
let scanner;
let pairing = false;
let newMapping = false;
let newDisplay = false;
let offlineReady = false;
let installPrompt;
let foregroundPending;
let foregroundAgain;
let viewChanged = false;
let startPage='dashboard';
let editingForm = false;
let updateHolds = 0;
let renderedFileTransferPC;
let renderedRemoteInputPC;
let renderedActionsKey;
let renderedRemoteInputKey;
let remoteInputSession;
let pollTimer;
let pollDue;
let noticeTimer;
let pageRevision = 0;
let changeMonitor;
const followupSync = new Set();
const current = () => paired.find(pc => pc.id === selected);
const hasEditorChanges = () => route === 'settings' ? settingsHaveDrafts(view) :
  editingForm || Boolean(view.querySelector('[data-automations] [data-editing="true"]'));
let activeStream;
let streamingClosing;
let streamingStatus = '';
let pendingStart;
const sessionMode=session=>session==='game'?'game':['wayland','x11','desktop'].includes(session)?'desktop':null;
const modeQuality=runtime=>sessionMode(runtime.session)==='game'?runtime.gameQuality:runtime.qualityPreference;
let renderedRecovery;

function state(id = selected) {
  if (!states.has(id)) states.set(id, {connection:'Unreachable'});
  return states.get(id);
}
