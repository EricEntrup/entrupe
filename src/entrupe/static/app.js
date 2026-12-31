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
    function line(tag, value) {
        const el = document.createElement(tag);
        el.textContent = value;
        sheet.append(el);
    }
    line("small", "AI Research   ·   Systems Architecture   ·   Technical Leadership");
    line("h1", data.name);
    line("div", data.target);
    line("a", "ericentrup.com/eric");
    sheet.lastChild.href = "https://ericentrup.com/eric";
    line("h2", "✦  Executive Profile");
    line("p", data.profile);
    line("h2", "◆  Professional Experience");
    for (const job of data.experience) {
        line("h3", job.title);
        for (const bullet of job.bullets) line("p", "•  " + bullet);
    }
    if (data.skills.length) {
        line("h2", "Technical Expertise");
        line("p", data.skills.join("  ·  "));
    }
    if (data.degrees.length) {
        line("h2", "Education");
        for (const degree of data.degrees) line("p", degree);
    }
    preview.showModal();
    let size = 11;
    sheet.style.fontSize = "11pt";
    while (sheet.scrollHeight > sheet.clientHeight && size > 9) {
        size -= 0.25;
        sheet.style.fontSize = size + "pt";
    }
    printResume.disabled = sheet.scrollHeight > sheet.clientHeight;
    document.querySelector("#review").textContent = printResume.disabled
        ? "Draft exceeds one page. Please regenerate."
        : "Review the draft for accuracy before sharing.";
    preview.scrollTop = 0;
}

const downloadHtml = document.createElement("button");
downloadHtml.type = "button";
downloadHtml.textContent = "Download HTML";
printResume.before(downloadHtml);
downloadHtml.onclick = () => {
    const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Professional résumé</title>
<style>
@page { size: letter; margin: 0.55in; }
body { margin: auto; max-width: 7.4in; padding: 5%; color: #191d1c;
       font: 11pt/1.45 Arial, sans-serif; overflow-wrap: anywhere; }
small, h2 { color: #087f73; text-transform: uppercase; letter-spacing: .09em; }
small { font-size: 9pt; }
h1 { font: bold 30pt Georgia, serif; margin: .15em 0; }
h1 + div { font-size: 14pt; font-weight: bold; }
a { color: #087f73; }
h2 { font-size: 11pt; border-bottom: 1px solid #a8e6d5; padding-bottom: 4px; margin: 18px 0 6px; }
h3 { font-size: 11pt; margin: 12px 0 4px; }
h2, h3 { break-after: avoid; }
p { margin: 4px 0; break-inside: avoid; }
@media print { body { padding: 0; font-size: 10pt; } }
</style></head><body><main>${sheet.innerHTML}</main></body></html>`;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([html], {type: "text/html;charset=utf-8"}));
    link.download = sheet.querySelector("h1").textContent.replace(/\s+/g, "-") + "-resume.html";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
};

printResume.onclick = () => window.print();
document.querySelector("#close-preview").onclick = () => preview.close();

const handle = location.pathname.startsWith("/p/") ? location.pathname.split("/")[2] : "";
const previewMode = location.pathname === "/static/index.html" && window.parent !== window;
const chatUrl = handle ? "/api/p/" + encodeURIComponent(handle) + "/chat" : "/api/chat";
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

    if (!handle) {
        const response = await fetch("/api/reset", { method: "POST" });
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

function renderProfile(profile, demo = false) {
    const name = profile.name.trim() || "Your name";
    const first = name.split(/\s+/)[0];
    document.title = name + " — AI Portfolio";
    document.querySelector(".brand").textContent = name;
    document.querySelector("h1").textContent = name;
    document.querySelector(".avatar").textContent = name.split(/\s+/).slice(0, 2)
        .map(word => Array.from(word)[0]).join("").toUpperCase();
    document.querySelector(".title").textContent = profile.headline;
    if (demo) {
        showSources("/api/sources");
        showSources("/api/github");
    } else {
        input.maxLength = 1500;
        input.placeholder = "Ask about " + first + "’s experience…";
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
    const prompts = demo ? ["What is Eric's professional background?","Show me his most interesting AI projects.","How does Eric approach software architecture?","What experience does Eric have leading teams?"] : [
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
    fetch("/api/p/" + encodeURIComponent(handle), {cache: "no-store"})
        .then(response => {
            if (!response.ok) throw new Error();
            return response.json();
        })
        .then(data => renderProfile(data))
        .catch(() => {
            document.body.textContent = "Portfolio unavailable.";
            document.body.hidden = false;
        });
} else if (location.pathname === "/eric") {
    renderProfile({name: "Eric Entrup", headline: "Principal AI Research Engineer"}, true);
    input.placeholder = "Ask about Eric or paste a job description and ask for a tailored résumé…";
} else {
    location.replace("/eric");
}
