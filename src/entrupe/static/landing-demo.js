/* Landing demonstrations use the real, static Studio and portfolio templates.
   The frames have no scripts, forms, navigation or live account/AI requests.
   Only fictional fixtures and scroll-derived UI state are inserted. */
const clamp = (n, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, n));
const ramp = (n, from, to) => clamp((n - from) / (to - from));
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const shortViewport = matchMedia("(max-height: 490px)");
const scenes = new Map();
const fictional = {
    name: "Alex Morgan",
    headline: "Principal AI Engineer",
    source: "Alex Morgan — Principal AI Engineer\nJuniper Loop Labs\nLed six engineers developing an AI support assistant. Cut median case review time from 18 to 11 minutes in a 12-week pilot across 4,800 cases.",
    knowledge: "### Principal AI Engineer — Juniper Loop Labs\n- Led six engineers developing an AI support assistant.\n- Cut median case review time from 18 to 11 minutes in a 12-week pilot across 4,800 cases.",
    question: "Has Alex led a team building AI agents?",
    answer: "Yes. Alex led six engineers building a support assistant that checks orders and drafts replies for human review.",
    evidence: "Cut median case review time from 18 to 11 minutes in a 12-week pilot across 4,800 cases.",
    posting: "Director of AI — Lead applied AI research and engineering teams. Define strategy, guide delivery of reliable AI systems, and mentor engineers. Create a tailored résumé for this role.",
    resume: {
        name: "Alex Morgan",
        target: "Director of AI",
        profile: "AI engineering leader with experience guiding a team of six engineers in developing human-reviewed AI systems. Combines technical leadership, evaluation, and delivery to translate applied research into practical products.",
        experience: [{title: "Principal AI Engineer — Juniper Loop Labs", bullets: ["Led six engineers developing an AI support assistant with human review.", "Cut median case review time from 18 to 11 minutes in a 12-week pilot across 4,800 cases."]}],
        skills: ["AI engineering leadership", "Agentic systems", "Evaluation", "Research delivery"],
        degrees: []
    }
};

// Preserve the existing landing routes, availability checks and signed-in state.
const createDialog = document.getElementById("create-dialog");
const createActions = document.querySelectorAll("[data-create]");
createActions.forEach(button => {
    button.onclick = async () => {
        try {
            const response = await fetch("/api/accounts/status");
            if (response.ok) location.assign("/studio?mode=signup");
            else createDialog.showModal();
        } catch { createDialog.showModal(); }
    };
});
fetch("/api/me", {cache: "no-store"}).then(response => {
    if (!response.ok) return;
    const account = document.getElementById("account-link");
    account.href = "/studio?mode=account";
    account.textContent = "Account";
    createActions.forEach(button => {
        button.textContent = button.closest("nav") ? "Studio" : "Open Studio";
        button.onclick = () => location.assign("/studio");
    });
}).catch(() => {});

const frameCSS = `
body[data-product-demo] { margin:0; overflow:hidden; background:#fff; }
body[data-product-demo] [hidden] { display:none!important; }
body[data-product-demo] header { padding:12px 20px; }
body[data-product-demo] .demo-cursor { position:fixed; z-index:100; width:17px; height:22px; pointer-events:none; top:0; left:0; opacity:0; transition:transform .22s ease,opacity .15s; filter:drop-shadow(0 1px 2px #17382b77); }
.demo-cursor::before { content:""; display:block; width:100%; height:100%; background:#243b32; clip-path:polygon(0 0,100% 68%,58% 70%,72% 96%,53% 100%,40% 75%,6% 100%); }
.demo-cursor.click::after { content:""; position:absolute; inset:-8px; border:2px solid #0d9488; border-radius:50%; animation:demo-click .55s ease-out infinite; }
@keyframes demo-click { from { opacity:.8; transform:scale(.5); } to { opacity:0; transform:scale(1.12); } }
body[data-product-demo] #preferences { position:static; width:100%; height:auto; max-height:none; border-radius:0; box-shadow:none; margin:0; }
body[data-product-demo] #settings-panel { min-height:500px; }
body[data-product-demo] #preferences .side { position:static; }
body[data-product-demo] #preferences .content { padding:24px; }
body[data-product-demo] #preferences .source-card { padding:10px; gap:8px; }
body[data-product-demo] #preferences .source-card-info p { font-size:11px; }
body[data-product-demo] #preferences .source-state { font-size:10px; }
body[data-product-demo] main.studio-demo { width:92%; margin:4px auto; padding:0; }
body[data-product-demo] main.studio-demo h1 { font-size:31px; margin:3px 0 8px; }
body[data-product-demo] main.studio-demo #state { margin-top:0; font-size:11px; }
body[data-product-demo] main.studio-demo #tabs { margin:7px 0 9px; }
body[data-product-demo] main.studio-demo #tabs button { padding:8px 12px; font-size:13px; }
body[data-product-demo] main.studio-demo #workspace h2 { font-size:19px; margin:9px 0 6px; }
body[data-product-demo] main.studio-demo #workspace p { margin:4px 0; font-size:12px; }
body[data-product-demo] main.studio-demo #workspace label { margin:8px 0 4px; font-size:12px; }
body[data-product-demo] main.studio-demo #workspace textarea,body[data-product-demo] main.studio-demo #workspace input { padding:7px 10px; font-size:13px; margin-top:4px; }
body[data-product-demo] main.studio-demo .source-manager { margin:8px 0 10px; gap:5px; }
body[data-product-demo] main.studio-demo .source-card { padding:5px 8px; }
body[data-product-demo] main.studio-demo .source-card-info p { font-size:10px; }
body[data-product-demo] main.studio-demo .source-card-info strong { font-size:12px; }
body[data-product-demo] main.studio-demo .source-icon { width:26px; height:26px; }
body[data-product-demo] main.studio-demo .source-menu-toggle { padding:6px 10px; }
body[data-product-demo] main.studio-demo #private-actions { margin-top:8px; padding-top:8px; }
body[data-product-demo] main.studio-demo button { font-size:12px; padding:7px 10px; }
body[data-product-demo] #preview.demo-resume { display:block; position:static; margin:0; width:100%; max-width:none; height:100%; max-height:none; overflow:hidden; border-radius:0; background:#f5f7f7; }
body[data-product-demo] #preview.demo-resume #sheet { width:410px; height:auto; min-height:400px; padding:16px 22px; margin:8px auto 0; font-size:9px; line-height:1.38; border:1px solid #dce5df; box-shadow:0 8px 24px #183f301a; }
body[data-product-demo] #preview.demo-resume .actions { padding:8px 18px; }
body[data-product-demo] #preview.demo-resume .actions button { font-size:12px; }
body[data-product-demo] #preview.demo-resume #review { text-align:center; font-size:11px; margin:3px 0; }
body[data-product-demo].portfolio-demo { display:flex; flex-direction:column; height:100vh; background:#fafaf8; }
body[data-product-demo].portfolio-demo main { flex:1; min-height:0; padding:12px 32px; overflow:hidden; }
body[data-product-demo].portfolio-demo header { padding:12px 24px; }
body[data-product-demo].portfolio-demo #welcome { margin:13px auto 0; max-width:620px; }
body[data-product-demo].portfolio-demo .avatar { width:52px; height:52px; margin:0 auto 11px; font-size:20px; }
body[data-product-demo].portfolio-demo #welcome h1 { font-size:31px; }
body[data-product-demo].portfolio-demo .title { margin:6px 0; font-size:15px; }
body[data-product-demo].portfolio-demo .description { font-size:13px; margin:7px auto 12px; }
body[data-product-demo].portfolio-demo .suggestions { gap:7px; }
body[data-product-demo].portfolio-demo .suggestion { padding:9px 12px; font-size:12px; }
body[data-product-demo].portfolio-demo .message { font-size:14px; margin-bottom:14px; line-height:1.6; }
body[data-product-demo].portfolio-demo .assistant blockquote { margin:12px 0; padding:9px 13px; }
body[data-product-demo].portfolio-demo footer { padding:8px 24px 13px; }
body[data-product-demo].portfolio-demo #message { font-size:13px; }
body[data-product-demo].portfolio-demo .portfolio-credit,body[data-product-demo].portfolio-demo .disclaimer { font-size:11px; }
`;

async function staticTemplate(path) {
    const response = await fetch("/static/" + path, {credentials:"omit"});
    if (!response.ok) throw new Error("Template unavailable");
    return new DOMParser().parseFromString(await response.text(), "text/html");
}
function clone(template, selector) {
    const node = template.querySelector(selector)?.cloneNode(true);
    if (!node) throw new Error("Demo component not found: " + selector);
    node.hidden = false;
    node.querySelectorAll("script,iframe,object,embed").forEach(el => el.remove());
    // No real links or form submissions: this is an isolated product illustration.
    [node, ...node.querySelectorAll("*")].forEach(el => {
        for (const attr of [...el.attributes]) {
            if (attr.name.startsWith("on") || ["href","action","formaction","src","target"].includes(attr.name)) el.removeAttribute(attr.name);
        }
    });
    return node;
}
function attachSourceManager(root, studio) {
    root.querySelectorAll("[data-source-manager]").forEach(host => {
        host.append(studio.querySelector("#source-manager-template").content.cloneNode(true));
    });
}
function editorDemo(studio, kind) {
    const editor = clone(studio, "#editor");
    editor.querySelector("#state").textContent = "Private draft";
    editor.querySelector("#workspace").hidden = false;
    editor.querySelector("#profile").remove();
    const keep = kind === "knowledge" ? ["source","notes","private-actions"] : ["career"];
    [...editor.querySelector("#workspace").children].forEach(node => {
        if (!keep.includes(node.id)) node.remove();
    });
    editor.querySelectorAll("#tabs button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.view === (kind === "knowledge" ? "source" : "career"))));
    if (kind === "knowledge") {
        attachSourceManager(editor, studio);
        editor.querySelector("#source").hidden = false;
        editor.querySelector("#raw").rows = 3;
        editor.querySelector("#knowledge").rows = 9;
    } else {
        editor.querySelector("#career").hidden = false;
        editor.querySelector("#draft-name").value = fictional.name;
        // The input values are populated from the fixture after the frame loads.
        editor.querySelector("#task-input").rows = 4;
    }
    const main = document.createElement("main");
    main.className = "studio-demo";
    main.append(editor);
    return main;
}
function sourceMarkup(studio) {
    const settings = clone(studio, "#settings-panel");
    settings.querySelectorAll("dialog").forEach(el => el.remove());
    const content = settings.querySelector(".content");
    [...content.children].forEach(el => { if (el.id !== "Sources") el.remove(); });
    content.querySelector("#Sources").hidden = false;
    settings.querySelectorAll("[data-pane]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.pane === "Sources")));
    attachSourceManager(settings, studio);
    const wrapper = document.createElement("div");
    wrapper.id = "preferences";
    wrapper.append(settings);
    return [wrapper, editorDemo(studio, "knowledge")];
}
function portfolioMarkup(template) {
    return ["header","main","footer"].map(selector => clone(template, selector));
}
function cleanHead(template) {
    return [...template.head.querySelectorAll('link[rel="stylesheet"],style')].map(node => node.outerHTML).join("");
}
function makeFrame(host, template, nodes, bodyClass, width, height) {
    return new Promise((resolve, reject) => {
        const frame = document.createElement("iframe");
        frame.setAttribute("sandbox", "allow-same-origin");
        frame.setAttribute("tabindex", "-1");
        frame.setAttribute("aria-hidden", "true");
        frame.title = host.getAttribute("aria-label");
        frame.width = width;
        frame.height = height;
        const resize = () => {
            if (!host.clientWidth) return;
            const scale = host.clientWidth / width;
            frame.style.transform = "scale(" + scale + ")";
            host.style.height = Math.ceil(height * scale) + "px";
        };
        frame.addEventListener("load", () => {
            const doc = frame.contentDocument;
            if (!doc?.body?.hasAttribute("data-product-demo")) return;
            const cursor = doc.createElement("div");
            cursor.className = "demo-cursor";
            doc.body.append(cursor);
            resize();
            new ResizeObserver(resize).observe(host);
            host.querySelector(".frame-fallback")?.remove();
            resolve({doc,cursor});
        });
        frame.addEventListener("error", () => reject(new Error("Demo frame unavailable")), {once:true});
        frame.srcdoc = '<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1">' + cleanHead(template) + '<style>' + frameCSS + '</style></head><body data-product-demo class="' + bodyClass + '">' + nodes.map(node => node.outerHTML).join("") + '</body></html>';
        host.append(frame);
        resize();
    });
}
function find(frame, selector) { return frame.doc.querySelector(selector); }
function setText(node, text) { if (node && node.textContent !== text) node.textContent = text; }
function setShown(node, shown) { if (node) node.hidden = !shown; }
function pointer(frame, target, click = false) {
    if (!target || reduced.matches || shortViewport.matches) { frame.cursor.style.opacity = 0; frame.cursor.classList.remove("click"); return; }
    const box = target.getBoundingClientRect();
    frame.cursor.style.transform = "translate(" + Math.max(0,box.right - 14) + "px," + Math.max(0,box.bottom - 10) + "px)";
    frame.cursor.style.opacity = 1;
    frame.cursor.classList.toggle("click", click);
}
function updateMeter(scene,p,label) {
    scene.querySelector(".scene-meter span").style.transform = "scaleX(" + p + ")";
    setText(scene.querySelector(".scene-status"),label);
}
function setSourceStatus(frame, key, text, added) {
    frame.doc.querySelectorAll('[data-source-status="' + key + '"]').forEach(node => {
        setText(node,text); node.dataset.added = String(added);
    });
}
function updateKnowledge(frame, p, scene) {
    const settings = find(frame,"#preferences"), editor = find(frame, ".studio-demo");
    const showEditor = p >= .42;
    setShown(settings,!showEditor); setShown(editor,showEditor);
    const menu = settings.querySelector(".source-menu");
    menu.open = p >= .13 && p < .42;
    setSourceStatus(frame,"document",showEditor ? "Résumé.pdf" : "Not added",showEditor);
    setSourceStatus(frame,"text",p >= .48 ? "Ready to review" : "Not added",p >= .48);
    setSourceStatus(frame,"links","Not added",false);
    const built = p >= .81;
    setShown(find(frame,"#source"),showEditor && !built);
    setShown(find(frame,"#notes"),showEditor && built);
    find(frame,"#tabs").querySelectorAll("button").forEach(button => button.setAttribute("aria-pressed",String(button.dataset.view === (built ? "notes" : "source"))));
    find(frame,"#raw").value = p >= .48 ? fictional.source : "";
    setText(find(frame,"#filename"),showEditor ? "Résumé.pdf" : "");
    find(frame,"#knowledge").value = built ? fictional.knowledge : "";
    setText(find(frame,"#build"),p >= .72 && !built ? "Building draft…" : "Build draft");
    setText(find(frame,"#saved"),built ? "Saved privately" : "");
    let label = "Open Settings → Sources", target = settings.querySelector(".source-menu-toggle"), click = false;
    if (p >= .09 && p < .17) { label = "Open Add source"; click = true; }
    else if (p >= .17 && p < .42) { label = "Choose a document to upload"; target = settings.querySelector('[data-source-action="upload"]'); click = p > .28; }
    else if (p >= .42 && p < .70) { label = "Review extracted experience"; target = find(frame,"#raw"); }
    else if (p >= .70 && !built) { label = "Build a private Knowledge draft"; target = find(frame,"#build"); click = true; }
    else if (built) { label = "Review your Knowledge"; target = null; }
    pointer(frame,target,click); updateMeter(scene,p,label);
}
function initializePortfolio(frame) {
    const doc = frame.doc;
    setText(find(frame,".brand"),"Alex Morgan · Demo");
    setText(find(frame,"#welcome h1"),fictional.name);
    setText(find(frame,"#welcome .avatar"),"AM");
    setText(find(frame,"#welcome .title"),fictional.headline);
    setText(find(frame,"#welcome .description"),"Alex is fictional. Ask about the support assistant, team leadership or a job description to try Entrupe.");
    const suggestions = find(frame,".suggestions");
    for (const prompt of [fictional.question,"What did the support assistant improve?","How did Alex evaluate search quality?","Tailor a résumé for a senior AI role"]) {
        const button = doc.createElement("button"); button.className = "suggestion"; button.textContent = prompt; suggestions.append(button);
    }
    const messages = find(frame,"#messages");
    for (const role of ["user","loading","assistant"]) {
        const node = doc.createElement("div"); node.className = "message " + role; messages.append(node);
    }
    const assistant = find(frame,".message.assistant");
    const text = doc.createElement("p"); text.className = "answer-text"; assistant.append(text);
    const evidence = doc.createElement("blockquote");
    for (const [tag,cls,val] of [["div","evidence-label","Supporting evidence"],["p","",fictional.evidence],["p","citation","Juniper Loop Labs · Fictional example"]]) {
        const el = doc.createElement(tag); el.className = cls; el.textContent = val; evidence.append(el);
    }
    assistant.append(evidence);
    setText(find(frame,".message.user"),fictional.question);
    setText(find(frame,".message.loading"),"Reviewing experience and supporting evidence...");
    setShown(find(frame,"#messages"),false);
    find(frame,"#message").placeholder = "Ask about Alex or paste a job description…";
}
function updatePortfolio(frame,p,scene) {
    const sent = p >= .38;
    setShown(find(frame,"#welcome"),!sent);
    setShown(find(frame,"#messages"),sent);
    const input = find(frame,"#message");
    input.value = sent ? "" : fictional.question.slice(0,Math.floor(fictional.question.length*ramp(p,.08,.33)));
    setShown(find(frame,".message.loading"),sent && p < .53);
    const answer = find(frame,".message.assistant");
    setShown(answer,p >= .53);
    setText(find(frame,".answer-text"),fictional.answer.slice(0,Math.floor(fictional.answer.length*ramp(p,.53,.78))));
    setShown(find(frame,".message.assistant blockquote"),p >= .81);
    const label = p < .33 ? "Ask a question" : p < .38 ? "Submit the question" : p < .53 ? "Review experience" : p < .81 ? "Answer from knowledge" : "Show supporting evidence";
    pointer(frame,p < .33 ? input : p < .45 ? find(frame,"#send") : null,p >= .33 && p < .45);
    updateMeter(scene,p,label);
}
function updateResume(frame,p,scene) {
    const doc = frame.doc, editor = find(frame,".studio-demo"), preview = find(frame,"#preview");
    setShown(editor,p < .71);
    // A modal in the real app; a static, isolated result in the landing preview.
    setShown(preview,p >= .71);
    preview.classList.toggle("demo-resume",p >= .71);
    const input = find(frame,"#task-input");
    input.value = fictional.posting.slice(0,Math.floor(fictional.posting.length*ramp(p,.10,.45)));
    setText(find(frame,"#run-task"),p >= .53 && p < .71 ? "Working…" : "Create résumé");
    setText(find(frame,"#task-info"),p >= .53 && p < .71 ? "Working…" : "");
    const label = p < .10 ? "Open Career tools" : p < .47 ? "Paste a job description and request" : p < .71 ? "Generate using your Knowledge" : "Review the tailored résumé";
    pointer(frame,p < .47 ? input : p < .71 ? find(frame,"#run-task") : null,p >= .49 && p < .58);
    updateMeter(scene,p,label);
}
let scrollFrame = 0;
function updateScenes() {
    scrollFrame = 0;
    for (const [id,frame] of scenes) {
        const scene = document.getElementById(id), pin = scene.querySelector(".story-pin"), rect = scene.getBoundingClientRect();
        const top = parseFloat(getComputedStyle(pin).top) || 0;
        const distance = Math.max(1,rect.height - pin.offsetHeight);
        const p = reduced.matches || shortViewport.matches ? 1 : clamp((top - rect.top) / distance);
        ({knowledge:updateKnowledge,portfolio:updatePortfolio,resumes:updateResume})[id](frame,p,scene);
    }
}
function queueUpdate() { if (!scrollFrame) scrollFrame = requestAnimationFrame(updateScenes); }
async function setupDemos() {
    const [studio, portfolio] = await Promise.all([staticTemplate("studio.html"), staticTemplate("index.html")]);
    const hero = await makeFrame(document.querySelector('[data-frame="hero"]'),portfolio,portfolioMarkup(portfolio),"portfolio-demo",820,410);
    initializePortfolio(hero);
    const source = await makeFrame(document.querySelector('[data-frame="knowledge"]'),studio,sourceMarkup(studio),"studio-demo-frame",760,530);
    const chat = await makeFrame(document.querySelector('[data-frame="portfolio"]'),portfolio,portfolioMarkup(portfolio),"portfolio-demo",760,530);
    initializePortfolio(chat);
    const resume = clone(studio,"#preview");
    resume.removeAttribute("open");
    const career = await makeFrame(document.querySelector('[data-frame="resumes"]'),studio,[editorDemo(studio,"resumes"),resume],"studio-demo-frame",760,530);
    find(career,"#draft-name").value = fictional.name;
    installResumeStyle(career.doc);
    populateResumeSheet(find(career,"#sheet"),fictional.resume,{demo:true,headline:fictional.headline,published:true});
    setText(find(career,"#review"),"Review the draft for accuracy before sharing.");
    scenes.set("knowledge",source); scenes.set("portfolio",chat); scenes.set("resumes",career);
    document.documentElement.classList.add("scroll-ready");
    addEventListener("scroll",queueUpdate,{passive:true});
    addEventListener("resize",queueUpdate);
    reduced.addEventListener("change",queueUpdate);
    shortViewport.addEventListener("change",queueUpdate);
    updateScenes();
}
setupDemos().catch(error => {
    // The actual product remains reachable even if a demonstration cannot load.
    console.warn("Product walkthrough unavailable",error);
    document.documentElement.classList.remove("scroll-ready");
    document.querySelectorAll(".frame-host:not(:has(.frame-fallback))").forEach(host => {
        host.replaceChildren(); host.style.height = "";
        const note = document.createElement("div"); note.className = "frame-fallback";
        note.textContent = "Illustrative preview unavailable. Explore the live example above."; host.append(note);
    });
});

// Subtle, original teal pixel texture; no game assets.
const canvas = document.querySelector(".hero-art");
function drawArt() {
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (!width || !height) return;
    const cols = Math.ceil(width/2), rows = Math.ceil(height/2), tile = width<700 ? 10 : 13;
    canvas.width=cols; canvas.height=rows;
    const ctx=canvas.getContext("2d"), img=ctx.createImageData(cols,rows);
    const palette=[[255,255,255],[244,250,247],[227,242,235],[199,230,221],[158,209,195]];
    const dither=[[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]];
    for(let y=0;y<rows;y++) for(let x=0;x<cols;x++) {
        const ix=Math.floor(x/tile),iy=Math.floor(y/tile),u=(ix+.5)*tile/cols,v=(iy+.5)*tile/rows;
        const edge=Math.abs(u-.5)*2,noise=.12*Math.sin(ix*.64+iy*.56)+.09*Math.cos(ix*.18-iy*.75);
        let a=clamp((edge-(width<700?.88:.70))*2.2+noise+Math.max(0,.20-v)*.8);
        if(edge<(width<700?.9:.62))a=0;
        a*=clamp((1-v)*1.4);
        const z=a*4,lo=Math.floor(z),k=Math.min(4,lo+(z-lo>dither[y%4][x%4]/16?1:0)),i=(y*cols+x)*4;
        img.data.set([...palette[k],255],i);
    }
    ctx.putImageData(img,0,0);
}
new ResizeObserver(drawArt).observe(canvas);
drawArt();
