const preview = document.querySelector("#preview");
const sheet = document.querySelector("#sheet");
const printResume = document.querySelector("#print-resume");
function populateResumeSheet(sheet,data,currentProfile) {
    const document = sheet.ownerDocument;
    sheet.replaceChildren();
    sheet.style.lineHeight = "1.4";
    function line(tag, value) {
        const el = document.createElement(tag);
        el.textContent = value;
        sheet.append(el);
    }
    line("small", currentProfile.demo ? "Fictional demo · " + currentProfile.headline : currentProfile.headline);
    line("h1", data.name);
    line("div", data.target);
    if (currentProfile.published || currentProfile.managed_sources) {
        const path = currentProfile.demo ? "/demo" : currentProfile.handle ? "/p/" + currentProfile.handle : location.pathname;
        line("a", location.host + path);
        sheet.lastChild.href = location.origin + path;
    }
    const header = document.createElement("header");
    header.append(...sheet.children);
    sheet.append(header);
    function section(title, path) {
        line("h2", title);
        const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        icon.setAttribute("viewBox", "0 0 24 24");
        icon.innerHTML = `<path fill="none" stroke="currentColor" stroke-width="2" d="${path}"/>`;
        sheet.lastChild.prepend(icon);
    }
    section("Executive Profile", "M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M4 21v-2a8 6 0 0 1 16 0v2");
    line("p", data.profile);
    sheet.lastChild.className = "summary-panel";
    section("Professional Experience", "M3 7h18v14H3z M8 7V3h8v4 M3 12h18 M12 11v4");
    for (const job of data.experience) {
        line("h3", job.title);
        const list = document.createElement("ul");
        for (const bullet of job.bullets) {
            const item = document.createElement("li");
            item.textContent = bullet;
            list.append(item);
        }
        sheet.append(list);
    }
    if (data.skills.length) {
        section("Technical Expertise", "M8 6l-6 6 6 6 M16 6l6 6-6 6 M14 3l-4 18");
        const skills = document.createElement("section");
        skills.className = "skill-panel";
        for (const skill of data.skills) {
            const tag = document.createElement("span");
            tag.textContent = skill;
            skills.append(tag);
        }
        sheet.append(skills);
    }
    if (data.degrees.length) {
        section("Education", "M2 9l10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v9");
        for (const degree of data.degrees) line("p", degree);
    }
}

function previewResume(data,currentProfile) {
    preview.classList.remove("mobile-ready");
    populateResumeSheet(sheet,data,currentProfile);
    preview.showModal();
    // Preserve the first accomplishment for each position when fitting one page.
    const lists = [...sheet.querySelectorAll("ul")];
    function overflows() {
        const bottom = sheet.lastElementChild.getBoundingClientRect().bottom;
        return bottom > sheet.getBoundingClientRect().bottom - 42;
    }
    let size = 11;
    sheet.style.fontSize = "11pt";
    while (overflows() && size > 10) {
        size -= 0.25;
        sheet.style.fontSize = size + "pt";
    }
    while (overflows()) {
        const longest = lists.slice().sort((a, b) => b.children.length - a.children.length)[0];
        if (!longest || longest.children.length <= 1) break;
        longest.lastElementChild.remove();
    }
    while (overflows() && size > 9) {
        size -= 0.25;
        sheet.style.fontSize = size + "pt";
    }
    // Expand readable spacing only while the entire document still fits.
    for (let spacing = 1.45; spacing <= 1.71; spacing += 0.05) {
        sheet.style.lineHeight = spacing.toFixed(2);
        if (overflows()) {
            sheet.style.lineHeight = (spacing - 0.05).toFixed(2);
            break;
        }
    }
    printResume.disabled = overflows();
    document.querySelector("#review").textContent = printResume.disabled
        ? "Draft exceeds one page. Please regenerate."
        : "Review the draft for accuracy before sharing.";
    preview.classList.add("mobile-ready");
    preview.scrollTop = 0;
}

function installResumeStyle(targetDocument) {
const resumeStyle = targetDocument.createElement("style");
resumeStyle.textContent = `
#sheet { print-color-adjust: exact; -webkit-print-color-adjust: exact; color:#191d1c; }
#sheet header { display:grid; grid-template-columns: minmax(0,1fr) auto;
    align-items:center; justify-content:normal; column-gap:1em; line-height:1.2;
    border-top:4px solid #087f73; padding:1em 1.2em; background:#f4faf8; }
#sheet header small, #sheet header h1 { grid-column:1 / -1; }
#sheet header a { white-space:nowrap; }
#sheet header div { font-size:1.08em; }
#sheet h1 { font-family:Georgia,serif; letter-spacing:-.035em; }
#sheet small { font-size:.78em; }
#sheet h2 { display:flex; align-items:center; gap:.55em; margin:.8em 0 .35em; }
#sheet h2 svg { width:1em; height:1em; padding:.28em; box-sizing:content-box;
    background:#087f73; color:white; border-radius:5px; }
#sheet .summary-panel { padding:.7em 1em; background:#f4faf8; border-left:3px solid #087f73; }
#sheet .skill-panel { display:flex; flex-wrap:wrap; gap:.35em; }
#sheet .skill-panel span { padding:.15em .6em; background:#eef7f5; border:1px solid #cee5df;
    border-radius:5px; font-size:.9em; color:#17594f; }
#sheet li { margin:.15em 0; }
#sheet li::marker { color:#087f73; }
#sheet ul { margin:.25em 0; padding-left:1.3em; }
`;
targetDocument.head.append(resumeStyle);
}
if (sheet) installResumeStyle(document);

if (printResume) printResume.onclick = () => window.print();
if (preview) document.querySelector("#close-preview").onclick = () => preview.close();
