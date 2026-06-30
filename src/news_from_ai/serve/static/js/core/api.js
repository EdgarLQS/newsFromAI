// Core API module - unified fetch wrapper
export async function apiGet(url) {
  const res = await fetch(url);
  if (!res.ok) {
    throw await buildApiError(res);
  }
  return await res.json();
}

export async function apiPost(url, body = {}) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw await buildApiError(res);
  }
  return await res.json();
}

async function buildApiError(res) {
  const text = await res.text();
  let message = text || `HTTP ${res.status}`;
  try {
    const payload = JSON.parse(text);
    if (payload && typeof payload.error === "string") {
      message = payload.error;
    }
  } catch {
    // Keep the original response body when it is not JSON.
  }

  const error = new Error(message);
  error.status = res.status;
  error.body = text;
  return error;
}
