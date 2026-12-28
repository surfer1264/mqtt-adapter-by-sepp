/* Offline DOM checks, executing the production script with synthetic nodes. */
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const markup=fs.readFileSync(path.join(__dirname,"..","index.html"),"utf8");
class Node{
 constructor(tag){this.tagName=tag;this.children=[];this.textContent="";this.className="";this.value="";this.checked=false;this.disabled=false;this.hidden=false}
 append(...c){this.children.push(...c)} replaceChildren(...c){this.children=c}
 showModal(){this.open=true} close(){this.open=false}
 querySelectorAll(q){return this.children.flatMap(n=>[...(n.children||[])]).filter(n=>n.tagName==="input"&&n.checked)}
 setAttribute(){}
}
const matches=[...markup.matchAll(/\bid="([^"]+)"/g)];
const nodes=new Map(matches.map(m=>[m[1],new Node("element")]));
assert.equal(nodes.size,matches.length);
const $=id=>{assert(nodes.has(id),"Unknown UI id "+id);return nodes.get(id)};
const requests=[],timers=[];
let response={};
const ctx=vm.createContext({document:{getElementById:$,createElement:t=>new Node(t),querySelectorAll:()=>[]},
 fetch:async(path,o)=>{requests.push([path,o]);return {ok:true,json:async()=>response}},
 setInterval:(fn,delay)=>{timers.push(delay);return 1},setTimeout:()=>{},console,confirm:()=>true});
vm.runInContext(markup.split("<script>")[1].split("</script>")[0].replace("refresh();setInterval(refresh,5000);","setInterval(refresh,5000);"),ctx);
const run=code=>vm.runInContext(code,ctx);
const state={version:"0.6.0",connected:true,host:"192.168.10.8",port:8091,mqttHost:"core-mosquitto",mqttPort:1883,message:"MQTT verbunden",
 revision:"rev",devices:[{name:"hyper01",label:"Hyper 1",sn:"TESTSERIAL",prodkey:"gDa3tb",deviceId:"D1",online:true,age:1,soc:15,packCount:2,packExpected:2,armed:false,acMode:1,outputHomePower:1199,gridInputPower:0,propertyAges:{acMode:10,outputHomePower:1,gridInputPower:1}}],
 discovered:[{prodkey:"gDa3tb",deviceId:"D2",sn:"TESTSERIAL2"}],allowedIps:[],persistent:false,reportPoll:{state:"active",accepted:3,failed:0,message:"getAll alle 60 Sekunden"},reports:10,published:0,rejected:0};
(async()=>{
 response=state;await run("refresh()");
 assert.equal($("online").textContent,"1 / 1");assert.equal($("writeCount").textContent,"Nur Lesen");assert.equal($("pollSummary").textContent,"getAll / 60 s");
 assert.equal($("devices").children.length,1);assert.equal($("devices").children[0].children[1].children[0].textContent,"http://192.168.10.8:8091/hyper01");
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
 assert.deepEqual(timers,[5000]);console.log("GRID DOM checks: overview, exact URLs, discovery, configurable names, write dialog and persistence, one refresh timer: OK");
})().catch(e=>{console.error(e);process.exit(1)});
