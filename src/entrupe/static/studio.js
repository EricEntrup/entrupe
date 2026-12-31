const byId = id => document.getElementById(id);
let action = "signup";
let current;

function show(id) {
    for (const section of document.querySelectorAll("main > section")) {
        section.hidden = section.id !== id;
    }
    byId("notice").textContent = "";
}

async function api(path, method = "GET", body) {
    const res = await fetch("/api/" + path, {
        method, headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body), cache: "no-store"
    });
    const data = await res.json();
    if (!res.ok) {
        throw new Error(typeof data.detail === "string" ? data.detail : "Check the fields and retry.");
    }
    return data;
}

function run(button, task) {
    button.disabled = true;
    byId("notice").textContent = "";
    task().catch(error => {
        byId("notice").textContent = error.message;
    }).finally(() => { button.disabled = false; });
}

function edit(data) {
    current = data;
    show("editor");
    byId("logout").hidden = false;
    for (const field of ["name", "headline", "bio", "github", "linkedin"]) {
        byId("profile").elements[field].value = data[field];
    }
    byId("state").textContent = data.published ? "Published" : "Private draft";
    byId("publish").textContent = data.published ? "Update public page" : "Publish";
    byId("draft").textContent = data.published ? "Unpublish and save" : "Save draft";
    byId("share").hidden = !data.published;
    byId("share").href = "/p/" + data.handle;
    byId("share").textContent = byId("share").href;
    byId("share").target = "_self";
}

function display(data) {
    show("visitor");
    const frame = byId("portfolio-preview");
    frame.onload = () => frame.contentWindow.postMessage(data, location.origin);
    frame.src = "/static/index.html";
}

byId("dismiss").onclick = () => {
    byId("backup-code").textContent = "";
    byId("backup").hidden = true;
};
byId("forgot").onclick = () => {
    action = "recover";
    byId("code-field").hidden = false;
    byId("credentials").elements.code.disabled = false;
    byId("heading").textContent = "Reset your password";
    byId("submit-account").textContent = "Set new password";
    byId("credentials").elements.password.autocomplete = "new-password";
    byId("switch").textContent = "Back to sign in";
};
byId("switch").onclick = () => {
    byId("code-field").hidden = true;
    byId("credentials").elements.code.disabled = true;
    action = action !== "login" ? "login" : "signup";
    byId("heading").textContent = action === "login" ? "Welcome back" : "Create your AI portfolio";
    byId("submit-account").textContent = action === "login" ? "Sign in" : "Create account";
    byId("switch").textContent = action === "login" ? "Create an account" : "Already have an account? Sign in";
    byId("credentials").elements.password.autocomplete = action === "login" ? "current-password" : "new-password";
};
byId("credentials").onsubmit = event => {
    event.preventDefault();
    run(byId("submit-account"), async () => {
        const data = await api(action === "recover" ? "recover" : "accounts/" + action,
            "POST", Object.fromEntries(new FormData(event.target)));
        if (data.code) {
            byId("backup-code").textContent = data.code;
            byId("backup").hidden = false;
        }
        if (action === "recover") byId("switch").click();
        else edit(data);
        event.target.reset();
    });
};
byId("logout").onclick = () => run(byId("logout"), async () => {
    await api("logout", "POST");
    location.reload();
});
const fields = () => Object.fromEntries(new FormData(byId("profile")));
function saveProfile(published) {
    run(byId("publish"), async () => {
        byId("draft").disabled = true;
        try {
            edit(await api("me", "PUT", {...fields(), published}));
            byId("notice").textContent = published ? "Published. Share your link above." : "Saved privately.";
        } finally {
            byId("draft").disabled = false;
        }
    });
}
byId("profile").onsubmit = event => { event.preventDefault(); saveProfile(true); };
byId("draft").onclick = () => saveProfile(false);
byId("preview-profile").onclick = () => display(fields());
byId("back").onclick = () => show("editor");
api("me").then(edit).catch(() => show("account"));
