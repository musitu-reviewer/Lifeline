"use strict";
// Actual recovered page code; DOM, session storage and RPC are boundary doubles.
// No claim of native browser, server authorization or financial acceptance.
const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs"), path=require("node:path"), vm=require("node:vm"), crypto=require("node:crypto");
const source=fs.readFileSync(path.join(__dirname,"../lifeline_hospitality/lifeline_hospitality/lifeline_hospitality/page/lifeline_reception/lifeline_reception.js"),"utf8");

class Element {
  constructor(tag){this.tagName=tag;this.children=[];this.style={};this.attributes={};this.listeners={};this.textContent="";this.value="";this.isConnected=true;}
  appendChild(n){this.children.push(n);return n;}
  replaceChildren(...n){this.children=n;}
  setAttribute(k,v){this.attributes[k]=v;}
  addEventListener(k,f){this.listeners[k]=f;}
  click(){return this.listeners.click?.();}
}
function descendants(n){return [n,...n.children.flatMap(descendants)];}
function storage(failWrite=false){
  const map=new Map();
  return {map,getItem:k=>map.get(k)??null,setItem:(k,v)=>{if(failWrite)throw Error("Storage blocked");map.set(k,v);},removeItem:k=>map.delete(k)};
}
async function flush(){for(let i=0;i<5;i++)await new Promise(resolve=>setImmediate(resolve));}
async function loadPage(store,post,actor="reception@example.test",board=null,folio=null,quote=null){
  let tick;
  const root=new Element("main");
  const document={createElement:tag=>new Element(tag),hidden:false};
  const window={confirm:()=>true,sessionStorage:store,location:{origin:"https://lifeline-v4.test"}};
  const frappe={pages:{"lifeline-reception":{}},session:{user:actor},ui:{make_app_page:()=>({main:[root]})},user:{has_role:()=>false},set_route:()=>{},call:async({method,args,type})=>{
    if(type==="POST")return post(method,args);
    if(method.endsWith(".room_board")){if(board)return {message:await board()};return {message:{classification:"SYNTHETIC",server_utc:"2026-12-16T06:00:00Z",guest_choices:[{id:"LIFELINE SYNTHETIC GUEST",label:"Synthetic guest"}],rooms:[{room:"TEST-01",room_label:"Fixture",readiness:"READY"}]}};}
    if(method.endsWith(".folio_summary")&&folio)return {message:await folio(args)};
    if(method.endsWith(".quote_stay")&&quote)return {message:await quote(args)};
    if(method.endsWith(".current_shift"))return {message:null};
    return {message:[]};
  }};
  const context=vm.createContext({frappe,document,window,sessionStorage:store,crypto,Intl,Date,JSON,Set,setInterval:fn=>{tick=fn;return 1;},clearInterval:()=>{}});
  vm.runInContext(source,context);
  frappe.pages["lifeline-reception"].on_page_load({});
  await flush();
  const find=(tag,label)=>descendants(root).find(x=>x.tagName===tag&&(label===undefined||x.textContent===label));
  async function start(){const input=descendants(root).find(x=>x.tagName==="input"&&x.type==="datetime-local");assert.ok(input,"Actual room deadline input");input.value="2026-12-16T12:00";const guest=find("select");if(guest)guest.value="LIFELINE SYNTHETIC GUEST";const b=find("button","Start stay");assert.ok(b,"Actual start-stay control");b.click();await flush();}
  async function retry(){const b=find("button","Retry unresolved request");assert.ok(b,"Actual retry control");b.click();await flush();}
  return {root,start,retry,tick:async()=>{tick();await flush();}};
}

test("a failed request survives page reload and retry preserves its exact key and payload",async()=>{
  const store=storage(),calls=[];
  const reject=async(method,args)=>{calls.push([method,JSON.stringify(args)]);throw Error("Authority unavailable");};
  let page=await loadPage(store,reject);await page.start();
  assert.equal(calls.length,1);
  const initial=calls[0];
  page=await loadPage(store,reject);
  await page.start();
  assert.equal(calls.length,1,"Reload must block a new command while the original outcome is unknown");
  await page.retry();
  assert.equal(calls.length,2);
  assert.deepEqual(calls[1],initial,"Retry must use the exact original method, key and payload");
});
test("storage failure prevents a new mutation rather than losing its idempotency key",async()=>{
  const store=storage(true),calls=[];
  const page=await loadPage(store,async(method,args)=>{calls.push([method,args]);throw Error("Authority unavailable");});
  await page.start();
  assert.equal(calls.length,0,"A command must not be sent if its pending state cannot be preserved");
});
test("authoritative success clears pending state and admits a later new command",async()=>{
  const store=storage(),calls=[];
  const post=async(method,args)=>{calls.push([method,JSON.stringify(args)]);return {message:{room:"TEST-01",stay_id:"SYNTH-01",revision:1,state:"ACTIVE"}};};
  let page=await loadPage(store,post);await page.start();
  assert.equal(calls.length,1);
  page=await loadPage(store,post);await page.start();
  assert.equal(calls.length,2);
  assert.notEqual(calls[1][1],calls[0][1],"New command after definitive success uses a fresh key");
});

test("reception binds an explicitly selected native synthetic guest to a check-in request",async()=>{
  const store=storage(),calls=[];
  const page=await loadPage(store,async(method,args)=>{calls.push([method,args]);return {message:{room:"TEST-01",stay_id:"SYNTH-01",revision:1,state:"ACTIVE",guest_customer:"LIFELINE SYNTHETIC GUEST"}};});
  const select=descendants(page.root).find(x=>x.tagName==="select");
  assert.ok(select,"Actual approved guest selection control required");
  const input=descendants(page.root).find(x=>x.tagName==="input"&&x.type==="datetime-local");
  input.value="2026-12-16T12:00";
  const button=descendants(page.root).find(x=>x.tagName==="button"&&x.textContent==="Start stay");
  select.value="";button.click();await flush();
  assert.equal(calls.length,0,"No check-in without explicit guest selection");
  await page.start();
  assert.equal(calls.length,1);
  assert.equal(calls[0][0],"lifeline_hospitality.api.check_in");
  assert.equal(calls[0][1].customer,"LIFELINE SYNTHETIC GUEST");
});


test("occupied room countdown uses server time, refreshes without mutation, and refuses stale identity",async()=>{
  let now="2026-12-16T06:00:00Z",revision=1,unavailable=false;
  const calls=[];
  const board=()=>{if(unavailable)throw Error("Read unavailable");return {classification:"SYNTHETIC",server_utc:now,rooms:[{room:"TEST-02",room_label:"Fixture",readiness:"OCCUPIED",stay_id:"SYNTH-02",revision,due_at:"2026-12-16T06:01:05Z",overdue:now>="2026-12-16T06:01:05Z"}]};};
  const page=await loadPage(storage(),async(...args)=>{calls.push(args);throw Error("Read-only");},"reception@example.test",board);
  const countdown=()=>descendants(page.root).find(x=>x.attributes["aria-label"]==="Room time remaining")?.textContent;
  assert.equal(countdown(),"Remaining: 00:01:05");
  now="2026-12-16T06:00:02Z";await page.tick();assert.equal(countdown(),"Remaining: 00:01:03");
  now="2026-12-16T06:01:06Z";await page.tick();assert.equal(countdown(),"Overdue by 00:00:01 — still occupied");
  unavailable=true;await page.tick();assert.equal(countdown(),"Countdown unavailable — refresh room board");
  unavailable=false;revision=2;await page.tick();assert.equal(countdown(),"Stay changed — refresh room board");
  assert.equal(calls.length,0,"Countdown never performs financial or stay mutations");
});


test("native folio displays exact cents and clears unavailable or mismatched readback",async()=>{
  const calls=[],reads=[];
  const board=()=>({classification:"SYNTHETIC",server_utc:"2026-12-16T06:00:00Z",rooms:[{room:"TEST-02",room_label:"Fixture",readiness:"OCCUPIED",stay_id:"SYNTH-02",revision:1,due_at:"2026-12-16T07:00:00Z",sales_invoice:"INV-01"}]});
  let result={classification:"SYNTHETIC",mutation:false,currency:"USD",room:"TEST-02",stay_id:"SYNTH-02",revision:1,state:"OUTSTANDING",invoice_id:"INV-01",billed_minor:"1500",outstanding_minor:"501"};
  const page=await loadPage(storage(),async(...args)=>{calls.push(args);throw Error("read only");},"reception@example.test",board,args=>{reads.push(args);if(!result)throw Error("offline");return result;});
  const node=()=>descendants(page.root).find(x=>x.attributes["aria-label"]==="Native folio balance");
  const button=descendants(page.root).find(x=>x.textContent==="View native folio");
  assert.ok(button);button.click();await flush();
  assert.match(node().textContent,/Billed: USD 15\.00 · Outstanding: USD 5\.01/);
  assert.equal(JSON.stringify(reads[0]),JSON.stringify({room:"TEST-02",stay_id:"SYNTH-02",revision:1}));
  result={...result,state:"SETTLED",outstanding_minor:"0"};button.click();await flush();assert.match(node().textContent,/Outstanding: USD 0\.00 · SETTLED/);
  result={...result,revision:2};button.click();await flush();assert.match(node().textContent,/Native folio unavailable/);
  result=null;button.click();await flush();assert.match(node().textContent,/Native folio unavailable/);
  assert.equal(calls.length,0);
});


test("configured tariff requires preview and binds exact server quote to check-in",async()=>{
  const posts=[],reads=[];
  const board=()=>({classification:"SYNTHETIC",server_utc:"2026-12-16T17:00:00Z",duration_tariffs_enabled:true,guest_choices:[{id:"LIFELINE SYNTHETIC GUEST",label:"Synthetic guest"}],rooms:[{room:"TEST-01",room_label:"Fixture",readiness:"READY"}]});
  const quote={quote_id:"synthetic-quote",version:"SYNTHETIC-V1",mode:"HOURLY",hours:1,currency:"USD",amount_minor:"500",start_at:"2026-12-16T17:00:00Z",due_at:"2026-12-16T18:00:00Z",expires_at:"2026-12-16T17:02:00Z",grace_until:"2026-12-16T18:10:00Z"};
  const page=await loadPage(storage(),async(method,args)=>{posts.push([method,args]);return {room:"TEST-01",stay_id:"SYNTH-01",revision:1,state:"ACTIVE"};},"reception@example.test",board,null,args=>{reads.push(args);return quote;});
  const nodes=()=>descendants(page.root);
  const button=label=>nodes().find(n=>n.tagName==="button"&&n.textContent===label);
  nodes().find(n=>n.tagName==="select"&&n.id.startsWith("guest-")).value="LIFELINE SYNTHETIC GUEST";
  button("Start stay").click();await flush();assert.equal(posts.length,0);
  button("Preview approved tariff").click();await flush();
  assert.match(nodes().find(n=>n.attributes["aria-label"]==="Approved tariff quote").textContent,/USD 5\.00/);
  assert.equal(JSON.stringify(reads[0]),JSON.stringify({mode:"HOURLY",hours:"1"}));
  const hours=nodes().find(n=>n.tagName==="input"&&n.type==="number");
  hours.value="2";hours.listeners.input();button("Start stay").click();await flush();assert.equal(posts.length,0);
  hours.value="1";hours.listeners.input();button("Preview approved tariff").click();await flush();
  button("Start stay").click();await flush();
  assert.equal(posts.length,1);
  assert.equal(posts[0][1].due_at,quote.due_at);
  assert.equal(JSON.stringify(posts[0][1].tariff_quote),JSON.stringify(quote));
});

test("Tari offline text read is explicit and clears the input",async()=>{
  const calls=[];
  const page=await loadPage(storage(),async(method,args)=>{
    calls.push([method,args]);return {message:{mode:"OFFLINE_TEXT_ONLY",mutation:false,tool:"rooms.list_available",rooms:["TEST-01"],as_of:"2026-12-16T06:00:00Z"}};
  });
  const n=descendants(page.root);
  const field=n.find(x=>x.attributes["aria-label"]==="Tari synthetic text query");field.value="Show available rooms";
  n.find(x=>x.tagName==="button"&&x.textContent==="Tari: offline text (limited)").click();await flush();
  assert.equal(field.value,"");
  assert.equal(calls.length,1);assert.equal(calls[0][0],"lifeline_hospitality.tari.offline_text");
  assert.ok(descendants(page.root).some(x=>x.textContent.includes("Offline text (read only): TEST-01")));
});
