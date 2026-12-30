import assert from "node:assert/strict";
import test from "node:test";

import { startWithPublicRoute } from "../js/startup.mjs";

test("renders the public route before a slow authentication check completes", async () => {
  const events = [];
  let resolveAuthentication;
  const authentication = new Promise((resolve) => {
    resolveAuthentication = resolve;
  });

  const started = startWithPublicRoute({
    renderRoute: () => events.push("render"),
    authenticate: () => {
      events.push("authenticate");
      return authentication;
    },
    onAuthenticated: (user) => events.push(`authenticated:${user.name}`),
    onAuthenticationError: (error) => events.push(`failed:${error.message}`),
  });

  assert.deepEqual(events, ["render"]);
  await Promise.resolve();
  assert.deepEqual(events, ["render", "authenticate"]);

  resolveAuthentication({ name: "customer" });
  await started;
  assert.deepEqual(events, ["render", "authenticate", "authenticated:customer"]);
});

test("keeps the public route rendered when authentication fails", async () => {
  const events = [];
  const authenticationError = new Error("session endpoint unavailable");

  await startWithPublicRoute({
    renderRoute: () => events.push("render"),
    authenticate: () => Promise.reject(authenticationError),
    onAuthenticated: () => events.push("authenticated"),
    onAuthenticationError: (error) => events.push(`failed:${error.message}`),
  });

  assert.deepEqual(events, ["render", "failed:session endpoint unavailable"]);
});
