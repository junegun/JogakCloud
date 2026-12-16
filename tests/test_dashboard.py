"""Dashboard tests with mocked ADB, service processes and HTTP sockets."""
from io import BytesIO
import json
from pathlib import Path
import shutil
import signal
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from jogak import dashboard


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.manager = dashboard.Manager(SimpleNamespace(cache=Path("test-cache"), model="demo", cpu=2))
        self.endpoints = {}

        def lookup(cache, name):
            if name not in self.endpoints:
                raise RuntimeError("inactive")
            return self.endpoints[name]

        for attr, value in (("endpoint", lookup), ("command", lambda: ["jogak"])):
            stub = patch.object(dashboard, attr, value)
            stub.start()
            self.addCleanup(stub.stop)

    def row(self, name):
        return next(row for row in self.manager.status()["services"] if row["name"] == name)

    @patch.object(dashboard.Device, "connect")
    def test_readings_parse_and_cache(self, connect):
        phone = connect.return_value
        phone.model = "demo"
        phone.shell.return_value = "15\nMemTotal: 8012 kB\nMemAvailable: 3001 kB\n  level: 81\n  temperature: 285\n"
        expected = {"model": "demo", "android": "15", "MemTotal": 8012,
                    "MemAvailable": 3001, "level": 81, "temperature": 285}
        with patch.object(dashboard.time, "monotonic", return_value=10):
            self.assertEqual(self.manager.status()["phone"], expected)
            self.assertEqual(self.manager.status()["phone"], expected)
        connect.assert_called_once_with("demo")
        phone.shell.assert_called_once()

    @patch.object(dashboard, "readings", return_value={"model": "demo"})
    @patch.object(dashboard.subprocess, "Popen")
    def test_start_stop_and_hide_credentials(self, popen, readings):
        child = popen.return_value
        child.pid, child.poll.return_value = 123, None
        self.manager.action("postgres", "start")
        self.assertEqual(popen.call_args.args[0], ["jogak", "--cache", str(self.manager.cache),
                                                  "--model", "demo", "--cpu", "2", "run", "postgres"])
        self.assertEqual(self.row("postgres")["state"], "starting")
        with self.assertRaises(ValueError):
            self.manager.action("postgres", "start")
        self.endpoints["postgres"] = {"owner": 123, "port": 49000, "password": "private", "logs": "private"}
        row = self.row("postgres")
        self.assertTrue(row["owned"])
        self.assertEqual((row["state"], row["port"]), ("running", 49000))
        self.assertNotIn("private", json.dumps(self.manager.status()))
        self.assertFalse({"owner", "password", "logs"} & row.keys())
        self.manager.action("postgres", "stop")
        self.assertEqual(self.row("postgres")["state"], "stopping")
        self.manager.close()
        child.send_signal.assert_called_once_with(signal.SIGINT)
        child.wait.assert_called_once()

    @patch.object(dashboard, "readings", return_value={"model": "demo"})
    @patch.object(dashboard.subprocess, "Popen")
    def test_unowned_process_cannot_be_stopped_or_replaced(self, popen, readings):
        self.endpoints["redis"] = {"owner": 456, "port": 49001}
        self.assertFalse(self.row("redis")["owned"])
        for verb in ("stop", "start"):
            with self.assertRaises(ValueError):
                self.manager.action("redis", verb)
        popen.assert_not_called()
        self.manager.close()
        popen.return_value.send_signal.assert_not_called()

    @patch.object(dashboard, "readings", return_value={"model": "demo"})
    @patch.object(dashboard.subprocess, "Popen")
    def test_different_owner_wins_startup_race(self, popen, readings):
        child = popen.return_value
        child.pid, child.poll.return_value = 123, None
        self.manager.action("nginx", "start")
        self.endpoints["nginx"] = {"owner": 456, "port": 49003}
        self.assertFalse(self.row("nginx")["owned"])
        with self.assertRaises(ValueError):
            self.manager.action("nginx", "stop")
        child.send_signal.assert_not_called()

    @patch.object(dashboard, "readings", side_effect=RuntimeError("unavailable"))
    @patch.object(dashboard.subprocess, "Popen")
    def test_reject_disconnected_phone_and_invalid_actions(self, popen, readings):
        for name, verb in (("mysql", "start"), ("unknown", "start"), ("redis", "restart")):
            with self.assertRaises(ValueError):
                self.manager.action(name, verb)
        popen.assert_not_called()


class DashboardHTTPTests(unittest.TestCase):
    host = "127.0.0.1:49002"

    def setUp(self):
        with patch.object(dashboard, "ThreadingHTTPServer") as bind:
            self.manager = Mock()
            self.server = dashboard.server(self.manager)
            bind.assert_called_once_with(("127.0.0.1", 0), dashboard.Handler)
        self.server.server_port = 49002

    def request(self, route, method="GET", **overrides):
        headers = {"Host": self.host, "Origin": "http://" + self.host, "X-JogakCloud": "1", **overrides}
        path = route if route.startswith("/") else self.server.prefix + route
        lines = [f"{method} {path} HTTP/1.1"] + [f"{k}: {v}" for k, v in headers.items() if v]
        sock = Mock()
        sock.makefile.return_value = BytesIO(("\r\n".join(lines) + "\r\n\r\n").encode())
        output = BytesIO()
        sock.sendall.side_effect = output.write
        dashboard.Handler(sock, ("127.0.0.1", 1), self.server)
        head, body = output.getvalue().decode().split("\r\n\r\n", 1)
        return int(head.split()[1]), head, body

    def test_page_and_security_headers(self):
        code, headers, page = self.request("", Origin=None, **{"X-JogakCloud": None})
        self.assertEqual(code, 200)
        self.assertIn(f'<script nonce="{self.server.nonce}">', page)
        self.assertNotIn("@SCRIPT_NONCE@", page)
        for text in ("JogakCloud", "nginx", "Redis", "PostgreSQL", "MySQL"):
            self.assertIn(text, page)
        for text in ("Cache-Control: no-store", "Referrer-Policy: no-referrer", "nosniff",
                     "frame-ancestors 'none'", f"script-src 'nonce-{self.server.nonce}'"):
            self.assertIn(text, headers)

    def test_reject_invalid_origin_host_header_and_token(self):
        for bad in ({"Origin": "https://example.org"}, {"Origin": None},
                    {"Host": "example.org"}, {"X-JogakCloud": None}):
            self.assertEqual(self.request("start/nginx", "POST", **bad)[0], 403)
        self.assertEqual(self.request("/missing/start/nginx", "POST")[0], 403)
        self.assertEqual(self.request("status", **{"X-JogakCloud": None})[0], 403)
        self.manager.action.assert_not_called()
        self.manager.status.assert_not_called()

    def test_status_and_action_routes(self):
        self.manager.status.return_value = {"services": []}
        code, _, body = self.request("status", Origin=None)
        self.assertEqual((code, json.loads(body)), (200, {"services": []}))
        self.assertEqual(self.request("start/nginx")[0], 404)
        self.assertEqual(self.request("start/nginx", "POST")[0], 202)
        self.manager.action.assert_called_once_with("nginx", "start")
        self.manager.action.side_effect = ValueError("private detail")
        code, _, body = self.request("stop/mysql", "POST")
        self.assertEqual(code, 409)
        self.assertNotIn("private detail", body)

    @unittest.skipUnless(shutil.which("node"), "Node is optional for the offline UI test")
    def test_bilingual_desktop_and_standalone_controls(self):
        """Run the served JS against a small in-memory DOM and a mocked status API."""
        _, _, page = self.request("", Origin=None, **{"X-JogakCloud": None})
        script = r"""
const assert=require('node:assert/strict'), vm=require('node:vm');
const html=require('node:fs').readFileSync(0,'utf8');
class Element {
  constructor(){this.style={};this.children=[];this.slots={};this.classList={toggle(){}}}
  setAttribute(name,value){this[name]=value}
  append(item){this.children.push(item)}
  querySelector(selector){return this.slots[selector]??=new Element()}
  showModal(){this.open=true}
  close(){this.open=false;this.onclose?.()}
}
const ids=Object.fromEntries([...html.matchAll(/ id="([^"]+)"/g)].map(m=>[m[1],new Element()]));
const texts=[...html.matchAll(/ data-i18n="([^"]+)"/g)].map(m=>({dataset:{i18n:m[1]}}));
const document={documentElement:{},getElementById:key=>ids[key],createElement:()=>new Element(),
  querySelectorAll(selector){
    if(selector==='[data-i18n]')return texts;
    if(selector==='.service')ids.list.children=[];
    return [];
  }};
const storage=new Map(),calls=[];
const localStorage={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)};
const phone={model:'SM-F731N',android:'15',level:0,temperature:295,kernel:'5.15.153-android13-demo'};
const services=[{name:'redis',state:'running',port:49100,check:'PONG',owned:true},
  {name:'postgres',state:'idle'}, {name:'nginx',state:'running',port:49101,owned:false},
  {name:'mysql',state:'error',error:'sensitive detail'}];
let response={phone,services};
const sandbox={document,localStorage,navigator:{language:'ko-KR'},setInterval(){},
  confirm(){throw Error('A phone stop should not prompt about data loss')},
  async fetch(path,options){
    assert.equal(options.headers['X-JogakCloud'],'1');
    calls.push(options.method+' '+path);
    return {ok:true,json:async()=>response};
  }};
vm.createContext(sandbox);
const run=js=>vm.runInContext(js,sandbox);
run(html.match(/<script nonce="[^"]+">([\s\S]+?)<\/script>/)[1]);
const row=i=>ids.list.children[i].slots;
const detail=i=>row(i)['.detail'].children[0].children[0];
const control=i=>row(i)['.ctrl'].children[0];
(async()=>{
  await new Promise(setImmediate);
  assert.equal(document.documentElement.lang,'ko');
  assert.match(ids.retention.textContent,/삭제/);
  assert.equal(ids.prefsButton.hidden,true);
  assert.equal(ids.kernel.textContent,'Linux 커널 5.15.153-android13-demo');
  assert.equal(ids.battery.textContent,'0%');
  assert.equal(detail(0).textContent,'jogak redis-cli PING');
  assert.equal(row(2)['.ctrl'].textContent,'터미널 제어');
  ids.en.onclick();
  assert.equal(run('initialLanguage()'),'en');
  assert.equal(document.documentElement.lang,'en');
  assert.equal(ids.refresh.title,'Refresh');
  assert.equal(ids.kernel.textContent,'Linux kernel 5.15.153-android13-demo');
  assert.ok(texts.every(n=>n.textContent));
  assert.equal(control(1)['aria-label'],'Start PostgreSQL');
  assert.equal(detail(1).textContent,'jogak run postgres');
  assert.match(ids.retention.textContent,/deletes/);
  response={standalone:true,phone,services};
  await ids.refresh.onclick();
  assert.match(ids.retention.textContent,/Data stays/);
  assert.equal(ids.column.textContent,'Local address');
  assert.equal(detail(0).textContent,'127.0.0.1:49100');
  assert.equal(detail(2).href,'http://127.0.0.1:49101/');
  assert.doesNotMatch(JSON.stringify(ids),/USB|jogak |terminal|sensitive detail/i);
  await control(2).onclick();
  await control(1).onclick();
  assert.deepEqual(calls.slice(-4),['POST stop/nginx','GET status','POST start/postgres','GET status']);
  ids.ko.onclick();
  assert.match(ids.retention.textContent,/기기에 남습니다/);
  assert.equal(control(0)['aria-label'],'Redis 종료');
  assert.equal(storage.size,1);

  const settings={boot:false,lan:false,services:[],host:'',url:'',fingerprint:'',
    remote:false,busy:false,error:'',maintenance:false};
  response.settings=settings;
  await ids.refresh.onclick();
  assert.equal(ids.prefsButton.hidden,false);
  ids.prefsButton.onclick();
  assert.equal(ids.prefs.open,true);
  const before=calls.length;
  ids.wifi.onclick();
  assert.equal(ids.ask.open,true);
  ids.cancel.onclick();
  assert.equal(calls.length,before);
  ids['share-redis'].onclick();
  assert.match(ids.explanation.textContent,/평문/);
  assert.equal(calls.length,before);
  await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST share/redis/on','GET status']);
  ids.boot.onclick();
  assert.match(ids.explanation.textContent,/잠금/);
  await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST boot/on','GET status']);
  ids.wifi.onclick();
  await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST wifi/on','GET status']);
  Object.assign(settings,{host:'192.168.1.40',url:'https://192.168.1.40:8800/private-link/',
    fingerprint:'sample-fingerprint',services:['redis'],lan:true,boot:true});
  await ids.refresh.onclick();
  assert.equal(ids.wifi['aria-checked'],'true');
  assert.equal(ids['share-redis']['aria-checked'],'true');
  assert.doesNotMatch(JSON.stringify(ids),/private-link|sample-fingerprint/);
  ids.reveal.onclick();
  assert.equal(ids.privateUrl.textContent,settings.url);
  assert.equal(ids.fingerprint.textContent,settings.fingerprint);
  ids.prefsClose.onclick();
  assert.doesNotMatch(JSON.stringify(ids),/private-link|sample-fingerprint/);
  ids.prefsButton.onclick();
  ids.reveal.onclick();
  settings.url='https://192.168.1.40:8800/new-link/';
  await ids.refresh.onclick();
  assert.equal(ids.credentials.hidden,true);
  assert.equal(ids.privateUrl.textContent,'');
  ids.disableSharing.onclick();
  await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST wifi/disable','GET status']);
  await ids.wifi.onclick();
  assert.deepEqual(calls.slice(-2),['POST wifi/off','GET status']);
  settings.maintenance=true;
  await ids.refresh.onclick();
  assert.equal(control(0).disabled,true);
  assert.equal(ids.boot.disabled,true);
  const blocked=calls.length;
  await ids['share-redis'].onclick();
  assert.equal(calls.length,blocked);
  settings.maintenance=false;
  settings.remote=true;
  await ids.refresh.onclick();
  ids.en.onclick();
  assert.equal(ids.prefsButton.hidden,true);
  assert.equal(ids.prefs.open,false);
  assert.equal(control(0).disabled,false);
  assert.equal(detail(0).textContent,'192.168.1.40:49100');
  assert.equal(row(2)['.detail'].children[0].textContent,'Not shared');
  assert.doesNotMatch(JSON.stringify(ids),/127\.0\.0\.1|49101|new-link|sample-fingerprint/);
  const remoteCalls=calls.length;
  ids.prefsButton.onclick();
  await ids.boot.onclick();
  assert.equal(calls.length,remoteCalls);
  await control(1).onclick();
  assert.deepEqual(calls.slice(-2),['POST start/postgres','GET status']);
  assert.equal(storage.size,1);
  sandbox.navigator.language='fr-FR';
  localStorage.getItem=()=>{throw Error('Storage disabled')};
  assert.equal(run('initialLanguage()'),'en');
  assert.equal(run('Object.keys(messages.en).sort().join()===Object.keys(messages.ko).sort().join()'),true);
})().catch(error=>{console.error(error);process.exitCode=1});
"""
        check = subprocess.run(["node", "-e", script], text=True, input=page,
                               capture_output=True, timeout=10)
        self.assertEqual(check.returncode, 0, check.stderr)
