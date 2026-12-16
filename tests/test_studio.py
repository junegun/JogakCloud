"""Exercise the packaged owner UI without a device, disk access in JavaScript or a network."""
from pathlib import Path
import re
import shutil
import subprocess
import unittest


class StudioTests(unittest.TestCase):
    page = (Path(__file__).resolve().parents[1] / "jogak" / "dashboard.html").read_text(encoding="utf-8")

    def test_controls_have_unique_ids(self):
        ids = re.findall(r' id="([^"]+)"', self.page)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse(set(re.findall(r"\$\('([^']+)'\)", self.page)) - set(ids))
        self.assertNotIn('src="http', self.page)

    @unittest.skipUnless(shutil.which("node"), "Node is optional for offline dashboard tests")
    def test_private_studio(self):
        script = r"""
const assert=require('node:assert/strict'), vm=require('node:vm');
const html=require('node:fs').readFileSync(0,'utf8');
class El {
  constructor(){this.style={};this.children=[];this.inputs={};this.value='';this.classList={toggle(){}}}
  get childNodes(){return this.children}
  get textContent(){return this.children.map(x=>x.textContent??x).join('')}
  set textContent(s){this.children=[s]}
  setAttribute(k,v){this[k]=v}
  append(...items){this.children.push(...items)}
  replaceChildren(...items){this.children=items}
  querySelector(k){return this.inputs[k]??=new El()}
  getBoundingClientRect(){return {top:0}}
  showModal(){this.open=true}
  close(){this.open=false;this.onclose?.()}
  focus(){}
}
const ids=Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m=>[m[1],new El()]));
const document={documentElement:new El(),getElementById:id=>ids[id],createElement:()=>new El(),
  createTextNode:s=>({textContent:s}),querySelectorAll:()=>[]};
const settings={remote:false,services:[]};
const state={standalone:true,settings,services:[],studio:{windows:{probe:'idle',memoryMiB:3072},
  apps:[],distros:[{name:'ubuntu',version:'24.04',installed:false}]}};
const output=['\x1b]0;title',' here\x07\x1b[3','1mhello\x1b[0m\r\n','\x1b]2;hidden\x1b','\\<b>literal</b>'];
const calls=[],tick=()=>new Promise(setImmediate);
let nextPoll,archive=null;
const sandbox={document,TextEncoder,TextDecoder,location:{hash:'#usb',protocol:'http:'},navigator:{language:'en'},
  atob:s=>Buffer.from(s,'base64').toString('binary'),btoa:s=>Buffer.from(s,'binary').toString('base64'),
  addEventListener(){},clearTimeout(){},setInterval(){},setTimeout(fn){if(fn.name==='poll')nextPoll=fn},
  async fetch(route,options){
    assert.equal(options.headers['X-JogakCloud'],'1');
    if(route==='status')return {ok:true,json:async()=>state};
    assert.match(route,/^studio\/\w+$/);
    assert.equal(options.method,'POST');
    assert.equal(options.headers['Content-Type'],'application/json');
    assert.equal(options.redirect,'error');
    const action=route.split('/')[1],data=JSON.parse(options.body);
    calls.push([action,data]);
    let result={};
    if(action==='open')result.id='session';
    if(action==='poll')result={output:output.shift(),alive:true};
    if(action==='list')result={entries:archive?[{name:'<b>실험<b>',dir:false,size:9}]:[]};
    if(action==='write')archive=data.data;
    if(action==='read')result={data:archive};
    if(action==='install')state.studio.distros[0].installed=true;
    if(action==='probe')Object.assign(state.studio.windows,{probe:'passed',uefi:true,ms:13000});
    return {ok:true,json:async()=>result};
  }};
vm.createContext(sandbox);
vm.runInContext(html.match(/<script nonce="[^"]+">([\s\S]+?)<\/script>/)[1],sandbox);
(async()=>{
  await tick();
  assert.equal(ids.deck.hidden,false);
  ids.toApps.onclick();
  await ids.distros.children[0].children.at(-1).children.at(-1).onclick();
  assert.deepEqual(calls.at(-1),['install',{name:'ubuntu'}]);
  ids.toShell.onclick();ids.env.value='ubuntu';
  ids.showSsh.onclick();assert.equal(ids.sshCommand.textContent,'jogak ssh --distro ubuntu');ids.sshClose.onclick();
  await ids.session.onclick();
  assert.deepEqual(calls.at(-1),['open',{name:'ubuntu'}]);
  for(let i=0;i<5;i++)await nextPoll();
  assert.match(ids.out.textContent,/hello\n<b>literal<\/b>/);
  assert.doesNotMatch(ids.out.textContent,/title|hidden|\x1b|31m/);
  ids.cmdline.value='pwd';await ids.send.onclick();
  assert.deepEqual(calls.at(-1),['input',{id:'session',text:'pwd\n'}]);
  await ids.signal.onclick();await ids.session.onclick();
  assert.deepEqual(calls.slice(-2).map(x=>x[0]),['interrupt','close']);
  ids.toFiles.onclick();await tick();
  ids.makeFile.onclick();ids.entryName.value='.hidden';ids.editBody.value='한글!';
  await ids.commitEdit.onclick();
  assert.equal(archive,null);
  ids.entryName.value='note.txt';await ids.commitEdit.onclick();
  assert.equal(Buffer.from(archive,'base64').toString(),'한글!');
  assert.equal(calls.at(-2)[1].replace,false);
  const line=ids.entries.children[0];
  assert.equal(line.children[0].textContent,'<b>실험<b>');
  line.children.at(-1).onclick();ids.cancelEdit.onclick();
  assert.ok(!calls.some(([action])=>action==='delete'));
  ids.toStack.onclick();const example=ids.yaml.value;
  ids.yaml.value='한'.repeat(2800);ids.launch.onclick();await tick();
  assert.ok(!calls.some(([action])=>action==='compose'));
  ids.yaml.value=example;ids.launch.onclick();await tick();
  assert.deepEqual(calls.at(-1),['compose',{yaml:example}]);
  ids.toLab.onclick();await ids.probe.onclick();
  assert.match(ids.probeState.textContent,/UEFI/);
  ids.ko.onclick();assert.match(ids.probeState.textContent,/성공/);
  ids.toShell.onclick();ids.showSsh.onclick();
  settings.remote=true;await ids.refresh.onclick();
  assert.equal(ids.deck.hidden,true);assert.equal(ids.sshBox.open,false);
  assert.equal(ids.out.textContent,'');
  const count=calls.length;
  ids.toFiles.onclick();await ids.session.onclick();await ids.probe.onclick();
  assert.equal(calls.length,count);
  settings.remote=false;sandbox.location.protocol='https:';await ids.refresh.onclick();
  assert.equal(ids.deck.hidden,true);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run(["node", "-e", script], text=True, input=self.page,
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
