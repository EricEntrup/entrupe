const form = document.querySelector("#chat-form");
const input = document.querySelector("#message");
const messages = document.querySelector("#messages");
const welcome = document.querySelector("#welcome");
const sendButton = document.querySelector("#send");
const resetButton = document.querySelector("#reset");
const main = document.querySelector("main");

const preview = document.querySelector("#preview");
const sheet = document.querySelector("#sheet");
const printResume = document.querySelector("#print-resume");
function previewResume(data) {
    sheet.replaceChildren();
    sheet.style.lineHeight = "1.4";
    function line(tag, value) {
        const el = document.createElement(tag);
        el.textContent = value;
        sheet.append(el);
    }
    line("small", currentProfile.headline);
    line("h1", data.name);
    line("div", data.target);
    line("a", location.host + location.pathname);
    sheet.lastChild.href = location.origin + location.pathname;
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
    preview.scrollTop = 0;
}

const resumeStyle = document.createElement("style");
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
document.head.append(resumeStyle);

printResume.onclick = () => window.print();
document.querySelector("#close-preview").onclick = () => preview.close();

const handle = location.pathname.split("/").filter(Boolean).pop();
const profileUrl = "/api/p/" + encodeURIComponent(handle);
let currentProfile;
const previewMode = location.pathname === "/static/index.html" && window.parent !== window;
const chatUrl = profileUrl + "/chat";
let busy = false;


function scrollToBottom() {
    main.scrollTop = main.scrollHeight;
}


function addMessage(role, content) {
    const element = document.createElement("div");

    element.className = `message ${role}`;

    if (role === "assistant" && window.marked && window.DOMPurify) {
        element.innerHTML = DOMPurify.sanitize(
            marked.parse(content),
            {
                FORBID_TAGS: ["img", "iframe", "form", "style"],
                FORBID_ATTR: ["style"]
            }
        );

        // Markdown can merge a quote and its attribution into one paragraph.
        element.querySelectorAll("blockquote > p:last-child").forEach(p => {
            if (p.textContent.trim().startsWith("—")) return;
            const marker = Array.from(p.childNodes).find(node =>
                node.nodeType === Node.TEXT_NODE && /\n[ \t]*—[ \t]+/.test(node.textContent)
            );
            if (!marker) return;
            const citation = document.createElement("p");
            const range = document.createRange();
            range.setStart(marker, marker.textContent.search(/\n[ \t]*—[ \t]+/) + 1);
            range.setEnd(p, p.childNodes.length);
            citation.append(range.extractContents());
            if (p.lastChild?.nodeName === "BR") p.lastChild.remove();
            p.after(citation);
        });

        element.querySelectorAll("blockquote > p:last-child").forEach(paragraph => {
            if (paragraph.textContent.trim().startsWith("—")) {
                paragraph.classList.add("citation");
                const first = paragraph.firstChild;
                if (first?.nodeType === Node.TEXT_NODE) {
                    first.textContent = first.textContent.replace(/^\s*—\s*/, "");
                }
                const label = document.createElement("div");
                label.className = "evidence-label";
                label.textContent = "Supporting evidence";
                paragraph.parentElement.prepend(label);
            }
        });

        element.querySelectorAll("a").forEach(link => {
            link.target = "_blank";
            link.rel = "noopener noreferrer";
        });

    } else {
        element.textContent = content;
    }

    messages.appendChild(element);

    scrollToBottom();

    return element;
}


function setBusy(value) {
    busy = value;
    sendButton.disabled = value;
    resetButton.disabled = value;
}


async function sendMessage(message) {
    if (previewMode || !message.trim() || busy) return;

    setBusy(true);

    welcome.hidden = true;

    addMessage("user", message);

    input.value = "";
    input.style.height = "auto";

    const loading = addMessage(
        "loading",
        "Reviewing experience and supporting evidence..."
    );

    try {
        const response = await fetch(chatUrl, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ message })
        });

        if (!response.ok) {
            const error = await response.json().catch(() => null);
            if (typeof error?.detail === "string") {
                loading.remove();
                addMessage("assistant", error.detail);
                return;
            }
            throw new Error("Request failed");
        }

        const data = await response.json();

        loading.remove();

        if (data.resume) {
            const card = addMessage("resume-card", "");
            const open = document.createElement("button");
            open.className = "resume-open";
            open.textContent = "View résumé · " + data.resume.target;
            open.onclick = () => previewResume(data.resume);
            card.replaceChildren(open);
            previewResume(data.resume);
        } else {
            addMessage("assistant", data.response);
        }

    } catch (error) {
        loading.remove();

        addMessage(
            "error",
             "Unable to retrieve a response. Please try again."
        );

        console.error(error);

    } finally {
        setBusy(false);
        input.focus();
    }
}


form.addEventListener("submit", event => {
    event.preventDefault();
    sendMessage(input.value.trim());
});


input.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        form.requestSubmit();
    }
});


input.addEventListener("input", () => {
    input.style.height = "auto";
    input.style.height = `${input.scrollHeight}px`;
});


resetButton.addEventListener("click", async () => {
    if (busy) return;

    if (!previewMode) {
        const response = await fetch(profileUrl + "/reset", { method: "POST" });
        if (!response.ok) return;
    }

    sheet.replaceChildren();
    messages.replaceChildren();
    welcome.hidden = false;

    input.value = "";
    input.style.height = "auto";
    input.focus();
});
async function showSources(url) {
    const row = document.querySelector("#sources");
    try {
        const response = await fetch(url);
        if (!response.ok) return;
        const status = await response.json();
        row.querySelectorAll("[data-source]").forEach(icon => {
            if (status[icon.dataset.source]) icon.hidden = false;
        });
        row.hidden = !row.querySelector("[data-source]:not([hidden])");
    } catch {
        console.warn("Source check unavailable", url);
    }
}

function renderProfile(profile) {
    currentProfile = profile;
    const name = profile.name.trim() || "Your name";
    const first = name.split(/\s+/)[0];
    document.title = name + " — AI Portfolio";
    document.querySelector(".brand").textContent = name;
    document.querySelector("h1").textContent = name;
    document.querySelector(".avatar").textContent = name.split(/\s+/).slice(0, 2)
        .map(word => Array.from(word)[0]).join("").toUpperCase();
    document.querySelector(".title").textContent = profile.headline;
    input.maxLength = 20000;
    input.placeholder = "Ask about " + first + " or paste a job description and ask for a tailored résumé…";
    if (profile.managed_sources) {
        showSources("/api/sources");
        showSources("/api/github");
    } else {
        const links = document.querySelector("#sources");
        links.setAttribute("aria-label", "Portfolio bio and external links");
        const icons = links.cloneNode(true);
        const documentIcon = links.querySelector('[data-source="resume"] svg').cloneNode(true);
        links.replaceChildren();
        if (profile.bio?.trim()) {
            const resume = document.createElement("a");
            resume.href = "data:text/plain;charset=utf-8," + encodeURIComponent(profile.bio);
            resume.download = name.trim().replace(/\s+/g, "-") + "-profile.txt";
            resume.title = "Download profile (.txt)";
            resume.append(documentIcon, "Profile");
            links.append(resume);
        }
        for (const [field, label, prefix] of [
            ["github", "GitHub", "https://github.com/"],
            ["linkedin", "LinkedIn", "https://www.linkedin.com/in/"]
        ]) {
            const slug = (profile[field] || "").trim().replace(/\/$/, "")
                .replace("https://linkedin.com/in/", prefix).replace(prefix, "");
            if (!/^[a-zA-Z0-9][a-zA-Z0-9_-]*$/.test(slug)) continue;
            const link = document.createElement("a");
            const icon = icons.querySelector('[data-source="' + field + '"] svg').cloneNode(true);
            link.append(icon, label + " ↗");
            link.title = "External profile link";
            link.href = prefix + slug;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            links.append(link);
        }
        links.hidden = !links.childElementCount;
    }
    const prompts = [
        "What is " + first + "’s professional background?",
        "Which projects stand out and why?",
        "What skills has " + first + " demonstrated?",
        "What experience does " + first + " have leading teams?"
    ];
    for (const prompt of prompts) {
        const button = document.createElement("button");
        button.className = "suggestion";
        button.textContent = prompt;
        button.disabled = previewMode;
        button.onclick = () => sendMessage(prompt);
        document.querySelector(".suggestions").append(button);
    }
    if (previewMode) {
        input.disabled = sendButton.disabled = resetButton.disabled = true;
        input.placeholder = "Preview · chat is available after publishing";
    }
    document.body.hidden = false;
}

if (previewMode) {
    window.addEventListener("message", event => {
        if (event.origin === location.origin && event.source === window.parent) {
            renderProfile(event.data);
        }
    });
} else if (handle) {
    fetch(profileUrl, {cache: "no-store"})
        .then(response => {
            if (!response.ok) throw new Error();
            return response.json();
        })
        .then(data => renderProfile(data))
        .catch(() => {
            document.body.textContent = "Portfolio unavailable.";
            document.body.hidden = false;
        });
} else {
    location.replace("/eric");
}
