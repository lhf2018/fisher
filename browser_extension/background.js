const SERVER_URL = "http://127.0.0.1:38941";
const BROWSER_NAME = "chromium";
const HEARTBEAT_ALARM = "activetrace-heartbeat";

let token = "";
let focusedWindowId = chrome.windows.WINDOW_ID_NONE;

chrome.alarms.create(HEARTBEAT_ALARM, { periodInMinutes: 0.5 });

chrome.storage.local.get({ token: "" }, (data) => {
  token = data.token || "";
});

chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes.token) {
    token = changes.token.newValue || "";
  }
});

function buildHeaders() {
  const headers = { "Content-Type": "application/json" };
  if (token) {
    headers["X-ActiveTrace-Token"] = token;
  }
  return headers;
}

async function sendTab(tab) {
  if (!tab || !tab.url) {
    return;
  }

  let parsed;
  try {
    parsed = new URL(tab.url);
  } catch (error) {
    return;
  }

  if (!["http:", "https:"].includes(parsed.protocol)) {
    return;
  }

  const payload = {
    browser: BROWSER_NAME,
    domain: parsed.hostname,
    title: tab.title || "",
    observed_at: new Date().toISOString(),
  };

  try {
    await fetch(SERVER_URL + "/browser-event", {
      method: "POST",
      headers: buildHeaders(),
      body: JSON.stringify(payload),
    });
  } catch (error) {
    // Ignore connection errors when the desktop app is not running.
  }
}

async function sendActiveTab(windowId) {
  const query = { active: true };
  if (windowId !== undefined) {
    if (windowId === chrome.windows.WINDOW_ID_NONE) {
      return;
    }
    query.windowId = windowId;
  }
  const tabs = await chrome.tabs.query(query);
  if (tabs.length > 0) {
    await sendTab(tabs[0]);
  }
}

chrome.tabs.onActivated.addListener(async ({ tabId, windowId }) => {
  const tab = await chrome.tabs.get(tabId);
  await sendTab(tab);
  focusedWindowId = windowId;
});

chrome.tabs.onUpdated.addListener(async (_tabId, changeInfo, tab) => {
  if (tab.active && (changeInfo.status === "complete" || changeInfo.title)) {
    await sendTab(tab);
  }
});

chrome.windows.onFocusChanged.addListener(async (windowId) => {
  focusedWindowId = windowId;
  await sendActiveTab(windowId);
});

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create(HEARTBEAT_ALARM, { periodInMinutes: 0.5 });
  chrome.runtime.openOptionsPage();
});

chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create(HEARTBEAT_ALARM, { periodInMinutes: 0.5 });
});

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name !== HEARTBEAT_ALARM) {
    return;
  }
  if (focusedWindowId === chrome.windows.WINDOW_ID_NONE) {
    const windows = await chrome.windows.getAll({ windowTypes: ["normal"] });
    const focused = windows.find((window) => window.focused);
    if (!focused) {
      return;
    }
    focusedWindowId = focused.id;
  }
  await sendActiveTab(focusedWindowId);
});
