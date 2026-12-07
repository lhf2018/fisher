const tokenInput = document.getElementById("token");
const statusLabel = document.getElementById("status");
const SERVER_URL = "http://127.0.0.1:38941/health";

function setStatus(text) {
  statusLabel.textContent = text;
}

function currentToken() {
  return tokenInput.value.trim();
}

function headers() {
  const result = { "Content-Type": "application/json" };
  if (currentToken()) {
    result["X-ActiveTrace-Token"] = currentToken();
  }
  return result;
}

chrome.storage.local.get({ token: "" }, (data) => {
  tokenInput.value = data.token || "";
});

document.getElementById("save").addEventListener("click", () => {
  chrome.storage.local.set({ token: currentToken() }, () => {
    setStatus("已保存，正在测试连接…");
    testConnection();
  });
});

document.getElementById("test").addEventListener("click", testConnection);

async function testConnection() {
  try {
    const response = await fetch(SERVER_URL, { headers: headers() });
    if (response.ok) {
      setStatus("已连接。域名会实时同步到桌面端。");
      return;
    }
    if (response.status === 401) {
      setStatus("口令不正确，请从桌面端重新复制。");
      return;
    }
    setStatus("桌面端返回 " + response.status + "。");
  } catch (error) {
    setStatus("未连接到桌面端，请先启动 ActiveTrace Lite。");
  }
}

testConnection();
