import {request, SAFETY_FLAGS, reportedFlags, sessionFailure, recoveryPayload} from "/case-client.js";

"use strict";
const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;return node;};
const link=(text,href,cls)=>{const a=el("a",text,cls);a.href=href;a.dataset.route="";return a;};
const button=(text,fn,cls="outline")=>{const b=el("button",text,cls);b.type="button";b.addEventListener("click",fn);return b;};
const add=(node,...children)=>{node.append(...children);return node;};
const main=$("main");
let data,productMap,categoryMap,photoMap,heroSlide=0,ready=false;
const favorites=new Set(),comparisons=new Set(),recent=[];
function restoreSet(key,set,max) {
  try {const values=JSON.parse(localStorage.getItem(key)||"[]");if(Array.isArray(values))for(const id of values.slice(0,max))if(productMap.has(id))set.add(id);}catch{}
}
function persistSet(key,set){try{localStorage.setItem(key,JSON.stringify([...set]));}catch{}}
function counters(){$("favorite-count").textContent=String(favorites.size);$("compare-count").textContent=comparisons.size?"("+comparisons.size+")":"";}
function photo(id,cls="",eager=false) {
  const item=photoMap.get(id),f=el("figure",undefined,"photo "+cls),frame=el("div",undefined,"photo-frame");
  const image=el("img");image.alt=item.alt;image.loading=eager?"eager":"lazy";image.decoding="async";
  const missing=el("div","Photograph not installed. Run the local photo installer to view this image.","photo-missing");missing.hidden=true;
  image.addEventListener("error",()=>{image.hidden=true;missing.hidden=false;frame.classList.add("photo-unavailable");if(cls.includes("hero-photo")){missing.textContent="Photograph unavailable · original technical illustration";credit.replaceChildren(document.createTextNode("MAKINA illustration · credited photograph not installed"));}});
  image.src="/photos/"+id+".jpg";
  const credit=el("figcaption",undefined,"photo-credit");credit.append(document.createTextNode(item.author+" · "+item.license+" · "),link("Credits","/credits"));
  return add(f,add(frame,image,missing),credit);
}
function photoStatus(){const p=el("p","Real photographs are illustrative examples, not verified products for sale. Image credits and license links are available on each page.","fine");return p;}
function heading(kicker,title,description){return add(el("div",undefined,"page-title"),el("p",kicker,"eyebrow"),el("h1",title),el("p",description,"muted"));}
function breadcrumb(items){const nav=el("nav",undefined,"bread");nav.setAttribute("aria-label","Breadcrumb");nav.append(link("Home","/"));for(const [label,href] of items){nav.append(el("span","/"),href?link(label,href):el("span",label));}return nav;}
function rowActions(...nodes){return add(el("div",undefined,"actions"),...nodes);}
function sectionHead(title,description,action){const wrap=el("div",undefined,"section-head"),copy=add(el("div"),el("h2",title));if(description)copy.append(el("p",description,"muted"));wrap.append(copy);if(action)wrap.append(action);return wrap;}
function section(title,description,content,action){return add(el("section",undefined,"section"),sectionHead(title,description,action),content);}
function railSection(title,description,nodes,action){
  const rail=el("div",undefined,"rail");rail.tabIndex=0;rail.setAttribute("aria-label",title);rail.append(...nodes);
  const controls=el("div",undefined,"scroll-controls");
  const move=sign=>rail.scrollBy({left:sign*Math.max(180,rail.clientWidth*.8),behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"});
  const prev=button("←",()=>move(-1),"arrow-button"),next=button("→",()=>move(1),"arrow-button");
  prev.setAttribute("aria-label","Previous "+title);next.setAttribute("aria-label","Next "+title);controls.append(prev,next);
  const group=add(el("div",undefined,"scroll-controls"),...(action?[action]:[]),controls);
  return section(title,description,rail,group);
}
function catCard(c){const card=el("article",undefined,"category-card tone-"+c.tone),title=el("h3");title.append(link(c.name+" →","/parts/category/"+c.id,"link-more"));const label=add(el("div",undefined,"cat-label"),title,el("p",c.description));card.append(photo(c.photo),label);return card;}
function toggleSet(set,key,product,b,max){if(set.has(product.id))set.delete(product.id);else if(set.size<max)set.add(product.id);else{window.alert("Compare up to "+max+" components at a time.");return;}persistSet(key,set);counters();if(location.pathname==="/favorites"||location.pathname==="/compare"){renderRoute(false);main.focus({preventScroll:true});}else syncProductButtons();}
function productButton(product,isCompare=false){const set=isCompare?comparisons:favorites,key=isCompare?"makai.compare.v1":"makai.favorites.v1",b=button("",()=>toggleSet(set,key,product,b,isCompare?4:data.products.length));b.dataset.product=product.id;b.dataset.toggle=isCompare?"compare":"favorite";return b;}
function syncProductButtons(){document.querySelectorAll("[data-toggle]").forEach(b=>{const compare=b.dataset.toggle==="compare",set=compare?comparisons:favorites,on=set.has(b.dataset.product),p=productMap.get(b.dataset.product);b.textContent=compare?(on?"✓ Added":"Compare"):(b.dataset.compact==="true"?(on?"♥":"♡"):(on?"♥ Saved":"♡ Save"));b.classList.toggle("pressed",on);b.setAttribute("aria-pressed",String(on));b.setAttribute("aria-label",(compare?"Compare ":"Favorite ")+p.name);});}
function card(p){
  const c=categoryMap.get(p.category),node=el("article",undefined,"part tone-"+c.tone);
  const title=el("h3");title.append(link(p.name,"/parts/"+p.id,"part-link"));
  const favorite=productButton(p);favorite.dataset.compact="true";favorite.classList.add("favorite-icon");const visual=add(el("div",undefined,"product-visual"),photo(p.photo),favorite);
  return add(node,visual,el("span",c.name,"tag"),title,el("p","Fitment not verified","fine"),add(el("div",undefined,"product-actions"),link("Explore component\u00a0→","/parts/"+p.id,"product-detail-link"),productButton(p,true)));
}
function componentGrid(items){const grid=el("div",undefined,"catalog-grid");grid.append(...items.map(card));return grid;}
function empty(message){return add(el("div",undefined,"empty"),el("p",message),link("Browse all components","/parts","primary"));}
const slides=[
{photo:"hero",kicker:"PERFORMANCE MEETS INTELLIGENCE",first:"BUILT FOR ",accent:"THE DRIVE.",description:"Precision engineering. Automotive knowledge. One place to explore your car and talk to Mech AI.",primary:"Explore parts",href:"/parts"},
{photo:"performance",kicker:"MAKINA PERFORMANCE",first:"PRECISION BEFORE ",accent:"POWER.",description:"Get to know the systems behind performance, from engine operation to wheels and braking.",primary:"Discover performance",href:"/performance"}
];
function hero(){const s=slides[heroSlide],title=el("h1",s.first);title.append(el("span",s.accent));const copy=add(el("div",undefined,"hero-copy"),el("p",s.kicker,"eyebrow"),title,el("p",s.description),rowActions(link(s.primary,s.href,"primary")),el("p","Educational catalog • No commercial inventory","fine"));return add(el("section",undefined,"hero"),copy,photo(s.photo,"hero-photo",true));}
function home(){
  const block=el("div"),banner=hero();banner.id="hero-banner";
  const promos=el("div",undefined,"promo-stack");
  promos.append(add(el("article",undefined,"mini-promo dark-promo"),add(el("div"),el("p","MAKINA PERFORMANCE","eyebrow"),el("h2","Unleash potential."),link("Explore performance →","/performance","promo-link")),photo("turbo")),
    add(el("article",undefined,"mini-promo steel-promo"),add(el("div"),el("p","YOUR DIGITAL GARAGE","eyebrow"),el("h2","Made for your car."),link("Add your vehicle →","/garage","promo-link")),photo("wheel")));
  block.append(add(el("div",undefined,"hero-bento"),banner,promos));
  const dots=el("div",undefined,"dots");slides.forEach((s,i)=>{const b=button("0"+(i+1),()=>{heroSlide=i;const newHero=hero();newHero.id="hero-banner";$("hero-banner").replaceWith(newHero);dots.querySelectorAll("button").forEach((x,j)=>x.setAttribute("aria-pressed",String(i===j)));});b.setAttribute("aria-label","Show "+s.kicker);b.setAttribute("aria-pressed",String(i===heroSlide));dots.append(b);});
  block.append(add(el("div",undefined,"hero-controls"),el("span","Explore the world of MAKINA","fine"),dots));
  const trust=el("div",undefined,"trust-strip");for(const [a,b] of [["Vehicle-first discovery","Start with your own vehicle context."],["Real component photography","Licensed illustrative examples."],["Mech AI assistance","Ask questions or start an investigation."]])trust.append(add(el("div",undefined,"trust-item"),el("strong",a),el("span",b)));block.append(trust);
  block.append(railSection("Shop by category","Find the system you want to understand.",data.categories.map(catCard),link("All parts →","/parts","link-more")));
  block.append(railSection("Discover performance","Explore the engineering behind motion.",["engine","turbo","wheel","brake-disc","shock","exhaust"].map(id=>card(productMap.get(id))),link("Explore →","/performance","link-more")));
  block.append(section("Your garage, your intelligence","",add(el("div",undefined,"callout"),add(el("div"),el("p","MECH AI / VEHICLE INTELLIGENCE","eyebrow"),el("h2","Understand what your car is telling you."),el("p","Save your vehicle's details, then use Ask MECH AI whenever you want to understand more.","muted"),rowActions(link("My Garage","/garage","primary"))),photo("workshop"))));
  if(recent.length)block.append(railSection("Recently viewed","Continue exploring.",recent.map(id=>card(productMap.get(id)))));
  block.append(photoStatus());return block;
}
function filterPanel(category){const panel=el("aside",undefined,"filter-panel");panel.append(el("h3","Explore systems"));const d=el("details");d.open=innerWidth>760;d.append(el("summary","Categories"));const list=el("div",undefined,"filter-links");const all=link("All components","/parts");if(!category)all.setAttribute("aria-current","page");list.append(all);for(const c of data.categories){const a=link(c.name,"/parts/category/"+c.id,"tone-"+c.tone);if(category===c.id)a.setAttribute("aria-current","page");list.append(a);}panel.append(add(d,list));return panel;}
function catalogPage(category,searchMode=false,favoriteMode=false){
  const c=category?categoryMap.get(category):null,title=favoriteMode?"Your favorites":searchMode?"Search results":c?c.name:"Explore automotive parts";
  const sectionNode=el("div");sectionNode.append(breadcrumb([["Parts",category||searchMode||favoriteMode?"/parts":null],...(c?[[c.name,null]]:searchMode?[["Search",null]]:favoriteMode?[["Favorites",null]]:[])]),heading("MAKINA / COMPONENT EXPLORER",title,"Browse real component examples. Verified supplier inventory and fitment are not available."));
  const shell=el("div",undefined,"catalog-shell"),content=el("div"),toolbar=el("div",undefined,"catalog-toolbar");
  const q=el("input");q.type="search";q.id="search";q.maxLength=100;q.placeholder="Filter by name or system";q.value=searchMode?(new URLSearchParams(location.search).get("q")||"").slice(0,100):"";
  const cat=el("select");cat.id="category";const any=el("option","All systems");any.value="all";cat.append(any);for(const item of data.categories){const opt=el("option",item.name);opt.value=item.id;cat.append(opt);}cat.value=category||"all";
  const sort=el("select");sort.id="sort";for(const [v,t] of [["featured","Featured"],["az","Name A–Z"],["za","Name Z–A"]]){const opt=el("option",t);opt.value=v;sort.append(opt);}
  const results=el("div");results.id="catalog";const count=el("p",undefined,"fine");count.id="count";count.setAttribute("role","status");
  function draw(){
    const query=q.value.trim().toLowerCase();let list=data.products.filter(p=>(cat.value==="all"||p.category===cat.value)&&(!favoriteMode||favorites.has(p.id))&&[p.name,p.description,categoryMap.get(p.category).name].join(" ").toLowerCase().includes(query));
    if(sort.value==="az")list.sort((a,b)=>a.name.localeCompare(b.name));if(sort.value==="za")list.sort((a,b)=>b.name.localeCompare(a.name));
    count.textContent=list.length+" component types · educational catalog";results.replaceChildren(list.length?componentGrid(list):empty("No matching components. Try a different search or category."));syncProductButtons();
  }
  const reset=button("Reset filters",()=>{q.value="";cat.value=category||"all";sort.value="featured";draw();});
  for(const [name,control] of [["Find a component",q],["System",cat],["Sort",sort]])toolbar.append(add(el("label",name),control));toolbar.append(reset,count);
  q.addEventListener("input",draw);cat.addEventListener("change",draw);sort.addEventListener("change",draw);
  content.append(toolbar,results,photoStatus());shell.append(filterPanel(category),content);sectionNode.append(shell);draw();return sectionNode;
}
function detailPage(p){const c=categoryMap.get(p.category);const pos=recent.indexOf(p.id);if(pos>=0)recent.splice(pos,1);recent.unshift(p.id);if(recent.length>6)recent.pop();const root=el("div");root.append(breadcrumb([["Parts","/parts"],[c.name,"/parts/category/"+c.id],[p.name,null]]));
  const copy=add(el("div",undefined,"detail-copy"),el("p",c.name.toUpperCase(),"eyebrow"),el("h1",p.name),el("p",p.description,"muted"),el("span","Educational component example","tag"),rowActions(productButton(p),productButton(p,true)),add(el("div",undefined,"info-box"),el("h3","Vehicle compatibility"),el("p",p.fitment),el("p","No fitment is verified. Confirm with the manufacturer or a qualified technician.","fine")),rowActions(link("Select vehicle","/garage","primary")),el("p","Use the Ask MECH AI button to discuss this component or your vehicle. Fitment cannot be confirmed from an image.","fine"));
  root.append(add(el("div",undefined,"detail-grid tone-"+c.tone),photo(p.photo,"",true),copy));
  const related=data.products.filter(x=>x.id!==p.id&&x.category===p.category);if(related.length)root.append(railSection("Related components","Explore this automotive system.",related.map(card)));
  root.append(photoStatus());return root;
}
function performance(){const title=el("h1","PRECISION BEFORE ");title.append(el("span","POWER."));const root=el("div");root.append(breadcrumb([["Performance",null]]),add(el("div",undefined,"hero performance-hero"),add(el("div",undefined,"hero-copy"),el("p","MAKINA / PERFORMANCE","eyebrow"),title,el("p","Explore the engineering behind motion, control and braking. Verified fitment and professional inspection come first."),rowActions(link("Engine components","/parts/category/engines","primary"),link("Braking systems","/parts/category/brakes","outline"))),photo("performance","hero-photo",true)),railSection("Performance essentials","Discover components, not unverified upgrades.",["engine","turbo","exhaust","wheel","tire","brake-disc","shock"].map(id=>card(productMap.get(id)))),photoStatus());return root;}
function garage(){const root=el("div",undefined,"garage-page");root.append(breadcrumb([["My Garage",null]]),heading("MAKINA / MY GARAGE","Your vehicle, your journey.","Save your vehicle's details to give Mech AI useful context for your next question."));
  const form=el("form",undefined,"garage-form");form.id="garage-form";for(const [name,title,placeholder] of [["make","Manufacturer","e.g. Hyundai"],["model","Model","e.g. Sonata"],["model_year","Model year","1996"]]){const input=el("input");input.name=name;input.maxLength=name==="model_year"?4:100;input.placeholder=placeholder;input.value=vehicleDraft[name]||"";if(name==="model_year"){input.inputMode="numeric";input.pattern="[0-9]{4}";}form.append(add(el("label",title),input));}
  const submit=el("button","Save vehicle","primary");submit.type="submit";const note=el("p","Your vehicle details stay in this tab. They are reported context, not a verified vehicle identity.","fine wide");note.id="garage-status";note.setAttribute("role","status");form.append(submit,note,button("Clear vehicle",()=>{if(!allowGarageChange({},note))return;vehicleDraft={};vehicleTouched=true;vehiclePending=true;proposals.clear();form.reset();form.querySelectorAll("input").forEach(i=>i.value="");vehicleLabel();renderState();note.textContent="Vehicle draft cleared. The next message will clear its previous context.";},"outline"));
  form.addEventListener("submit",event=>{event.preventDefault();const next=Object.fromEntries([...new FormData(form)].map(([key,value])=>[key,String(value).trim()]));if(!allowGarageChange(next,note))return;vehicleDraft=next;vehicleTouched=true;vehiclePending=true;proposals.clear();vehicleLabel();renderState();note.textContent="Vehicle saved. Send a message to apply it before continuing a guided check.";if(diagnosticActive&&state?.question&&!state.question.options.length&&vehicleDraft[state.question.id])$("answer").value=vehicleDraft[state.question.id];});
  const intro=add(el("div",undefined,"info-box"),photo("workshop"),el("h3","Vehicle workspace"),el("p","Maintenance history, multiple vehicles and durable diagnostic records are planned. This release stores only the current tab's vehicle draft."));root.append(add(el("div",undefined,"garage-layout"),form,intro));return root;
}
function vehicleLabel(){$("vehicle-label").textContent=[vehicleDraft.make,vehicleDraft.model,vehicleDraft.model_year].filter(Boolean).join(" ")||"Select vehicle ›";}
function allowGarageChange(next, note) {
  if (!state?.urgent && !hazardPending) return true;
  const current = Object.keys(state?.reported_vehicle || {}).length ? state.reported_vehicle : vehicleDraft;
  const known = value => typeof value === "string" && value.trim() && value.trim().toLowerCase() !== "unknown";
  const clearing = !Object.values(next).some(known) && Object.values(current).some(known);
  const changing = ["make", "model", "model_year"].some(key =>
    known(current[key]) && Object.hasOwn(next, key) && current[key].trim().toLowerCase() !== next[key].trim().toLowerCase());
  if (!clearing && !changing) return true;
  note.textContent = "This case contains unresolved safety reports. Keep it attached to the recorded vehicle; open MAKINA in a new tab for a different vehicle. Its known vehicle details cannot be replaced or cleared here.";
  return false;
}
function syncConfirmedVehicle() {
  vehicleDraft = Object.fromEntries(["make", "model", "model_year"]
    .filter(key => state?.reported_vehicle?.[key]).map(key => [key, state.reported_vehicle[key]]));
  vehicleLabel();
  document.querySelectorAll("#garage-form input[name]").forEach(input => {input.value = vehicleDraft[input.name] || "";});
}
function acknowledgeVehicle(payload) {
  if (!Object.hasOwn(payload, "vehicle")) return;
  const same = Object.keys({...payload.vehicle, ...vehicleDraft})
    .every(key => (payload.vehicle[key] || "") === (vehicleDraft[key] || ""));
  if (!same) return;
  if (vehiclePending) proposals.clear();
  vehiclePending = false;
  if (!Object.keys(payload.vehicle).length) vehicleTouched = false;
}
function compare(){const root=el("div");root.append(breadcrumb([["Compare",null]]),heading("MAKINA / COMPARISON","Compare components","Compare up to four component types. No numerical specifications or fitment claims are invented."));
  const list=[...comparisons].map(id=>productMap.get(id));if(!list.length){root.append(empty("No components selected for comparison."));return root;}
  const table=el("table",undefined,"compare-table"),thead=el("thead"),first=el("tr");first.append(el("th","Component"));for(const p of list)first.append(add(el("th"),photo(p.photo),link(p.name,"/parts/"+p.id,"link-more"),productButton(p,true)));thead.append(first);table.append(thead);
  const tbody=el("tbody");for(const [label,get] of [["System",p=>categoryMap.get(p.category).name],["Function",p=>p.description],["Fitment factors",p=>p.fitment],["Compatibility",()=>"Not verified"],["Commercial data",()=>"Not available"]]){const tr=el("tr");tr.append(el("th",label));for(const p of list)tr.append(el("td",get(p)));tbody.append(tr);}table.append(tbody);root.append(add(el("div",undefined,"compare-wrap"),table));return root;
}
function about(){return add(el("div"),breadcrumb([["About MAKINA",null]]),heading("ENGINEERED WITH INTELLIGENCE","Beyond the machine.","MAKINA brings automotive discovery and conversation together."),add(el("div",undefined,"callout"),add(el("div"),el("h2","Mech AI, built on MechIQ."),el("p","Ask questions about your car, compare automotive ideas, and follow up naturally. A configured language model powers open-ended conversation; web search can add current sources when enabled. Mech AI cannot certify roadworthiness, confirm a component failure, verify fitment or sell parts.","muted"),rowActions(link("Read image credits","/credits","outline"))),photo("workshop")));}
function credits(){const root=el("div");root.append(breadcrumb([["Photo credits",null]]),heading("MAKINA / IMAGE PROVENANCE","Photography & licenses","Photographs are sourced from Wikimedia Commons and installed locally on request. Images may be resized by Wikimedia and cropped in the interface; no endorsement is implied."));const list=el("div",undefined,"credit-list");for(const p of data.photos){const src=el("a","Original photograph");src.href=p.source;src.target="_blank";src.rel="noopener noreferrer";const lic=el("a",p.license);lic.href=p.license_url;lic.target="_blank";lic.rel="noopener noreferrer";list.append(add(el("div",undefined,"credit-item"),el("strong",p.file),el("p",p.author,"fine"),add(el("div",undefined,"actions"),src,lic)));}root.append(list);return root;}
function navigate(href){if(!ready)return;const target=new URL(href,location.origin);if(target.origin!==location.origin)return;if(target.pathname+target.search===location.pathname+location.search)return;window.history.pushState({},"",target.pathname+target.search);renderRoute(true);}
function renderRoute(focus=true){
  // Old bookmarks remain useful without a second chat page or component.
  const legacyChat=location.pathname==="/diagnostics";
  if(legacyChat)window.history.replaceState({},"","/");
  const path=location.pathname;
  let view,title;
  if(path==="/"){view=home();title="Beyond the machine";}
  else if(path==="/parts"){view=catalogPage();title="Shop parts";}
  else if(path==="/search"){view=catalogPage(null,true);title="Search";}
  else if(path==="/favorites"){view=catalogPage(null,false,true);title="Favorites";}
  else if(path==="/compare"){view=compare();title="Compare";}
  else if(path==="/performance"){view=performance();title="Performance";}
  else if(path==="/garage"){view=garage();title="My Garage";}
  else if(path==="/about"){view=about();title="About";}
  else if(path==="/credits"){view=credits();title="Photo credits";}
  else if(path.startsWith("/parts/category/")&&categoryMap.has(path.slice(16))){const id=path.slice(16);view=catalogPage(id);title=categoryMap.get(id).name;}
  else if(path.startsWith("/parts/")&&productMap.has(path.slice(7))){const p=productMap.get(path.slice(7));view=detailPage(p);title=p.name;}
  else{view=add(el("div"),heading("404 / MAKINA","Page not found","This page is not available."),link("Return home","/","primary"));title="Page not found";}
  main.replaceChildren(view);document.title="MAKINA | "+title;
  document.querySelectorAll("#primary-nav a").forEach(a=>{const href=a.getAttribute("href"),current=href===path||(href==="/parts"&&path.startsWith("/parts/"));if(current)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");});
  $("global-query").value=path==="/search"?(new URLSearchParams(location.search).get("q")||"").slice(0,100):"";
  $("primary-nav").classList.remove("open");$("mobile-menu").setAttribute("aria-expanded","false");
  syncProductButtons();counters();vehicleLabel();
  if(focus&&!dialog.open){window.scrollTo(0,0);main.focus({preventScroll:true});}
  if(legacyChat)openChat();
}
document.addEventListener("click",e=>{const a=e.target.closest("a[data-route]");if(!a||e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;if(!ready)return;e.preventDefault();navigate(a.getAttribute("href"));});
window.addEventListener("popstate",()=>{if(ready)renderRoute(true);});
$("global-search").addEventListener("submit",e=>{e.preventDefault();navigate("/search?q="+encodeURIComponent($("global-query").value.trim()));});
$("mobile-menu").addEventListener("click",()=>{const open=$("primary-nav").classList.toggle("open");$("mobile-menu").setAttribute("aria-expanded",String(open));});
async function boot(){try{const response=await fetch("/catalog.json",{cache:"no-store"});if(!response.ok)throw Error("Catalog unavailable");data=await response.json();productMap=new Map(data.products.map(p=>[p.id,p]));categoryMap=new Map(data.categories.map(c=>[c.id,c]));photoMap=new Map(data.photos.map(p=>[p.id,p]));restoreSet("makai.favorites.v1",favorites,data.products.length);restoreSet("makai.compare.v1",comparisons,4);ready=true;renderRoute(false);}catch(error){main.replaceChildren(heading("MAKINA","Unable to load the catalog","Reload the page or restart the local server."));}}
const dialog = $("chat");
const launcher = $("launcher");
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const WELCOME = "Hi, I’m MECH AI. Ask me anything about cars.";
let state = null, busy = false, uncertain = false, hazardPending = false;
let sessionIssue = null;
const queuedHazards = new Set(), pendingHazards = new Set();
let transitionAttempt = null;
let diagnosticActive = false, modelConfigured = false, modelReady = null, searchConfigured = false;
let vehicleDraft = {}, vehicleTouched = false, vehiclePending = false, answerKey = "", safetyExpanded = false;
let contextResetNotice = "";
let activeRequest = null, previousAttempt = null, cancelPending = false, sessionPromise = null;
let healthPromise = null;
let conversationVersion = 0, modalVersion = 0, opener = launcher, scrollLock = null;
let feedScroll = 0, followFeed = true, backdropPressed = false;
const proposals = new Map();
const label = value => String(value).replaceAll("_", " ");

function setError(message = "") {
  $("chat-error").textContent = message;
  $("chat-error").hidden = !message;
}
function showWelcome() {
  const welcome = el("p", WELCOME, "chat-welcome");
  welcome.id = "chat-welcome";
  $("history").replaceChildren(welcome);
  feedScroll = 0;
  followFeed = true;
}
function updateViewport() {
  if (!dialog.open) return;
  const viewport = window.visualViewport;
  dialog.style.setProperty("--chat-viewport-height", (viewport?.height || innerHeight) + "px");
  dialog.style.setProperty("--chat-viewport-top", (viewport?.offsetTop || 0) + "px");
}
function lockPage() {
  if (scrollLock) return;
  const body = document.body, keys = ["position", "top", "left", "width", "overflow", "paddingRight"];
  const styles = Object.fromEntries(keys.map(key => [key, body.style[key]]));
  const scrollbar = Math.max(0, innerWidth - document.documentElement.clientWidth);
  scrollLock = {x: scrollX, y: scrollY, styles};
  body.style.position = "fixed";
  body.style.top = -scrollLock.y + "px";
  body.style.left = -scrollLock.x + "px";
  body.style.width = "100%";
  body.style.overflow = "hidden";
  if (scrollbar) body.style.paddingRight = (parseFloat(getComputedStyle(body).paddingRight) + scrollbar) + "px";
  body.classList.add("chat-open");
}
function unlockPage() {
  if (!scrollLock) return;
  const saved = scrollLock, root = document.documentElement;
  scrollLock = null;
  document.body.classList.remove("chat-open");
  Object.assign(document.body.style, saved.styles);
  const behavior = root.style.scrollBehavior;
  root.style.scrollBehavior = "auto";
  window.scrollTo(saved.x, saved.y);
  root.style.scrollBehavior = behavior;
}
function finishModalClose(returnFocus = true) {
  dialog.dataset.state = "closed";
  launcher.setAttribute("aria-expanded", "false");
  unlockPage();
  if (returnFocus) {
    const target = opener?.isConnected ? opener : launcher;
    target.focus({preventScroll: true});
  }
}
async function waitForMotion(version) {
  if (reducedMotion.matches) return;
  await new Promise(resolve => requestAnimationFrame(resolve));
  if (version !== modalVersion) return;
  const animations = dialog.getAnimations().filter(animation =>
    Number.isFinite(animation.effect?.getComputedTiming().endTime));
  if (!animations.length) return;
  let timer;
  await Promise.race([
    Promise.allSettled(animations.map(animation => animation.finished)),
    new Promise(resolve => {timer = setTimeout(resolve, 450);})
  ]);
  clearTimeout(timer);
}
function cancelModalMotion() {
  dialog.getAnimations().forEach(animation => animation.cancel());
}
function focusComposer() {
  if (!dialog.open || dialog.dataset.state === "closing") return;
  // Avoid forcing the mobile keyboard over the welcome message.
  (matchMedia("(max-width: 640px)").matches ? $("chat-title") : $("message")).focus({preventScroll: true});
}
function scrollFeed(force = false) {
  if (!dialog.open) {
    if (force) followFeed = true;
    return;
  }
  const feed = $("chat-feed");
  if (force || followFeed) feed.scrollTop = feed.scrollHeight;
  feedScroll = feed.scrollTop;
}
function sizeComposer() {
  const input = $("message");
  if (!dialog.open) return;
  updateViewport();
  input.style.height = "auto";
  input.style.height = Math.min(144, Math.max(56, input.scrollHeight)) + "px";
  scrollFeed();
}
async function revealChat(event) {
  if (dialog.open && dialog.dataset.state !== "closing") return;
  const version = ++modalVersion;
  cancelModalMotion();
  if (!dialog.open) {
    opener = event?.currentTarget instanceof HTMLElement ? event.currentTarget : launcher;
    lockPage();
    dialog.dataset.state = "opening";
    dialog.showModal();
    updateViewport();
    launcher.setAttribute("aria-expanded", "true");
    requestAnimationFrame(() => {
      if (version !== modalVersion || !dialog.open) return;
      sizeComposer();
      $("chat-feed").scrollTop = followFeed ? $("chat-feed").scrollHeight : feedScroll;
      focusComposer();
    });
  } else {
    dialog.dataset.state = "opening";
    focusComposer();
  }
  await waitForMotion(version);
  if (version === modalVersion && dialog.open) dialog.dataset.state = "open";
}
async function closeChat(returnFocus = true) {
  if (!dialog.open || dialog.dataset.state === "closing") return;
  const version = ++modalVersion;
  feedScroll = $("chat-feed").scrollTop;
  cancelModalMotion();
  dialog.dataset.state = "closing";
  await waitForMotion(version);
  if (version !== modalVersion || !dialog.open) return;
  dialog.close();
  finishModalClose(returnFocus);
}

function providerStatus(mode = "") {
  if (mode === "safety") return "Here to help you stay safe";
  if (mode === "model_unavailable") return "AI connection unavailable";
  if (mode === "model_rejected") return "Generated answer could not be used";
  if (mode === "offline_knowledge" || (!modelConfigured && !mode)) return "Limited offline mode";
  if (mode === "web_search" || mode === "web_grounded") return "Answer with web sources";
  if (modelConfigured && modelReady === false) return "AI connection needs attention";
  return modelConfigured || mode === "local_model" || mode === "hosted_model" ? "Your automotive assistant" : "Ready when you are";
}
function applyCapabilities(snapshot) {
  modelConfigured = snapshot.model_configured === true;
  modelReady = typeof snapshot.model_ready === "boolean" ? snapshot.model_ready : null;
  searchConfigured = snapshot.search_configured === true;
  $("assistant-mode").textContent = providerStatus();
}
function responseStatus(result) {
  const sources = sourceMapFor(result);
  const cited = (Array.isArray(result.citations) ? result.citations : []).map(id => sources.get(id)).filter(Boolean);
  if (!cited.length) return providerStatus(result.mode);
  if (result.mode === "model_rejected") return "Search results · answer rejected";
  if (result.mode === "model_unavailable") return "Search results · AI unavailable";
  if (result.mode === "offline_knowledge") return cited.some(source => source.kind !== "reference") ?
    "Search results · AI offline" : "Offline answer · reference";
  return "Answer with sources";
}
async function ensureSession() {
  if (state) return true;
  if (sessionPromise) return sessionPromise;
  const version = conversationVersion;
  busy = true;
  $("assistant-mode").textContent = "Connecting…";
  syncControls();
  sessionPromise = (async () => {
    try {
      const result = await request("/api/session", {});
      if (version !== conversationVersion) return false;
      state = result;
      applyCapabilities(result);
      setError();
      renderState();
      return true;
    } catch (error) {
      if (version === conversationVersion) {
        setError("Could not start the conversation. " + error.message);
        $("assistant-mode").textContent = "Connection unavailable";
      }
      return false;
    } finally {
      if (version === conversationVersion) {
        busy = false;
        sessionPromise = null;
        syncControls();
      }
    }
  })();
  return sessionPromise;
}
async function openChat(event) {
  revealChat(event);
  if (await ensureSession()) refreshHealth();
}
function refreshHealth() {
  if (healthPromise) return;
  const version = conversationVersion, controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  healthPromise = (async () => {
    try {
      const response = await fetch("/api/health", {cache: "no-store", credentials: "same-origin", signal: controller.signal});
      if (!response.ok) return;
      const health = await response.json();
      if (version === conversationVersion && state && typeof health.model_configured === "boolean") applyCapabilities(health);
    } catch {
      // A health probe never blocks a question or overwrites the last usable connection state.
    } finally {
      clearTimeout(timer);
      healthPromise = null;
    }
  })();
}

function sourceMapFor(result) {
  const map = new Map();
  const sources = Array.isArray(result?.sources) ? result.sources : [];
  for (const source of sources.slice(0, 12)) {
    if (!source || typeof source.id !== "string" || !/^[A-Za-z0-9_-]{1,64}$/.test(source.id) ||
        typeof source.url !== "string" || source.url.length > 2048 || typeof source.title !== "string") continue;
    try {
      const url = new URL(source.url);
      if (!["https:", "http:"].includes(url.protocol) || url.username || url.password || !url.hostname) continue;
      const host = url.hostname.toLowerCase();
      if (host === "localhost" || host.endsWith(".localhost") || host.endsWith(".local") ||
          host === "[::1]" || /^(?:0|10|127|169\.254|192\.168)\./.test(host) ||
          /^172\.(?:1[6-9]|2\d|3[01])\./.test(host)) continue;
      if (!map.has(source.id)) map.set(source.id, {
        id: source.id, title: source.title.slice(0, 240) || url.hostname,
        url: url.href, host: url.hostname.replace(/^www\./, ""), kind: String(source.kind || ""),
        retrieved_at: typeof source.retrieved_at === "string" ? source.retrieved_at : ""
      });
    } catch {}
  }
  return map;
}
function sourceLink(source, text, cls = "source-link") {
  const anchor = el("a", text, cls);
  anchor.href = source.url;
  anchor.target = "_blank";
  anchor.rel = "noopener noreferrer";
  anchor.setAttribute("aria-label", source.title + " — " + source.host);
  return anchor;
}
function inlineText(target, text, sources, allowed) {
  // Rich text is assembled as nodes. HTML and model-written URLs are never executed or linkified.
  const pattern = /(\*\*([^*\n]+)\*\*|\x60([^\x60\n]+)\x60|\[([A-Za-z0-9_-]{1,64})\])/g;
  let offset = 0;
  for (const match of text.matchAll(pattern)) {
    target.append(document.createTextNode(text.slice(offset, match.index)));
    if (match[2]) target.append(el("strong", match[2]));
    else if (match[3]) target.append(el("code", match[3]));
    else if (allowed.has(match[4]) && sources.has(match[4])) {
      target.append(sourceLink(sources.get(match[4]), "[" + ([...allowed].indexOf(match[4]) + 1) + "]", "citation"));
    } else target.append(document.createTextNode(match[0]));
    offset = match.index + match[0].length;
  }
  target.append(document.createTextNode(text.slice(offset)));
}
function replyContent(text, sources, allowed) {
  const content = el("div", undefined, "bubble-content");
  let list = null, paragraph = [];
  const flush = () => {
    if (!paragraph.length) return;
    const p = el("p");
    inlineText(p, paragraph.join("\n"), sources, allowed);
    content.append(p);
    paragraph = [];
  };
  for (const line of String(text).split("\n")) {
    const item = line.match(/^\s*(?:([-*])|(\d+)\.)\s+(.+)$/);
    const heading = line.match(/^#{1,4}\s+(.+)$/);
    if (item) {
      flush();
      const tag = item[2] ? "OL" : "UL";
      if (!list || list.tagName !== tag) {list = el(tag.toLowerCase());content.append(list);}
      const li = el("li");
      inlineText(li, item[3], sources, allowed);
      list.append(li);
    } else {
      list = null;
      if (heading) {flush();const h = el("h3");inlineText(h, heading[1], sources, allowed);content.append(h);}
      else if (!line.trim()) flush();
      else paragraph.push(line);
    }
  }
  flush();
  return content;
}
function renderSources(node, sources, allowed) {
  const used = [...allowed].map(id => sources.get(id)).filter(Boolean);
  if (!used.length) return;
  const details = el("details", undefined, "message-sources");
  details.append(el("summary", "Sources · " + used.length));
  const list = el("ul", undefined, "source-list");
  for (const [index, source] of used.entries()) {
    const li = el("li");
    li.append(sourceLink(source, "[" + (index + 1) + "] " + source.title));
    const kind = /snippet|search_result/i.test(source.kind) ? "Search snippet" :
      /^(?:page|fetched_page|full_page)$/i.test(source.kind) ? "Page source" : "Web source";
    const when = new Date(source.retrieved_at);
    const date = source.retrieved_at && !Number.isNaN(when.getTime()) ?
      " · Retrieved " + when.toLocaleDateString(undefined, {year: "numeric", month: "short", day: "numeric"}) : "";
    li.append(el("small", source.host + " · " + kind + date, "source-meta"));
    list.append(li);
  }
  details.append(list);
  node.append(details);
}
function bubble(text, user = false, result = null) {
  $("chat-welcome")?.remove();
  const node = el("article", undefined, user ? "bubble user" : "bubble assistant");
  node.dir = "auto";
  node.setAttribute("aria-label", user ? "You" : "Mech AI");
  if (user) node.append(el("p", text, "bubble-content"));
  else {
    const sources = sourceMapFor(result);
    const allowed = new Set((Array.isArray(result?.citations) ? result.citations : [])
      .filter(id => typeof id === "string" && sources.has(id)));
    node.append(replyContent(text, sources, allowed));
    renderSources(node, sources, allowed);
    for (const notice of (Array.isArray(result?.notices) ? result.notices : []).slice(0, 4)) {
      if (typeof notice === "string" && notice.trim()) node.append(el("p", notice.slice(0, 600), "message-notice"));
    }
  }
  $("history").append(node);
  scrollFeed(user);
  return node;
}
function pendingBubble() {
  const node = el("article", undefined, "bubble assistant pending");
  node.setAttribute("role", "status");
  node.setAttribute("aria-label", "Mech AI is thinking");
  node.append(el("span", "Working on your question…", "thinking-indicator"));
  $("history").append(node);
  scrollFeed();
  return node;
}
function fields(target, values) {
  target.replaceChildren();
  Object.entries(values).forEach(([key, value]) => target.append(
    el("dt", label(key)), el("dd", value === null ? "Unknown" : String(value))));
}
function setSafetyVisibility() {
  $("hazard-form").hidden = !safetyExpanded;
  $("safety-reports").hidden = !safetyExpanded || !state?.hazards?.length;
  $("safety-toggle").setAttribute("aria-expanded", String(safetyExpanded));
}
function reconcileHazards() {
  for (const flag of reportedFlags(state)) {
    pendingHazards.delete(flag);
    queuedHazards.delete(flag);
  }
  hazardPending = pendingHazards.size > 0;
}
function flushHazardQueue() {
  if (busy || sessionIssue || transitionAttempt?.uncertain || !state || !queuedHazards.size) return;
  const flag = queuedHazards.values().next().value;
  queuedHazards.delete(flag);
  action("hazard", flag, "present");
}
function noteSessionFailure(error) {
  const issue = sessionFailure(error);
  if (!issue) return false;
  sessionIssue = issue;
  uncertain = true;
  proposals.clear();
  renderRecovery();
  $("session-recovery").scrollIntoView({block: "nearest"});
  return true;
}
function renderRecovery() {
  const notice = state?.recovery?.message || contextResetNotice;
  const transitionUncertain = !!transitionAttempt?.uncertain;
  $("session-recovery").hidden = !sessionIssue && !notice && !transitionUncertain;
  $("session-recovery-message").textContent = sessionIssue ? (
    sessionIssue.recoverable ?
      "This session expired. Your draft and visible messages are still here. Recover the stored safety context before continuing; earlier chat memory will not be restored." :
      "This session's history is unavailable. Your visible messages and reported hazards have been kept in this tab. Continuing creates a new case and reports those hazards again; it does not restore the lost history or establish that the vehicle is safe."
  ) : notice;
  $("recover-session").hidden = transitionUncertain || !sessionIssue?.recoverable;
  $("acknowledge-history-loss").hidden = transitionUncertain || !sessionIssue || sessionIssue.recoverable || sessionIssue.code === "session_retired";
  $("recover-session").disabled = busy || cancelPending;
  $("acknowledge-history-loss").disabled = busy || cancelPending;
  $("retry-conversation").hidden = !transitionUncertain;
  $("retry-conversation").disabled = busy || cancelPending;
  if (sessionIssue?.code === "session_retired") {
    $("session-recovery-message").textContent = "This conversation was replaced. Use its newer conversation. These visible messages and safety reports have been kept here; this retired session cannot be used to change the new one.";
  }
  if (transitionUncertain) {
    $("session-recovery-message").textContent = "The connection did not confirm the conversation change. Your draft, visible messages and safety reports are still here. Retry this change to find its result before continuing.";
  }
}
function renderHazardRecords() {
  const list = $("hazard-records");
  list.replaceChildren();
  for (const report of (state?.hazards || []).slice(0, SAFETY_FLAGS.length)) {
    if (!SAFETY_FLAGS.includes(report.flag)) continue;
    const item = el("li", undefined, "hazard-record");
    item.dataset.flag = report.flag;
    item.dataset.reportId = String(report.id || "");
    item.append(el("strong", label(report.flag) + " · unresolved user report"));
    const vehicle = [report.vehicle_context?.make, report.vehicle_context?.model, report.vehicle_context?.model_year].filter(Boolean).join(" ");
    item.append(el("span", "Reported vehicle: " + (vehicle || "Unknown at the time of this report")));
    const received = new Date(report.received_at);
    const when = Number.isNaN(received.getTime()) ? "Receipt time unavailable" : "Recorded " + received.toLocaleString();
    item.append(el("small", when + " · " + label(report.channel || "user report"), "fine"));
    list.append(item);
  }
}
function urgentBanner() {
  const urgent = hazardPending || state?.urgent;
  const text = hazardPending ?
    "Urgent report pending. Do not continue the journey. Seek assistance; do not wait for the assistant." :
    "Unresolved vehicle safety report. Do not continue the affected vehicle's journey. Seek qualified assistance, or emergency services for immediate danger. Safety lists each report and its recorded vehicle.";
  for (const id of ["urgent-banner", "chat-urgent"]) {
    $(id).hidden = !urgent;
    $(id).textContent = urgent ? text : "";
  }
}
function syncControls() {
  const sessionBlocked = !!sessionIssue || !!transitionAttempt?.uncertain;
  const locked = busy || !!activeRequest || uncertain || hazardPending || vehiclePending || sessionBlocked || !state || state.urgent;
  $("answer-form").querySelectorAll("input,button").forEach(n => {n.disabled = locked;});
  $("choices").querySelectorAll("button").forEach(n => {n.disabled = locked;});
  $("proposals").querySelectorAll("button").forEach(n => {n.disabled = locked;});
  $("resume").disabled = locked;
  const engaged = diagnosticActive || !!$("history").querySelector(".bubble") || !!state?.urgent;
  $("reset").hidden = !engaged;
  $("reset").disabled = busy || cancelPending || sessionBlocked;
  $("chat-options").hidden = !engaged;
  $("refresh").hidden = !uncertain;
  $("refresh").disabled = busy || !!activeRequest || !state || sessionBlocked;
  $("start-diagnostics").disabled = busy || !!activeRequest || !state || sessionBlocked || (vehiclePending && !diagnosticActive);
  dialog.classList.toggle("welcome-state", !engaged);
  setSafetyVisibility();
  // Urgency restricts dangerous advice on the server, never the user's ability to ask for help.
  $("send-message").disabled = busy || !!activeRequest || cancelPending || sessionBlocked || !state || !$("message").value.trim();
  $("stop-response").hidden = !activeRequest;
  $("stop-response").disabled = cancelPending;
  $("retry-message").hidden = !((previousAttempt || (!state && $("chat-error").textContent)) && !activeRequest);
  $("retry-message").disabled = busy || cancelPending || sessionBlocked;
  $("retry-message").textContent = state ? "Retry message" : "Retry connection";
  $("hazard-form").querySelectorAll("select,button").forEach(n => {
    n.disabled = !state || sessionBlocked;
  });
  $("message-status").textContent = cancelPending ? "Stopping response…" :
    activeRequest ? "Mech AI is thinking · you can keep typing" :
    "Enter to send · Shift+Enter for a new line";
  urgentBanner();
  renderRecovery();
}
function renderProposals(q) {
  const panel = $("proposals");
  panel.replaceChildren();
  if (!diagnosticActive || !state || state.urgent) {panel.hidden = true;return;}
  const candidates = [...proposals.values()].filter(p =>
    (q && p.key === q.id && p.value.length <= q.limit && (!q.options.length || q.options.includes(p.value))) ||
    (p.correction && Object.hasOwn(state.answers, p.key) && state.answers[p.key] !== p.value));
  panel.hidden = !candidates.length;
  if (panel.hidden) return;
  panel.append(el("p", "Details from your message — confirm before adding them to the guided check.", "fine"));
  for (const p of candidates) {
    const kind = p.correction && Object.hasOwn(state.answers, p.key) ? "correct" : "answer";
    const line = add(el("div", undefined, "proposal-row"),
      el("span", label(p.key) + ": " + label(p.value)),
      button(kind === "correct" ? "Confirm correction" : "Use this answer", () => action(kind, p.key, p.value), "soft-button"));
    line.append(el("small", "From: " + p.quote, "fine"));
    panel.append(line);
  }
}
function renderState() {
  if (!state) {syncControls();return;}
  reconcileHazards();
  renderHazardRecords();
  const contextNotice = vehiclePending ? "Send a message to apply your selected vehicle before continuing the guided check. Urgent reports will use your selected vehicle." : state.context_notice || "";
  $("case-context-notice").textContent = contextNotice;
  $("case-context-notice").hidden = !contextNotice;
  const q = state.question;
  $("guided-check").hidden = !diagnosticActive;
  $("start-diagnostics").textContent = diagnosticActive ? "Hide guided check" : "Start guided check";
  $("start-diagnostics").setAttribute("aria-expanded", String(diagnosticActive));
  $("question").hidden = !diagnosticActive;
  $("question").textContent = q ? q.prompt : state.message;
  $("question").dataset.questionId = q && diagnosticActive ? q.id : "";
  $("choices").replaceChildren();
  $("answer-form").hidden = !diagnosticActive || !q || q.options.length > 0 || state.urgent;
  if (q && diagnosticActive && !state.urgent) {
    if (q.options.length) q.options.forEach(value => $("choices").append(button(label(value), () => action("answer", q.id, value))));
    else {
      $("answer").maxLength = q.limit;
      if (answerKey !== q.id) $("answer").value = vehicleDraft[q.id] || "";
    }
  }
  answerKey = diagnosticActive ? (q?.id || "") : "";
  const context = Object.fromEntries(Object.entries(vehicleDraft).filter(([, value]) => value).map(([key, value]) => [key + " (garage report)", value]));
  for (const [key, value] of Object.entries(state.answers || {})) {
    if (["make", "model", "model_year", "market", "powertrain", "engine", "transmission", "mileage", "description", "category"].includes(key)) context[key] = value;
  }
  fields($("context"), Object.keys(context).length ? context : {"vehicle details": "No vehicle selected yet"});
  $("areas").replaceChildren(...(state.possible_areas || []).map(area => el("li", area)));
  $("result-note").textContent = state.message || "No advisory yet.";
  $("evidence-count").textContent = "(" + (state.evidence || []).length + ")";
  fields($("evidence"), Object.fromEntries((state.evidence || []).map(item => [
    item.key.replace(/^interview\./, ""), item.validity === "unknown" ? "Unknown · user report" : item.value + " · user report"
  ])));
  renderProposals(q);
  syncControls();
}
function currentComponent() {
  const id = location.pathname.startsWith("/parts/") ? location.pathname.slice(7) : "";
  return productMap?.has(id) ? id : "";
}
function requestId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  return [...crypto.getRandomValues(new Uint8Array(16))].map(value => value.toString(16).padStart(2, "0")).join("");
}
function chatPayload(text, id) {
  return {
    session: state.session, revision: state.revision, generation: state.generation,
    request_id: id, text, component: currentComponent(), active: diagnosticActive,
    ...(vehicleTouched ? {vehicle: {...vehicleDraft}} : {})
  };
}
function validateChatResponse(result, attempt) {
  if (!result || typeof result.reply !== "string" || !result.state ||
      result.request_id !== attempt.id || result.state.session !== attempt.payload.session ||
      result.state.generation !== attempt.payload.generation) throw new Error("The response could not be matched to this conversation. Please retry.");
}
async function sendMessage(retry = null) {
  if (busy || activeRequest || cancelPending || sessionIssue || transitionAttempt?.uncertain) return;
  if (!state && !await ensureSession()) return;
  if (uncertain) {await action("read");if (uncertain) return;}
  const input = $("message"), text = retry ? retry.text : input.value.trim();
  if (!text || text.length > 2000) return;
  if (!retry && !vehiclePending && diagnosticActive && state.question?.options?.length && !state.urgent) {
    const normalized = text.toLowerCase().replace(/[.!?]+$/, "").trim();
    let choice = state.question.options.find(value => value === normalized || label(value) === normalized);
    if (!choice && state.question.options.includes("unknown") && ["not sure", "i don't know", "i dont know", "unsure"].includes(normalized)) choice = "unknown";
    if (choice) {input.value = "";sizeComposer();await action("answer", state.question.id, choice);return;}
  }
  const vehicleUnchanged = !retry || (Object.hasOwn(retry.payload, "vehicle") === vehicleTouched &&
    (!vehicleTouched || Object.keys({...retry.payload.vehicle, ...vehicleDraft})
      .every(key => (retry.payload.vehicle?.[key] || "") === (vehicleDraft[key] || ""))));
  const canReuse = retry?.reuseId && vehicleUnchanged && retry.payload.session === state.session &&
    retry.payload.generation === state.generation && retry.payload.revision === state.revision;
  const id = canReuse ? retry.id : requestId();
  const payload = canReuse ? retry.payload : chatPayload(text, id);
  if (retry && !canReuse) payload.component = retry.payload.component;
  const attempt = {
    id, text, payload, version: conversationVersion, controller: new AbortController(),
    userNode: retry?.userNode?.isConnected ? retry.userNode : null,
    pendingNode: null, cancelled: false, reuseId: false
  };
  if (!retry) input.value = "";
  else if (input.value.trim() === text) input.value = "";
  sizeComposer();
  setError();
  previousAttempt = null;
  if (!attempt.userNode) attempt.userNode = bubble(text, true);
  attempt.userNode.classList.remove("message-failed", "message-stopped");
  attempt.userNode.querySelector(".message-delivery")?.remove();
  attempt.pendingNode = pendingBubble();
  activeRequest = attempt;
  syncControls();
  try {
    const result = await request("/api/chat", payload, 95000, attempt.controller.signal);
    if (activeRequest !== attempt || attempt.cancelled || attempt.version !== conversationVersion ||
        state?.session !== payload.session || state?.generation !== payload.generation) return;
    validateChatResponse(result, attempt);
    if (state.revision > result.state.revision || (state.urgent && !result.state.urgent) || (hazardPending && !result.state.urgent)) return;
    state = result.state;
    acknowledgeVehicle(payload);
    reconcileHazards();
    if (result.intent === "safety" || ["model_rejected", "model_unavailable"].includes(result.mode)) proposals.clear();
    if (diagnosticActive && ["diagnostic", "correction"].includes(result.intent)) {
      for (const p of Array.isArray(result.facts) ? result.facts : []) {
        if (p && typeof p.key === "string" && typeof p.value === "string" && typeof p.quote === "string") {
          proposals.set(p.key, {...p, correction: result.intent === "correction"});
        }
      }
    }
    attempt.pendingNode.remove();
    $("assistant-mode").textContent = responseStatus(result);
    bubble(result.reply, false, result);
    if (["model_unavailable", "model_rejected", "cancelled"].includes(result.mode)) {
      previousAttempt = attempt;
      if (!input.value) input.value = text;
    }
    renderState();
  } catch (error) {
    if (activeRequest !== attempt || attempt.cancelled || attempt.version !== conversationVersion) return;
    attempt.pendingNode.remove();
    attempt.reuseId = !error.status || error.status >= 500;
    attempt.userNode.classList.add("message-failed");
    attempt.userNode.append(el("small", "Response not received", "message-delivery"));
    previousAttempt = attempt;
    if (!input.value) input.value = text;
    setError(error.name === "TimeoutError" ? "The response took too long. Your message is saved; try it again." :
      "Could not complete this response. " + error.message);
    if (error.status === 409) uncertain = true;
    if (error.code === "vehicle_context_locked") {
      vehicleTouched = false;
      vehiclePending = false;
      syncConfirmedVehicle();
    }
    noteSessionFailure(error);
  } finally {
    attempt.pendingNode?.remove();
    if (activeRequest === attempt) activeRequest = null;
    if (attempt.version === conversationVersion) {sizeComposer();syncControls();}
  }
}
async function stopResponse(quiet = false) {
  const attempt = activeRequest;
  if (!attempt) return;
  activeRequest = null;
  attempt.cancelled = true;
  attempt.reuseId = false;
  attempt.controller.abort();
  attempt.pendingNode?.remove();
  attempt.userNode.classList.add("message-stopped");
  attempt.userNode.querySelector(".message-delivery")?.remove();
  attempt.userNode.append(el("small", "Response stopped", "message-delivery"));
  if (!quiet) {
    previousAttempt = attempt;
    if (!$("message").value) $("message").value = attempt.text;
  }
  cancelPending = true;
  syncControls();
  try {
    await request("/api/chat/cancel", {session: attempt.payload.session, generation: attempt.payload.generation, request_id: attempt.id});
  } catch {
    if (!quiet && attempt.version === conversationVersion) setError("Stopped displaying the response. The connection did not confirm cancellation; a new message will replace it.");
  } finally {
    cancelPending = false;
    sizeComposer();
    syncControls();
  }
}
async function replaceConversation({recover = false, historyLost = false} = {}) {
  if (busy || cancelPending) return;
  busy = true;
  syncControls();
  await stopResponse(true);
  const oldSession = state?.session;
  const version = ++conversationVersion;
  try {
    const intent = historyLost ? "history_loss" : recover ? "recover" : "new_chat";
    if (!transitionAttempt || transitionAttempt.intent !== intent || transitionAttempt.previous !== oldSession) {
      const payload = recover ? recoveryPayload(state, {
        historyLost, pending: [...pendingHazards], vehicle: vehicleDraft
      }) : oldSession ? {previous_session: oldSession} : {};
      if (oldSession) payload.request_id = requestId();
      transitionAttempt = {intent, previous: oldSession, payload};
    }
    const payload = transitionAttempt.payload;
    const result = await request("/api/session", payload);
    if (version !== conversationVersion) return;
    if (result?.transition) {
      const transition = result.transition;
      if (!["session_expired", "session_unavailable"].includes(transition.status) ||
          !/^[a-f0-9]{48}$/.test(transition.previous_session) ||
          transition.recoverable !== (transition.status === "session_expired")) {
        throw new Error("The conversation change returned an unreadable recovery result. Please retry.");
      }
      // This is a limited handoff to an unavailable successor, not a live
      // snapshot. Keep the visible case/draft until explicit recovery succeeds.
      state = {...state, session: transition.previous_session};
      transitionAttempt = null;
      sessionIssue = {code: transition.status, recoverable: transition.recoverable};
      uncertain = true;
      proposals.clear();
      if (previousAttempt) previousAttempt.reuseId = false;
      setError();
      renderState();
      $("session-recovery").scrollIntoView({block: "nearest"});
      return;
    }
    state = result;
    transitionAttempt = null;
    sessionIssue = null;
    contextResetNotice = "";
    if (!recover) previousAttempt = null;
    else if (previousAttempt) previousAttempt.reuseId = false;
    applyCapabilities(result);
    uncertain = false;
    reconcileHazards();
    for (const flag of pendingHazards) queuedHazards.add(flag);
    diagnosticActive = false;
    safetyExpanded = false;
    answerKey = "";
    proposals.clear();
    $("chat-options").open = false;
    if (!recover) {
      $("message").value = "";
      showWelcome();
    }
    setError();
    renderState();
    if (recover) $("session-recovery").scrollIntoView({block: "nearest"});
    focusComposer();
  } catch (error) {
    if (version !== conversationVersion) return;
    if (error.status && error.status < 500) transitionAttempt = null;
    else if (transitionAttempt) transitionAttempt.uncertain = true;
    noteSessionFailure(error);
    setError("Could not change the conversation. Your draft, visible messages and safety reports are still here. " + error.message);
  } finally {
    busy = false;
    sizeComposer();
    syncControls();
    flushHazardQueue();
  }
}
async function newConversation() {
  return replaceConversation();
}
async function recoverSession(historyLost = false) {
  return replaceConversation({recover: true, historyLost});
}
async function action(kind, key = "", value = "") {
  if (!state || sessionIssue || transitionAttempt?.uncertain) return;
  if (vehiclePending && !["hazard", "read"].includes(kind)) {
    setError("Send a message to apply your selected vehicle before continuing the guided check.");
    return;
  }
  if (kind === "hazard") {
    if (!SAFETY_FLAGS.includes(key)) return;
    pendingHazards.add(key);
    reconcileHazards();
    if (reportedFlags(state).has(key)) {syncControls();return;}
    if (busy) {
      queuedHazards.add(key);
      syncControls();
      return;
    }
  }
  if (busy || (activeRequest && kind !== "hazard")) return;
  if (kind === "hazard") {
    hazardPending = true;
    if (activeRequest) stopResponse(true);
  } else if (kind !== "read" && (uncertain || hazardPending || state.urgent)) return;
  busy = true;
  syncControls();
  if (!hazardPending) setError();
  const previous = state, version = conversationVersion;
  const payload = {session: state.session, revision: state.revision,
    ...(kind === "read" ? {} : {generation: state.generation}), kind, question_id: key, value,
    ...(kind === "hazard" && vehiclePending ? {vehicle: {...vehicleDraft}} : {})};
  try {
    const updated = await request("/api/action", payload);
    if (version !== conversationVersion || state.session !== updated.session || state.revision > updated.revision) return;
    state = updated;
    acknowledgeVehicle(payload);
    if (previous.generation !== updated.generation) {
      contextResetNotice = "This conversation was reset on the server. Visible messages remain here, but earlier AI memory is unavailable. Repeat relevant details before continuing.";
      proposals.clear();
      diagnosticActive = false;
      answerKey = "";
      if (previousAttempt) previousAttempt.reuseId = false;
    }
    uncertain = false;
    reconcileHazards();
    if (["answer", "correct"].includes(kind) && ["make", "model", "model_year"].includes(key)) syncConfirmedVehicle();
    if (kind === "answer") {
      proposals.delete(key);
      bubble(previous.question?.options.length ? label(value) : value, true);
    } else if (kind === "correct") {
      proposals.clear();
      bubble("Correction confirmed: " + label(key) + " = " + value, true);
    } else if (kind === "resume") {
      proposals.clear();
    } else if (kind === "hazard") {
      proposals.clear();
      bubble("Urgent indicator reported: " + label(key), true);
      bubble(updated.message || "Do not continue the journey. Seek appropriate assistance.");
    }
    if (hazardPending) setError("The urgent report has not been confirmed. Do not continue the journey; seek assistance.");
    else setError();
    renderState();
  } catch (error) {
    if (version !== conversationVersion) return;
    uncertain = true;
    noteSessionFailure(error);
    setError((hazardPending ? "Urgent report not confirmed. Do not continue the journey. Seek assistance. " : "Could not update the guided check. ") + error.message);
  } finally {
    busy = false;
    syncControls();
    flushHazardQueue();
  }
}

launcher.addEventListener("click", openChat);
$("close-chat").addEventListener("click", () => closeChat());
dialog.addEventListener("cancel", event => {event.preventDefault();closeChat();});
dialog.addEventListener("close", () => {
  if (!dialog.open && dialog.dataset.state !== "closed") {++modalVersion;finishModalClose();}
});
function outsideDialog(event) {
  const rect = dialog.getBoundingClientRect();
  return event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom;
}
dialog.addEventListener("pointerdown", event => {backdropPressed = event.target === dialog && outsideDialog(event);});
dialog.addEventListener("pointerup", event => {
  if (backdropPressed && event.target === dialog && outsideDialog(event)) closeChat();
  backdropPressed = false;
});
dialog.addEventListener("pointercancel", () => {backdropPressed = false;});
dialog.addEventListener("keydown", event => {
  if (event.key !== "Tab" || !dialog.open) return;
  const focusable = [...dialog.querySelectorAll('button:not(:disabled),a[href],input:not(:disabled),textarea:not(:disabled),select:not(:disabled),summary,[tabindex]:not([tabindex="-1"])')]
    .filter(node => node.getClientRects().length && !node.closest("[hidden]") && getComputedStyle(node).visibility !== "hidden");
  if (!focusable.length) {event.preventDefault();$("chat-title").focus();return;}
  const first = focusable[0], last = focusable.at(-1), focused = document.activeElement;
  if (event.shiftKey && (focused === first || !focusable.includes(focused))) {event.preventDefault();last.focus();}
  else if (!event.shiftKey && (focused === last || !dialog.contains(focused))) {event.preventDefault();first.focus();}
});
reducedMotion.addEventListener("change", () => {if (reducedMotion.matches) cancelModalMotion();});
window.visualViewport?.addEventListener("resize", updateViewport);
window.visualViewport?.addEventListener("scroll", updateViewport);
window.addEventListener("resize", updateViewport);
$("chat-feed").addEventListener("scroll", () => {
  if (!dialog.open) return;
  const feed = $("chat-feed");
  feedScroll = feed.scrollTop;
  followFeed = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
}, {passive: true});
$("safety-toggle").addEventListener("click", () => {
  safetyExpanded = !safetyExpanded;
  setSafetyVisibility();
  if (safetyExpanded) {$("hazard").focus({preventScroll: true});$("hazard-form").scrollIntoView({block: "nearest"});}
});
$("start-diagnostics").addEventListener("click", () => {
  diagnosticActive = !diagnosticActive;
  renderState();
  if (diagnosticActive) $("guided-check").scrollIntoView({block: "nearest"});
});
$("chat-options").addEventListener("toggle", () => {if ($("chat-options").open) renderState();});
$("message-form").addEventListener("submit", event => {event.preventDefault();sendMessage();});
$("message").addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault();
    sendMessage();
  }
});
$("message").addEventListener("input", () => {sizeComposer();syncControls();});
$("stop-response").addEventListener("click", () => stopResponse());
$("retry-message").addEventListener("click", async () => {
  if (!state) {await ensureSession();return;}
  if (uncertain) await action("read");
  if (previousAttempt) sendMessage(previousAttempt);
});
$("answer-form").addEventListener("submit", event => {
  event.preventDefault();
  if (state?.question && diagnosticActive) action("answer", state.question.id, $("answer").value);
});
$("unknown").addEventListener("click", () => {if (state?.question && diagnosticActive) action("answer", state.question.id, "unknown");});
$("hazard-form").addEventListener("submit", event => {event.preventDefault();action("hazard", $("hazard").value, "present");});
$("refresh").addEventListener("click", () => action("read"));
$("resume").addEventListener("click", () => action("resume"));
$("reset").addEventListener("click", newConversation);
$("recover-session").addEventListener("click", () => recoverSession());
$("acknowledge-history-loss").addEventListener("click", () => recoverSession(true));
$("retry-conversation").addEventListener("click", () => {
  if (transitionAttempt) replaceConversation({
    recover: transitionAttempt.intent !== "new_chat",
    historyLost: transitionAttempt.intent === "history_loss"
  });
});
syncControls();
boot();
