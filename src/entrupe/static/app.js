const form = document.querySelector("#chat-form");
const input = document.querySelector("#message");
const messages = document.querySelector("#messages");
const welcome = document.querySelector("#welcome");
const sendButton = document.querySelector("#send");
const resetButton = document.querySelector("#reset");
const main = document.querySelector("main");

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
    busy = value;
    sendButton.disabled = value;
    resetButton.disabled = value;
}


async function sendMessage(message) {
    if (!message.trim() || busy) return;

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
        const response = await fetch("/api/chat", {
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

        addMessage("assistant", data.response);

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


document.querySelectorAll(".suggestion").forEach(button => {
    button.addEventListener("click", () => {
        sendMessage(button.textContent.trim());
    });
});


resetButton.addEventListener("click", async () => {
    if (busy) return;

    const response = await fetch("/api/reset", {
        method: "POST"
    });

    if (!response.ok) return;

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
