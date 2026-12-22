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
const storage=new Map(),calls=[],requests=[],redirects=[],copied=[];
const localStorage={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)};
const phone={model:'SM-F731N',android:'15',level:0,temperature:295,kernel:'5.15.153-android13-demo'};
const services=[{name:'redis',state:'running',port:49100,check:'PONG',owned:true},
  {name:'postgres',state:'idle'}, {name:'nginx',state:'running',port:49101,owned:false},
  {name:'mysql',state:'error',error:'sensitive detail'}];
let response={phone,services},statusCode=200;
const sandbox={document,localStorage,navigator:{language:'ko-KR',clipboard:{writeText:s=>copied.push(s)}},
  location:{protocol:'http:',pathname:'/local/',replace:path=>redirects.push(path)},
  setInterval(){},setTimeout(){},clearTimeout(){},
  confirm(){throw Error('A phone stop should not prompt about data loss')},
  async fetch(path,options){
    assert.equal(options.headers['X-JogakCloud'],'1');
    assert.equal(options.credentials,'same-origin');
    assert.equal(options.redirect,'error');
    requests.push(options.headers);
    calls.push(options.method+' '+path);
    return {ok:statusCode===200,status:statusCode,json:async()=>response};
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
  assert.equal(ids.accessBar.hidden,true);
  assert.equal(ids.deviceStats.hidden,true);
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
  assert.equal(ids.manageRecovery.hidden,true);
  assert.equal(ids.recoveryOptions.hidden,true);
  assert.equal(ids.powerBar.hidden,true);
  assert.equal(ids.managePower.hidden,true);
  assert.equal(ids.powerOptions.hidden,true);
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

  // The owner must opt in, even for a previously saved port. A polling refresh
  // cannot clobber a draft port or an extra routed network.
  Object.assign(phone,{storageFree:2**31,storageTotal:2**36,uptimeSeconds:90060});
  Object.assign(settings,{lan:false,remote:false,host:'',url:'',fingerprint:'',services:[],dashboardPort:18443,
    dashboardUrl:'',accessCode:'',codeSeconds:0,sessionCount:0,allowedNetwork:'',wifiError:''});
  await ids.refresh.onclick();
  assert.equal(ids.disk.textContent,'2.0 / 64.0 GiB');
  assert.equal(ids.uptime.textContent,'1d 1h 1m');
  assert.equal(ids.accessBar.hidden,false);
  assert.equal(ids.homeCopy.hidden,true);
  ids.manageAccess.onclick();
  assert.equal(ids.dashboardPort.value,'18443');
  const idle=calls.length;
  for(const value of ['','1023','17861','18222','65536','01900','10e2']){
    ids.dashboardPort.value=value;ids.wifi.onclick();
    assert.equal(ids.ask.open,false);
    assert.match(ids.settingsNote.textContent,/port/);
  }
  ids.dashboardPort.value='19443';
  for(const value of ['0.0.0.0/0','8.8.8.0/24','172.32.0.0/16','10.0.1.4/24','10.1.2.3/33','10.0.0.0/8','10.00.2.3/32']){
    ids.allowedNetwork.value=value;ids.wifi.onclick();
    assert.equal(ids.ask.open,false);
    assert.match(ids.settingsNote.textContent,/private IPv4/);
  }
  assert.equal(calls.length,idle);
  ids.allowedNetwork.value='192.168.2.0/24';
  await ids.refresh.onclick();
  ids.wifi.onclick();
  assert.equal(ids.ask.open,true);
  assert.match(ids.explanation.textContent,/19443.*192\.168\.2\.0\/24/);
  ids.cancel.onclick();
  assert.deepEqual(calls.slice(idle),['GET status']);
  ids.wifi.onclick();await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST wifi/on','GET status']);
  assert.equal(requests.at(-2)['X-Jogak-Port'],'19443');
  assert.equal(requests.at(-2)['X-Jogak-Network'],'192.168.2.0/24');
  ids.allowedNetwork.value='';
  ids.wifi.onclick();await ids.apply.onclick();
  assert.ok(!('X-Jogak-Network' in requests.at(-2)));
  Object.assign(settings,{lan:true,host:'192.168.1.40',dashboardPort:19443,dashboardUrl:'https://192.168.1.40:19443/',
    allowedNetwork:'192.168.2.0/24',url:'https://192.168.1.40:19443/private-control/',fingerprint:'fingerprint-fixture'});
  await ids.refresh.onclick();
  assert.equal(ids.homeUrl.textContent,settings.dashboardUrl);
  assert.equal(ids.dashboardPort.disabled,true);
  assert.equal(ids.allowedNetwork.disabled,true);
  assert.equal(ids.allowedNetwork.value,settings.allowedNetwork);
  await ids.homeCopy.onclick();await ids.copyDashboard.onclick();
  assert.deepEqual(copied,[settings.dashboardUrl,settings.dashboardUrl]);
  assert.doesNotMatch(JSON.stringify(ids),/private-control|fingerprint-fixture/);
  settings.dashboardUrl=settings.url;
  await ids.refresh.onclick();await ids.homeCopy.onclick();
  assert.equal(ids.homeCopy.hidden,true);
  assert.equal(ids.homeUrl.textContent,'');
  assert.equal(copied.length,2);
  settings.dashboardUrl='https://192.168.1.40:19443/';
  await ids.refresh.onclick();
  await ids.viewCode.onclick();
  assert.deepEqual(calls.slice(-2),['POST wifi/invite/view','GET status']);
  Object.assign(settings,{accessCode:'08089070',codeSeconds:299,codeControl:false});
  await ids.refresh.onclick();
  assert.match(ids.codeState.textContent,/View only/);
  assert.doesNotMatch(JSON.stringify(ids),/08089070/);
  ids.revealCode.onclick();
  assert.equal(ids.accessCode.textContent,'08089070');
  assert.equal(ids.codeFingerprint.textContent,'fingerprint-fixture');
  await ids.refresh.onclick();
  assert.equal(ids.accessCode.textContent,'08089070');
  document.hidden=true;document.onvisibilitychange();
  assert.doesNotMatch(JSON.stringify(ids),/08089070|fingerprint-fixture/);
  document.hidden=false;await ids.refresh.onclick();
  ids.revealCode.onclick();ids.prefsClose.onclick();
  assert.doesNotMatch(JSON.stringify(ids),/08089070|fingerprint-fixture/);
  ids.manageAccess.onclick();
  ids.controlCode.onclick();
  assert.equal(ids.ask.open,true);
  assert.match(ids.explanation.textContent,/start and stop/);
  await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST wifi/invite/control','GET status']);
  Object.assign(settings,{accessCode:'67349123',codeControl:true,codeSeconds:300});
  await ids.refresh.onclick();
  ids.revealCode.onclick();
  assert.equal(ids.accessCode.textContent,'67349123');
  assert.match(ids.codeState.textContent,/Service control/);
  settings.accessCode='91236734';
  await ids.refresh.onclick();
  assert.equal(ids.accessCode.textContent,'');
  ids.revealCode.onclick();
  run('codeUntil=Date.now()-1;drawCode()');
  assert.equal(ids.oneTime.hidden,true);
  assert.equal(ids.accessCode.textContent,'');
  Object.assign(settings,{sessionCount:8,accessCode:'',codeSeconds:0});
  await ids.refresh.onclick();
  assert.equal(ids.viewCode.disabled,true);
  assert.equal(ids.controlCode.disabled,true);
  assert.match(ids.sessionCount.textContent,/8 \/ 8/);
  ids.revokeAccess.onclick();await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST wifi/revoke','GET status']);
  Object.assign(settings,{accessCode:'88880909',sessionCount:0,codeSeconds:20});
  await ids.refresh.onclick();ids.revealCode.onclick();
  assert.equal(ids.accessCode.textContent,'88880909');
  statusCode=503;await ids.refresh.onclick();
  assert.equal(ids.prefs.open,false);
  assert.doesNotMatch(JSON.stringify(ids),/88880909|private-control|fingerprint-fixture/);
  statusCode=200;
  Object.assign(settings,{lan:false,wifiError:'port_unavailable',error:'wifi'});
  await ids.refresh.onclick();ids.manageAccess.onclick();
  assert.match(ids.settingsNote.textContent,/open the port/);
  ids.ko.onclick();
  assert.match(ids.settingsNote.textContent,/포트/);
  assert.equal(ids.uptime.textContent,'1일 1시간 1분');

  // Alpha.7 recovery is local to the owner. Only the Android app requests identification.
  const recovery={network:false,ssh:false,watchdog:false,updates:false,matched:false,available:false,
    restarts:3,state:'off',trustedBrowsers:0};
  Object.assign(settings,{error:'',wifiError:'',recovery,accessCode:'',codeSeconds:0});
  await ids.refresh.onclick();
  ids.prefsClose.onclick();ids.manageRecovery.onclick();
  assert.equal(ids.recoveryTitle.textContent,'자동 복구');
  assert.equal(ids.prefs.open,true);
  assert.equal(ids.recoveryOptions.hidden,false);
  assert.equal(ids.identificationHelp.hidden,false);
  assert.match(ids.restartCount.textContent,/3회/);
  assert.equal(ids['recover-network'].disabled,true);
  assert.equal(ids['recover-ssh'].disabled,true);
  const noPermission=calls.length;
  ids['recover-network'].onclick();ids['recover-ssh'].onclick();
  assert.equal(ids.ask.open,false);
  assert.equal(calls.length,noPermission);
  for(const name of ['watchdog','updates']){
    const toggle=ids['recover-'+name],beforeToggle=calls.length;
    toggle.onclick();
    assert.equal(ids.ask.open,true);
    assert.ok(ids.question.textContent&&ids.explanation.textContent);
    ids.cancel.onclick();
    assert.equal(calls.length,beforeToggle);
    toggle.onclick();await ids.apply.onclick();
    assert.deepEqual(calls.slice(-2),['POST recovery/'+name+'/on','GET status']);
    recovery[name]=true;await ids.refresh.onclick();
    assert.equal(toggle['aria-checked'],'true');
    await toggle.onclick();
    assert.deepEqual(calls.slice(-2),['POST recovery/'+name+'/off','GET status']);
    recovery[name]=false;
  }
  recovery.available=true;
  await ids.refresh.onclick();
  assert.equal(ids.identificationHelp.hidden,true);
  ids['recover-network'].onclick();
  assert.match(ids.explanation.textContent,/19443.*추가 사설망/);
  // Recheck eligibility after the owner opens a confirmation.
  recovery.available=false;
  const stale=calls.length;
  await ids.apply.onclick();
  assert.equal(calls.length,stale);
  recovery.available=true;
  ids['recover-network'].onclick();await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST recovery/network/on','GET status']);
  assert.ok(!('X-Jogak-Network' in requests.at(-2)));
  Object.assign(recovery,{network:true,matched:true,state:'active',trustedBrowsers:2});
  settings.lan=true;await ids.refresh.onclick();
  assert.match(ids.accessInfo.textContent,/연결됨/);
  assert.equal(ids.rememberGuide.hidden,false);
  assert.match(ids.rememberedCount.textContent,/2개/);
  assert.equal(ids.rememberedHelp.hidden,false);
  assert.equal(ids.forgetBrowsers.hidden,true);
  assert.equal(ids['recover-ssh'].disabled,true);
  assert.match(ids.sshRecoveryHint.textContent,/jogak key pair/);
  // Confirm SSH separately for an existing key even when the listener is off.
  const paired=()=>run("latest={...latest,studio:{key:{paired:true,enabled:false}}};sheetState()");
  paired();
  assert.equal(ids['recover-ssh'].disabled,false);
  ids['recover-ssh'].onclick();
  assert.match(ids.explanation.textContent,/SSH가 꺼져.*기존 키/);
  await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST recovery/ssh/on','GET status']);
  ids.wifi.onclick();assert.match(ids.explanation.textContent,/브라우저/);ids.cancel.onclick();
  ids.revokeAccess.onclick();assert.match(ids.explanation.textContent,/브라우저/);ids.cancel.onclick();
  settings.lan=false;
  Object.assign(recovery,{matched:false,state:'waiting'});
  await ids.refresh.onclick();paired();
  assert.equal(ids['recover-ssh'].disabled,true);
  assert.match(ids.accessInfo.textContent,/대기/);
  assert.equal(ids.rememberGuide.hidden,true);
  assert.equal(ids.disableSharing.hidden,false);
  assert.equal(ids.forgetBrowsers.hidden,false);
  ids.forgetBrowsers.onclick();await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST recovery/browsers/off','GET status']);
  ids.en.onclick();
  Object.assign(recovery,{trustedBrowsers:0,available:false,state:'permission',ssh:true});
  await ids.refresh.onclick();
  assert.match(ids.recoveryState.textContent,/Wi-Fi identification/);
  assert.equal(ids.forgetBrowsers.hidden,true);
  assert.equal(ids['recover-network'].disabled,false);
  assert.equal(ids['recover-ssh'].disabled,false);
  await ids['recover-ssh'].onclick();
  assert.deepEqual(calls.slice(-2),['POST recovery/ssh/off','GET status']);
  ids['recover-network'].onclick();
  assert.match(ids.explanation.textContent,/SSH.*remembered browsers/);
  await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST recovery/network/off','GET status']);
  settings.maintenance=true;await ids.refresh.onclick();
  assert.ok(['updates','watchdog','network','ssh'].every(name=>ids['recover-'+name].disabled));
  settings.maintenance=false;ids.ko.onclick();

  // Power controls and the phone's continuous-test record are owner-only.
  const trial={state:'idle',seconds:0,samples:0,reason:'',startLevel:-1,endLevel:-1,gapSeconds:0};
  const power={mode:false,wake:false,held:false,exempt:false,plugged:true,saver:false,
    interactive:true,paused:false,level:91,remainingMinutes:-1,trial};
  settings.power=power;
  await ids.refresh.onclick();
  assert.equal(ids.powerBar.hidden,false);
  assert.equal(ids.battery.textContent,'91%');
  assert.match(ids.powerSource.textContent,/전원 연결/);
  assert.equal(ids.managePower.hidden,false);
  ids.prefsClose.onclick();ids.managePower.onclick();
  assert.equal(ids.prefs.open,true);
  assert.equal(ids.powerOptions.hidden,false);
  assert.equal(ids.powerMode['aria-checked'],'false');
  assert.equal(ids.powerWake.disabled,true);
  assert.equal(ids.trialAction.disabled,true);
  assert.match(ids.trialHint.textContent,/24시간 서버 모드/);
  assert.equal(ids.trialSummary.hidden,true);
  const noMode=calls.length;
  ids.powerWake.onclick();ids.trialAction.onclick();
  assert.equal(ids.ask.open,false);
  ids.powerMode.onclick();assert.match(ids.explanation.textContent,/10%.*MySQL/);
  ids.cancel.onclick();assert.equal(calls.length,noMode);
  ids.powerMode.onclick();await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST power/mode/on','GET status']);
  Object.assign(power,{mode:true,plugged:false,saver:true});
  await ids.refresh.onclick();
  assert.match(ids.powerEstimate.textContent,/수집/);
  assert.equal(ids.estimateGuide.hidden,false);
  assert.match(ids.displayState.textContent,/화면 켜짐.*절전 켜짐/);
  assert.equal(ids.powerWake.disabled,false);
  assert.match(ids.trialHint.textContent,/PostgreSQL/);
  assert.equal(ids.trialAdvice.hidden,false);
  ids.powerWake.onclick();assert.match(ids.explanation.textContent,/배터리/);
  await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST power/wake/on','GET status']);
  Object.assign(power,{wake:true,held:false,exempt:true,remainingMinutes:427});
  await ids.refresh.onclick();
  assert.match(ids.powerEstimate.textContent,/10%.*427분/);
  assert.match(ids.optimizationState.textContent,/최적화 제외/);
  assert.match(ids.wakeState.textContent,/대기/);
  power.held=true;
  ids.en.onclick();
  assert.match(ids.wakeState.textContent,/lock held/);
  assert.match(ids.powerEstimate.textContent,/427 min to 10%/);
  assert.equal(ids.estimateGuide.hidden,true);
  assert.equal(ids.trialAdvice.hidden,true);
  await ids.powerWake.onclick();
  assert.deepEqual(calls.slice(-2),['POST power/wake/off','GET status']);
  response.services=services.map(row=>({...row,state:'running'}));
  power.level=10;
  await ids.refresh.onclick();
  assert.equal(ids.trialAction.disabled,true);
  assert.match(ids.trialHint.textContent,/above 10%/);
  power.level=93;
  await ids.refresh.onclick();
  assert.equal(ids.trialAction.disabled,false);
  ids.trialAction.onclick();
  assert.match(ids.explanation.textContent,/24 hours.*screen/);
  // A service can stop while a confirmation is open.
  response.services[0].state='idle';
  const staleTrial=calls.length;
  await ids.apply.onclick();
  assert.equal(calls.length,staleTrial);
  response.services[0].state='running';
  ids.trialAction.onclick();await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST power/trial/on','GET status']);
  trial.state='armed';
  await ids.refresh.onclick();
  assert.match(ids.trialState.textContent,/Waiting/);
  assert.match(ids.trialAction.textContent,/Cancel/);
  assert.equal(ids.trialSummary.hidden,false);
  Object.assign(trial,{state:'running',seconds:3672,samples:501,startLevel:93,endLevel:81,gapSeconds:15});
  power.interactive=false;await ids.refresh.onclick();
  assert.match(ids.trialSummary.textContent,/Running.*01:01:12/);
  assert.match(ids.trialMetrics.textContent,/501 samples.*15 s.*93%.*81%/);
  assert.equal(ids.trialProgress.value,3672);
  assert.match(ids.displayState.textContent,/Screen off/);
  ids.trialAction.onclick();await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST power/trial/off','GET status']);
  Object.assign(trial,{state:'cancelled',reason:'user'});
  await ids.refresh.onclick();
  assert.match(ids.trialReason.textContent,/cancelled/);
  for(const reason of ['power','screen','service','low','gap','restart','probe','network','storage']){
    Object.assign(trial,{state:'failed',reason});
    await ids.refresh.onclick();
    assert.equal(ids.trialReason.hidden,false);
    assert.ok(ids.trialReason.textContent);
  }
  trial.reason='private diagnostic';await ids.refresh.onclick();
  assert.doesNotMatch(JSON.stringify(ids),/private diagnostic/);
  Object.assign(trial,{state:'passed',seconds:86403,reason:''});await ids.refresh.onclick();
  assert.match(ids.trialState.textContent,/Passed/);
  assert.equal(ids.trialReason.hidden,true);
  assert.equal(ids.trialProgress.value,86400);
  settings.maintenance=true;await ids.refresh.onclick();
  assert.ok(ids.powerMode.disabled&&ids.powerWake.disabled&&ids.trialAction.disabled);
  settings.maintenance=false;
  response.services=services;
  Object.assign(power,{paused:true,level:9,held:false,remainingMinutes:0});
  await ids.refresh.onclick();
  assert.equal(ids.powerPaused.hidden,false);
  assert.equal(control(1).disabled,true);
  const paused=calls.length;
  await control(1).onclick();
  assert.equal(calls.length,paused);
  ids.powerMode.onclick();assert.match(ids.explanation.textContent,/resumes paused services/);
  await ids.apply.onclick();
  assert.deepEqual(calls.slice(-2),['POST power/mode/off','GET status']);
  Object.assign(power,{mode:false,wake:false,paused:false,remainingMinutes:25});
  await ids.refresh.onclick();
  assert.equal(ids.powerPaused.hidden,true);
  assert.equal(control(1).disabled,false);
  assert.match(ids.powerEstimate.textContent,/25 min to 0%/);
  statusCode=503;await ids.refresh.onclick();
  assert.equal(ids.trialSummary.hidden,true);
  assert.equal(ids.powerBar.hidden,true);
  assert.equal(ids.prefs.open,false);
  statusCode=200;ids.ko.onclick();

  // HTTPS login gives viewers no action even if a disabled button is invoked.
  sandbox.location.protocol='https:';sandbox.location.pathname='/';
  response.settings={remote:true,session:true,readOnly:true,lan:true,services:[],recovery,power};
  await ids.refresh.onclick();
  assert.equal(ids.powerBar.hidden,false);
  assert.match(ids.powerEstimate.textContent,/0%.*25분/);
  assert.equal(ids.powerOptions.hidden,true);
  assert.equal(ids.managePower.hidden,true);
  assert.equal(ids.trialCard.hidden,true);
  assert.equal(ids.trialMetrics.textContent,'');
  assert.equal(ids.trialSummary.textContent,'');
  assert.equal(ids.manageAccess.hidden,true);
  assert.equal(ids.manageRecovery.hidden,true);
  assert.equal(ids.recoveryOptions.hidden,true);
  assert.equal(ids.rememberedCount.textContent,'');
  assert.equal(ids.restartCount.textContent,'');
  assert.equal(ids.logout.hidden,false);
  assert.equal(ids.prefsButton.hidden,true);
  assert.equal(ids.homeUrl.textContent,'');
  assert.equal(ids.accessInfo.textContent,'조회 전용');
  assert.equal(control(0).disabled,true);
  assert.equal(control(1).disabled,true);
  const readOnly=calls.length;
  ids.managePower.onclick();ids.powerMode.onclick();ids.powerWake.onclick();ids.trialAction.onclick();
  ids.manageRecovery.onclick();ids['recover-network'].onclick();ids.forgetBrowsers.onclick();
  await control(0).onclick();await control(1).onclick();ids.manageAccess.onclick();await ids.wifi.onclick();
  assert.equal(calls.length,readOnly);
  response.settings.readOnly=false;
  await ids.refresh.onclick();
  assert.equal(control(1).disabled,false);
  await control(1).onclick();
  assert.deepEqual(calls.slice(-2),['POST start/postgres','GET status']);
  await ids.logout.onclick();
  assert.equal(calls.at(-1),'POST logout');
  assert.deepEqual(redirects,['/']);
  statusCode=401;await ids.refresh.onclick();
  assert.deepEqual(redirects,['/','/']);
  statusCode=200;response.settings.session=false;sandbox.location.pathname='/private-control/';
  await ids.refresh.onclick();
  assert.equal(ids.accessBar.hidden,true);
  statusCode=401;await ids.refresh.onclick();
  assert.deepEqual(redirects,['/','/']);
  assert.equal(storage.size,1);
  assert.doesNotMatch(JSON.stringify([...storage]),/private-control|fingerprint|08089070|67349123|88880909/);
  sandbox.navigator.language='fr-FR';
  localStorage.getItem=()=>{throw Error('Storage disabled')};
  assert.equal(run('initialLanguage()'),'en');
  assert.equal(run('Object.keys(messages.en).sort().join()===Object.keys(messages.ko).sort().join()'),true);
})().catch(error=>{console.error(error);process.exitCode=1});
"""
        check = subprocess.run(["node", "-e", script], text=True, input=page,
                               capture_output=True, timeout=10)
        self.assertEqual(check.returncode, 0, check.stderr)
