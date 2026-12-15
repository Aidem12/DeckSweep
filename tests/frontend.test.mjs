import assert from "node:assert/strict";
import test from "node:test";

// Load the built plugin with a simulated Decky and Steam. The panel stays unmounted.
const listeners = new Map();
const toasts = [];
const calls = [];
const opened = [];
let lifetimeCallback = null;
let unregistered = 0;

const api = {
  _version: 2,
  callable: (name) => (...args) => { calls.push([name, ...args]); return Promise.resolve(null); },
  addEventListener(name, fn) { listeners.set(name, fn); return fn; },
  removeEventListener(name, fn) {
    assert.equal(listeners.get(name), fn);
    listeners.delete(name);
  },
  toaster: { toast: (data) => toasts.push(data) },
};
globalThis.window = { __DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit: {
  connect: () => api,
} };
globalThis.SP_REACT = {};
globalThis.SP_JSX = { jsx: (type, props) => ({ type, props }), jsxs: (type, props) => ({ type, props }) };
globalThis.DFL = {
  staticClasses: { Title: "Title" },
  Navigation: { OpenQuickAccessMenu: (tab) => opened.push(tab) },
  QuickAccessTab: { Decky: 999 },
};
globalThis.appStore = {
  GetAppOverviewByAppID: (appid) => appid === 1234 ? { display_name: "Portal 2" } : null,
};
globalThis.SteamClient = {
  GameSessions: {
    RegisterForAppLifetimeNotifications(callback) {
      lifetimeCallback = callback;
      return { unregister: () => { unregistered += 1; } };
    },
  },
};

const { default: load } = await import("../dist/index.js");

function setSteamLanguage(language) {
  globalThis.window.LocalizationManager = { m_rgLocalesToUse: [language] };
}

// Load the plugin, run the steps and return the simplified toasts.
function session(language, steps) {
  setSteamLanguage(language);
  toasts.length = 0;
  calls.length = 0;
  const plugin = load();
  steps();
  plugin.onDismount();
  assert.equal(listeners.size, 0);
  return toasts.map(({ title, body }) => ({ title, body }));
}

test("close results become short toasts", () => {
  const shown = session("english", () => {
    const result = listeners.get("sweep_result");
    result("Portal 2", 5, []);
    result("Portal 2", 0, []);
    result("Game.exe", 3, [{ pid: 1, name: "Game.exe", state: "D" }]);
    result("Game.exe", 1, [{ pid: 2, name: "x", state: "Z" }, { pid: 3, name: "y", state: "Z" }]);
    result("Game.exe", 1, [{ pid: 2, name: "x", state: "S" }]);
    result("Portal 2", 0, null);
    result("Old Game", 2, [], true);
  });
  assert.deepEqual(shown, [
    { title: "Portal 2 closed", body: "5 processes ended" },
    { title: "Portal 2 closed", body: "Nothing was left running" },
    { title: "Game.exe: 1 still running", body: "Waiting on storage or GPU; a restart frees them" },
    { title: "Game.exe: 2 still running", body: "Already ended; waiting for their parent" },
    { title: "Game.exe: 1 still running", body: "They could not be ended" },
    { title: "Could not close Portal 2", body: "See the DeckSweep log" },
    { title: "Old Game: leftovers cleaned", body: "2 processes ended" },
  ]);
});

test("leftover warnings follow the Steam language and open Decky on tap", () => {
  opened.length = 0;
  setSteamLanguage("spanish");
  toasts.length = 0;
  const plugin = load();
  listeners.get("leftovers_found")(1234, "Portal 2", 3, 1258291);
  plugin.onDismount();
  assert.deepEqual(toasts.map(({ title, body }) => ({ title, body })), [
    { title: "Portal 2 dejó procesos", body: "3 activos · 1,2 GB · toca para revisar" },
  ]);
  toasts[0].onClick();
  assert.deepEqual(opened, [999]);
});

test("gameplay warnings", () => {
  const shown = session("english", () => {
    listeners.get("background_hog")("firefox", 63);
    listeners.get("memory_pressure")(14);
    listeners.get("disk_low")("internal", 3 * 1024 * 1024);
    listeners.get("disk_low")("SD Card", 512 * 1024);
  });
  assert.deepEqual(shown, [
    { title: "firefox is using CPU", body: "63% in the background · tap to review" },
    { title: "Memory is full", body: "Games may stutter (14% waiting) · close something" },
    { title: "Internal almost full", body: "3 GB free · loads and saves may fail" },
    { title: "SD Card almost full", body: "512 MB free · loads and saves may fail" },
  ]);
  const spanish = session("spanish", () => listeners.get("disk_low")("internal", 1258291));
  assert.deepEqual(spanish, [{ title: "Interno casi lleno", body: "1,2 GB libres · cargas y guardados pueden fallar" }]);
});

test("Steam's closed-game notification asks the backend to check for leftovers", () => {
  const before = unregistered;
  session("english", () => {
    lifetimeCallback({ unAppID: 1234, bRunning: true });
    lifetimeCallback({ unAppID: 1234, bRunning: false });
    lifetimeCallback({ unAppID: 77, bRunning: false });
    lifetimeCallback({ unAppID: 0, bRunning: false });
  });
  assert.deepEqual(calls, [["app_exited", 1234, "Portal 2"], ["app_exited", 77, ""]]);
  assert.equal(unregistered, before + 1);
});

test("the plugin loads without the Steam APIs", () => {
  const client = globalThis.SteamClient;
  delete globalThis.SteamClient;
  try {
    const shown = session("english", () => listeners.get("sweep_result")("X", 1, []));
    assert.deepEqual(shown, [{ title: "X closed", body: "1 process ended" }]);
  } finally {
    globalThis.SteamClient = client;
  }
});
