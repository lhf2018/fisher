const SERVER_URL = "http://127.0.0.1:38941/browser-event";
const BROWSER_NAME = "chromium";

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
    await fetch(SERVER_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });
  } catch (error) {
    // Ignore connection errors when the desktop app is not running.
  }
}

chrome.tabs.onActivated.addListener(async ({ tabId }) => {
  const tab = await chrome.tabs.get(tabId);
  await sendTab(tab);
});

chrome.tabs.onUpdated.addListener(async (_tabId, changeInfo, tab) => {
  if (tab.active && (changeInfo.status === "complete" || changeInfo.title)) {
    await sendTab(tab);
  }
});

chrome.windows.onFocusChanged.addListener(async (windowId) => {
  if (windowId === chrome.windows.WINDOW_ID_NONE) {
    return;
  }
  const tabs = await chrome.tabs.query({ active: true, windowId });
  if (tabs.length > 0) {
    await sendTab(tabs[0]);
  }
});
