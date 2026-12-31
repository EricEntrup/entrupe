const form = document.querySelector("#chat-form");
const input = document.querySelector("#message");
const messages = document.querySelector("#messages");
const welcome = document.querySelector("#welcome");
const sendButton = document.querySelector("#send");
const resetButton = document.querySelector("#reset");
const main = document.querySelector("main");

const tailor = document.querySelector("#tailor");
const preview = document.querySelector("#preview");
const sheet = document.querySelector("#sheet");
const printResume = document.querySelector("#print-resume");
const defaultPrompt = input.placeholder;

tailor.onchange = () => {
    input.placeholder = tailor.checked ? "Paste the job description to tailor Eric’s résumé…" : defaultPrompt;
    input.focus();
};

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

printResume.onclick = () => window.print();
document.querySelector("#close-preview").onclick = () => preview.close();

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
    tailor.disabled = value;
    busy = value;
    sendButton.disabled = value;
    resetButton.disabled = value;
}


async function sendMessage(message) {
    if (!message.trim() || busy) return;

    const writing = tailor.checked;
    setBusy(true);

    welcome.hidden = true;

    addMessage("user", message);

    input.value = "";
    input.style.height = "auto";

    const loading = addMessage(
        "loading",
        writing ? "Drafting your one-page résumé…" : "Reviewing experience and supporting evidence..."
    );

    try {
        const response = await fetch(writing ? "/api/resume" : "/api/chat", {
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

        if (writing) {
            const card = addMessage("resume-card", "");
            const open = document.createElement("button");
            open.className = "resume-open";
            open.textContent = "View résumé · " + data.target;
            open.onclick = () => previewResume(data);
            card.replaceChildren(open);
            previewResume(data);
        } else {
            addMessage("assistant", data.response);
        }

    } catch (error) {
        loading.remove();

        addMessage(
            "error",
            writing ? "Couldn’t draft a résumé. Please paste the full job posting and retry." : "Unable to retrieve a response. Please try again."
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


document.querySelectorAll(".suggestion").forEach(button => {
    button.addEventListener("click", () => {
        tailor.checked = false;
        tailor.onchange();
        sendMessage(button.textContent.trim());
    });
});


resetButton.addEventListener("click", async () => {
    if (busy) return;

    const response = await fetch("/api/reset", {
        method: "POST"
    });

    if (!response.ok) return;

    tailor.checked = false;
    tailor.onchange();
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

showSources("/api/sources");
showSources("/api/github");
