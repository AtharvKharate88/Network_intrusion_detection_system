import test from "node:test";
import assert from "node:assert/strict";
import { apiRequest, normalizeApiBase } from "../src/api.js";

test("API base defaults to same-origin and strips trailing slashes", () => {
  assert.equal(normalizeApiBase(), "");
  assert.equal(normalizeApiBase("  http://localhost:8000/// "), "http://localhost:8000");
});

test("API requests use the configured base and return parsed JSON", async () => {
  let requestedUrl = "";
  const fetcher = async (url) => {
    requestedUrl = url;
    return { ok: true, status: 200, json: async () => ({ status: "healthy" }) };
  };
  const result = await apiRequest("http://127.0.0.1:8000/", "/api/health", {}, fetcher);
  assert.equal(requestedUrl, "http://127.0.0.1:8000/api/health");
  assert.deepEqual(result, { status: "healthy" });
});

test("API validation errors retain useful field details", async () => {
  const fetcher = async () => ({
    ok: false,
    status: 422,
    json: async () => ({ detail: [{ loc: ["body", "flows"], msg: "field required" }] }),
  });
  await assert.rejects(apiRequest("", "/api/predict", {}, fetcher), /flows: field required/);
});
