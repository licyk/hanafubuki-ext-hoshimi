import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import type { Client } from "../shared/contracts";

export function loopback(value: string): URL {
  const url = new URL(value);
  if (url.protocol !== "http:" || url.hostname !== "127.0.0.1" || !/^http:\/\/127\.0\.0\.1:[0-9]{1,5}\/?$/.test(value) ||
      url.username || url.password || url.search || url.hash || url.pathname !== "/")
    throw Error("webviewFailed");
  return url;
}
export function backendClient(api: ExtensionApi, open: (url: string) => Promise<void>): Client {
  const call = async <T>(method: string, payload?: unknown): Promise<T> => {
    const base = api.backend.url;
    const token = api.meta.host?.bridgeToken;
    if (!base || !token) throw Error("notReady");
    loopback(base);
    // Backend URL is assigned by the host supervisor, never page-provided.
    const response = await api.backend.fetch("/rpc", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
      body: JSON.stringify({ method, payload: payload ?? {} }),
      redirect: "error", credentials: "omit", cache: "no-store",
    });
    const data = await response.json() as { result: T; error?: string };
    if (!response.ok || data.error) throw Error(data.error ?? "requestFailed");
    return data.result;
  };
  return {
    call, ready() {},
    onLocale(callback) {
      const observer = new MutationObserver(() => callback(document.documentElement.lang || navigator.language));
      observer.observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
      return () => observer.disconnect();
    },
    onBackend() { return () => {}; }, // v2 loader mounts/unmounts the page itself.
    onSettings(callback) {
      const listener = api.events.on("settings", () => callback());
      return () => listener.dispose();
    },
    onOpenWebuiTab() { return () => {}; }, // old host native service-tab contribution is not exposed by v2.
    async patchSettings(patch) {
      await api.settings.patch(patch);
      await call("provider.sync").catch(() => undefined);
    },
    async openServiceWebview(url) { await open(loopback(url).href); },
    async openSettings(section) { await api.tauri.invoke("reveal_shell_surface", { kind: "settings", hint: section }); },
  };
}
