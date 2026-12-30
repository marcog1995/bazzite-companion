"""Run the same JS cases in JavaScriptCore when Node.js is unavailable."""
from pathlib import Path
import json
import re
import sys

import gi
gi.require_version('JavaScriptCore', '6.0')
from gi.repository import JavaScriptCore

ROOT = Path(__file__).resolve().parents[1]
context = JavaScriptCore.Context()
sys.path.insert(0,str(ROOT))
from build import source_text
app = source_text('app.js')
ui = source_text('ui.js')
storage = (ROOT / 'public/storage.js').read_text()
for script in (app, ui, storage, (ROOT / 'public/scanner.js').read_text(),
               (ROOT / 'public/app-update.js').read_text(),
               (ROOT / 'public/remote-input.js').read_text()):
    plain = re.sub(r'^import[\s\S]*?;\n', '', script, flags=re.MULTILINE)
    plain = re.sub(r'^export ', '', plain, flags=re.MULTILINE)
    context.evaluate('new Function(' + json.dumps(plain) + ')', -1)
    if error := context.get_exception():
        raise AssertionError(error.get_message())

model = (ROOT / 'public/model.js').read_text().replace('export ', '')
pdf = re.sub(r'^import .+;\n', '', (ROOT / 'public/pdf.js').read_text()).replace('export ', '')
cases = re.sub(r'^import .+;\n', '', (ROOT / 'tests/model.test.js').read_text(), flags=re.MULTILINE)
cases = cases.replace("new URL('../public/sw.js',import.meta.url)", "'worker source'")
cases = cases.replace("new URL('../public/storage.js',import.meta.url)", "'storage source'")
worker = json.dumps((ROOT / 'public/sw.js').read_text())
harness = '''
const crypto = { getRandomValues: arr => { for (let i = 0; i < arr.length; i++) arr[i] = (i * 17 + 3) & 255; return arr; } };
const tests = [];
const test = (name, action) => tests.push([name, action]);
const check = (condition, message) => { if (!condition) throw Error(message); };
const assert = {
  ok: check, equal: (a,b) => check(a === b, String(a) + ' differs from ' + String(b)),
  deepEqual: (actual, expected) => check(equal(actual, expected), 'Values differ'),
  match: (value, expr) => check(expr.test(value), 'Missing ' + expr),
  throws: (fn, expr) => {
    try { fn(); } catch (error) { check(!expr || expr.test(error.message), error.message); return; }
    throw Error('Expected exception');
  },
  rejects: async (fn, shape) => {
    try { await fn(); } catch (error) {
      check(Object.entries(shape).every(([key,value]) => error[key] === value), error.message); return;
    }
    throw Error('Expected rejection');
  },
};
const structuredClone = value => JSON.parse(JSON.stringify(value));
const setTimeout = () => 1;
const clearTimeout = () => {};
const AbortController = class { signal = {}; abort() {this.signal.aborted=true;} };
const URL = class {
  constructor(input, base) {
    const raw = base ? new URL(base).origin + new URL(base).pathname + input : String(input);
    this.href = raw;
    const [_, scheme, authority, pathname, search, hash] = raw.match(/^([a-z]+:)\\/\\/([^/?#]+)([^?#]*)(\\?[^#]*)?(#.*)?$/);
    this.protocol = scheme; this.origin = scheme + '//' + authority;
    this.pathname = pathname || '/'; this.search = search || ''; this.hash = hash || '';
    const auth = authority.split('@');
    this.username = auth.length === 2 ? auth[0] : '';
    this.hostname = auth.at(-1).split(':')[0];
  }
  toString() { return this.href; }
};
let generated = '';
const process = {env:{BCM_PDF_TEST_OUTPUT:true}};
const writeFileSync = (_, data) => { generated = data; };
const readFileSync = file => file === 'storage source' ? STORAGE_SOURCE : WORKER_SOURCE;
let results = [];
let complete = false;
'''
layout = (ROOT / 'public/display-layout.js').read_text()
viewer = re.sub(r'^import .+;\n', '', (ROOT / 'public/streaming-viewer.js').read_text(),
                flags=re.MULTILINE).replace('export ', '')
controls = (ROOT / 'public/streaming-controls.js').read_text().replace('export ', '')
stream_input = (ROOT / 'public/streaming-input.js').read_text().replace('export ', '')
stream_input = 'const {directPointerGesture,directPointerPosition}=(()=>{'+stream_input+';return {directPointerGesture,directPointerPosition};})();'
pad = (ROOT / 'public/gamepad.js').read_text().replace('export ', '')
pad = 'const {standardPad,mergePads,streamingSink,stickDefaults,stickAxes,stickGeometry,stickOutput,padDefaults,orderedPadStates} = (()=>{'+pad+';return {standardPad,mergePads,streamingSink,stickDefaults,stickAxes,stickGeometry,stickOutput,padDefaults,orderedPadStates};})();'
program = harness.replace('WORKER_SOURCE', worker).replace('STORAGE_SOURCE', json.dumps(storage)) + model + '\n' + pdf + '\n' + layout + '\n' + viewer + '\n' + controls + '\n' + stream_input + '\n' + pad + '\n' + cases + '''
(async () => {
  for (const [name, action] of tests) {
    try { await action(); results.push([name, 'passed']); }
    catch (error) { results.push([name, String(error)]); }
  }
  complete = true;
})();
'''
context.evaluate(program, -1)
if error := context.get_exception():
    raise AssertionError(error.get_message())
assert context.evaluate('complete', -1).to_boolean(), 'The engine did not complete the test promises'
results = json.loads(context.evaluate('JSON.stringify(results)', -1).to_string())
for name, outcome in results:
    print(name, '—', outcome)
if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text(context.evaluate('generated', -1).to_string(), encoding='ascii')
assert all(outcome == 'passed' for _, outcome in results)
