/* Offline DOM checks, executing the production script with synthetic nodes. */
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const markup=fs.readFileSync(path.join(__dirname,"..","index.html"),"utf8");
class Node{
 constructor(tag){this.tagName=tag;this.children=[];this.textContent="";this.className="";this.value="";this.checked=false;this.disabled=false;this.hidden=false}
 append(...c){this.children.push(...c)} replaceChildren(...c){this.children=c}
 showModal(){this.open=true} close(){this.open=false}
 querySelectorAll(q){return this.children.flatMap(n=>[...(n.tagName==="input"&&n.checked?[n]:[]),...n.querySelectorAll(q)])} focus(){}
 setAttribute(){}
}
const matches=[...markup.matchAll(/\bid="([^"]+)"/g)];
const nodes=new Map(matches.map(m=>[m[1],new Node("element")]));
assert.equal(nodes.size,matches.length);
const $=id=>{assert(nodes.has(id),"Unknown UI id "+id);return nodes.get(id)};
const requests=[],timers=[];
let response={},malformed=false,answers={},errors=new Set();
const ctx=vm.createContext({document:{getElementById:$,createElement:t=>new Node(t),querySelectorAll:()=>[]},
 fetch:async(path,o)=>{requests.push([path,o]);return malformed||errors.has(path)?{ok:false,status:502,json:async()=>{throw SyntaxError("invalid JSON")}}:{ok:true,status:200,json:async()=>answers[path]??response}},
 setInterval:(fn,delay)=>{timers.push(delay);return 1},setTimeout:()=>{},console,confirm:()=>true});
vm.runInContext(markup.split("<script>")[1].split("</script>")[0].replace("refresh();setInterval(refresh,5000);","setInterval(refresh,5000);"),ctx);
const run=code=>vm.runInContext(code,ctx);
const state={version:"0.6.17",connected:true,host:"192.168.10.8",port:8091,mqttHost:"core-mosquitto",mqttPort:1883,message:"MQTT verbunden",
 revision:"rev",devices:[{name:"hyper01",label:"Hyper 1",sn:"TESTSERIAL",prodkey:"gDa3tb",deviceId:"D1",online:true,age:1,soc:15,packCount:2,packExpected:2,armed:false,acMode:1,outputHomePower:1199,gridInputPower:0,effectiveAcMode:2,directionReason:"Entladen",autoModel:8,inputLimit:1200,outputLimit:1200,propertyAges:{acMode:10,outputHomePower:1,gridInputPower:1,autoModel:1,inputLimit:1,outputLimit:1}}],
 discovered:[{prodkey:"gDa3tb",deviceId:"D2",sn:"TESTSERIAL2"}],allowedIps:[],persistent:false,reportPoll:{state:"active",accepted:3,failed:0,message:"getAll alle 60 Sekunden"},reports:10,published:0,rejected:0,trace:{active:true,hasCapture:true,events:12,capacity:16000,replies:2,checksMatched:1,commandSubscriptions:6,commandSubscriptionsTotal:6,httpReads:7,httpReadErrors:1,httpReadMeanMs:1.75,httpReadMaxMs:8.25,httpReadMaxPowerAgeS:5.25}};
(async()=>{
 response=state;await run("refresh()");
 assert.equal($("traceActive").textContent,"Aufzeichnung aktiv");
 const diag=Object.fromEntries(Array.from({length:$("traceSummary").children.length/2},(_,i)=>[$("traceSummary").children[i*2].textContent,$("traceSummary").children[i*2+1].textContent]));
 assert.equal(diag["HTTP-Reportabfragen"],"7");assert.equal(diag["HTTP-Reportabfragen fehlgeschlagen"],"1");assert.equal(diag["HTTP-Report · Ø Serverzeit"],"1.75 ms");assert.equal(diag["HTTP-Report · längste Serverzeit"],"8.25 ms");assert.equal(diag["HTTP-Report · ältester Leistungswert"],"5.25 s");assert.ok($("standbyJobs").children.some(n=>n.textContent==="Kein Auftrag"));assert.ok($("traceSummary").children.some(n=>n.textContent==="12 / 16000"));assert.equal($("online").textContent,"1 / 1");assert.equal($("writeCount").textContent,"Nur Lesen");assert.equal($("pollSummary").textContent,"getAll / 60 s");
 response={...state,reportPoll:{...state.reportPoll,adaptiveEnabled:true,adaptiveAccepted:4,adaptiveFailed:1},trace:{...state.trace,adaptiveReads:5,adaptiveReadErrors:1,energySubscriptions:3,energySubscriptionsTotal:3,energyMessages:18,energyPowerMessages:16,energyNoPowerMessages:2,regularPowerMessages:7,readReplyPowerMessages:4}};
 await run("refresh()");
 assert.equal($("pollSummary").textContent,"getAll / 60 s");
 assert.match(markup, /<button id="cloudOff">Cloud-MQTT freigeben<\/button>/);
 const adaptiveDiag=Object.fromEntries(Array.from({length:$("traceSummary").children.length/2},(_,i)=>[$("traceSummary").children[i*2].textContent,$("traceSummary").children[i*2+1].textContent]));
 assert.equal(adaptiveDiag["Zusätzliche getAll-Bedarfsabfragen"],"5");
 assert.equal(adaptiveDiag["Bedarfsabfragen fehlgeschlagen"],"1");
 assert.equal(adaptiveDiag["Energie-Topic-Abonnements"],"3 / 3");
 assert.equal(adaptiveDiag["properties/energy · Meldungen"],"18");
 assert.equal(adaptiveDiag["davon mit numerischen Leistungsfeldern"],"16");
 assert.equal(adaptiveDiag["davon ohne bekannte Leistungsfelder"],"2");
 assert.equal(adaptiveDiag["Normale MQTT-Leistungsmeldungen"],"7");
 assert.equal(adaptiveDiag["Leistungsmeldungen in getAll-Antworten"],"4");
 response={...state,standbyAckEnabled:true,devices:[{...state.devices[0],standby:{phase:"await_mode",ackPending:true,commands:1,elapsedS:2}}],trace:{...state.trace,standbyAckPending:17,standbyObserved:12}};
 await run("refresh()");
 assert.ok($("standbyJobs").children.some(n=>n.textContent.includes("Aus-Befehl quittiert · realer Stillstand noch offen")));
 const ackDiag=Object.fromEntries(Array.from({length:$("traceSummary").children.length/2},(_,i)=>[$("traceSummary").children[i*2].textContent,$("traceSummary").children[i*2+1].textContent]));
 assert.equal(ackDiag["Standby · quittiert, Stillstand offen"],"17");assert.equal(ackDiag["Standby · nachträglich real bestätigt"],"12");
 assert.ok($("details").children.some(n=>n.textContent==="Standby · Gerätequittung früh zurückmelden"));

 response=state;await run("refresh()");
 assert.ok($("direction").children[1].children.some(n=>n.textContent==="2 · Entladen"));assert.ok($("details").children.some(n=>n.textContent==="HTTP-Schreibvorgänge bestätigt"));assert.equal($("devices").children.length,1);assert.equal($("devices").children[0].children[2].children[0].textContent,"http://192.168.10.8:8091/hyper01");
 run('$("arm").onclick()');assert.equal($("persistent").checked,false);assert.equal($("exclusive").checked,false);
 $("ips").value="192.168.10.5";$("exclusive").checked=true;$("persistent").checked=true;
 await run('$("armForm").onsubmit({preventDefault(){}})');
 const req=requests.find(x=>x[0]==="./api/arm");assert.ok(req);
 assert.deepEqual(JSON.parse(req[1].body),{revision:"rev",ips:["192.168.10.5"],names:["hyper01"],persistent:true,exclusive:true});
 run('edit(-1,S.discovered[0])');assert.equal($("f_name").value,"hyper02");assert.equal($("f_sn").value,"TESTSERIAL2");
 await run('$("editForm").onsubmit({preventDefault(){}})');
 const save=requests.find(x=>x[0]==="./api/devices");assert.equal(JSON.parse(save[1].body).revision,"rev");assert.equal(JSON.parse(save[1].body).devices[1].deviceId,"D2");
 response={...state,persistent:true,allowedIps:["192.168.10.5"],devices:[{...state.devices[0],armed:true}]};await run("refresh()");
 assert.equal($("writeCount").textContent,"1 freigegeben");assert.match($("policy").textContent,/Dauerhafte Freigabe/);
 // Ingress temporarily returns plain HTTP 502; status error clears upon recovery,
 // but unrelated failed write/export notices must stay until their own resolution.
 malformed=true;await run("refresh()");
 assert.match($("notice").textContent,/HTTP 502/);
 assert.equal($("mqtt").textContent,"Status nicht erreichbar");
 malformed=false;await run("refresh()");
 assert.equal($("notice").textContent,"");
 assert.equal($("mqtt").textContent,"MQTT verbunden");
 run('notice("Schreibweg konnte nicht freigegeben werden",true)');
 await run("refresh()");
 assert.equal($("notice").textContent,"Schreibweg konnte nicht freigegeben werden");
 // Optional controls are disabled by default; enabling options exposes only explicit actions.
 assert.equal($("managerCheck").disabled,true);assert.equal($("cloudCheck").disabled,true);assert.equal($("wanCheck").disabled,true);
 const guard={desired:false,state:"off",addresses:[],targetPolicy:{revision:"p",manual:[],excluded:[],dnsAddresses:["93.184.216.34"]}};
 const cloud={host:"mqtt.zendure.tech",port:1883,ready:true,addresses:["93.184.216.34"],dnsAddresses:["93.184.216.34"],reason:"Bereit",revision:"r",policyRevision:"p",guard,observed:0,precheck:true,localFresh:true,allHyper:true,connections:[{ip:"93.184.216.34",established:0}],localReportCheck:{maxAgeSeconds:90,rows:[{label:"Hyper 1",age:1,ready:true,reason:"Aktuell"}]}};
 const wan={revision:"w",allReady:true,rows:[{name:"hyper01",sn:"TESTSERIAL",label:"Hyper 1",confirmed:true,ready:true,ip:"192.168.10.161",mac:"94:00:00:00:00:01",state:"off",reason:"Bereit"}]};
 response={...state,access:{managerEnabled:true,wanEnabled:true,cloudEnabled:true,guard}};
 answers={"./api/cloud-inspect":cloud,"./api/wan-status":wan,"./api/manager-status":{mode:"smart",off:false}};
 const before=requests.length;await run("refresh()");
 assert.deepEqual(requests.slice(before).map(r=>r[0]),["./api/status","./api/cloud-inspect","./api/wan-status","./api/manager-status"]);
 assert.equal($("managerCheck").disabled,false);assert.equal($("managerOff").disabled,false);
 assert.equal($("managerOverview").textContent,"smart");assert.equal($("cloudOverview").textContent,"Eigene Sperre aus");assert.equal($("wanOverview").textContent,"Alle gesperrt");
 assert.equal($("cloudOn").disabled,false);assert.equal($("wanAllow").disabled,false);
 assert.ok($("cloudPreview").children.some(n=>n.textContent==="TCP-Ziel 93.184.216.34"));
 assert.ok($("guardDetails").children.some(n=>n.textContent==="Firewall-Treffer (Zendure-Cloud-MQTT)"));
 assert.equal($("devices").children[0].children[1].children[0].textContent,"192.168.10.161");
 assert.match(markup,/details class="net-status"><summary><strong>Zendure-Cloud-IP-Adressen verwalten/);
 $("manualTargetIp").value="192.0.2.1";const n=requests.length;await run("refresh()");
 assert.equal(requests.length,n+1);assert.equal($("manualTargetIp").value,"192.0.2.1");
 // Guard action followed by automatic read; preserve both detail and action result.
 const active={...guard,state:"active",desired:true,updated:Date.now()/1000,addresses:["93.184.216.34"],packets:6,message:"Aktiv"};
 answers["./api/cloud-guard-on"]=active;answers["./api/cloud-inspect"]={...cloud,ready:false,reason:"Sperre bereits angefordert",guard:active};
 response={...response,access:{...response.access,guard:active}};await run('$("cloudOn").onclick()');
 // onclick callback doesn't return the promise; wait until background action settles.
 while(run("accessBusy"))await new Promise(r=>setImmediate(r));
 assert.equal($("cloudOverview").textContent,"Gesperrt");assert.equal($("cloudOn").disabled,true);assert.equal($("cloudNote").textContent,"Aktiv");
 assert.ok($("cloudPreview").children.some(n=>n.textContent==="DNS-Zieladressen"));assert.ok($("guardDetails").children.some(n=>n.textContent==="6"));
 // Manual IP draft survives refresh; explicit commit uses policy revision, never an automatic write.
 answers["./api/cloud-targets"]={...active,message:"Gespeichert"};
 await run('$("manualTargetSave").onclick()');while(run("accessBusy"))await new Promise(r=>setImmediate(r));
 const targetReq=requests.find(r=>r[0]==="./api/cloud-targets");
 assert.deepEqual(JSON.parse(targetReq[1].body),{confirm:true,revision:"p",policy:{manual:["192.0.2.1"],excluded:[]}});
 // Read failure and expiry must not claim blocked or allow an action.
 errors.add("./api/wan-status");await run("refresh(true)");assert.equal($("wanOverview").textContent,"Unbekannt");assert.equal($("wanAllow").disabled,true);errors.clear();
 answers["./api/manager-status"]={mode:"off",off:true};await run("refresh(true)");assert.equal($("managerOverview").textContent,"OFF");assert.equal($("managerOff").disabled,true);
 run("accessLast.wan=Date.now()-100000;render()");assert.equal($("wanOverview").textContent,"Unbekannt");assert.equal($("wanAllow").disabled,true);
 run("accessLast.manager=Date.now()-100000;render()");assert.equal($("managerOverview").textContent,"Unbekannt");
 assert.ok(!requests.some(r=>r[0]==="./api/manager-off"||r[0]==="./api/wan-set"));
 // Capture is inactive until a deliberate button click.
 const idle={active:false,hasCapture:false,events:0,capacity:16000};
 response={...state,trace:idle};await run("refresh()");
 assert.equal($("traceActive").textContent,"Aus");assert.equal($("traceStart").disabled,false);
 assert.equal($("traceStop").disabled,true);assert.equal($("traceSave").disabled,true);
 const start={active:true,hasCapture:true,events:2,capacity:16000};
 response={...state,trace:start};answers["./api/trace-start"]=start;
 await run('$("traceStart").onclick()');
 assert.equal($("traceActive").textContent,"Aufzeichnung aktiv");assert.equal($("traceStop").disabled,false);
 assert.deepEqual(JSON.parse(requests.find(r=>r[0]==="./api/trace-start")[1].body),{confirm:true,replace:false});
 const stopped={...start,active:false,events:15,stopped:"2026-12-30T12:00:00Z"};
 response={...state,trace:stopped};answers["./api/trace-stop"]=stopped;
 await run('$("traceStop").onclick()');assert.equal($("traceActive").textContent,"Beendet");
 assert.equal($("traceSave").disabled,false);assert.equal($("traceStart").disabled,false);assert.equal($("traceStop").disabled,true);
 await run("refresh()");assert.ok($("traceSummary").children.some(n=>n.textContent==="15 / 16000"));
 response={...state,trace:start};await run('$("traceStart").onclick()');
 assert.deepEqual(JSON.parse(requests.filter(r=>r[0]==="./api/trace-start").at(-1)[1].body),{confirm:true,replace:true});
 assert.deepEqual(timers,[5000]);console.log("GRID DOM checks: overview, exact URLs, discovery, configurable names, write dialog and persistence, one refresh timer: OK");
})().catch(e=>{console.error(e);process.exit(1)});
