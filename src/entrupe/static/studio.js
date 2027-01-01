const byId = id => document.getElementById(id);
let action = "signup";
let current;

function show(id) {
    for (const section of document.querySelectorAll("main > section")) {
        section.hidden = section.id !== id;
    }
    byId("notice").textContent = "";
}

async function studioRequest(url, options) {
    const read = options.method === "GET";
    for (let attempt = 0; ; attempt++) {
        let response;
        try {
            response = await fetch(url, options);
        } catch (err) {
            if (!(err instanceof TypeError)) throw err;
        }
        if (read && attempt < 2 && (!response || [502,503,504].includes(response.status))) {
            await new Promise(resolve => setTimeout(resolve, 750 * (attempt + 1)));
            continue;
        }
        const data = response && await response.json().catch(() => null);
        if (response?.ok && data !== null) return data;
        const message = read ? "Studio is temporarily unavailable. Please try again shortly."
            : "Studio could not confirm the result. Check your account before retrying.";
        const detail = data?.detail;
        throw Object.assign(new Error(typeof detail === "string" ? detail :
            Array.isArray(detail) ? "Check the fields and retry." : message), {status:response?.status});
    }
}

function api(path, method = "GET", body) {
    return studioRequest("/api/" + path, {
        method, headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body), cache: "no-store"
    });
}

function run(button, task) {
    button.disabled = true;
    byId("notice").textContent = "";
    task().catch(error => {
        byId("notice").textContent = error.message;
    }).finally(() => { button.disabled = false; });
}

function edit(data) {
    const firstVisit = !current;
    current = data;
    if (firstVisit && byId("tabs")) loadNotes().catch(error => {
        byId("notice").textContent = error.message;
    });
    show("editor");
    byId("logout").hidden = false;
    for (const field of ["name", "headline", "bio", "github", "linkedin"]) {
        byId("profile").elements[field].value = data[field];
    }
    updateAccount(data);
    updateSyncNotice();
    updateSourceManagers();
}

function updateAccount(data) {
    const path = data.public_path || "/p/" + data.handle;
    byId("publish-path").textContent = path;
    if (byId("settings")) {
        byId("settings").hidden = byId("editor").hidden;
        if (byId("initials")) {
            byId("display-name").textContent = data.name || data.handle;
            byId("initials").textContent = (data.name || data.handle).trim().split(/\s+/).slice(0,2).map(word => word[0]).join("").toUpperCase();
        }
        byId("account-name").textContent = data.public_path ? path + " · /p/" + data.handle : path;
        byId("delete-id").textContent = "Portfolio ID: " + data.handle;
        byId("visibility").textContent = data.published ? "Published" : "Private draft";
    }
    byId("state").textContent = data.published ? "Published" : "Private draft";
    byId("publish").textContent = data.published ? "Update public page" : "Publish";
    byId("draft").textContent = data.published ? "Unpublish and save" : "Save draft";
    for (const id of ["open-chat", "share", "public-link"]) {
        const link = byId(id);
        link.hidden = !data.published;
        if (data.published) link.href = path;
        else link.removeAttribute("href");
    }
    byId("chat-url").textContent = data.published ? byId("share").href : "";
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
function legacyRecovery() {
    authFields("recover");
    action = "recover";
    byId("account").dataset.mode = action;
    byId("code-field").hidden = false;
    byId("credentials").elements.code.disabled = false;
    byId("credentials").elements.password.value = "";
    byId("credentials").elements.password.placeholder = "New password (at least 12 characters)";
    byId("heading").textContent = "Reset your password";
    byId("submit-account").textContent = "Set new password";
    byId("credentials").elements.password.autocomplete = "new-password";
    byId("switch").textContent = "Back to sign in";
};
byId("switch").onclick = () => {
    byId("code-field").hidden = true;
    byId("credentials").elements.code.disabled = true;
    action = action !== "login" ? "login" : "signup";
    authFields(action);
    byId("account").dataset.mode = action;
    byId("credentials").elements.password.placeholder = action === "login" ? "Password" : "At least 12 characters";
    byId("heading").textContent = action === "login" ? "Welcome back" : "Create your AI portfolio";
    byId("submit-account").textContent = action === "login" ? "Sign in" : "Email me a signup link";
    byId("switch").textContent = action === "login" ? "Create an account" : "Already have an account? Sign in";
    byId("credentials").elements.password.autocomplete = action === "login" ? "current-password" : "new-password";
};
function authFields(next) {
    const form = byId("credentials");
    for (const [field, visible] of Object.entries({
        email: ["signup","forgot","login"].includes(next),
        handle: ["old-login","recover"].includes(next),
        password: !["signup","forgot"].includes(next), code: next === "recover"
    })) {
        const input = form.elements[field];
        if (!input) continue;
        input.disabled = !visible;
        input.closest("label").hidden = !visible;
    }
    form.elements.email.autocomplete = next === "login" ? "username" : "email";
    byId("old-login").hidden = !["old-login","login"].includes(next);
    byId("old-login").textContent = next === "old-login" ? "Use email instead" : "No verified email? Use your old username";
    if (byId("legacy")) byId("legacy").hidden = next !== "forgot";
    byId("notice").textContent = "";
}
byId("old-login").onclick = () => {
    const form = byId("credentials");
    form.elements.password.value = "";
    authFields(form.elements.handle.disabled ? "old-login" : "login");
};
function emailScreen(next) {
    action = next;
    authFields(next);
    byId("account").dataset.mode = next;
    byId("heading").textContent = {register:"Set your password",forgot:"Reset your password",reset:"Set a new password",verify:"Verify your email"}[next];
    byId("submit-account").textContent = {register:"Create account",forgot:"Send reset link",reset:"Update password",verify:"Verify email"}[next];
    byId("switch").textContent = "Back to sign in";
    const password = byId("credentials").elements.password;
    password.value = "";
    password.placeholder = next === "verify" ? "Current account password" : "At least 12 characters";
    password.autocomplete = next === "verify" ? "current-password" : "new-password";
}
byId("forgot").onclick = () => {
    if (!byId("legacy")) return legacyRecovery();
    run(byId("forgot"), async () => {
        const status = await api("accounts/status");
        if (status.email_enabled) emailScreen("forgot");
        else legacyRecovery();
    });
};
if (byId("legacy")) byId("legacy").onclick = legacyRecovery;
byId("credentials").onsubmit = event => {
    event.preventDefault();
    run(byId("submit-account"), async () => {
        if (action === "register") {
            await api("email/register", "POST", {token:mailToken,password:event.target.elements.password.value});
            location.replace("/studio");
            return;
        }
        if (action === "forgot") {
            await api("email/forgot", "POST", {email:event.target.elements.email.value});
            byId("notice").textContent = "If this email is verified, a reset link will arrive shortly. It expires in 30 minutes.";
            return;
        }
        if (action === "verify" || action === "reset") {
            const verify = action === "verify";
            await api("email/" + action, "POST", {token:mailToken,password:event.target.elements.password.value});
            event.target.reset();
            byId("switch").click();
            byId("notice").textContent = verify ? "Email verified. Sign in to continue." : "Password updated. Sign in again.";
            return;
        }
        const data = await api(action === "recover" ? "recover" : "accounts/" + action,
            "POST", Object.fromEntries(new FormData(event.target)));
        if (data.registration) {
            byId("notice").textContent = "Check your inbox for a signup link valid for 30 minutes. Already registered? Sign in or reset your password.";
            return;
        }
        if (data.code) {
            byId("backup-code").textContent = data.code;
            byId("backup").hidden = false;
        }
        if (action === "recover") byId("switch").click();
        else {
            edit(data);
            if (data.verification) byId("notice").textContent = "Check your email to verify your recovery address. The link expires in 30 minutes.";
            if (data.needs_email) {
                openSettings();
                selectPane("Security");
            } else if (mode === "account") openSettings();
            if (mode === "plan" && !data.needs_email) goPlan();
        }
        event.target.reset();
    });
};
byId("logout").onclick = () => run(byId("logout"), async () => {
    await api("logout", "POST");
    location.replace("/studio?mode=login");
});
const fields = () => Object.fromEntries(new FormData(byId("profile")));
function saveProfile(published) {
    run(byId("publish"), async () => {
        byId("draft").disabled = true;
        try {
            edit(await api("me", "PUT", {...fields(), published}));
            byId("notice").textContent = published ? "Published. Your AI chat is live." : "Saved privately. Publish to enable visitor chat.";
        } finally {
            byId("draft").disabled = false;
        }
    });
}
byId("profile").onsubmit = event => { event.preventDefault(); saveProfile(true); };
byId("draft").onclick = () => saveProfile(false);
byId("preview-profile").onclick = event => run(event.currentTarget, async () => {
    const plan = await api("billing");
    display({...fields(), brand: plan.pro ? plan.brand : ""});
});
byId("back").onclick = () => show("editor");


let notes;
const raw = byId("raw");
const knowledge = byId("knowledge");
const background = byId("profile").elements.bio;

function updateSourceManagers() {
    const filename = notes?.filename || "";
    const count = ["github", "linkedin"].filter(name => byId("profile").elements[name].value.trim()).length;
    document.querySelectorAll('[data-source-action="current"]').forEach(button => {
        button.hidden = !background.value.trim();
    });
    const statuses = {
        document: filename && filename !== "Current portfolio" ? filename : "Not added",
        text: raw.value.trim() ? "Ready" : "Not added",
        links: count ? count + (count === 1 ? " link" : " links") : "Not added"
    };
    document.querySelectorAll("[data-source-status]").forEach(node => {
        const text = statuses[node.dataset.sourceStatus];
        node.textContent = text;
        node.title = text;
        node.dataset.added = String(text !== "Not added");
    });
}

function setupSourceManagers() {
    const template = byId("source-manager-template");
    for (const host of document.querySelectorAll("[data-source-manager]")) {
        host.append(template.content.cloneNode(true));
        host.addEventListener("click", event => {
            const action = event.target.closest("[data-source-action]")?.dataset.sourceAction;
            if (!action) return;
            if (!notes) {
                byId("settings-message").textContent = "Sources are still loading. Try again in a moment.";
                byId("notice").textContent = "Sources are still loading. Try again in a moment.";
                return;
            }
            host.querySelector(".source-menu").open = false;
            if (byId("preferences").open) byId("preferences").close();
            show("editor");
            view(action === "links" ? "public" : "source");
            if (action === "upload") byId("upload").click();
            else if (action === "paste") raw.focus();
            else if (action === "current") byId("use-current").click();
            else if (action === "links") byId("profile").elements.github.focus();
        });
    }
    document.addEventListener("click", event => {
        for (const menu of document.querySelectorAll(".source-menu[open]")) {
            if (!menu.contains(event.target)) menu.open = false;
        }
    });
    document.addEventListener("keydown", event => {
        if (event.key !== "Escape") return;
        const menu = document.querySelector(".source-menu[open]");
        if (!menu) return;
        event.preventDefault();
        menu.open = false;
        menu.querySelector("summary").focus();
    });
    byId("profile").addEventListener("input", updateSourceManagers);
    updateSourceManagers();
}
setupSourceManagers();


function view(id) {
    for (const tab of document.querySelectorAll("#tabs button")) {
        tab.setAttribute("aria-pressed", String(tab.dataset.view === id));
    }
    byId("private-actions").hidden = id === "career";
    byId("workspace").hidden = id === "public";
    byId("profile").hidden = id !== "public";
    for (const name of ["source", "notes", "inbox", "career"]) byId(name).hidden = name !== id;
    byId("original").textContent = raw.value || "No source uploaded.";
    byId("notice").textContent = "";
    if (id === "public") updateSyncNotice();
    if (id === "source") updateSourceManagers();
    document.querySelectorAll(".source-menu[open]").forEach(menu => menu.open = false);
    if (id === "inbox") renderQuestions();
    if (id === "career" && !byId("draft-name").value) {
        byId("draft-name").value = byId("profile").elements.name.value.trim() || current.name || "";
    }
}

function updateSyncNotice() {
    byId("sync-knowledge").hidden = !knowledge.value.trim() || background.value === knowledge.value;
}
byId("review-knowledge").onclick = () => view("notes");
background.addEventListener("input", updateSyncNotice);

function dirty() {
    byId("saved").textContent = "Unsaved changes";
    updateSourceManagers();
}

async function saveNotes() {
    notes.source = raw.value;
    notes.text = knowledge.value;
    const saved = await api("studio/notes", "PUT", notes);
    notes.revision = saved.revision;
    byId("saved").textContent = "Saved privately";
}

function task(work) {
    const workspace = byId("workspace");
    workspace.inert = true;
    byId("tabs").inert = true;
    byId("notice").textContent = "";
    byId("saved").textContent = "Working…";
    work().catch(error => {
        dirty();
        byId("notice").textContent = error.message;
    }).finally(() => {
        workspace.inert = false;
        byId("tabs").inert = false;
    });
}

function countQuestions() {
    const count = notes.questions.filter(q => q.status === "open").length;
    byId("count").hidden = !count;
    byId("count").textContent = count;
}

function renderQuestions() {
    countQuestions();
    const list = byId("questions");
    list.replaceChildren();
    if (!notes.questions.length) list.textContent = "Build a draft in Sources to get your first questions.";
    for (const q of notes.questions) {
        const card = document.createElement("article");
        const label = document.createElement("label");
        label.textContent = q.question;
        const input = document.createElement("textarea");
        input.maxLength = 2000;
        input.rows = 3;
        input.value = q.answer;
        input.oninput = () => { q.answer = input.value; dirty(); };
        label.append(input);
        card.append(label);
        const actions = document.createElement("div");
        actions.className = "actions";
        function button(title, fn) {
            const el = document.createElement("button");
            el.textContent = title;
            el.onclick = fn;
            actions.append(el);
        }
        if (q.status === "open") {
            const roles = document.createElement("select");
            roles.setAttribute("aria-label", "Add answer to");
            const headings = [...knowledge.value.matchAll(/^### (.+)$/gm)];
            for (const heading of headings) {
                if (/education|technical expertise/i.test(heading[1])) continue;
                roles.add(new Option(heading[1], String(heading.index + heading[0].length)));
            }
            roles.add(new Option("Additional experience", "end"));
            actions.append(roles);
            button("Add to knowledge", () => {
                const fact = input.value.trim().replace(/\s+/g, " ");
                if (!fact) return input.focus();
                const text = knowledge.value;
                const pos = Number(roles.value);
                const next = roles.value === "end"
                    ? text + "\n\n## Additional experience\n- " + fact
                    : text.slice(0, pos) + "\n- " + fact + text.slice(pos);
                if (next.length > knowledge.maxLength) {
                    byId("notice").textContent = "Shorten your knowledge before adding this answer.";
                    return;
                }
                knowledge.value = next;
                q.status = "included";
                renderQuestions();
                task(saveNotes);
            });
            button("Skip", () => { q.status = "skipped"; renderQuestions(); task(saveNotes); });
        } else {
            input.readOnly = true;
            if (q.status === "included") actions.textContent = "Added · Edit in Knowledge";
            else button("Reopen", () => { q.status = "open"; renderQuestions(); task(saveNotes); });
        }
        card.append(actions);
        list.append(card);
    }
}

async function loadNotes() {
    notes = await api("studio/notes");
    raw.value = notes.source;
    knowledge.value = notes.text;
    byId("filename").textContent = notes.filename;
    updateSourceManagers();
    countQuestions();
    for (const tab of document.querySelectorAll("#tabs button")) {
        tab.onclick = () => view(tab.dataset.view);
    }
    view(current.published || current.bio ? "public" : notes.revision ? "notes" : "source");
    byId("workspace").oninput = event => {
        if (!event.target.closest("#career")) dirty();
    };
    byId("save-notes").onclick = () => task(saveNotes);
    byId("use-current").onclick = () => {
        if (raw.value && !confirm("Replace the source text with your current background?")) return;
        raw.value = background.value;
        notes.filename = byId("filename").textContent = "Current portfolio";
        dirty();
    };
    byId("upload").onchange = event => {
        const file = event.target.files[0];
        if (!file) return;
        if (file.size > 5000000) {
            byId("notice").textContent = "Choose a file under 5 MB.";
            return;
        }
        task(async () => {
            const result = await studioRequest("/api/studio/extract?filename=" + encodeURIComponent(file.name), {
                method: "POST", body: file, headers: {"Content-Type": "application/octet-stream"}
            });
            raw.value = result.source;
            notes.filename = byId("filename").textContent = file.name;
            dirty();
        });
    };
    byId("build").onclick = () => {
        if (notes.revision && (knowledge.value || notes.questions.length) &&
            !confirm("Replace your private knowledge and questions with a new draft? Your public portfolio stays as it is.")) return;
        task(async () => {
            byId("saved").textContent = "Organizing your experience…";
            const proposed = await api("studio/organize", "POST", {...notes, source: raw.value});
            knowledge.value = proposed.text;
            notes.questions = proposed.questions;
            countQuestions();
            view("notes");
            await saveNotes();
        });
    };
    byId("apply").onclick = () => {
        if (!knowledge.value.trim()) return knowledge.focus();
        if (background.value && background.value !== knowledge.value &&
            !confirm("Replace the background in your editor with these reviewed notes?")) return;
        task(async () => {
            await saveNotes();
            background.value = knowledge.value;
            view("public");
            byId("notice").textContent = "Review your background below, then publish when ready.";
        });
    };
}
const providerNames = {google:"Google", github:"GitHub"};
const authError = new URLSearchParams(location.search).get("auth");
function authMessage() {
    if (!authError) return;
    history.replaceState(null,"","/studio?mode=login");
    byId("notice").textContent = ({
        cancelled:"Sign-in was canceled or expired. Try again.",
        pending:"Sign in with your previous username and verify your email under Settings → Security first.",
        proof:"Verify your email through email signup or sign in by email first. Then connect Google under Settings → Security.",
        mismatch:"Choose a provider account with the same verified email as this Studio account.",
        conflict:"A different account from this provider is already connected. Sign in by email.",
        unverified:"Verify the primary email on your provider account first."
    })[authError] || "Provider sign-in failed. Try again or use email.";
}
api("accounts/status").then(({providers = []}) => {
    const box = byId("providers");
    for (const name of providers) {
        const link = box.querySelector('a[href="/api/auth/' + name + '/start"]');
        if (link) link.hidden = false;
    }
    box.hidden = !providers.length;
}).catch(() => {});
const mode = new URLSearchParams(location.search).get("mode");
const mailToken = location.hash.slice(1);
const redeeming = ["verify","reset","register"].includes(mode) && !!mailToken;
if (redeeming) {
    history.replaceState(null, "", "/studio?mode=login");
    emailScreen(mode);
} else if (mode !== "signup") byId("switch").click();

function feedback(form, message, error = false) {
    const output = form.classList.contains("content") ? byId("settings-message") : form.querySelector("output");
    output.classList.toggle("error", error);
    output.textContent = message;
}

for (const operation of ["privacy", "username", "password", "delete"]) {
    const form = byId(operation);
    if (!form) continue;
    form.onsubmit = async event => {
        event.preventDefault();
        const body = Object.fromEntries(new FormData(form));
        const privacy = operation === "privacy";
        if (privacy) {
            for (const box of form.querySelectorAll("input")) body[box.name] = box.checked;
        }
        if (operation === "password" && body.new_password !== body.repeat)
            return feedback(form, "The new passwords don’t match.", true);
        delete body.repeat;
        if (operation === "delete") {
            if (body.confirmation !== current.handle)
                return feedback(form, "Enter " + current.handle + " to confirm.", true);
            if (!confirm("Permanently delete @" + current.handle + " and all saved portfolio data?")) return;
        }
        const button = form.querySelector("button:not([data-cancel])");
        button.disabled = true;
        feedback(form, "Saving…");
        try {
            const result = await api("account/" + operation, privacy ? "PUT" : "POST", body);
            if (result.deleted) return location.replace("/studio?mode=login");
            Object.assign(current, result);
            updateAccount(current);
            if (!privacy) form.reset();
            const modal = form.closest("#preferences dialog");
            if (modal) modal.close();
            feedback(modal ? preferences.querySelector(".content") : form, {privacy:"Privacy settings saved.", username:"Portfolio URL updated to /p/" + current.handle + ".", password:"Password updated."}[operation]);
        } catch (error) {
            feedback(form, error.message, true);
        } finally {
            button.disabled = false;
        }
    };
}

const preferences = byId("preferences");
function selectPane(name) {
    preferences.scrollTop = 0;
    preferences.querySelectorAll(".source-menu").forEach(menu => menu.open = false);
    if (name === "Sources") updateSourceManagers();
    if (["Account", "Plan", "Usage"].includes(name)) refreshBilling();
    byId("settings-message").textContent = "";
    for (const button of preferences.querySelectorAll("[data-pane]")) {
        const active = name === button.dataset.pane;
        button.setAttribute("aria-pressed", String(active));
        byId(button.dataset.pane).hidden = !active;
    }
}
if (preferences) {
    for (const button of preferences.querySelectorAll("[data-pane]"))
        button.onclick = () => selectPane(button.dataset.pane);
    for (const button of preferences.querySelectorAll("[data-edit]")) {
        const form = byId(button.dataset.edit);
        const modal = form.closest("dialog");
        button.onclick = () => {
            byId("settings-message").textContent = "";
            if (form.id === "username") form.elements.username.value = current.handle;
            if (form.id === "mail") loadEmail().catch(error => feedback(form,error.message,true));
            modal.showModal();
        };
        form.querySelector("[data-cancel]").onclick = () => modal.close();
        modal.onclose = () => {
            if (form.id === "mail") form.elements.password.value = "";
            else form.reset();
            feedback(form, "");
        };
    }
    byId("close-settings").onclick = () => preferences.close();

    preferences.onclose = () => {
        billingRequest = null;
        byId("brand-form").reset();
        feedback(byId("brand-form"), "");
        if (["plan","account"].includes(mode)) history.replaceState(null, "", "/studio");
    };
}

async function loadEmail() {
    const info = await api("email");
    const linked = info.linked || [];
    const providers = info.providers || [];
    byId("connected").hidden = !info.address || !(linked.length || providers.length);
    byId("connect-hint").hidden = !byId("connected").hidden;
    byId("connect-hint").textContent = info.address ? "You sign in with your email and password." : "Verify your email to link another sign-in method.";
    const methods = ["Email", ...linked.map(name => providerNames[name])];
    byId("connected-list").replaceChildren(...methods.map(name => {
        const item = document.createElement("li");
        item.textContent = name;
        return item;
    }));
    const options = byId("connect-options");
    options.replaceChildren();
    byId("provider-help").hidden = providers.every(name => linked.includes(name));
    for (const name of providers.filter(name => !linked.includes(name))) {
        const link = document.createElement("a");
        link.href = "/api/auth/" + name + "/start?connect=true";
        link.textContent = "Connect " + providerNames[name];
        options.append(link);
    }
    const setup = byId("set-password");
    setup.hidden = !linked.length || !info.enabled || !info.address;
    setup.onclick = async () => {
        setup.disabled = true;
        try {
            await api("email/forgot","POST",{email:info.address});
            byId("settings-message").textContent = "Check your email for a password setup link.";
        } catch (error) {
            byId("settings-message").textContent = error.message;
        } finally { setup.disabled = false; }
    };
    byId("mail-status").textContent = info.address || "No verified email";
    byId("mail").elements.email.value = info.pending || info.address || "";
    byId("send-email").textContent = info.enabled ? "Send verification" : "Save email";
    byId("mail-help").textContent = !info.enabled
        ? "Email delivery is not active yet. Keep your recovery code until your email is verified."
        : info.pending ? "Pending verification: " + info.pending + ". Open Manage email to resend the link."
        : info.address ? "Use this email to sign in and reset your password." : "Add and verify your email to sign in with it and receive password reset links.";
}
if (byId("mail")) byId("mail").onsubmit = event => {
    event.preventDefault();
    const form = event.target;
    run(byId("send-email"), async () => {
        try {
            const result = await api("email", "POST", Object.fromEntries(new FormData(form)));
            form.closest("dialog").close();
            await loadEmail();
            byId("settings-message").textContent = result.enabled ? "Check your inbox for a verification link." : "Address saved for verification.";
        } catch (error) { feedback(form, error.message, true); }
    });
};
function openSettings() {
    byId("copy-referral").disabled = true;
    byId("brand-form").hidden = true;
    byId("offers").replaceChildren();
    if (byId("mail")) loadEmail().catch(error => {
        byId("mail-status").textContent = error.message;
        byId("connect-hint").textContent = "Could not load linked sign-in methods.";
    });
    if (preferences) {
        selectPane("Account");
        preferences.showModal();
    } else show("settings-panel");
    const form = byId("privacy");
    if (form) {
        const controls = form.querySelector("fieldset");
        controls.disabled = true;
        feedback(form, "Loading…");
        api("account/privacy").then(data => {
            for (const box of form.querySelectorAll("input")) box.checked = data[box.name];
            controls.disabled = false;
            feedback(form, "");
        }).catch(error => feedback(form, error.message, true));
    }
    if (!preferences) byId("settings").hidden = true;
}

if (byId("settings")) byId("settings").onclick = openSettings;
if (byId("manage-profile")) byId("manage-profile").onclick = () => {
    if (preferences) preferences.close();
    show("editor");
    byId("settings").hidden = false;
    view("public");
    byId("profile").elements.name.focus();
};
if (redeeming) show("account");
else api("me").then(data => {
    edit(data);
    if (mode === "account") openSettings();
    if (mode === "plan") goPlan();
    authMessage();
}).catch(err => {
    show("account");
    if (err.status === 401 || authError) authMessage();
    else byId("notice").textContent = err.message;
});

const offers = {pro:"Pro · $15 / month",founding:"Founding member · $99 for one year",pack:"3 résumé credits · $9.99"};
const metrics = {public:"Public questions",visitor_resume:"Visitor résumé previews",knowledge:"Knowledge drafts",resume:"Private résumés",private:"Coaching and job fit",interview:"Interview turns"};
const formatDay = timestamp => new Date(timestamp*1000).toLocaleDateString();

function showUsage(container,data) {
    container.replaceChildren();
    for (const [kind,title] of Object.entries(metrics)) {
        const used = data.usage[kind] || 0;
        const cap = data.limits[kind];
        const label = document.createElement("label");
        label.textContent = title + (cap ? " · " + used + " / " + cap : " · Pro");
        if (cap) {
            const bar = document.createElement("progress");
            bar.max = cap;
            bar.value = used;
            label.append(bar);
        }
        container.append(label);
    }
}

function paymentAction(label,path,parent) {
    const button = document.createElement("button");
    button.textContent = label;
    parent.append(button);
    button.onclick = async () => {
        button.disabled = true;
        try {
            const data = await api("billing/"+path,"POST");
            location.assign(data.url);
        } catch (err) {
            byId("billing-error").textContent = err.message;
            button.disabled = false;
        }
    };
}

let billingRequest;
async function refreshBilling() {
    if (billingRequest) return;
    const request = api("billing");
    billingRequest = request;
    try {
        const data = await request;
        if (request === billingRequest) renderBilling(data);
    } catch (error) {
        if (request !== billingRequest) return;
        billingRequest = null;
        byId("settings-message").textContent = error.message;
    }
}

function renderBilling(data) {
    byId("billing-error").textContent="";
    byId("level").textContent = data.founding ? "Founding member" : data.pro ? "Entrupe Pro" : "Entrupe Free";
    byId("price").textContent = data.pro ? (data.cancel || data.founding ? "Access ends " : "$15 monthly · Next renewal ") + formatDay(data.expires) : "$0 per month";
    byId("credit").textContent = "Extra résumé credits: " + data.credits + " · Only you can use these.";
    byId("founders").textContent = data.seats + " of 100 founding places available at $99. One year of Pro, no automatic renewal.";
    const actions = byId("offers");
    actions.replaceChildren();
    byId("availability").textContent = !data.payments ? "Paid plans are in preview. Checkout is not open yet." :
        data.payments==="test" ? "Stripe test mode · Use test cards only." :
        data.founding || data.cancel ? "Your plan won’t renew automatically." : "Monthly Pro renews until canceled. Credit packs are one-time purchases.";
    byId("plan-description").hidden = data.pro;
    byId("plan-description").textContent = "Pro includes higher usage limits, career tools, analytics and custom branding.";
    byId("founders").hidden = data.pro || !data.seats;

    if (data.complimentary) {
        byId("price").textContent = "Complimentary · No expiration";
        byId("availability").textContent = "Monthly usage limits apply.";
    }
    if (data.payments && !data.complimentary) {
        for (const [sku,label] of Object.entries(offers)) {
            if (sku !== "pack" && data.pro || sku==="founding" && !data.seats) continue;
            paymentAction(label,"checkout/"+sku,actions);
        }
        if (data.customer) paymentAction("Billing history · Manage or cancel","portal",actions);
    }
    const history = byId("receipts");
    history.replaceChildren();
    for (const order of data.history) {
        const row = document.createElement("p");
        row.textContent = formatDay(order.created)+" · "+offers[order.sku]+" · "+order.status;
        history.append(row);
    }
    byId("referral").value = data.referral;
    byId("copy-referral").disabled = !data.referral;
    byId("ref-count").textContent = data.referrals + (data.referrals === 1 ? " account" : " accounts") + " joined from your link.";
    byId("brand-form").hidden = !data.pro;
    byId("brand-input").defaultValue = data.brand || "";
    showUsage(byId("meters"),data);
    byId("stats").textContent = data.analytics ?
        data.analytics.threads+" conversation threads · "+data.analytics.questions+" public questions this month" :
        "Pro includes public conversation analytics and custom footer branding.";
    const params = new URLSearchParams(location.search);
    if (params.get("checkout")==="success" && !data.pro && !data.credits)
        byId("billing-error").textContent = "Waiting for Stripe confirmation. Close and reopen Settings to refresh.";
}
byId("brand-form").onsubmit = async event => {
    event.preventDefault();
    try {
        const label = byId("brand-input").value;
        await api("billing/brand", "PUT", {label});
        byId("brand-input").defaultValue = label;
        feedback(event.target, "Footer updated.");
    } catch (err) { feedback(event.target, err.message, true); }
};
function goPlan() {
    if (!preferences.open) openSettings();
    selectPane("Plan");
}
byId("copy-referral").onclick = async () => {
    const link = byId("referral");
    try {
        await navigator.clipboard.writeText(link.value);
        byId("settings-message").textContent = "Referral link copied.";
    } catch {
        link.select();
        byId("settings-message").textContent = "Select Copy to copy your referral link.";
    }
};
byId("compare-plan").onclick = goPlan;

const toolKind = byId("tool-kind");
const taskField = byId("task-input");
const taskStatus = byId("task-info");
const taskOutput = byId("task-result");
const drafts = new Map();
const tools = {
    resume: ["Paste the job description", "Create résumé"],
    fit: ["Paste the job description", "Analyze job fit"],
    interview: ["Describe a project you recently completed", "Start interview"],
    coach: ["What would you like to work on?", "Ask coach"]
};

function renderTask() {
    const kind = toolKind.value;
    const draft = drafts.get(kind) || {};
    const ongoing = kind === "interview" && draft.result;
    byId("draft-label").hidden = byId("draft-name").disabled = kind !== "resume";
    taskField.value = draft.input || "";
    taskField.placeholder = ongoing ? "Answer the latest question" : tools[kind][0];
    taskField.minLength = ongoing ? 1 : 5;
    byId("run-task").textContent = ongoing ? "Send answer" : tools[kind][1];
    byId("restart-task").hidden = !ongoing;
    byId("reopen").hidden = !draft.resume;
    byId("append-answer").hidden = !draft.result || draft.copied;
    byId("append-answer").textContent = ongoing ? "Copy my answers to Knowledge draft" : "Copy result to Knowledge draft";
    taskStatus.textContent = "";
    taskOutput.replaceChildren();
    // Treat model text as untrusted. Render emphasis with DOM nodes only.
    const text = (draft.result || "").replace(/^#{1,6} (.+)$/gm, "**$1**");
    for (const part of text.split(/(\*\*[^*\n]+\*\*)/g)) {
        if (!part) continue;
        if (part.startsWith("**") && part.endsWith("**")) {
            const bold = document.createElement("strong");
            bold.textContent = part.slice(2,-2);
            taskOutput.append(bold);
        } else taskOutput.append(part);
    }
}
toolKind.onchange = renderTask;
taskField.oninput = () => {
    drafts.set(toolKind.value, {...drafts.get(toolKind.value), input:taskField.value});
};
byId("restart-task").onclick = () => {
    drafts.delete("interview");
    renderTask();
    taskField.focus();
};
function openDraft() {
    const draft = drafts.get("resume");
    byId("preview").classList.remove("mobile-ready");
    previewResume(draft.resume,draft.profile);
    byId("preview").classList.add("mobile-ready");
}
byId("reopen").onclick = openDraft;
byId("career-form").onsubmit = async event => {
    event.preventDefault();
    const kind = toolKind.value;
    const draft = drafts.get(kind) || {};
    const input = taskField.value.trim();
    const source = knowledge.value.trim() || background.value.trim();
    const name = byId("draft-name").value.trim();
    if (source.length < 20) {
        taskStatus.textContent = "Add your experience in Knowledge or Portfolio first.";
        return;
    }
    if (kind === "resume" && !name) {
        taskStatus.textContent = "Enter a name for this résumé.";
        return;
    }
    const interview = kind === "interview";
    const prompt = interview ? [draft.result, "You: "+input].filter(Boolean).join("\n\n") : input;
    if (!input || prompt.length > 16000) {
        taskStatus.textContent = !input ? "Enter a question or answer." : "Copy your answers and start a new interview.";
        return;
    }
    const controls = ["run-task","tool-kind","task-input","restart-task","append-answer","reopen","draft-name"];
    controls.forEach(id=>byId(id).disabled=true);
    taskStatus.textContent = "Working…";
    try {
        const result = await api("studio/career","POST",{kind,prompt,background:source,...(kind==="resume"?{name}:{})});
        if (result.resume) {
            drafts.set(kind,{input,resume:result.resume,profile:{...current}});
        } else if (interview) {
            drafts.set(kind,{result:prompt+"\n\nInterviewer: "+result.response,answers:[...(draft.answers||[]),input]});
        } else drafts.set(kind,{input,result:result.response});
        renderTask();
        if (result.resume) openDraft();
        taskStatus.textContent = interview ? "Answer below or copy your notes for review." : "Review before sharing.";
    } catch (err) {
        taskStatus.textContent = err.message;
    } finally {
        controls.forEach(id=>byId(id).disabled=false);
        byId("draft-name").disabled = kind !== "resume";
    }
};
byId("append-answer").onclick = () => {
    const draft = drafts.get(toolKind.value);
    const text = draft.answers ? draft.answers.join("\n") : draft.result.trim();
    const combined = [knowledge.value, text].filter(Boolean).join("\n\n");
    if (combined.length > 24000) {
        taskStatus.textContent="Not enough space. Copy the relevant details into Knowledge.";
        return;
    }
    knowledge.value = combined;
    draft.answers = [];
    draft.copied = true;
    dirty();
    renderTask();
    view("notes");
};
