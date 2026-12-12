import { Api, ApiError } from "./api.js";
import { fill, h } from "./dom.js";
import { LANGUAGES, detectLanguage, getLanguage, setLanguage, t } from "./i18n.js";
import { gemLoader, icon } from "./icons.js";
import { parseBlocks } from "./markdown.js";
import { timelinePanel, updatesPanel } from "./timeline.js";
import { DEFAULT_SERVER, POLL_IDLE_MS, POLL_INDEXING_MS, POLL_SETUP_MS, SUGGESTIONS } from "./config.js";

const root = document.getElementById("app");
const api = new Api();
let store = { token: "", email: "", activeId: null, lang: "" };

/* ---------- small helpers ---------- */

let uid = 0;
function field(label, props = {}) {
  const id = `f${++uid}`;
  const input = h("input", { id, ...props });
  return { node: h("div", { class: "field" }, h("label", { for: id }, label), input), input };
}

async function save(patch) {
  store = { ...store, ...patch };
  await chrome.storage.local.set(patch);
}

let toastTimer;
function toast(text) {
  const el = document.getElementById("toast");
  el.textContent = text;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), 4500);
}

// Each view gets an id; background polling stops when another view replaces it.
let viewId = 0;
function mount(node) {
  viewId++;
  root.replaceChildren(node);
  return viewId;
}

function every(id, delay, task) {
  const tick = async () => {
    if (id !== viewId) return;
    try { await task(); } catch { /* the next tick retries */ }
    if (id === viewId) setTimeout(tick, typeof delay === "function" ? delay() : delay);
  };
  setTimeout(tick, typeof delay === "function" ? delay() : delay);
}

async function ensureServer() {
  const origin = new URL(DEFAULT_SERVER).origin;
  const origins = [`${origin}/*`];
  // request() must run inside the user's click, so this is called first in handlers.
  if (!(await chrome.permissions.contains({ origins })) && !(await chrome.permissions.request({ origins }))) {
    throw new Error(t("Access to the server was not allowed."));
  }
  api.server = origin;
}

function busy(button, label, on) {
  button.disabled = on;
  if (on) { button.dataset.label = button.textContent; button.textContent = label; }
  else if (button.dataset.label) button.textContent = button.dataset.label;
}

function backLink(onclick, label = t("Back")) {
  return h("button", { class: "link back", type: "button", onclick }, icon("back", 16), label);
}

/* ---------- onboarding ---------- */

function welcomeView() {
  const create = h("button", { class: "btn primary wide" }, t("Create account"));
  const login = h("button", { class: "btn wide" }, t("I already have an account"));

  create.addEventListener("click", async () => {
    busy(create, t("Connecting…"), true);
    try {
      await ensureServer();
      let config;
      try {
        config = await api.authConfig();
      } catch (error) {
        // A server older than this extension has no /auth/config: let the user try an invite code anyway.
        if (error.status !== 404 && error.status !== 405) throw error;
        config = { invite_required: null };
      }
      registerView(config);
    } catch (error) {
      toast(error.message);
      busy(create, "", false);
    }
  });
  login.addEventListener("click", async () => {
    try { await ensureServer(); loginView(); } catch (error) { toast(error.message); }
  });

  mount(h("div", { class: "page welcome" },
    h("img", { src: "assets/wordmark.png", class: "wordmark", alt: "SHARD" }),
    h("h1", {}, t("Copilot that lives in your university site")),
    h("div", { class: "actions" }, create, login)));
}

function registerView(config) {
  const email = field(t("Email"), { type: "email", autocomplete: "username", required: true });
  const password = field(t("Choose a password (8+ characters)"), { type: "password", autocomplete: "new-password", minlength: "8", required: true });
  const url = field(t("Moodle address"), { type: "url", placeholder: "https://moodle.university.edu", required: true });
  const login = field(t("Moodle login"), { autocomplete: "off", required: true });
  const pass = field(t("Moodle password"), { type: "password", autocomplete: "off", required: true });
  const invite = config.invite_required === false ? null
    : field(config.invite_required ? t("Invite code") : t("Invite code (if you were given one)"), { autocomplete: "off", required: config.invite_required === true });
  const error = h("p", { class: "error", role: "alert" });
  const submit = h("button", { class: "btn primary wide", type: "submit" }, t("Create account"));

  const form = h("form", { class: "page", novalidate: true },
    backLink(welcomeView),
    h("h2", {}, t("Create your account")),
    h("p", { class: "eyebrow section-label" }, t("01 / Your account")), email.node, password.node,
    h("p", { class: "eyebrow section-label" }, t("02 / Your Moodle")), url.node, login.node, pass.node,
    h("p", { class: "note" }, t("Your Moodle password is stored encrypted on the server and used only to download your course files.")),
    invite && h("p", { class: "eyebrow section-label" }, t("03 / Invitation")), invite?.node,
    error, submit);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.textContent = "";
    if (!email.input.value.includes("@")) return (error.textContent = t("Enter a valid email address."));
    if (password.input.value.length < 8) return (error.textContent = t("The password needs at least 8 characters."));
    if (!/^https?:\/\//i.test(url.input.value.trim())) return (error.textContent = t("The Moodle address must start with https://"));
    if (!login.input.value.trim() || !pass.input.value) return (error.textContent = t("Enter your Moodle login and password."));

    busy(submit, t("Creating account…"), true);
    try {
      await api.register({
        email: email.input.value.trim(),
        app_password: password.input.value,
        moodle_url: url.input.value.trim(),
        moodle_login: login.input.value.trim(),
        moodle_pass: pass.input.value,
        invite_code: invite ? invite.input.value.trim() : undefined,
      });
      api.token = await api.login(email.input.value.trim(), password.input.value);
      await save({ token: api.token, email: email.input.value.trim().toLowerCase(), activeId: null });
      setupView(await api.me());
    } catch (err) {
      error.textContent =
        err.status === 409 ? t("This email is already registered. Go back and log in instead.")
        : err.status === 403 ? t("The invite code is not valid.")
        : err.message;
      busy(submit, "", false);
    }
  });
  mount(form);
}

function loginView() {
  const email = field(t("Email"), { type: "email", autocomplete: "username", required: true, value: store.email });
  const password = field(t("Password"), { type: "password", autocomplete: "current-password", required: true });
  const error = h("p", { class: "error", role: "alert" });
  const submit = h("button", { class: "btn primary wide", type: "submit" }, t("Log in"));

  const form = h("form", { class: "page" },
    backLink(welcomeView),
    h("h2", {}, t("Welcome back")), email.node, password.node, error, submit);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.textContent = "";
    busy(submit, t("Logging in…"), true);
    try {
      await ensureServer();
      api.token = await api.login(email.input.value.trim(), password.input.value);
      await save({ token: api.token, email: email.input.value.trim().toLowerCase() });
      await start();
    } catch (err) {
      error.textContent = err.status === 401 ? t("Wrong email or password.") : err.message;
      busy(submit, "", false);
    }
  });
  mount(form);
}

const STEPS = ["Account created", "Connecting to Moodle", "Downloading your course files", "Indexing files for search"];

function setupStage(me) {
  const { status, indexing } = me;
  if (status === "action_required" || status === "error") return { failed: status };
  if (status === "pending" || status === "authenticating") return { step: 1 };
  if (status === "syncing") return { step: 2 };
  return indexing.remaining > 0 || indexing.total === 0 ? { step: 3 } : { step: 4 };
}

function reconnectForm(failed, onDone) {
  const url = field(t("Moodle address"), { type: "url", required: true });
  const login = field(t("Moodle login"), { autocomplete: "off", required: true });
  const pass = field(t("Moodle password"), { type: "password", autocomplete: "off", required: true });
  const error = h("p", { class: "error", role: "alert" });
  const submit = h("button", { class: "btn primary wide", type: "submit" }, t("Try again"));
  const form = h("form", { class: "card" },
    h("p", { class: "eyebrow" }, t("Connection problem")),
    h("h3", {}, failed === "action_required" ? t("Moodle didn't accept these details") : t("Downloading your files failed")),
    h("p", {}, failed === "action_required"
      ? t("Check the address, login and password, then try again.")
      : t("Moodle may be unavailable right now. You can try again.")),
    url.node, login.node, pass.node, error, submit);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    busy(submit, t("Connecting…"), true);
    try {
      await api.reconnectMoodle({ moodle_url: url.input.value.trim(), moodle_login: login.input.value.trim(), moodle_pass: pass.input.value });
      onDone();
    } catch (err) {
      error.textContent = err.message;
      busy(submit, "", false);
    }
  });
  return form;
}

function setupView(me) {
  const stepsEl = h("ul", { class: "steps" });
  const actionEl = h("div");
  const noteEl = h("p", { class: "note", hidden: true }, t("You can already ask questions. Answers get better as more files are indexed."));
  const id = mount(h("div", { class: "page" }, h("p", { class: "eyebrow" }, t("First-time setup")), h("h2", {}, t("Setting things up")),
    h("p", { class: "lead" }, t("This takes a few minutes the first time. You can close this panel; it continues on the server.")),
    stepsEl, actionEl, noteEl));

  // The action area is only rebuilt when it changes, so polling never wipes what the user is typing.
  let actionKey = null;
  const setAction = (key, build) => {
    if (key === actionKey) return;
    actionKey = key;
    fill(actionEl, key ? build() : null);
  };

  const render = (current) => {
    const stage = setupStage(current);
    if (stage.step === 4) return start();
    const items = STEPS.map((label, index) => {
      const state = stage.failed ? (index < 1 ? "done" : index === 1 ? "failed" : "todo")
        : index < stage.step ? "done" : index === stage.step ? "active" : "todo";
      const extra = state === "active" && index === 3 && current.indexing.total
        ? ` (${current.indexing.completed + current.indexing.failed}/${current.indexing.total})` : "";
      return h("li", { class: `step ${state}` }, h("span", { class: "dot", "aria-hidden": "true" }), t(label) + extra);
    });
    fill(stepsEl, items);
    if (stage.failed) {
      setAction(`failed:${stage.failed}`, () => reconnectForm(stage.failed, () => render({ ...current, status: "pending" })));
    } else if (stage.step === 3 && current.status === "active") {
      setAction("start", () => h("button", { class: "btn primary wide", onclick: () => start() }, t("Start chatting now")));
    } else {
      setAction(null);
    }
    noteEl.hidden = stage.step !== 3;
  };
  render(me);
  every(id, POLL_SETUP_MS, async () => render(await api.me()));
}

/* ---------- chat ---------- */

function inlineNodes(parts) {
  return parts.map((part) => {
    if (part.t === "b") return h("strong", {}, part.v);
    if (part.t === "i") return h("em", {}, part.v);
    if (part.t === "code") return h("code", {}, part.v);
    if (part.t === "a") return h("a", { href: part.href, target: "_blank", rel: "noopener noreferrer" }, part.v);
    return part.v;
  });
}

// Indented items become real nested lists, each with its own bullet or number style.
function listNode(items) {
  const root = h(items[0].ordered ? "ol" : "ul");
  const stack = [{ depth: items[0].depth, list: root }];
  let lastItem = null;
  for (const item of items) {
    while (stack.length > 1 && item.depth < stack.at(-1).depth) stack.pop();
    if (item.depth > stack.at(-1).depth && lastItem) {
      const sub = h(item.ordered ? "ol" : "ul");
      lastItem.append(sub);
      stack.push({ depth: item.depth, list: sub });
    }
    lastItem = h("li", {}, inlineNodes(item.inline));
    stack.at(-1).list.append(lastItem);
  }
  return root;
}

function markdownNode(text) {
  return h("div", { class: "md" }, parseBlocks(text).map((block) => {
    if (block.t === "h") return h(`h${Math.min(block.level + 2, 6)}`, {}, inlineNodes(block.inline));
    if (block.t === "code") return h("pre", {}, h("code", {}, block.v));
    if (block.t === "list") return listNode(block.items);
    return h("p", {}, inlineNodes(block.inline));
  }));
}

// The server names a fresh conversation in English until the first question gives it a title.
const conversationTitle = (conversation) => (conversation.title === "New conversation" ? t("New conversation") : conversation.title);

const GROUPS = ["Today", "Yesterday", "Previous 7 days", "Older"];
function groupOf(updatedAt) {
  const then = new Date(updatedAt.replace(" ", "T") + "Z");
  const days = Math.floor((Date.now() - then.getTime()) / 86400000);
  return days < 1 ? 0 : days < 2 ? 1 : days < 7 ? 2 : 3;
}

function chatView(me) {
  const chat = { me, conversations: [], messages: [], busy: false };

  const title = h("span", { class: "title" }, t("New chat"));
  const banner = h("div", { class: "banner", hidden: true });
  const list = h("div", { class: "messages", role: "log", "aria-live": "polite" });
  const input = h("textarea", { rows: "1", placeholder: t("Ask about your courses…"), "aria-label": t("Message") });
  const sendBtn = h("button", { class: "send", type: "submit", "aria-label": t("Send"), disabled: true }, icon("send", 18));
  const drawer = h("aside", { class: "drawer", hidden: true, "aria-label": t("Conversations") });
  const backdrop = h("div", { class: "backdrop", hidden: true });

  const closeOverlays = () => { drawer.hidden = backdrop.hidden = true; };
  const scrollDown = () => { list.scrollTop = list.scrollHeight; };

  /* messages */
  function messageNode(message) {
    if (message.pending) {
      return h("div", { class: "msg assistant", role: "status", "aria-label": t("Thinking") },
        h("div", { class: "thinking" }, gemLoader(), h("span", { class: "shimmer" }, t("Thinking…"))));
    }
    if (message.error) {
      return h("div", { class: "msg error" }, message.error,
        message.retry ? h("button", { class: "link", onclick: () => retry(message.retry) }, t("Retry")) : null);
    }
    if (message.role === "user") return h("div", { class: "msg user" }, message.content);
    const label = h("span", {}, t("Copy"));
    const copy = h("button", { class: "link small", type: "button" }, icon("copy", 14), label);
    copy.addEventListener("click", async () => {
      await navigator.clipboard.writeText(message.content);
      label.textContent = t("Copied");
      setTimeout(() => (label.textContent = t("Copy")), 1500);
    });
    return h("div", { class: "msg assistant" }, markdownNode(message.content), h("div", { class: "actions" }, copy));
  }

  function renderMessages() {
    if (!chat.messages.length) {
      list.replaceChildren(h("div", { class: "empty" },
        h("img", { src: "assets/gem.svg", class: "gem", alt: "" }),
        h("h2", {}, t("Ask about your courses")),
        h("p", { class: "lead" }, t("Their structure, their rules, or any topic from your materials.")),
        SUGGESTIONS.map((suggestion) => h("button", { class: "chip", onclick: () => send(t(suggestion)) }, t(suggestion), icon("arrow", 16)))));
    } else {
      list.replaceChildren(...chat.messages.map(messageNode));
    }
    scrollDown();
  }

  function setBusy(on) {
    chat.busy = on;
    sendBtn.disabled = on || !input.value.trim();
  }

  async function send(text) {
    text = text.trim();
    if (!text || chat.busy) return;
    setBusy(true);
    input.value = "";
    autosize();
    chat.messages.push({ role: "user", content: text }, { pending: true });
    renderMessages();
    try {
      if (!store.activeId) {
        const { conversation_id } = await api.createConversation();
        await save({ activeId: conversation_id });
      }
      const reply = await api.send(store.activeId, text);
      chat.messages.splice(-1, 1, { role: "assistant", content: reply.content });
      refreshConversations();
    } catch (error) {
      chat.messages.splice(-1, 1, { error: error.message, retry: text });
    }
    renderMessages();
    setBusy(false);
    input.focus();
  }

  function retry(text) {
    // Drop the failed attempt (error bubble and the question before it), then ask again.
    chat.messages.splice(-2, 2);
    send(text);
  }

  /* conversations */
  async function refreshConversations() {
    chat.conversations = await api.conversations();
    const active = chat.conversations.find((c) => c.id === store.activeId);
    chatTitle = active ? conversationTitle(active) : t("New chat");
    paintTitle();
    if (!drawer.hidden && !drawer.querySelector("input.rename")) renderDrawer();
  }

  async function openConversation(id) {
    closeOverlays();
    await save({ activeId: id });
    try {
      chat.messages = (await api.messages(id)).map((m) => ({ role: m.role, content: m.content }));
    } catch (error) {
      if (error.status !== 404) toast(error.message);
      return newChat();
    }
    renderMessages();
    refreshConversations();
  }

  async function newChat() {
    closeOverlays();
    await save({ activeId: null });
    chat.messages = [];
    chatTitle = t("New chat");
    paintTitle();
    renderMessages();
    input.focus();
  }

  function conversationRow(conversation) {
    const open = h("button", { class: `row-title${conversation.id === store.activeId ? " current" : ""}` }, conversationTitle(conversation));
    open.addEventListener("click", () => openConversation(conversation.id));
    const rename = h("button", { class: "icon-btn", title: t("Rename"), "aria-label": t("Rename") }, icon("edit", 15));
    const remove = h("button", { class: "icon-btn", title: t("Delete"), "aria-label": t("Delete") }, icon("trash", 15));
    const row = h("div", { class: "row" }, open, rename, remove);

    rename.addEventListener("click", () => {
      const edit = h("input", { class: "rename", value: conversationTitle(conversation), maxlength: "120", "aria-label": t("Conversation name") });
      let done = false;
      const finish = async (apply) => {
        if (done) return;
        done = true;
        const name = edit.value.trim();
        edit.remove();
        if (apply && name && name !== conversationTitle(conversation)) {
          try { await api.rename(conversation.id, name); } catch (error) { toast(error.message); }
        }
        refreshConversations();
      };
      edit.addEventListener("keydown", (e) => { if (e.key === "Enter") finish(true); if (e.key === "Escape") finish(false); });
      edit.addEventListener("blur", () => finish(true));
      row.replaceChildren(edit);
      edit.focus();
      edit.select();
    });

    let armed;
    remove.addEventListener("click", async () => {
      if (!armed) {
        armed = setTimeout(() => { armed = null; fill(remove, icon("trash", 15)); remove.classList.remove("danger"); }, 3000);
        fill(remove, t("Delete?"));
        remove.classList.add("danger");
        return;
      }
      clearTimeout(armed);
      try {
        await api.remove(conversation.id);
        if (conversation.id === store.activeId) await newChat();
        refreshConversations();
      } catch (error) { toast(error.message); }
    });
    return row;
  }

  function renderDrawer() {
    const newBtn = h("button", { class: "btn primary wide", onclick: newChat }, icon("plus", 16), t("New chat"));
    const groups = GROUPS.map((name, index) => {
      const items = chat.conversations.filter((c) => groupOf(c.updated_at) === index);
      return items.length ? h("section", {}, h("h4", { class: "eyebrow" }, t(name)), items.map(conversationRow)) : null;
    });
    fill(drawer,
      h("div", { class: "drawer-head" }, h("span", { class: "eyebrow" }, t("Conversations")),
        h("button", { class: "icon-btn", "aria-label": t("Close"), onclick: closeOverlays }, icon("close", 16))),
      newBtn,
      chat.conversations.length ? groups : h("p", { class: "note" }, t("No conversations yet.")));
  }

  /* tabs: chat, timeline, updates */
  const refreshBadge = () => chrome.runtime.sendMessage({ type: "check-deadlines" }).catch(() => {});
  const timeline = timelinePanel({ api, toast, onChange: refreshBadge, onAsk: async (text) => { await showTab("chat"); await newChat(); send(text); } });
  const updates = updatesPanel({ api, toast });
  const disclaimer = h("p", { class: "disclaimer" }, t("AI can make mistakes. Check important details in your course materials."));
  const newBtn = h("button", { class: "icon-btn", "aria-label": t("New chat"), title: t("New chat"), onclick: newChat }, icon("plus"));
  const badge = h("span", { class: "badge", hidden: true });
  const tabButtons = {};
  const TABS = [["chat", t("Chat")], ["timeline", t("Timeline")], ["updates", t("Updates")]];
  const tabs = h("nav", { class: "tabs", role: "tablist" }, TABS.map(([key, label]) => {
    tabButtons[key] = h("button", { class: "tab", role: "tab", type: "button", onclick: () => showTab(key) }, label, key === "updates" ? badge : null);
    return tabButtons[key];
  }));
  let chatTitle = t("New chat");
  let tab = "chat";
  const paintTitle = () => { title.textContent = tab === "chat" ? chatTitle : TABS.find(([key]) => key === tab)[1]; };
  const setBadge = (count) => { badge.textContent = count > 9 ? "9+" : String(count); badge.hidden = !count; };

  async function showTab(next) {
    tab = next;
    paintTitle();
    for (const [key] of TABS) tabButtons[key].setAttribute("aria-selected", String(key === next));
    list.hidden = form.hidden = disclaimer.hidden = next !== "chat";
    menuBtn.hidden = newBtn.hidden = next !== "chat";
    timeline.node.hidden = next !== "timeline";
    updates.node.hidden = next !== "updates";
    closeOverlays();
    if (next === "timeline") await timeline.load();
    if (next === "updates") {
      await updates.load();
      // Left unread while shown so new items stand out; cleared once seen.
      api.readUpdates().then(() => setBadge(0)).catch(() => {});
    }
    if (next === "chat") input.focus();
  }

  /* header buttons */
  const menuBtn = h("button", { class: "icon-btn", "aria-label": t("Conversations"), title: t("Conversations"), onclick: () => {
    renderDrawer();
    drawer.hidden = backdrop.hidden = false;
    refreshConversations().catch((error) => toast(error.message));
  } }, icon("menu"));
  const settingsBtn = h("button", { class: "icon-btn", "aria-label": t("Settings"), title: t("Settings"), onclick: () => settingsView(chat.me) }, icon("sliders"));
  backdrop.addEventListener("click", closeOverlays);

  /* composer */
  function autosize() {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 140)}px`;
  }
  input.addEventListener("input", () => { autosize(); sendBtn.disabled = chat.busy || !input.value.trim(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(input.value); }
  });
  const form = h("form", { class: "composer" }, input, sendBtn);
  form.addEventListener("submit", (e) => { e.preventDefault(); send(input.value); });

  document.onkeydown = (e) => { if (e.key === "Escape") closeOverlays(); };

  /* status banner */
  function updateBanner() {
    const { status, indexing } = chat.me;
    if (status === "action_required" || status === "error") {
      banner.replaceChildren(t("Moodle isn't connected. "),
        h("button", { class: "link", onclick: () => setupView(chat.me) }, t("Fix connection")));
      banner.hidden = false;
    } else if (status !== "active") {
      banner.textContent = t("Connecting to Moodle and downloading your files…");
      banner.hidden = false;
    } else if (indexing.remaining > 0) {
      banner.textContent = t("Indexing your files ({done}/{total}). Answers may be incomplete for now.", { done: indexing.completed + indexing.failed, total: indexing.total });
      banner.hidden = false;
    } else {
      banner.hidden = true;
    }
  }

  const id = mount(h("div", { class: "chat" },
    h("header", { class: "bar" }, menuBtn, title,
      newBtn, settingsBtn),
    tabs, banner, list, timeline.node, updates.node, form,
    disclaimer,
    backdrop, drawer));

  updateBanner();
  showTab("chat");
  refreshBadge();
  api.updates().then((data) => setBadge(data.unread)).catch(() => {});
  every(id, () => (chat.me.indexing.remaining > 0 || chat.me.status !== "active" ? POLL_INDEXING_MS : POLL_IDLE_MS),
    async () => {
      chat.me = await api.me();
      updateBanner();
      if (tab === "timeline") await timeline.load();
      if (tab !== "updates") setBadge((await api.updates()).unread);
    });

  (async () => {
    renderMessages();
    try { await refreshConversations(); } catch { /* shown by the banner/toast on next action */ }
    if (store.activeId) await openConversation(store.activeId);
    input.focus();
  })();
}

/* ---------- confirmations and settings ---------- */

// An "are you sure?" window. Resolves true only if the user confirms; Escape, the backdrop and Cancel all decline.
function confirmAction({ title, text, confirm, danger = false }) {
  return new Promise((resolve) => {
    const previous = document.activeElement;
    const cancelBtn = h("button", { class: "btn", type: "button" }, t("Cancel"));
    const okBtn = h("button", { class: `btn ${danger ? "danger" : "primary"}`, type: "button" }, confirm);
    const backdrop = h("div", { class: "modal-backdrop" },
      h("div", { class: "modal", role: "alertdialog", "aria-modal": "true", "aria-labelledby": "modal-title", "aria-describedby": "modal-text" },
        h("h3", { id: "modal-title" }, title),
        h("p", { id: "modal-text" }, text),
        h("div", { class: "modal-actions" }, cancelBtn, okBtn)));

    const onKey = (event) => {
      if (event.key === "Escape") { event.stopPropagation(); close(false); }
    };
    const close = (answer) => {
      document.removeEventListener("keydown", onKey, true);
      backdrop.remove();
      previous?.focus?.();
      resolve(answer);
    };
    document.addEventListener("keydown", onKey, true);
    backdrop.addEventListener("click", (event) => { if (event.target === backdrop) close(false); });
    cancelBtn.addEventListener("click", () => close(false));
    okBtn.addEventListener("click", () => close(true));
    document.body.append(backdrop);
    cancelBtn.focus();
  });
}

function settingsView(me) {
  const languages = h("div", { class: "segs", role: "group", "aria-label": t("Language") }, LANGUAGES.map(([code, name]) =>
    h("button", { class: "seg", type: "button", lang: code, "aria-pressed": String(getLanguage() === code), onclick: async () => {
      setLanguage(code);
      await save({ lang: code });
      settingsView(me);
    } }, name)));
  const sync = h("button", { class: "btn wide", type: "button" }, t("Re-sync course materials"));
  const credentials = h("button", { class: "btn wide", type: "button" }, t("Change credentials and reconnect"));

  sync.addEventListener("click", async () => {
    const ok = await confirmAction({
      title: t("Re-sync course materials?"),
      text: t("SHARD will check Moodle for new and changed files and index them. This can take several minutes, and answers may be incomplete until it finishes."),
      confirm: t("Re-sync"),
    });
    if (!ok) return;
    busy(sync, t("Starting…"), true);
    try {
      await api.syncNow();
      toast("Re-sync started. You can keep chatting meanwhile.");
    } catch (error) {
      toast(error.message);
    }
    busy(sync, "", false);
  });

  credentials.addEventListener("click", async () => {
    const ok = await confirmAction({
      title: t("Change Moodle credentials?"),
      text: t("You'll enter new Moodle details and SHARD will reconnect with them. Files already downloaded and your conversations are kept."),
      confirm: t("Continue"),
    });
    if (ok) credentialsView(me);
  });

  mount(h("div", { class: "page" },
    backLink(() => start(), t("Back to chat")),
    h("h2", {}, t("Settings")),
    h("div", { class: "card" }, h("p", { class: "eyebrow" }, t("Account")), h("p", { class: "lead" }, store.email || me.email)),
    h("div", { class: "card" }, h("p", { class: "eyebrow" }, t("Language")), languages),
    h("div", { class: "card" }, h("p", { class: "eyebrow" }, "Moodle"), sync, credentials),
    h("button", { class: "btn danger wide", onclick: () => logout() }, t("Log out"))));
}

function credentialsView(me) {
  const url = field(t("Moodle address"), { type: "url", placeholder: "https://moodle.university.edu", required: true, value: me.moodle_url || "" });
  const login = field(t("Moodle login"), { autocomplete: "off", required: true, value: me.moodle_login || "" });
  const pass = field(t("Moodle password"), { type: "password", autocomplete: "off", required: true });
  const error = h("p", { class: "error", role: "alert" });
  const submit = h("button", { class: "btn primary wide", type: "submit" }, t("Save and reconnect"));

  const form = h("form", { class: "page" },
    backLink(() => settingsView(me), t("Back to settings")),
    h("h2", {}, t("Change credentials")),
    url.node, login.node, pass.node,
    h("p", { class: "note" }, t("Files that are already downloaded stay. New files are fetched with the new details.")),
    error, submit);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.textContent = "";
    if (!/^https?:\/\//i.test(url.input.value.trim())) return (error.textContent = t("The Moodle address must start with https://"));
    busy(submit, t("Connecting…"), true);
    try {
      await api.reconnectMoodle({ moodle_url: url.input.value.trim(), moodle_login: login.input.value.trim(), moodle_pass: pass.input.value });
      setupView(await api.me());
    } catch (err) {
      error.textContent = err.message;
      busy(submit, "", false);
    }
  });
  mount(form);
}

/* ---------- session ---------- */

async function logout(message) {
  document.onkeydown = null;
  api.token = "";
  await save({ token: "", activeId: null });
  welcomeView();
  if (message) toast(t(message));
}

async function start() {
  try {
    const me = await api.me();
    me.status === "active" ? chatView(me) : setupView(me);
  } catch (error) {
    if (error.status === 401) return;
    mount(h("div", { class: "page center" }, h("h2", {}, t("Can't reach the server")), h("p", {}, error.message),
      h("button", { class: "btn primary wide", onclick: start }, t("Try again")),
      h("button", { class: "btn wide", onclick: () => logout() }, t("Log out"))));
  }
}

(async () => {
  store = { ...store, ...(await chrome.storage.local.get(["token", "email", "activeId", "lang"])) };
  setLanguage(store.lang || detectLanguage());
  api.server = new URL(DEFAULT_SERVER).origin;
  api.token = store.token;
  api.onUnauthorized = () => { if (api.token) logout("Your session expired. Please log in again."); };
  store.token ? start() : welcomeView();
})();
