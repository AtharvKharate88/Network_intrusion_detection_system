export function normalizeApiBase(value = "") {
  return String(value || "").trim().replace(/\/+$/, "");
}

function errorMessage(detail, fallback) {
  if (Array.isArray(detail)) {
    return detail.map((item) => {
      const field = Array.isArray(item?.loc) ? item.loc.at(-1) : "request";
      return `${field}: ${item?.msg || "invalid value"}`;
    }).join("; ");
  }
  if (typeof detail === "string") return detail;
  if (detail && typeof detail.message === "string") return detail.message;
  return fallback;
}

export async function apiRequest(base, path, init = {}, fetcher = globalThis.fetch) {
  const url = `${normalizeApiBase(base)}/${String(path).replace(/^\/+/, "")}`;
  const options = { ...init };
  if (!options.signal && typeof AbortSignal !== "undefined" && AbortSignal.timeout) {
    options.signal = AbortSignal.timeout(15000);
  }

  const response = await fetcher(url, options);
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    throw new Error(errorMessage(body?.detail, body?.message || `Request failed (${response.status})`));
  }
  return body;
}
