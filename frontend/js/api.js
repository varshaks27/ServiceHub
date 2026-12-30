const localDevelopmentHosts = new Set(["127.0.0.1", "localhost"]);
const defaultBase = localDevelopmentHosts.has(window.location.hostname)
  ? "http://127.0.0.1:5000/api"
  : "/api";
const configuredBase = window.SERVICEHUB_API_URL || defaultBase;
const API_BASE = configuredBase.replace(/\/+$/, "");

export class ApiError extends Error {
  constructor(message, status, errors = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.errors = errors;
  }
}

export async function api(path, { method = "GET", body } = {}) {
  const headers = {};
  const options = {
    method,
    credentials: "include",
    headers,
  };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, options);
  } catch (error) {
    throw new ApiError("Could not reach the ServiceHub API. Check that the backend is running.", 0);
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch (error) {
    payload = null;
  }
  if (!response.ok) {
    throw new ApiError(
      payload?.message || `Request failed (${response.status}).`,
      response.status,
      payload?.errors || null,
    );
  }
  return payload;
}
