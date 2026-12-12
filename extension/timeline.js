import { fill, h } from "./dom.js";
import { icon } from "./icons.js";
import { dateLocale, days, hours, minutes, t } from "./i18n.js";

const DAY = 86400;

const SECTIONS = ["overdue", "today", "week", "later"];
const sectionLabels = () => ({ overdue: t("Overdue"), today: t("Today"), week: t("Next 7 days"), later: t("Later") });

export function bucketOf(dueTs, nowTs) {
  const endOfToday = new Date(nowTs * 1000);
  endOfToday.setHours(23, 59, 59, 999);

  if (dueTs < nowTs) return "overdue";
  if (dueTs <= endOfToday.getTime() / 1000) return "today";
  return dueTs <= nowTs + 7 * DAY ? "week" : "later";
}

function distance(seconds) {
  const abs = Math.abs(seconds);
  if (abs < 3600) return minutes(Math.max(1, Math.round(abs / 60)));
  if (abs < DAY) return hours(Math.round(abs / 3600));
  return days(Math.round(abs / DAY));
}

export function relative(ts, nowTs) {
  return ts < nowTs ? t("{x} ago", { x: distance(nowTs - ts) }) : t("in {x}", { x: distance(ts - nowTs) });
}

function whenText(ts, nowTs) {
  const date = new Date(ts * 1000).toLocaleString(dateLocale(), {
    weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  });
  return `${date} · ${relative(ts, nowTs)}`;
}

const HUES = [210, 160, 35, 280, 0, 330, 95, 190];
// 2024-01-01 is a Monday
const weekdays = () => Array.from({ length: 7 }, (_, index) =>
  new Date(2024, 0, 1 + index).toLocaleDateString(dateLocale(), { weekday: "short" }));

// A stable colour per course, like calendar colours.
function hueOf(course) {
  let hash = 0;
  for (const char of course) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
  return HUES[hash % HUES.length];
}

const dayKey = (date) => `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;

const askAbout = (item) =>
  t('What do I need to do for "{title}" in {course}? Summarise the task and what I should prepare.', { title: item.title, course: item.course });

// Titles are stored in English by the server; the known prefixes are translated here.
function updateTitle(title) {
  for (const prefix of ["New deadline", "Deadline moved"]) {
    if (title.startsWith(`${prefix}: `)) return `${t(prefix)}: ${title.slice(prefix.length + 2)}`;
  }
  return title;
}

export function timelinePanel({ api, onAsk, onChange, toast }) {
  const node = h("section", { class: "panel", "aria-label": t("Timeline") });
  let data = null;
  let view = "month";
  let cursor = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
  let selected = dayKey(new Date());

  async function setDismissed(item, dismissed) {
    try {
      await api.dismissDeadline(item.id, dismissed);
      item.dismissed = dismissed;
      render();
      onChange?.();
    } catch (error) {
      toast(error.message);
    }
  }

  function row(item, nowTs, bucket) {
    const actions = [];

    if (item.dismissed) {
      actions.push(h("button", { class: "icon-btn", title: t("Show again"), "aria-label": t("Show again"), onclick: () => setDismissed(item, false) }, icon("restore", 15)));
    } else {
      if (!item.done) {
        actions.push(h("button", { class: "link small", type: "button", onclick: () => onAsk(askAbout(item)) }, t("Ask SHARD"), icon("arrow", 14)));
      }
      if (item.url) {
        actions.push(h("a", { class: "icon-btn", href: item.url, target: "_blank", rel: "noopener noreferrer", title: t("Open in Moodle"), "aria-label": t("Open in Moodle") }, icon("external", 15)));
      }
      actions.push(h("button", { class: "icon-btn", title: t("Hide"), "aria-label": t("Hide"), onclick: () => setDismissed(item, true) }, icon("close", 15)));
    }

    return h("article", { class: `deadline ${item.done ? "done" : bucket}`, style: `--hue:${hueOf(item.course)}` },
      h("span", { class: "mark" }, icon(item.kind === "quiz" ? "clock" : "file", 16)),
      h("div", { class: "info" },
        h("h4", {}, item.title),
        h("p", { class: "meta" }, item.course),
        h("p", { class: "when" }, item.done ? t("Submitted") : whenText(item.due_ts, nowTs)),
        h("div", { class: "acts" }, actions)));
  }

  function collapsible(label, items, nowTs) {
    if (!items.length) return null;
    return h("details", { class: "fold" },
      h("summary", { class: "eyebrow" }, `${label} (${items.length})`),
      items.map((item) => row(item, nowTs, "later")));
  }

  function listNodes() {
    const nowTs = Math.floor(Date.now() / 1000);
    const visible = data.items.filter((item) => !item.dismissed);
    const open = visible.filter((item) => !item.done);
    const groups = Object.fromEntries(SECTIONS.map((key) => [key, []]));
    for (const item of open) groups[bucketOf(item.due_ts, nowTs)].push(item);

    const soon = groups.today.length + groups.week.length;
    const summary = open.length
      ? [groups.overdue.length ? t("{n} overdue", { n: groups.overdue.length }) : null, t("{n} due in the next 7 days", { n: soon })].filter(Boolean).join(" · ")
      : null;

    return [
      summary ? h("p", { class: "eyebrow summary" }, summary) : null,
      open.length ? null : h("div", { class: "empty-panel" },
        h("h3", {}, data.synced_at ? t("Nothing due") : t("No deadlines yet")),
        h("p", { class: "note" }, data.synced_at
          ? t("Assignments and quizzes you still have to hand in will show up here. SHARD checks Moodle regularly.")
          : t("Deadlines appear after the first Moodle check, which runs when your files finish syncing."))),
      SECTIONS.map((key) => groups[key].length
        ? h("div", { class: `group ${key}` }, h("h4", { class: "eyebrow" }, sectionLabels()[key]), groups[key].map((item) => row(item, nowTs, key)))
        : null),
      collapsible(t("Done"), visible.filter((item) => item.done), nowTs),
      collapsible(t("Hidden"), data.items.filter((item) => item.dismissed), nowTs),
    ];
  }

  function monthNodes() {
    const nowTs = Math.floor(Date.now() / 1000);
    const byDay = new Map();
    for (const item of data.items.filter((entry) => !entry.dismissed)) {
      const key = dayKey(new Date(item.due_ts * 1000));
      byDay.set(key, [...(byDay.get(key) || []), item]);
    }

    const year = cursor.getFullYear();
    const month = cursor.getMonth();
    const offset = (cursor.getDay() + 6) % 7; // weeks start on Monday
    const weeks = Math.ceil((offset + new Date(year, month + 1, 0).getDate()) / 7);
    const todayKey = dayKey(new Date());

    const shift = (months) => { cursor = new Date(year, month + months, 1); render(); };
    const nav = h("div", { class: "cal-nav" },
      h("button", { class: "icon-btn", "aria-label": t("Previous month"), onclick: () => shift(-1) }, icon("back", 16)),
      h("h3", {}, cursor.toLocaleDateString(dateLocale(), { month: "long", year: "numeric" })),
      h("button", { class: "icon-btn", "aria-label": t("Next month"), onclick: () => shift(1) }, icon("next", 16)),
      h("button", { class: "link small", type: "button", onclick: () => {
        cursor = new Date(new Date().getFullYear(), new Date().getMonth(), 1);
        selected = todayKey;
        render();
      } }, t("Today")));

    const cells = [];
    for (let index = 0; index < weeks * 7; index++) {
      const date = new Date(year, month, 1 - offset + index);
      const key = dayKey(date);
      const items = (byDay.get(key) || []).sort((a, b) => a.due_ts - b.due_ts);
      const chips = items.slice(0, 2).map((item) => {
        const late = !item.done && item.due_ts < nowTs;
        return h("span", { class: `chip-ev${item.done ? " done" : ""}${late ? " late" : ""}`, style: `--hue:${hueOf(item.course)}` }, item.title);
      });
      const classes = ["day"];
      if (date.getMonth() !== month) classes.push("out");
      if (key === todayKey) classes.push("today");
      if (key === selected) classes.push("selected");
      cells.push(h("button", { class: classes.join(" "), type: "button", "aria-label": date.toLocaleDateString(dateLocale(), { day: "numeric", month: "long" }) + (items.length ? `, ${t("{n} due", { n: items.length })}` : ""), onclick: () => {
        selected = key;
        if (date.getMonth() !== month) cursor = new Date(date.getFullYear(), date.getMonth(), 1);
        render();
      } },
      h("span", { class: "num" }, date.getDate()),
      chips,
      items.length > 2 ? h("span", { class: "more" }, `+${items.length - 2}`) : null));
    }

    const [selYear, selMonth, selDay] = selected.split("-").map(Number);
    const selectedDate = new Date(selYear, selMonth, selDay);
    const dayItems = (byDay.get(selected) || []).sort((a, b) => a.due_ts - b.due_ts);

    return [
      nav,
      h("div", { class: "cal" },
        weekdays().map((name) => h("span", { class: "wd" }, name)),
        cells),
      h("h4", { class: "eyebrow agenda-title" }, selectedDate.toLocaleDateString(dateLocale(), { weekday: "long", day: "numeric", month: "long" })),
      dayItems.length
        ? dayItems.map((item) => row(item, nowTs, bucketOf(item.due_ts, nowTs)))
        : h("p", { class: "note pad" }, t("Nothing due this day.")),
    ];
  }

  function render() {
    const tab = (key, label) => h("button", { class: "seg", type: "button", "aria-pressed": String(view === key), onclick: () => { view = key; render(); } }, label);

    fill(node,
      h("div", { class: "panel-head" },
        h("div", { class: "segs", role: "group", "aria-label": t("View") }, tab("month", t("Month")), tab("list", t("List"))),
        h("button", { class: "link small", type: "button", onclick: () => load(true) }, t("Refresh"))),
      view === "month" ? monthNodes() : listNodes());
  }

  async function load(announce = false) {
    try {
      data = await api.timeline();
      render();
      if (announce) toast("Timeline refreshed.");
    } catch (error) {
      if (!data) fill(node, h("p", { class: "note pad" }, error.message));
      else if (announce) toast(error.message);
    }
  }

  fill(node, h("p", { class: "note pad" }, t("Loading…")));
  return { node, load };
}

export function updatesPanel({ api, toast }) {
  const node = h("section", { class: "panel", "aria-label": t("Updates") });

  function render(data) {
    const nowTs = Math.floor(Date.now() / 1000);

    fill(node, data.items.length
      ? data.items.map((item) => h("article", { class: `update${item.read ? "" : " unread"}` },
        h("div", { class: "info" },
          h("h4", {}, updateTitle(item.title)),
          item.body ? h("p", { class: "meta clamp" }, item.body) : null,
          h("p", { class: "when" }, relative(item.created_ts, nowTs))),
        item.url ? h("a", { class: "icon-btn", href: item.url, target: "_blank", rel: "noopener noreferrer", title: t("Open in Moodle"), "aria-label": t("Open in Moodle") }, icon("external", 15)) : null))
      : h("div", { class: "empty-panel" },
        h("h3", {}, t("No updates yet")),
        h("p", { class: "note" }, t("New deadlines, moved dates and Moodle notifications show up here after each sync."))));
  }

  async function load() {
    try {
      const data = await api.updates();
      render(data);
      return data.unread;
    } catch (error) {
      toast(error.message);
      return 0;
    }
  }

  fill(node, h("p", { class: "note pad" }, t("Loading…")));
  return { node, load };
}
