import { DEFAULT_SERVER } from "./config.js";
import { dateLocale, detectLanguage, setLanguage, t } from "./i18n.js";

// Clicking the toolbar icon opens the side panel.
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });

const ALARM = "shard-deadlines";
const CHECK_MINUTES = 30;
const SOON_SECONDS = 24 * 3600;

function ensureAlarm() {
  chrome.alarms.get(ALARM, (alarm) => {
    if (!alarm) chrome.alarms.create(ALARM, { delayInMinutes: 1, periodInMinutes: CHECK_MINUTES });
  });
}

chrome.runtime.onInstalled.addListener(ensureAlarm);
chrome.runtime.onStartup.addListener(ensureAlarm);

function dueText(ts) {
  return new Date(ts * 1000).toLocaleString(dateLocale(), { weekday: "short", hour: "2-digit", minute: "2-digit" });
}

async function checkDeadlines() {
  const { token, lang, notified = {} } = await chrome.storage.local.get(["token", "lang", "notified"]);
  setLanguage(lang || detectLanguage());
  if (!token) {
    chrome.action.setBadgeText({ text: "" });
    return;
  }

  let timeline;
  try {
    const response = await fetch(`${new URL(DEFAULT_SERVER).origin}/me/timeline`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) return;
    timeline = await response.json();
  } catch {
    return; // offline or the server is down: try again next time
  }

  const now = Math.floor(Date.now() / 1000);
  const open = timeline.items.filter((item) => !item.done && !item.dismissed);
  const urgent = open.filter((item) => item.due_ts < now + SOON_SECONDS);

  chrome.action.setBadgeBackgroundColor({ color: "#f87171" });
  chrome.action.setBadgeText({ text: urgent.length ? String(urgent.length) : "" });

  // One notification per deadline and due date; a moved deadline notifies again.
  const next = {};
  for (const item of urgent.filter((entry) => entry.due_ts >= now)) {
    const key = `${item.id}:${item.due_ts}`;
    next[key] = true;
    if (notified[key]) continue;
    chrome.notifications.create(`deadline-${key}`, {
      type: "basic",
      iconUrl: "icons/icon128.png",
      title: t("Due soon: {title}", { title: item.title }),
      message: `${item.course}\n${t("Due {when}", { when: dueText(item.due_ts) })}`,
    });
  }
  await chrome.storage.local.set({ notified: next });
}

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === ALARM) checkDeadlines();
});

// The panel hands over a fresh check right after login or when it opens.
chrome.runtime.onMessage.addListener((message) => {
  if (message?.type === "check-deadlines") checkDeadlines();
});
