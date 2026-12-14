"use strict";
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const catalog = [
  ["Engine","Engine assembly","ENG","Converts fuel energy into mechanical motion in combustion vehicles."],
  ["Engine","Turbocharger","TUR","Uses exhaust energy to compress intake air in applicable engines."],
  ["Engine","Air intake","AIR","Supplies and filters air entering a combustion engine."],
  ["Exhaust","Exhaust system","EXH","Routes exhaust gases through the vehicle's exhaust system."],
  ["Wheels & tires","Alloy wheel","WHL","Supports the tire; dimensions and load suitability require verification."],
  ["Wheels & tires","Tire","TYR","Provides the contact patch between the vehicle and the road."],
  ["Brakes","Brake pad","BRK","Creates friction against a brake disc in applicable systems."],
  ["Brakes","Brake disc","DSC","Provides a friction surface for disc braking."],
  ["Suspension","Shock absorber","SHK","Damps suspension motion to help control oscillation."],
  ["Electrical","Battery","BAT","Stores electrical energy; battery type and application vary."],
  ["Electrical","Starter motor","STR","Turns over a combustion engine in applicable starting systems."],
  ["Electrical","Alternator","ALT","Supplies electrical energy in applicable vehicle charging systems."],
  ["Drivetrain","Transmission","TRN","Transfers power through the drivetrain; designs vary widely."],
  ["Maintenance","Oil filter","FLT","Removes contaminants from engine oil in applicable engines."]
];
const favorites = new Set();
let activePart = null;
function savePart(i) {
  if (favorites.has(i)) favorites.delete(i); else favorites.add(i);
  renderCatalog();
  if (activePart === i) updateSave();
}
function updateSave() {
  $("part-save").textContent = favorites.has(activePart) ? "Remove favorite" : "Save favorite";
  $("part-save").setAttribute("aria-pressed", String(favorites.has(activePart)));
}
function showPart(i) {
  activePart = i;
  $("part-title").textContent = catalog[i][1];
  $("part-description").textContent = catalog[i][3];
  updateSave();
  $("part-dialog").showModal();
}
function renderCatalog() {
  const search = $("search").value.trim().toLowerCase();
  const category = $("category").value;
  const cards = $("catalog");
  cards.replaceChildren();
  let count = 0;
  catalog.forEach(([system, name, mark, description], i) => {
    if (category !== "all" && category !== system) return;
    if ($("saved-only").checked && !favorites.has(i)) return;
    if (!(system + " " + name + " " + description).toLowerCase().includes(search)) return;
    count++;
    const card = el("article", undefined, "part");
    const graphic = el("div", mark, "part-mark");
    graphic.setAttribute("aria-hidden","true");
    const actions = el("div", undefined, "actions");
    const details = el("button","Explore","outline");
    details.setAttribute("aria-label","Explore " + name);
    details.addEventListener("click",()=>showPart(i));
    const save = el("button",favorites.has(i) ? "Saved" : "Save","outline");
    save.setAttribute("aria-label","Favorite " + name);
    save.setAttribute("aria-pressed",String(favorites.has(i)));
    save.addEventListener("click",()=>{
      savePart(i);
      const replacement = [...cards.querySelectorAll("button")].find(b=>b.getAttribute("aria-label")==="Favorite "+name);
      (replacement || $("saved-only")).focus();
    });
    actions.append(details,save);
    card.append(graphic,el("p",system.toUpperCase()),el("h3",name),el("p","Fitment unverified"),actions);
    cards.append(card);
  });
  $("count").textContent = count + " component types · demonstration catalog";
  if (!count) cards.append(el("p","No matching components. Change your search or filters.","muted"));
}
["search","category","saved-only"].forEach(id=>$(id).addEventListener("input",renderCatalog));
$("close-part").addEventListener("click",()=>$("part-dialog").close());
$("part-save").addEventListener("click",()=>savePart(activePart));
function filter(system) {
  $("category").value = system;
  $("search").value = "";
  $("saved-only").checked = false;
  renderCatalog();
  location.hash = "parts";
  $("search").focus();
}
$("performance-filter").addEventListener("click",()=>filter("Engine"));
$("brake-filter").addEventListener("click",()=>filter("Brakes"));
renderCatalog();

const dialog = $("chat");
let state = null;
let busy = false;
let uncertain = false;
let hazardPending = false;
let queuedHazard = null;
let vehicleDraft = {};
let opener = null;
const label = value => String(value).replaceAll("_"," ");
function bubble(text, user=false) {
  $("history").append(el("p",text,user ? "bubble user" : "bubble"));
  $("history").scrollTop = $("history").scrollHeight;
}
async function request(path, payload) {
  const response = await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),cache:"no-store",signal:AbortSignal.timeout(8000)});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed.");
  return result;
}
function fields(target, values) {
  target.replaceChildren();
  Object.entries(values).forEach(([key,value])=>target.append(el("dt",label(key)),el("dd",value===null ? "Unknown" : String(value))));
}
function syncControls() {
  const locked = busy || uncertain || hazardPending || !state || state.urgent;
  $("answer-form").querySelectorAll("input,button").forEach(n=>n.disabled=locked);
  $("choices").querySelectorAll("button").forEach(n=>n.disabled=locked);
  $("resume").disabled=locked;
  $("reset").disabled=locked;
  $("refresh").disabled=busy || !state;
  $("hazard-form").querySelectorAll("select,button").forEach(n=>n.disabled=!state || state.urgent || queuedHazard !== null);
}
function renderState() {
  if (!state) return;
  const q = state.question;
  $("question").textContent = q ? q.prompt : state.message;
  $("question").dataset.questionId = q ? q.id : "";
  if (!q && state.possible_areas.length) {
    $("question").append(el("h3","Possible inspection areas","advisory-title"));
    const areas = el("ul",undefined,"advisory-list");
    areas.append(...state.possible_areas.map(area=>el("li",area)));
    $("question").append(areas);
  }
  $("choices").replaceChildren();
  $("answer-form").hidden = !q || q.options.length>0;
  if (q) {
    if (q.options.length) {
      q.options.forEach(value=>{
        const button=el("button",label(value));
        button.type="button";
        button.addEventListener("click",()=>action("answer",q.id,value));
        $("choices").append(button);
      });
    } else {
      $("answer").maxLength=q.limit;
      $("answer").value=vehicleDraft[q.id] || "";
    }
  }
  fields($("context"),Object.fromEntries(Object.entries(state.answers).filter(([key])=>["make","model","model_year","market","powertrain","engine","transmission","mileage","description","category"].includes(key))));
  $("areas").replaceChildren(...state.possible_areas.map(area=>el("li",area)));
  $("result-note").textContent=state.message || "No advisory yet. Continue the structured interview.";
  $("evidence-count").textContent="("+state.evidence.length+")";
  fields($("evidence"),Object.fromEntries(state.evidence.map(item=>[item.key.replace(/^interview\./,""),item.validity==="unknown" ? "Unknown · user report" : item.value+" · user report"])));
  if (state.urgent) $("chat-error").textContent=state.message;
  syncControls();
}
async function openChat(event) {
  if (!dialog.open) {
    opener=event?.currentTarget || document.activeElement;
    dialog.showModal();
    $("close-chat").focus();
  }
  if (state || busy) return;
  busy=true;
  $("chat-error").textContent="";
  syncControls();
  try {
    state=await request("/api/session",{});
    bubble("Welcome to Mech AI. I use a structured, rule-based interview. First, let's establish safety.");
    renderState();
  } catch(error) {
    $("chat-error").textContent="Could not start a local case. "+error.message+" Minimize and reopen to retry.";
  } finally {busy=false;syncControls();}
}
async function action(kind,key="",value="") {
  if (!state) return;
  if (busy && kind==="hazard") {
    queuedHazard=key;
    hazardPending=true;
    $("chat-error").textContent="Urgent indicator reported. Do not continue the journey. Seek qualified assistance or emergency services if in immediate danger. The report will be sent when the current request ends.";
    syncControls();
    return;
  }
  if (busy) return;
  if (kind==="hazard") {
    hazardPending=true;
    $("chat-error").textContent="Potentially serious hazard reported. Do not continue the journey. Seek qualified assistance or emergency services if in immediate danger.";
  } else if (kind!=="read" && (uncertain || hazardPending || state.urgent)) return;
  busy=true;
  syncControls();
  if (!hazardPending) $("chat-error").textContent="";
  const previous=state;
  try {
    const updated=await request("/api/action",{session:state.session,revision:state.revision,kind,question_id:key,value});
    state=updated;
    uncertain=false;
    if (state.urgent) hazardPending=false;
    if (kind==="reset") {
      $("history").replaceChildren();
      bubble("New case. Complete a fresh safety check.");
    } else if (kind==="answer") {
      if (previous.question) bubble(previous.question.prompt);
      bubble(previous.question?.options.length ? label(value) : value,true);
    } else if (kind==="resume") bubble("Rechecking parking and reported safety indicators.");
    else if (kind==="hazard") bubble("Urgent indicator reported: "+label(key),true);
    else if (kind==="read" && updated.revision!==previous.revision) bubble("Refreshed the active case. The current question and evidence reflect the server state.");
    if (!hazardPending && !state.urgent) $("chat-error").textContent="";
    if (hazardPending) $("chat-error").textContent="Urgent report not confirmed by server. Do not continue; retry the urgent report and seek assistance.";
    renderState();
  } catch(error) {
    uncertain=true;
    $("chat-error").textContent=(hazardPending ? "Urgent report not confirmed. Do not continue the journey. Seek assistance. " : "Action not confirmed. Refresh the case before proceeding. ")+error.message;
  } finally {
    busy=false;
    const pending=queuedHazard;
    queuedHazard=null;
    syncControls();
    if (pending && !state.urgent) action("hazard",pending,"present");
  }
}
document.querySelectorAll("[data-chat]").forEach(button=>button.addEventListener("click",openChat));
$("close-chat").addEventListener("click",()=>dialog.close());
dialog.addEventListener("close",()=>{if(opener?.isConnected) opener.focus();});
$("expand").addEventListener("click",()=>{
  const full=dialog.classList.toggle("full");
  $("expand").textContent=full?"Compact":"Expand";
  $("expand").setAttribute("aria-pressed",String(full));
});
$("answer-form").addEventListener("submit",event=>{
  event.preventDefault();
  if(state?.question) action("answer",state.question.id,$("answer").value);
});
$("unknown").addEventListener("click",()=>{if(state?.question) action("answer",state.question.id,"unknown");});
$("hazard-form").addEventListener("submit",event=>{event.preventDefault();action("hazard",$("hazard").value,"present");});
$("refresh").addEventListener("click",()=>action("read"));
$("resume").addEventListener("click",()=>action("resume"));
$("reset").addEventListener("click",()=>{
  if(confirm("Discard this nonurgent case and start a fresh safety screen?")) action("reset");
});
$("garage-form").addEventListener("submit",event=>{
  event.preventDefault();
  vehicleDraft=Object.fromEntries(new FormData(event.currentTarget));
  $("garage-status").textContent="Vehicle draft prepared for this tab. Confirm the details during the interview.";
  if (state?.question && !state.question.options.length && vehicleDraft[state.question.id]) $("answer").value=vehicleDraft[state.question.id];
  openChat(event);
});
syncControls();
