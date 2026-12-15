import { shallowReactive } from "vue";
import type { Client, Login } from "../../shared/contracts";
import { problem, type Key } from "../../shared/i18n";

export function loginFlow(client: Client, refresh: () => Promise<void>) {
  const flow = shallowReactive<{
    current: Login;
    error: Key | null;
    busy: boolean;
    seconds: number;
  }>({
    current: { state: "idle" },
    error: null,
    busy: false,
    seconds: 0,
  });
  let timer: ReturnType<typeof setTimeout> | undefined;
  let generation = 0;
  function clear() {
    clearTimeout(timer);
    generation++;
    Object.assign(flow, {
      current: { state: "idle" },
      busy: false,
      error: null,
      seconds: 0,
    });
  }
  async function call(
    method: "start" | "poll" | "input" | "cancel" | "reopen",
    params: unknown = {},
  ) {
    clearTimeout(timer);
    const asked = ++generation;
    if (method !== "poll") flow.busy = true;
    flow.error = null;
    try {
      const reply = await client.call<Login>("login." + method, params);
      if (asked !== generation) return;
      flow.current = reply;
      if (reply.state === "pending") {
        flow.seconds = Math.max(
          0,
          Math.ceil((reply.expiresAt ?? 0) - Date.now() / 1000),
        );
        timer = setTimeout(() => void call("poll"), 1100);
      } else if (reply.state === "succeeded") {
        await refresh();
      }
    } catch (error) {
      if (asked === generation) flow.error = problem(error);
    } finally {
      if (asked === generation) flow.busy = false;
    }
  }
  return Object.assign(flow, { call, clear });
}
