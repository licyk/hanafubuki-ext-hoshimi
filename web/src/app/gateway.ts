import { reactive } from "vue";
import type {
  Client,
  Channel,
  Model,
  Overview,
  Preferences,
  Service,
  Stats,
} from "../shared/contracts";
import { language, problem, type Key } from "../shared/i18n";
import { resource } from "../shared/resource";
import { loginFlow } from "../features/accounts/login";

export type Gateway = ReturnType<typeof gateway>;
export type Tab = "models" | "channels" | "usage" | "settings";

export function gateway(client: Client, initial: string) {
  const { locale, t } = language(initial);
  const ui = reactive<{
    tab: Tab;
    range: "day" | "7d";
    service: Service | null;
    error: Key | null;
    statusError: Key | null;
    notice: Key | null;
    busy: boolean;
    offline: boolean;
    refreshing: boolean;
  }>({
    tab: "models",
    range: "day",
    service: null,
    error: null,
    statusError: null,
    notice: null,
    busy: false,
    offline: false,
    refreshing: false,
  });
  const read = <T>(name: string, params?: unknown) =>
    client.call<T>("dashboard." + name, params);
  const overview = resource(() => read<Overview>("overview"));
  const models = resource(() => read<Model[]>("models"));
  const channels = resource(() => read<Channel[]>("channels"));
  const providers = resource(() => client.call<string[]>("login.providers"));
  const usage = resource(() => read<Stats>("usage", { range: ui.range }));
  const settings = resource(() => read<Preferences>("settings"));
  const panels = { models, channels, usage, settings };
  const login = loginFlow(client, () => refresh(true));
  let generation = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let disposed = false;
  let receivedOpenIntent = false;
  let pendingOpen = false;
  let openInFlight = false;
  let openEpoch = 0;

  function cancelOpenIntent() {
    // A user action also wins over a cold-open intent delivered later.
    receivedOpenIntent = true;
    pendingOpen = false;
    openEpoch++;
  }
  function considerOpen() {
    if (!pendingOpen || disposed || ui.offline || !ui.service) return;
    if (ui.service.state === "ready") {
      pendingOpen = false;
      void open(true);
    } else if (!["starting", "restarting"].includes(ui.service.state)) {
      cancelOpenIntent();
    }
  }
  function requestOpen() {
    if (receivedOpenIntent || disposed) return;
    receivedOpenIntent = true;
    pendingOpen = true;
    considerOpen();
  }

  function clear() {
    overview.set(null);
    clearPanels();
  }
  function clearPanels() {
    for (const panel of Object.values(panels)) panel.set(null);
    providers.set(null);
    login.clear();
  }
  async function loadTab(force = false) {
    if (!overview.value?.authorized) return;
    const panel = panels[ui.tab];
    const jobs = [];
    if (force || (!panel.value && !panel.busy)) jobs.push(panel.read());
    if (ui.tab === "channels" && (force || !providers.value))
      jobs.push(providers.read());
    if (ui.tab === "channels" && login.current.state === "idle" && !login.busy)
      jobs.push(login.call("poll"));
    await Promise.all(jobs);
  }
  async function applyStatus(next: Service, force: boolean) {
    const wasReady =
      ui.service?.state === "ready" && ui.service.port === next.port;
    ui.service = next;
    if (!wasReady || next.state !== "ready") clear();
    if (next.state !== "ready" && openInFlight) cancelOpenIntent();
    considerOpen();
    if (next.state !== "ready") return;
    if (force || !wasReady || !overview.value) {
      await overview.read();
      if (overview.value?.authorized) await loadTab(true);
      else if (overview.value) clearPanels();
    }
  }
  async function refresh(force = true) {
    clearTimeout(timer);
    if (disposed || ui.offline) return;
    const requested = ++generation;
    if (force) {
      ui.refreshing = true;
      ui.error = null;
    }
    try {
      const next = await client.call<Service>("service.status");
      if (requested !== generation) return;
      ui.statusError = null;
      await applyStatus(next, force);
    } catch (error) {
      if (requested === generation) {
        cancelOpenIntent();
        ui.statusError = problem(error);
      }
    } finally {
      if (requested === generation) {
        ui.refreshing = false;
        const changing = ["starting", "restarting", "stopping"].includes(
          ui.service?.state || "",
        );
        timer = setTimeout(() => void refresh(false), changing ? 700 : 6000);
      }
    }
  }

  async function run(action: () => Promise<void>, preserveIntent = false) {
    if (!preserveIntent) cancelOpenIntent();
    if (ui.busy) return;
    ui.error = null;
    ui.notice = null;
    ui.busy = true;
    try {
      await action();
    } catch (error) {
      ui.error = problem(error);
    } finally {
      ui.busy = false;
    }
  }
  function updateService(
    method: string,
    refreshDashboard: boolean,
    success?: Key,
  ) {
    return run(async () => {
      const requested = ++generation;
      clearTimeout(timer);
      ui.refreshing = false;
      let next: Service;
      try {
        next = await client.call<Service>(method);
      } catch (error) {
        if (requested === generation) void refresh(false);
        throw error;
      }
      if (requested !== generation) return;
      await applyStatus(next, refreshDashboard);
      if (
        success &&
        (next.provider.state === "connected" ||
          next.provider.state === "noModels")
      )
        ui.notice = success;
      await refresh(false);
    });
  }
  function saveProvider(
    change: Pick<Service, "autoRegister"> | Pick<Service, "agentProtocol">,
  ) {
    return run(async () => {
      await client.patchSettings(change);
      await refresh(false);
    });
  }
  function open(fromIntent = false) {
    if (openInFlight) return;
    return run(async () => {
      const epoch = openEpoch;
      openInFlight = true;
      try {
        const { taskId } = await client.call<{ taskId: string }>(
          "service.webview",
        );
        if (disposed || epoch !== openEpoch) return;
        try {
          await client.openServiceWebview(taskId);
        } catch {
          if (!disposed && epoch === openEpoch) ui.error = "webviewFailed";
        }
      } finally {
        openInFlight = false;
      }
    }, fromIntent);
  }
  function access(input?: { token: string; remember: boolean }) {
    return run(async () => {
      const value = await read<Overview>(input ? "unlock" : "forget", input);
      clear();
      overview.set(value);
      if (value.authorized) await loadTab();
    });
  }
  function saveConnection(autoStart: boolean, port: number) {
    return run(async () => {
      if (!Number.isInteger(port) || port < 1 || port > 65535)
        throw Error("invalidPort");
      await client.patchSettings({ autoStart, port });
      await refresh(false);
      ui.notice = "saved";
    });
  }
  function save(patch: Partial<Preferences>) {
    return run(async () => {
      const value = await read<Preferences>("save", { patch });
      settings.set(value);
      await overview.read();
      ui.notice = "saved";
    });
  }
  function select(tab: Tab) {
    cancelOpenIntent();
    ui.tab = tab;
    ui.notice = null;
    void loadTab(tab === "usage");
  }
  function setRange(range: "day" | "7d") {
    cancelOpenIntent();
    ui.range = range;
    void usage.read();
  }
  function start() {
    const off = [
      client.onLocale((value) => (locale.value = value)),
      client.onBackend((status) => {
        if (status.state === "active") {
          if (ui.offline) {
            ui.offline = false;
            void refresh();
          }
        } else {
          if (status.state !== "starting") cancelOpenIntent();
          generation++;
          clearTimeout(timer);
          clear();
          ui.service = null;
          ui.statusError = null;
          ui.refreshing = false;
          ui.offline = true;
        }
      }),
      client.onSettings(() => void refresh(false)),
      client.onOpenWebuiTab(requestOpen),
    ];
    client.ready();
    void refresh();
    return () => {
      disposed = true;
      cancelOpenIntent();
      generation++;
      clearTimeout(timer);
      clear();
      off.forEach((stop) => stop());
    };
  }
  return {
    ui,
    locale,
    t,
    overview,
    models,
    channels,
    providers,
    usage,
    settings,
    login,
    start,
    refresh: (force = true) => {
      if (force) cancelOpenIntent();
      return refresh(force);
    },
    saveProvider,
    service: (action: "start" | "stop" | "restart") =>
      updateService("service." + action, true),
    testProvider: () =>
      updateService("provider.refresh", false, "connectionOk"),
    refreshModels: () =>
      updateService("provider.refresh", true, "modelsRefreshed"),
    retryProvider: () => updateService("provider.retry", false, "connectionOk"),
    open: () => open(),
    access,
    select,
    setRange,
    saveConnection,
    save,
    agent: () => run(() => client.openSettings("agent")),
  };
}
