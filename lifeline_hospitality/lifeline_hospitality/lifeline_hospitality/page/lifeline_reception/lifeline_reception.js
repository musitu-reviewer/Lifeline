frappe.pages["lifeline-reception"].on_page_load = function (wrapper) {
    "use strict";
    const page = frappe.ui.make_app_page({parent: wrapper,title:"LIFELINE Reception — synthetic qualification",single_column:true});
    const root = document.createElement("section");
    page.main[0].appendChild(root);
    const el=(tag,text,parent=root)=>{
        const n=document.createElement(tag); n.textContent=text||""; parent.appendChild(n); return n;
    };
    el("p","SYNTHETIC ONLY — no guest data, live payments or fiscal receipts. Native synthetic USD collection candidate only.");
    const status=el("p","Loading..."); status.setAttribute("role","status"); status.setAttribute("aria-live","polite");
    const controls=el("div","");
    const table=el("div","");
    const alerts=el("div","");
    // Synthetic command continuity only, scoped to the current tab, origin and actor.
    const pending={value:null,blocked:false};
    const actor=frappe.session?.user;
    const origin=window.location.origin;
    const storageKey="lifeline.synthetic.pending.v1:"+origin+":"+actor;
    const admittedMethods=new Set(["check_in","extend","extend_priced","accounting.create_invoice","accounting.receive_cash","accounting.receive_tenders","checkout","housekeeping","shifts.open_shift","shifts.close_shift","receipts.claim","receipts.report","receipts.quarantine","receipts.marked_copy","acknowledge"]);
    function decodePending(raw){
        if(typeof raw!=="string"||raw.length>8192)throw Error("Invalid pending record");
        const p=JSON.parse(raw);
        if(!p||p.actor!==actor||p.origin!==origin||!admittedMethods.has(p.method)||!p.args||Array.isArray(p.args)||typeof p.args!=="object"||typeof p.args.request_id!=="string"||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(p.args.request_id))throw Error("Invalid pending record");
        return p;
    }
    function pendingStatus(){
        if(pending.blocked)status.textContent="Pending request storage unavailable or invalid. Inspect the authoritative site before continuing.";
        else if(pending.value)status.textContent="Request outcome unknown. Request key: "+pending.value.args.request_id+". Retry the same request or inspect the site.";
    }
    try{
        if(typeof actor!=="string"||!actor||actor==="Guest")throw Error("Authenticated actor required");
        const raw=window.sessionStorage.getItem(storageKey);
        if(raw!==null)pending.value=decodePending(raw);
    }catch(e){pending.blocked=true;}
    pendingStatus();
    let activeShift=null;
    const shiftPanel=el("section",""); const readPanel=el("section",""); const printPanel=el("section","");
    let busy=false;
    const button=(label,fn,parent=controls)=>{
        const b=el("button",label,parent); b.type="button"; b.className="btn btn-default btn-sm";
        b.addEventListener("click",fn); return b;
    };
    const cat=iso=>new Intl.DateTimeFormat("en-ZW",{timeZone:"Africa/Harare",dateStyle:"medium",timeStyle:"short"}).format(new Date(iso));
    const call=async(method,args={},type="GET")=>{
        const r=await frappe.call({method:"lifeline_hospitality."+(method.includes(".")?method:"api."+method),args,type,freeze:false});
        if(!r||r.exc||r.exception)throw Error("Authority returned an error");
        return r.message;
    };
    async function submit(method,args){
        if (busy || pending.value || pending.blocked) {pendingStatus();return;}
        if (!window.confirm("Confirm synthetic "+method.replaceAll("_"," ")+"?")) return;
        try{
            const raw=JSON.stringify({actor,origin,method,args:{...args,request_id:crypto.randomUUID()}});
            const p=decodePending(raw);
            if(window.sessionStorage.getItem(storageKey)!==null)throw Error("Pending request already exists");
            window.sessionStorage.setItem(storageKey,raw);
            if(window.sessionStorage.getItem(storageKey)!==raw)throw Error("Pending request not preserved");
            pending.value=p;
        }catch(e){pending.blocked=true;pendingStatus();return;}
        await retry();
    }
    async function retry(){
        if (!pending.value || busy || pending.blocked) return;
        busy=true; const p=pending.value;
        try{
            const raw=window.sessionStorage.getItem(storageKey);
            if(JSON.stringify(decodePending(raw))!==JSON.stringify(p))throw Error("Pending record changed");
            if(frappe.session?.user!==actor)throw Error("Actor changed");
            const result=await call(p.method,p.args,"POST");
            if(!result||typeof result!=="object"||Array.isArray(result))throw Error("No authoritative result");
            if(window.sessionStorage.getItem(storageKey)!==raw)throw Error("Pending record changed");
            window.sessionStorage.removeItem(storageKey);
            if(window.sessionStorage.getItem(storageKey)!==null)throw Error("Pending record not cleared");
            pending.value=null;
            status.textContent="Request committed; refreshing.";
            if(result?.expected_minor!==undefined){
                readPanel.replaceChildren();
                el("h4","Shift reconciliation — "+result.state,readPanel);
                for(const k of ["expected_minor","counted_minor","difference_minor","ledger_difference_minor"])
                    el("p",k.replaceAll("_"," ")+": USD "+result[k]+" minor units",readPanel);
            }
            if(result?.payments) for(const leg of result.payments) el("p",leg.method+" · Pending receipt "+leg.receipt_intent_id+" · "+leg.provider_status,readPanel);
            if(result?.receipt_intent_id) el("p","Pending receipt intent: "+result.receipt_intent_id+" (no print dispatched)",readPanel);
            if(result?.transport==="OPERATOR_ONLY_NO_AUTOMATIC_DISPATCH"){
                readPanel.replaceChildren();
                el("h4",result.copy_no ? "COPY "+result.copy_no+" — TEST ONLY" : "Original test receipt",readPanel);
                el("p","Payment "+result.payment_id+" · USD "+result.amount_minor+" minor units",readPanel);
                el("p","NOT FISCAL. No printing performed. Attempt "+result.attempt_id,readPanel);
            }
        }catch(e){
            status.textContent="Request failed or outcome unknown. Request key: "+p.args.request_id+". Retry this same request or inspect the site before continuing.";
        }finally{busy=false; await refresh();}
    }
    function dueInput(parent){
        const label=el("label","Deadline (Harare CAT, UTC+02:00)",parent);
        const input=el("input","",parent);input.type="datetime-local"; input.step=60;
        input.id="deadline-"+crypto.randomUUID();label.htmlFor=input.id;
        return ()=>input.value ? input.value+":00+02:00" : null;
    }
    button("Refresh",refresh);
    button("Retry unresolved request",retry);
    button("Native Sales Invoices",()=>frappe.set_route("List","Sales Invoice"));
    button("Native Payment Entries",()=>frappe.set_route("List","Payment Entry"));
    el("p","Native ERPNext is authoritative. Synthetic USD partial cash and manager-recorded two-tender fixtures are candidates. Bank records are not settlement proof. No print is automatically dispatched; local QZ trust must be provisioned.");
    for (const [label,tool] of [["Tari: available rooms","rooms.list_available"],["Tari: due rooms","stays.list_due"]]){
        button(label,async()=>{
            try{
                const r=await call("tari.read",{raw:JSON.stringify({tool,args:{}})},"POST");
                readPanel.replaceChildren();el("p",label+": "+(r.rooms.join(", ")||"None")+" · as of "+cat(r.as_of),readPanel);
            }catch(e){readPanel.replaceChildren();el("p","Read unavailable",readPanel);}
        });
    }
    const utterance=el("input","",controls);
    utterance.setAttribute("aria-label","Tari synthetic text query");
    utterance.maxLength=256;
    button("Tari: local model probe",async()=>{
        try{
            const result=await call("tari.interpret",{text:utterance.value},"POST");
            readPanel.replaceChildren();
            el("p",result?.status==="ABSTAIN"?"Tari abstained.":(result?.rooms||[]).join(", ")||"None",readPanel);
        }catch(e){readPanel.replaceChildren();el("p","Local model unavailable or disabled.",readPanel);}
    });
    button("Tari: offline text (limited)",async()=>{
        const text=utterance.value;utterance.value="";
        readPanel.replaceChildren();
        try{
            const result=await call("tari.offline_text",{text},"POST");
            if(result?.mode!=="OFFLINE_TEXT_ONLY"||result.mutation!==false)throw Error("Unexpected offline response");
            if(result.status==="ABSTAIN"){el("p","Offline text: unsupported query; no action taken.",readPanel);return;}
            if(!["rooms.list_available","stays.list_due"].includes(result.tool)||!Array.isArray(result.rooms))throw Error("Unexpected read response");
            el("p","Offline text (read only): "+(result.rooms.join(", ")||"None")+" · as of "+cat(result.as_of),readPanel);
        }catch(e){el("p","Offline text unavailable; no action taken.",readPanel);}
    });
    async function printQz(intent){
        if(busy||pending.value||pending.blocked||!window.confirm("Print one synthetic test copy on the approved Epson queue?"))return;
        busy=true;
        let admitted=false, connected=false;
        try{
            if(!window.qz||qz.websocket.isActive())throw Error("Separate local QZ session required");
            await qz.websocket.connect({host:"localhost",usingSecure:true});connected=true;
            // User-approved QZ trust prompts remain intact; no signing bypass.
            const ticket=await call("receipts.admit_qz",{intent_id:intent.name,attempt_id:intent.attempt_id},"POST");
            admitted=true;
            if(ticket.classification!=="SYNTHETIC"||ticket.intent_id!==intent.name||ticket.attempt_id!==intent.attempt_id)throw Error("Ticket mismatch");
            const config=qz.configs.create(ticket.printer);
            await qz.print(config,[{type:"raw",format:"command",flavor:"base64",data:ticket.payload_base64}]);
            await call("receipts.report",{intent_id:intent.name,attempt_id:intent.attempt_id,event:"DRIVER_ACK",request_id:crypto.randomUUID()},"POST");
            status.textContent="Client reported spool acceptance. Inspect physical paper.";
        }catch(e){
            // Never retry the actual print. A missing admission response is ambiguous.
            if(admitted)try{await call("receipts.report",{intent_id:intent.name,attempt_id:intent.attempt_id,event:"INTERRUPTED",request_id:crypto.randomUUID()},"POST");}catch(_){}
            status.textContent="Print outcome uncertain or not admitted. Inspect and quarantine before any copy.";
        }finally{
            if(connected)try{await qz.websocket.disconnect();}catch(_){}
            busy=false;await refresh();
        }
    }
    function exactUsd(minor){
        if(typeof minor!=="string"||!/^(0|[1-9][0-9]{0,12})$/.test(minor)||BigInt(minor)>1000000000000n)throw Error("Invalid native amount");
        const v=minor.padStart(3,"0");
        return "USD "+v.slice(0,-2)+"."+v.slice(-2);
    }
    async function showFolio(args,target){
        target.textContent="Reading native folio…";
        try{
            const f=await call("accounting.folio_summary",args);
            if(!f||f.classification!=="SYNTHETIC"||f.mutation!==false||f.currency!=="USD"||
               f.room!==args.room||f.stay_id!==args.stay_id||f.revision!==args.revision)throw Error("Folio identity mismatch");
            if(f.state==="UNBILLED"&&f.invoice_id===null&&f.billed_minor===null&&f.outstanding_minor===null){
                target.textContent="Unbilled — no native invoice";return;
            }
            if(!["OUTSTANDING","SETTLED"].includes(f.state)||typeof f.invoice_id!=="string"||!f.invoice_id)throw Error("Invalid folio");
            const billed=exactUsd(f.billed_minor),outstanding=exactUsd(f.outstanding_minor);
            if(BigInt(f.outstanding_minor)>BigInt(f.billed_minor)||((f.state==="SETTLED")!==(f.outstanding_minor==="0")))throw Error("Invalid balance");
            target.textContent="Native invoice "+f.invoice_id+" · Billed: "+billed+" · Outstanding: "+outstanding+" · "+f.state+" (invoice readback)";
        }catch(e){target.textContent="Native folio unavailable — refresh and reconcile before relying on balance.";}
    }
    function moneyInput(parent,label){
        const l=el("label",label,parent), i=el("input","",parent);
        i.type="text";i.inputMode="numeric";i.id="cash-"+crypto.randomUUID();l.htmlFor=i.id;
        return ()=> /^(0|[1-9][0-9]{0,12})$/.test(i.value)?i.value:null;
    }
    // Countdown is read-only and anchored to the authoritative server snapshot.
    // Never infer occupancy or perform a stay/financial mutation from the clock.
    let countdowns=new Map(), countdownBusy=false;
    function countdownText(room,serverUtc){
        if(typeof room.due_at!=="string"||typeof serverUtc!=="string")return "Countdown unavailable — refresh room board";
        const delta=Date.parse(room.due_at)-Date.parse(serverUtc);
        if(!Number.isFinite(delta))return "Countdown unavailable — refresh room board";
        const seconds=delta>0?Math.ceil(delta/1000):Math.floor(-delta/1000);
        const hh=String(Math.floor(seconds/3600)).padStart(2,"0");
        const mm=String(Math.floor(seconds/60)%60).padStart(2,"0");
        const ss=String(seconds%60).padStart(2,"0");
        const duration=hh+":"+mm+":"+ss;
        return delta>0?"Remaining: "+duration:"Overdue by "+duration+" — still occupied";
    }
    async function pollCountdowns(){
        if(countdownBusy||busy||!root.isConnected||document.hidden||!countdowns.size)return;
        countdownBusy=true;
        const displayed=countdowns;
        try{
            const data=await call("room_board");
            if(displayed!==countdowns)return;
            if(data?.classification!=="SYNTHETIC"||!Array.isArray(data.rooms))throw Error("Room board unavailable");
            const current=new Map(data.rooms.map(r=>[r.room,r]));
            for(const [code,record] of displayed){
                const room=current.get(code);
                if(record.changed||!room||room.readiness!=="OCCUPIED"||room.stay_id!==record.stay||room.revision!==record.revision){
                    record.changed=true;record.node.textContent="Stay changed — refresh room board";
                }else record.node.textContent=countdownText(room,data.server_utc);
            }
        }catch(e){
            if(displayed===countdowns)for(const record of displayed.values())if(!record.changed)record.node.textContent="Countdown unavailable — refresh room board";
        }finally{countdownBusy=false;}
    }
    async function refresh(){
        try{
            const [data,raised,shift,intents]=await Promise.all([call("room_board"),call("current_alerts"),call("shifts.current_shift"),call("receipts.list_intents")]);
            activeShift=shift;
            if (!data || data.classification!=="SYNTHETIC") throw Error("Site not admitted");
            countdowns=new Map();
            table.replaceChildren(); alerts.replaceChildren();shiftPanel.replaceChildren();
            el("h3","USD cashier shift — synthetic",shiftPanel);
            if(!shift){
                const val=moneyInput(shiftPanel,"Opening cash (USD minor units, e.g. 1000 = $10)");
                button("Open shift",()=>{const v=val();if(v!==null)submit("shifts.open_shift",{opening_minor:v});},shiftPanel);
            } else {
                el("p","Shift "+shift.name+" — "+shift.state,shiftPanel);
                if(shift.state==="OPEN"){
                    const val=moneyInput(shiftPanel,"Counted cash (USD minor units)");
                    const reason=el("input","",shiftPanel);reason.setAttribute("aria-label","Discrepancy reason");
                    button("Count and close shift",()=>{const v=val();if(v!==null)submit("shifts.close_shift",{shift_id:shift.name,counted_minor:v,reason:reason.value});},shiftPanel);
                } else el("p","Review required; new shift blocked.",shiftPanel);
            }
            el("h3","Rooms",table);
            for(const room of data.rooms){
                const box=el("article","",table);
                box.className="card";
                box.style.padding="12px";box.style.marginBottom="8px";
                el("h4",room.room+" — "+room.room_label,box);
                el("p",room.readiness+(room.overdue?" · OVERDUE (still occupied)":""),box);
                if(room.stay_id) {
                    el("p","Deadline: "+cat(room.due_at)+" · Revision "+room.revision,box);
                    if(room.readiness==="OCCUPIED"){
                        const node=el("p",countdownText(room,data.server_utc),box);
                        node.setAttribute("aria-label","Room time remaining");
                        countdowns.set(room.room,{node,stay:room.stay_id,revision:room.revision,changed:false});
                    }
                    if(room.grace_until)el("p","Approved grace until "+cat(room.grace_until)+" (does not change occupancy)",box);
                    el("p",room.guest_customer?"Guest: "+room.guest_customer:"Guest binding absent — reconcile before billing.",box);
                }
                if(room.readiness==="READY"||room.readiness==="OCCUPIED"){
                    const value=data.duration_tariffs_enabled===true&&room.readiness==="READY"||room.tariff_quoted?()=>null:dueInput(box);
                    if(room.readiness==="READY"){
                        const guestLabel=el("label","Select approved synthetic guest",box);
                        const guest=el("select","",box);guest.id="guest-"+crypto.randomUUID();guestLabel.htmlFor=guest.id;
                        const placeholder=el("option","Select a guest",guest);placeholder.value="";
                        const admitted=new Set();
                        for(const choice of data.guest_choices||[]){
                            if(choice?.id!=="LIFELINE SYNTHETIC GUEST"||admitted.has(choice.id))continue;
                            const opt=el("option",choice.label,guest);opt.value=choice.id;admitted.add(choice.id);
                        }
                        guest.value="";
                        let quote=null;
                        let readQuote=()=>null;
                        if(data.duration_tariffs_enabled===true){
                            const modeLabel=el("label","Approved stay mode",box);
                            const mode=el("select","",box);mode.id="mode-"+crypto.randomUUID();modeLabel.htmlFor=mode.id;
                            for(const k of ["HOURLY","OVERNIGHT"]){const opt=el("option",k,mode);opt.value=k;}
                            mode.value="HOURLY";
                            const hoursLabel=el("label","Whole hours (hourly only)",box);
                            const hours=el("input","",box);hours.id="hours-"+crypto.randomUUID();hoursLabel.htmlFor=hours.id;hours.type="number";hours.min=1;hours.max=48;hours.step=1;hours.value="1";
                            const preview=el("p","Request approved tariff before starting.",box);preview.setAttribute("aria-label","Approved tariff quote");
                            const selection=()=>mode.value==="HOURLY"?{mode:"HOURLY",hours:hours.value}:{mode:mode.value};
                            let selected=null;
                            const invalidate=()=>{quote=null;selected=null;preview.textContent="Request approved tariff before starting.";};
                            mode.addEventListener("change",()=>{hours.disabled=mode.value!=="HOURLY";invalidate();});
                            hours.addEventListener("input",invalidate);
                            readQuote=()=>selected===JSON.stringify(selection())?quote:null;
                            button("Preview approved tariff",async()=>{
                                invalidate();
                                const input=selection(), fingerprint=JSON.stringify(input);
                                try{
                                    const result=await call("quote_stay",input);
                                    if(fingerprint!==JSON.stringify(selection())||!result||result.mode!==input.mode||result.currency!=="USD"||
                                       typeof result.quote_id!=="string"||!result.due_at||!result.expires_at)throw Error("Invalid quote");
                                    const price=exactUsd(result.amount_minor);
                                    const deadline=cat(result.due_at),expiry=cat(result.expires_at);
                                    quote=result;selected=fingerprint;
                                    preview.textContent=price+" · "+result.version+" · due "+deadline+" · confirm before "+expiry;
                                }catch(e){invalidate();preview.textContent="Approved tariff unavailable; no stay started.";}
                            },box);
                        }
                        button("Start stay",()=>{
                            const due_at=value(),customer=guest.value;
                            if(!admitted.has(customer)){status.textContent="Select an approved synthetic guest before starting a stay.";return;}
                            if(data.duration_tariffs_enabled===true){
                                const q=readQuote();
                                if(!q){status.textContent="Preview the approved tariff before starting a stay.";return;}
                                submit("check_in",{room:room.room,due_at:q.due_at,customer,tariff_quote:q});
                            }else if(due_at)submit("check_in",{room:room.room,due_at,customer});
                        },box);
                    } else{
                        const stayArgs={room:room.room,stay_id:room.stay_id,revision:room.revision};
                        const folio=el("p","Native folio not yet read.",box);folio.setAttribute("role","status");folio.setAttribute("aria-label","Native folio balance");
                        button("View native folio",()=>showFolio(stayArgs,folio),box);
                        if(!room.sales_invoice){
                            if(room.tariff_quoted){
                                if(data.extension_tariff_enabled===true && room.tariff_extended!==true && frappe.user.has_role("Lifeline Manager")){
                                    const label=el("label","Additional approved hours",box);
                                    const hours=el("input","",box);hours.type="number";hours.min=1;hours.max=48;hours.step=1;hours.id="extension-hours-"+crypto.randomUUID();label.htmlFor=hours.id;
                                    const display=el("p","No extension quote selected.",box);display.setAttribute("aria-live","polite");
                                    let quote=null;
                                    hours.addEventListener("input",()=>{quote=null;display.textContent="Request a new extension quote.";});
                                    button("Preview incremental charge",async()=>{
                                        quote=null;const selected=hours.value;
                                        try{
                                            const result=await call("quote_extension",{...stayArgs,hours:selected});
                                            if(selected!==hours.value||!result||result.currency!=="USD"||result.revision!==stayArgs.revision||result.hours!==Number(selected))throw Error("Extension quote identity mismatch");
                                            const additional=exactUsd(result.additional_minor),total=exactUsd(result.total_minor);
                                            display.textContent="Additional: "+additional+" · New total: "+total+" · Deadline: "+cat(result.due_at)+" · Quote valid until "+cat(result.expires_at);
                                            quote=result;
                                        }catch(e){display.textContent="Approved extension quote unavailable.";}
                                    },box);
                                    button("Confirm incremental extension",()=>{
                                        if(!quote||quote.hours!==Number(hours.value)){display.textContent="Preview an approved incremental charge first.";return;}
                                        submit("extend_priced",{...stayArgs,extension_quote:quote});
                                    },box);
                                }else el("p","Priced extension requires an approved manager tariff; no posted invoice is changed.",box);
                            }
                            else button("Extend before billing",()=>{const due_at=value();if(due_at)submit("extend",{...stayArgs,due_at});},box);
                            button("Create synthetic invoice",()=>submit("accounting.create_invoice",stayArgs),box);
                        }else{
                            el("p","Native invoice: "+room.sales_invoice,box);
                            if(activeShift?.state==="OPEN"){
                                const val=moneyInput(box,"Collection amount (USD minor units)");
                                button("Receive synthetic cash payment",()=>{const v=val();if(v!==null)submit("accounting.receive_cash",{...stayArgs,amount_minor:v,shift_id:activeShift.name});},box);
                                if(frappe.user.has_role("Lifeline Manager")){
                                    const bank=moneyInput(box,"Recorded bank amount (USD minor units, synthetic)");
                                    button("Manager: record cash + bank",()=>{
                                        const v=val(),b=bank();
                                        if(v!==null&&b!==null)submit("accounting.receive_tenders",{...stayArgs,shift_id:activeShift.name,legs:[{method:"CASH",amount_minor:v},{method:"BANK_RECORDED",amount_minor:b}]});
                                    },box);
                                }
                            }
                        }
                        button("Checkout → dirty",()=>submit("checkout",{room:room.room,stay_id:room.stay_id,revision:room.revision}),box);
                    }
                }
                const next={DIRTY:"CLEANING",CLEANING:"INSPECTION",INSPECTION:"READY"}[room.readiness];
                if(next) button("Manager: "+next,()=>submit("housekeeping",{room:room.room,target:next}),box);
            }
            printPanel.replaceChildren();
            el("h3","Receipt intents — opt-in synthetic QZ probe",printPanel);
            for(const intent of intents||[]){
                const b=el("article","",printPanel);
                el("p",intent.payment+" · "+(intent.copy_no?"COPY "+intent.copy_no:"ORIGINAL")+" · "+intent.state,b);
                if(intent.state==="PENDING") button("Claim test preview",()=>submit("receipts.claim",{intent_id:intent.name}),b);
                if(["UNKNOWN","DRIVER_ACCEPTED"].includes(intent.state) && intent.attempt_id) button("Staff witness: physical receipt confirmed",()=>submit("receipts.report",{intent_id:intent.name,attempt_id:intent.attempt_id,event:"OPERATOR_CONFIRMS"}),b);
                if(intent.state==="DISPATCHING"){
                    if(!intent.transport_issued_at && frappe.user.has_role("Lifeline Manager"))button("Manager: one-use QZ test print",()=>printQz(intent),b);
                    button("Mark outcome unknown",()=>submit("receipts.report",{intent_id:intent.name,attempt_id:intent.attempt_id,event:"INTERRUPTED"}),b);
                    button("Manager quarantine",()=>submit("receipts.quarantine",{intent_id:intent.name}),b);
                }
                if(intent.copy_no===0 && ["UNKNOWN","PHYSICAL_CONFIRMED"].includes(intent.state)){
                    const reason=el("input","",b);reason.setAttribute("aria-label","Marked copy reason");
                    button("Manager: request marked copy",()=>submit("receipts.marked_copy",{original_id:intent.name,reason:reason.value}),b);
                }
            }
            drawAlerts(raised);
            if(pending.value||pending.blocked)pendingStatus();
            else status.textContent="Connected to synthetic site. Last read: "+cat(data.server_utc);
        } catch(e){
            activeShift=null;countdowns=new Map();table.replaceChildren();alerts.replaceChildren();shiftPanel.replaceChildren();printPanel.replaceChildren();
            if(pending.value||pending.blocked)pendingStatus();
            else status.textContent="Site unavailable or access denied. No local financial fallback.";
        }
    }
    let audioContext=null, seenAlerts=new Set(), alertPollBusy=false;
    const alertHealth=el("p","Alert polling awaiting connection.",controls);
    alertHealth.setAttribute("role","status");
    button("Enable local alert chime",async()=>{
        try{
            if(!audioContext) audioContext=new AudioContext();
            await audioContext.resume();
            alertHealth.textContent="Local chime enabled (not a physical hearing witness).";
        }catch(e){alertHealth.textContent="Audio unavailable; visual alerts remain active.";}
    });
    function drawAlerts(raised){
        alerts.replaceChildren();el("h3","Unacknowledged durable alerts",alerts);
        const nowSeen=new Set(); let chimed=false;
        for(const a of raised||[]){
            nowSeen.add(a.occurrence_id);
            const row=el("div","Room "+a.room+" — "+a.kind+" ",alerts);
            button("Acknowledge",()=>submit("acknowledge",{room:a.room,occurrence_id:a.occurrence_id}),row);
            if(!chimed&&!seenAlerts.has(a.occurrence_id)&&audioContext?.state==="running"){
                chimed=true;
                try{
                    const o=audioContext.createOscillator(),g=audioContext.createGain();
                    o.frequency.value=660;g.gain.value=0.05;o.connect(g);g.connect(audioContext.destination);
                    o.start();o.stop(audioContext.currentTime+0.12);
                }catch(e){alertHealth.textContent="Audio unavailable; check visual alerts.";}
            }
        }
        seenAlerts=nowSeen;
    }
    async function pollAlerts(){
        if(alertPollBusy||busy||!root.isConnected||document.hidden)return;
        alertPollBusy=true;
        try{
            const data=await call("current_alerts");
            drawAlerts(data);
            alertHealth.textContent="Alert feed refreshed at "+new Date().toLocaleTimeString()+" (workstation time).";
        }catch(e){alertHealth.textContent="Alert feed unavailable — check server/worker and rooms manually.";}
        finally{alertPollBusy=false;}
    }
    const pollHandle=setInterval(()=>{
        if(!root.isConnected){clearInterval(pollHandle);if(audioContext)audioContext.close();return;}
        pollAlerts();
        pollCountdowns();
    },2000);
    refresh();
};
