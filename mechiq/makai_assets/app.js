"use strict";
const $=id=>document.getElementById(id);
const el=(tag,text,cls)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;return node;};
const link=(text,href,cls)=>{const a=el("a",text,cls);a.href=href;a.dataset.route="";return a;};
const button=(text,fn,cls="outline")=>{const b=el("button",text,cls);b.type="button";b.addEventListener("click",fn);return b;};
const add=(node,...children)=>{node.append(...children);return node;};
const main=$("main");
let data,productMap,categoryMap,photoMap,heroSlide=0,lastPage="/",ready=false;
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
  image.addEventListener("error",()=>{image.hidden=true;missing.hidden=false;});
  image.src="/photos/"+id+".jpg";
  const credit=el("figcaption",undefined,"photo-credit");credit.append(document.createTextNode(item.author+" · "+item.license+" · "),link("Credits","/credits"));
  return add(f,add(frame,image,missing),credit);
}
function photoStatus(){const p=el("p","Real photographs are illustrative examples, not verified products for sale. Image credits and license links are available on each page.","fine");return p;}
function chatButton(text="Ask Mech AI",cls="primary"){return button(text,()=>openChat(),cls);}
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
function syncProductButtons(){document.querySelectorAll("[data-toggle]").forEach(b=>{const compare=b.dataset.toggle==="compare",set=compare?comparisons:favorites,on=set.has(b.dataset.product),p=productMap.get(b.dataset.product);b.textContent=compare?(on?"Added":"Compare"):(on?"♥ Saved":"♡ Save");b.classList.toggle("pressed",on);b.setAttribute("aria-pressed",String(on));b.setAttribute("aria-label",(compare?"Compare ":"Favorite ")+p.name);});}
function card(p){
  const c=categoryMap.get(p.category),node=el("article",undefined,"part");
  const title=el("h3");title.append(link(p.name,"/parts/"+p.id,"part-link"));
  return add(node,photo(p.photo),el("span",c.name,"tag"),title,el("p","Fitment not verified","fine"),rowActions(productButton(p),productButton(p,true)),link("Explore component →","/parts/"+p.id,"link-more"));
}
function componentGrid(items){const grid=el("div",undefined,"catalog-grid");grid.append(...items.map(card));return grid;}
function empty(message){return add(el("div",undefined,"empty"),el("p",message),link("Browse all components","/parts","primary"));}
const slides=[
{photo:"hero",kicker:"THE FUTURE OF AUTOMOTIVE DISCOVERY",first:"BEYOND THE ",accent:"MACHINE.",description:"Explore real automotive components. Understand your vehicle. Discover a smarter approach to automotive intelligence.",primary:"Explore parts",href:"/parts"},
{photo:"performance",kicker:"MAKAI PERFORMANCE",first:"PRECISION BEFORE ",accent:"POWER.",description:"Get to know the systems behind performance, from engine operation to wheels and braking.",primary:"Discover performance",href:"/performance"}
];
function hero(){const s=slides[heroSlide],title=el("h1",s.first);title.append(el("span",s.accent));const copy=add(el("div",undefined,"hero-copy"),el("p",s.kicker,"eyebrow"),title,el("p",s.description),rowActions(link(s.primary,s.href,"primary"),chatButton("Ask Mech AI","outline")),el("p","Educational catalog • No commercial inventory","fine"));return add(el("section",undefined,"hero"),copy,photo(s.photo,"hero-photo",true));}
function home(){
  const block=el("div"),banner=hero();banner.id="hero-banner";block.append(banner);
  const dots=el("div",undefined,"dots");slides.forEach((s,i)=>{const b=button("0"+(i+1),()=>{heroSlide=i;const newHero=hero();newHero.id="hero-banner";$("hero-banner").replaceWith(newHero);dots.querySelectorAll("button").forEach((x,j)=>x.setAttribute("aria-pressed",String(i===j)));});b.setAttribute("aria-label","Show "+s.kicker);b.setAttribute("aria-pressed",String(i===heroSlide));dots.append(b);});
  block.append(add(el("div",undefined,"hero-controls"),el("span","Explore the world of MAKAI","fine"),dots));
  const trust=el("div",undefined,"trust-strip");for(const [a,b] of [["Vehicle-first discovery","Start with your own vehicle context."],["Real component photography","Licensed illustrative examples."],["Evidence-aware diagnostics","Actual structured MechIQ interviews."]])trust.append(add(el("div",undefined,"trust-item"),el("strong",a),el("span",b)));block.append(trust);
  block.append(railSection("Shop by category","Find the system you want to understand.",data.categories.map(catCard),link("All parts →","/parts","link-more")));
  block.append(railSection("Discover performance","Explore the engineering behind motion.",["engine","turbo","wheel","brake-disc","shock","exhaust"].map(id=>card(productMap.get(id))),link("Explore →","/performance","link-more")));
  block.append(section("Your garage, your intelligence","",add(el("div",undefined,"callout"),add(el("div"),el("p","MECH AI / VEHICLE INTELLIGENCE","eyebrow"),el("h2","Understand what your car is telling you."),el("p","Choose your vehicle, answer relevant questions and see reported evidence, without assuming a fault.","muted"),rowActions(link("My Garage","/garage","primary"),chatButton("Talk to Mech AI","outline"))),photo("workshop"))));
  if(recent.length)block.append(railSection("Recently viewed","Continue exploring.",recent.map(id=>card(productMap.get(id)))));
  block.append(photoStatus());return block;
}
function filterPanel(category){const panel=el("aside",undefined,"filter-panel");panel.append(el("h3","Explore systems"));const d=el("details");d.open=innerWidth>760;d.append(el("summary","Categories"));const list=el("div",undefined,"filter-links");const all=link("All components","/parts");if(!category)all.setAttribute("aria-current","page");list.append(all);for(const c of data.categories){const a=link(c.name,"/parts/category/"+c.id);if(category===c.id)a.setAttribute("aria-current","page");list.append(a);}panel.append(add(d,list));return panel;}
function catalogPage(category,searchMode=false,favoriteMode=false){
  const c=category?categoryMap.get(category):null,title=favoriteMode?"Your favorites":searchMode?"Search results":c?c.name:"Explore automotive parts";
  const sectionNode=el("div");sectionNode.append(breadcrumb([["Parts",category||searchMode||favoriteMode?"/parts":null],...(c?[[c.name,null]]:searchMode?[["Search",null]]:favoriteMode?[["Favorites",null]]:[])]),heading("MAKAI / COMPONENT EXPLORER",title,"Browse real component examples. Verified supplier inventory and fitment are not available."));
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
  const copy=add(el("div",undefined,"detail-copy"),el("p",c.name.toUpperCase(),"eyebrow"),el("h1",p.name),el("p",p.description,"muted"),el("span","Educational component example","tag"),rowActions(productButton(p),productButton(p,true)),add(el("div",undefined,"info-box"),el("h3","Vehicle compatibility"),el("p",p.fitment),el("p","No fitment is verified. Confirm with the manufacturer or a qualified technician.","fine")),rowActions(link("Select vehicle","/garage","primary"),chatButton("Ask Mech AI","outline")),el("p","Mech AI opens a structured diagnostic investigation; it does not interpret the product image or confirm that this part has failed.","fine"));
  root.append(add(el("div",undefined,"detail-grid"),photo(p.photo,"",true),copy));
  const related=data.products.filter(x=>x.id!==p.id&&x.category===p.category);if(related.length)root.append(railSection("Related components","Explore this automotive system.",related.map(card)));
  root.append(photoStatus());return root;
}
function performance(){const title=el("h1","PRECISION BEFORE ");title.append(el("span","POWER."));const root=el("div");root.append(breadcrumb([["Performance",null]]),add(el("div",undefined,"hero performance-hero"),add(el("div",undefined,"hero-copy"),el("p","MAKAI / PERFORMANCE","eyebrow"),title,el("p","Explore the engineering behind motion, control and braking. Verified fitment and professional inspection come first."),rowActions(link("Engine components","/parts/category/engines","primary"),link("Braking systems","/parts/category/brakes","outline"))),photo("performance","hero-photo",true)),railSection("Performance essentials","Discover components, not unverified upgrades.",["engine","turbo","exhaust","wheel","tire","brake-disc","shock"].map(id=>card(productMap.get(id)))),photoStatus());return root;}
function garage(){const root=el("div");root.append(breadcrumb([["My Garage",null]]),heading("MAKAI / MY GARAGE","Your vehicle, your journey.","Prepare your vehicle's reported details. They are offered during the diagnostic interview after safety screening."));
  const form=el("form",undefined,"garage-form");form.id="garage-form";for(const [name,title,placeholder] of [["make","Manufacturer","e.g. Hyundai"],["model","Model","e.g. Sonata"],["model_year","Model year","1996"]]){const input=el("input");input.name=name;input.maxLength=name==="model_year"?4:100;input.placeholder=placeholder;input.value=vehicleDraft[name]||"";if(name==="model_year"){input.inputMode="numeric";input.pattern="[0-9]{4}";}form.append(add(el("label",title),input));}
  const submit=el("button","Use vehicle in Mech AI","primary");submit.type="submit";const note=el("p","The vehicle draft stays in this tab. No verified identity or account synchronization.","fine wide");note.id="garage-status";note.setAttribute("role","status");form.append(submit,note,button("Clear vehicle",()=>{vehicleDraft={};form.reset();form.querySelectorAll("input").forEach(i=>i.value="");vehicleLabel();note.textContent="Vehicle draft cleared.";},"outline"));
  form.addEventListener("submit",event=>{event.preventDefault();vehicleDraft=Object.fromEntries(new FormData(form));vehicleLabel();note.textContent="Vehicle prepared. Confirm its details during the interview.";if(state?.question&&!state.question.options.length&&vehicleDraft[state.question.id])$("answer").value=vehicleDraft[state.question.id];openChat();});
  const intro=add(el("div",undefined,"info-box"),photo("workshop"),el("h3","Vehicle workspace"),el("p","Maintenance history, multiple vehicles and durable diagnostic records are planned. This release stores only the current tab's vehicle draft."));root.append(add(el("div",undefined,"garage-layout"),form,intro));return root;
}
function vehicleLabel(){$("vehicle-label").textContent=[vehicleDraft.make,vehicleDraft.model,vehicleDraft.model_year].filter(Boolean).join(" ")||"Select vehicle ›";}
function compare(){const root=el("div");root.append(breadcrumb([["Compare",null]]),heading("MAKAI / COMPARISON","Compare components","Compare up to four component types. No numerical specifications or fitment claims are invented."));
  const list=[...comparisons].map(id=>productMap.get(id));if(!list.length){root.append(empty("No components selected for comparison."));return root;}
  const table=el("table",undefined,"compare-table"),thead=el("thead"),first=el("tr");first.append(el("th","Component"));for(const p of list)first.append(add(el("th"),photo(p.photo),link(p.name,"/parts/"+p.id,"link-more"),productButton(p,true)));thead.append(first);table.append(thead);
  const tbody=el("tbody");for(const [label,get] of [["System",p=>categoryMap.get(p.category).name],["Function",p=>p.description],["Fitment factors",p=>p.fitment],["Compatibility",()=>"Not verified"],["Commercial data",()=>"Not available"]]){const tr=el("tr");tr.append(el("th",label));for(const p of list)tr.append(el("td",get(p)));tbody.append(tr);}table.append(tbody);root.append(add(el("div",undefined,"compare-wrap"),table));return root;
}
function about(){return add(el("div"),breadcrumb([["About MAKAI",null]]),heading("ENGINEERED WITH INTELLIGENCE","Beyond the machine.","MAKAI combines automotive discovery and structured diagnostics in an educational research prototype."),add(el("div",undefined,"callout"),add(el("div"),el("h2","Mech AI, built on MechIQ."),el("p","The real Python engine asks adaptive questions, screens reported hazards and displays evidence. This release is rule-based, not a language model. It cannot certify roadworthiness, confirm component failure, verify fitment or sell parts.","muted"),rowActions(link("Read image credits","/credits","outline"),link("Open diagnostics","/diagnostics","primary"))),photo("workshop")));}
function credits(){const root=el("div");root.append(breadcrumb([["Photo credits",null]]),heading("MAKAI / IMAGE PROVENANCE","Photography & licenses","Photographs are sourced from Wikimedia Commons and installed locally on request. Images may be resized by Wikimedia and cropped in the interface; no endorsement is implied."));const list=el("div",undefined,"credit-list");for(const p of data.photos){const src=el("a","Original photograph");src.href=p.source;src.target="_blank";src.rel="noopener noreferrer";const lic=el("a",p.license);lic.href=p.license_url;lic.target="_blank";lic.rel="noopener noreferrer";list.append(add(el("div",undefined,"credit-item"),el("strong",p.file),el("p",p.author,"fine"),add(el("div",undefined,"actions"),src,lic)));}root.append(list);return root;}
function diagnosticPage(){return add(el("div"),breadcrumb([["Diagnostics",null]]),heading("MAKAI / MECH AI","Intelligent investigation","A real structured interview, active reported evidence and bounded inspection guidance."),el("div",undefined,"diagnostic-slot"));}
function navigate(href){if(!ready)return;const target=new URL(href,location.origin);if(target.origin!==location.origin)return;if(target.pathname+target.search===location.pathname+location.search)return;window.history.pushState({},"",target.pathname+target.search);renderRoute(true);}
function renderRoute(focus=true){
  const path=location.pathname;
  if(dialog.open)dialog.close();
  $("chat-home").append(dialog);dialog.classList.remove("full");
  document.body.classList.toggle("diagnostics-page",path==="/diagnostics");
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
  else if(path==="/diagnostics"){view=diagnosticPage();title="Mech AI diagnostics";}
  else if(path.startsWith("/parts/category/")&&categoryMap.has(path.slice(16))){const id=path.slice(16);view=catalogPage(id);title=categoryMap.get(id).name;}
  else if(path.startsWith("/parts/")&&productMap.has(path.slice(7))){const p=productMap.get(path.slice(7));view=detailPage(p);title=p.name;}
  else{view=add(el("div"),heading("404 / MAKAI","Page not found","This page is not available."),link("Return home","/","primary"));title="Page not found";}
  main.replaceChildren(view);document.title="MAKAI | "+title;
  document.querySelectorAll("#primary-nav a").forEach(a=>{const href=a.getAttribute("href"),current=href===path||(href==="/parts"&&path.startsWith("/parts/"));if(current)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");});
  $("global-query").value=path==="/search"?(new URLSearchParams(location.search).get("q")||"").slice(0,100):"";
  $("primary-nav").classList.remove("open");$("mobile-menu").setAttribute("aria-expanded","false");
  if(path==="/diagnostics"){dialog.classList.add("full");view.querySelector(".diagnostic-slot").append(dialog);$("expand").textContent="Compact";$("expand").setAttribute("aria-pressed","true");$("close-chat").textContent="Back";dialog.show();openChat();}
  else{$("expand").textContent="Expand";$("expand").setAttribute("aria-pressed","false");$("close-chat").textContent="Minimize";lastPage=path+location.search;}
  syncProductButtons();counters();vehicleLabel();
  if(focus){window.scrollTo(0,0);main.focus({preventScroll:true});}
}
document.addEventListener("click",e=>{const a=e.target.closest("a[data-route]");if(!a||e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;if(!ready)return;e.preventDefault();navigate(a.getAttribute("href"));});
window.addEventListener("popstate",()=>{if(ready)renderRoute(true);});
$("global-search").addEventListener("submit",e=>{e.preventDefault();navigate("/search?q="+encodeURIComponent($("global-query").value.trim()));});
$("mobile-menu").addEventListener("click",()=>{const open=$("primary-nav").classList.toggle("open");$("mobile-menu").setAttribute("aria-expanded",String(open));});
async function boot(){try{const response=await fetch("/catalog.json",{cache:"no-store"});if(!response.ok)throw Error("Catalog unavailable");data=await response.json();productMap=new Map(data.products.map(p=>[p.id,p]));categoryMap=new Map(data.categories.map(c=>[c.id,c]));photoMap=new Map(data.photos.map(p=>[p.id,p]));restoreSet("makai.favorites.v1",favorites,data.products.length);restoreSet("makai.compare.v1",comparisons,4);ready=true;renderRoute(false);}catch(error){main.replaceChildren(heading("MAKAI","Unable to load the catalog","Reload the page or restart the local server."));}}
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
$("close-chat").addEventListener("click",()=>{if(location.pathname==="/diagnostics")navigate(lastPage);else dialog.close();});
dialog.addEventListener("close",()=>{if(!dialog.open&&opener?.isConnected&&location.pathname!=="/diagnostics")opener.focus();});
$("expand").addEventListener("click",()=>{
  if(location.pathname==="/diagnostics"){navigate(lastPage);openChat();}else navigate("/diagnostics");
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
syncControls();
boot();
