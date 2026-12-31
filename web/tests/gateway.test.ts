import { afterEach, expect, test } from "bun:test";
import { gateway } from "../src/app/gateway";
import type { Client } from "../src/shared/contracts";
import { resource } from "../src/shared/resource";

const ready = {
  state: "ready",
  autoStart: true,
  autoRegister: true,
  agentProtocol: "responses",
  provider: { state: "connected", modelCount: 1, credentialConfigured: false },
  port: 10600,
  configuredPort: 10600,
  issue: null,
  restartRequired: false,
};
const unlocked = { authorized: true, baseUrl: "http://127.0.0.1:10600/v1" };
const defaults: Record<string, unknown> = {
  "service.status": ready,
  "dashboard.overview": unlocked,
  "dashboard.models": [{ id: "qwen" }],
  "dashboard.channels": [],
  "login.providers": ["openrouter"],
  "login.poll": { state: "idle" },
  "dashboard.usage": { calls: 3 },
};
const dispose: Array<() => void> = [];
afterEach(() => {
  for (const stop of dispose.splice(0)) stop();
});
const tick = () => new Promise((r) => setTimeout(r, 0));

function setup(overrides: Record<string, unknown> = {}) {
  const responses = { ...defaults, ...overrides };
  const actions: Array<[string, unknown]> = [];
  const listen = new Map<string, (v: unknown) => void>();
  const hook = (name: string) => (fn: (v: unknown) => void) => {
    listen.set(name, fn);
    return () => listen.delete(name);
  };
  const invoke = async (method: string, args?: unknown) => {
    actions.push([method, args]);
    const response = responses[method];
    if (response instanceof Error) throw response;
    return typeof response === "function" ? response(args) : response;
  };
  const client = {
    call: invoke,
    ready: () => {},
    onBackend: hook("backend"),
    onSettings: hook("settings"),
    onOpenWebuiTab: hook("openWebuiTab"),
    onLocale: hook("locale"),
    patchSettings: (v: unknown) => invoke("patchSettings", v),
    openSettings: (s: string) => invoke("openSettings", s),
    openServiceWebview: (s: string) => invoke("openServiceWebview", s),
  } as Client;
  const panel = gateway(client, "en");
  const close = panel.start();
  dispose.push(close);
  return {
    actions,
    listen,
    panel,
    close,
    responses,
    names: () => actions.map(([name]) => name),
  };
}

test("a dashboard opens without navigation and only hands a live task ID to the child WebView", async () => {
  const { panel, actions, names, responses } = setup({
    "service.webview": { taskId: "srv-1" },
  });
  await tick();
  expect(names()).toEqual([
    "service.status",
    "dashboard.overview",
    "dashboard.models",
  ]);
  expect(panel.models.value?.[0]?.id).toBe("qwen");
  await panel.open();
  expect(actions.at(-1)).toEqual(["openServiceWebview", "srv-1"]);
  responses.openServiceWebview = new Error("task gone");
  await panel.open();
  expect(panel.ui.error).toBe("webviewFailed");
  await panel.agent();
  expect(actions.at(-1)).toEqual(["openSettings", "agent"]);
});

test("the locked view keeps model access separate and forget discards cached data", async () => {
  const { panel, names } = setup({
    "dashboard.overview": { authorized: false },
    "dashboard.unlock": unlocked,
    "dashboard.forget": { authorized: false },
  });
  await tick();
  expect(names()).not.toContain("dashboard.models");
  await panel.access({ token: "session", remember: false });
  expect(panel.models.value?.length).toBe(1);
  await panel.access();
  expect(panel.models.value).toBeNull();
  expect(panel.overview.value?.authorized).toBe(false);
});

test("a transient startup failure recovers on automatic status and a new host drops cached data", async () => {
  const { panel, responses, listen, close } = setup({
    "service.status": new Error("unreachable"),
  });
  await tick();
  expect(panel.ui.statusError).toBe("unreachable");
  responses["service.status"] = ready;
  await panel.refresh(false);
  expect(panel.ui.statusError).toBeNull();
  listen.get("locale")!("zh-CN");
  expect(panel.t("models")).toBe("模型");
  listen.get("backend")!({ state: "failed" });
  expect(panel.ui.offline).toBe(true);
  expect(panel.models.value).toBeNull();
  listen.get("backend")!({ state: "active" });
  await tick();
  expect(panel.models.value?.length).toBe(1);
  close();
  expect(listen.size).toBe(0);
});

test("resume a pending authorization, then ignore the late poll after cancel", async () => {
  const pending = {
    state: "pending",
    provider: "openrouter",
    expiresAt: Date.now() / 1000 + 110,
    deviceCode: "example",
  };
  const { panel, responses } = setup({
    "login.poll": pending,
    "login.cancel": { state: "cancelled" },
  });
  await tick();
  panel.select("channels");
  await tick();
  expect(panel.login.current.deviceCode).toBe("example");
  expect(panel.login.seconds).toBeGreaterThan(0);
  let finish!: (value: unknown) => void;
  responses["login.poll"] = new Promise((resolve) => (finish = resolve));
  const polling = panel.login.call("poll");
  await panel.login.call("cancel");
  finish(pending);
  await polling;
  expect(panel.login.current).toEqual({ state: "cancelled" });
});

test("service configuration is separate from a Hoshimi settings patch", async () => {
  const { panel, actions, names } = setup({
    "dashboard.save": { checkUpdates: false, restartRequired: true },
  });
  await tick();
  await panel.saveConnection(true, 65536);
  expect(panel.ui.error).toBe("invalidPort");
  expect(names()).not.toContain("patchSettings");
  await panel.saveConnection(false, 6100);
  expect(actions).toContainEqual([
    "patchSettings",
    { autoStart: false, port: 6100 },
  ]);
  await panel.save({ checkUpdates: false });
  expect(actions).toContainEqual([
    "dashboard.save",
    { patch: { checkUpdates: false } },
  ]);
  expect(panel.settings.value?.restartRequired).toBe(true);
});

test("slow prior usage response and stale errors cannot restore an older view", async () => {
  let finish!: (v: number) => void;
  let fail!: (v: Error) => void;
  const first = new Promise<number>((resolve) => (finish = resolve));
  const earlier = new Promise<number>((_, reject) => (fail = reject));
  const reads = [first, earlier, Promise.resolve(17)];
  const rows = resource(() => reads.shift()!);
  const a = rows.read();
  const b = rows.read();
  await rows.read();
  finish(3);
  fail(new Error("unauthorized"));
  await Promise.all([a, b]);
  expect(rows.value).toBe(17);
  expect(rows.error).toBeNull();
  expect(rows.busy).toBe(false);
});

test("stopping while a previous refresh is in flight keeps the page stopped", async () => {
  const stopped = { ...ready, port: null, state: "stopped" };
  let finish!: (v: unknown) => void;
  const { panel, responses } = setup({
    "service.status": new Promise((resolve) => (finish = resolve)),
    "service.stop": stopped,
  });
  responses["service.status"] = stopped;
  await panel.service("stop");
  finish(ready);
  await tick();
  expect(panel.ui.service?.state).toBe("stopped");
  expect(panel.overview.value).toBeNull();
});

test("registration only patches its own settings and connection tests do not fetch management data", async () => {
  const { panel, actions, names, responses } = setup({
    "dashboard.overview": { authorized: false },
  });
  await tick();
  await panel.saveProvider({ autoRegister: false });
  await panel.saveProvider({ agentProtocol: "chatCompletions" });
  expect(
    actions.filter(([name]) => name === "patchSettings").map(([, v]) => v),
  ).toEqual([{ autoRegister: false }, { agentProtocol: "chatCompletions" }]);
  actions.length = 0;
  responses["provider.refresh"] = ready;
  await panel.testProvider();
  expect(panel.ui.notice).toBe("connectionOk");
  expect(names()).toEqual(["provider.refresh", "service.status"]);
  await panel.refreshModels();
  expect(panel.ui.notice).toBe("modelsRefreshed");
  responses["provider.retry"] = ready;
  await panel.retryProvider();
  expect(names()).toContain("provider.retry");
  expect(names()).not.toContain("service.restart");
  expect(names()).not.toContain("dashboard.models");
});

test("model refresh also refreshes the visible catalog without a separate sign-in", async () => {
  const { panel, actions, names } = setup({ "provider.refresh": ready });
  await tick();
  actions.length = 0;
  await panel.refreshModels();
  expect(names()).toEqual([
    "provider.refresh",
    "dashboard.overview",
    "dashboard.models",
    "service.status",
  ]);
});


test("explicit global tab intent opens a ready service once; polling and duplicate intent do not repeat it", async () => {
  const { actions, names, panel, listen } = setup({
    "service.webview": { taskId: "srv-tab" },
  });
  listen.get("openWebuiTab")!(undefined);
  await tick();
  expect(actions).toContainEqual(["openServiceWebview", "srv-tab"]);
  expect(names().filter((name) => name === "service.webview")).toHaveLength(1);
  listen.get("openWebuiTab")!(undefined);
  await panel.refresh(false);
  expect(names().filter((name) => name === "service.webview")).toHaveLength(1);
  expect(names()).not.toContain("service.start");
});

test("cold tab waits while service is starting, then opens only the live task", async () => {
  const { panel, actions, names, responses, listen } = setup({
    "service.status": { ...ready, state: "starting", port: null },
  });
  listen.get("openWebuiTab")!(undefined);
  await tick();
  expect(names()).not.toContain("service.webview");
  responses["service.status"] = ready;
  responses["service.webview"] = { taskId: "new-task" };
  await panel.refresh(false);
  await tick();
  expect(actions).toContainEqual(["openServiceWebview", "new-task"]);
});

test("stopped or failed service leaves the dashboard and never opens later without an explicit action", async () => {
  for (const phase of ["stopped", "failed"]) {
    const { names, responses, panel, listen, close } = setup({
      "service.status": { ...ready, state: phase, autoStart: false, port: null },
    });
    listen.get("openWebuiTab")!(undefined);
    await tick();
    responses["service.status"] = ready;
    await panel.refresh(false);
    await tick();
    expect(names()).not.toContain("service.webview");
    expect(names()).not.toContain("service.start");
    close();
  }
});

test("user panel interaction cancels pending automatic opening", async () => {
  const { panel, responses, names, listen } = setup({
    "service.status": { ...ready, state: "starting", port: null },
  });
  listen.get("openWebuiTab")!(undefined);
  await tick();
  panel.select("settings");
  responses["service.status"] = ready;
  await panel.refresh(false);
  await tick();
  expect(names()).not.toContain("service.webview");
});

test("unmount suppresses stale live-task response and manual opening coalesces with active intent", async () => {
  let finish!: (value: unknown) => void;
  const { panel, names, listen, close } = setup({
    "service.webview": new Promise((resolve) => (finish = resolve)),
  });
  listen.get("openWebuiTab")!(undefined);
  await tick();
  await panel.open();
  expect(names().filter((name) => name === "service.webview")).toHaveLength(1);
  close();
  finish({ taskId: "late" });
  await tick();
  expect(names()).not.toContain("openServiceWebview");
});


test("a delayed cold-open message cannot steal a dashboard the user already started using", async () => {
  const { panel, names, listen } = setup({
    "service.webview": { taskId: "late-intent" },
  });
  await tick();
  panel.select("usage");
  listen.get("openWebuiTab")!(undefined);
  await tick();
  expect(names()).not.toContain("openServiceWebview");
  expect(panel.ui.tab).toBe("usage");
});
