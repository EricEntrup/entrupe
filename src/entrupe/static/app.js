const form = document.querySelector("#chat-form");
const input = document.querySelector("#message");
const messages = document.querySelector("#messages");
const welcome = document.querySelector("#welcome");
const sendButton = document.querySelector("#send");
const resetButton = document.querySelector("#reset");
const main = document.querySelector("main");

const handle = location.pathname === "/demo" ? "_demo" : location.pathname.split("/").filter(Boolean).pop();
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
            open.onclick = () => previewResume(data.resume,currentProfile);
            card.replaceChildren(open);
            previewResume(data.resume,currentProfile);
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
    const credit = document.querySelector(".portfolio-credit");
    if (profile.brand) credit.textContent = profile.brand;
    else if (profile.referral && credit.querySelector("a"))
        credit.querySelector("a").href = "/r/"+profile.referral;
    const name = profile.name.trim() || "Your name";
    document.body.classList.toggle("demo", !!profile.demo);
    if (profile.demo) {
        document.querySelector(".description").textContent =
            "Alex is fictional. Ask about the support assistant, team leadership or a job description to try Entrupe.";
    }
    const first = name.split(/\s+/)[0];
    document.title = name + " — AI Portfolio";
    document.querySelector(".brand").textContent = profile.demo ? name + " · Demo" : name;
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
    const prompts = profile.demo ? [
        "Has Alex led a team building AI agents?",
        "What did the support assistant improve?",
        "How did Alex evaluate search quality?",
        "Create a tailored résumé for a senior AI engineer leading a team working on retrieval, evaluation and model reliability."
    ] : [
        "What is " + first + "’s professional background?",
        "Which projects stand out and why?",
        "What skills has " + first + " demonstrated?",
        "What experience does " + first + " have leading teams?"
    ];
    for (const prompt of prompts) {
        const button = document.createElement("button");
        button.className = "suggestion";
        button.textContent = profile.demo && prompt.startsWith("Create a tailored résumé")
            ? "Tailor a résumé for a senior AI role" : prompt;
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
    location.replace("/demo");
}
