import { shallowReactive } from "vue";
import { problem, type Key } from "./i18n";

export type Resource<T> = ReturnType<typeof resource<T>>;

export function resource<T>(fetch: () => Promise<T>) {
  const state = shallowReactive<{
    value: T | null;
    busy: boolean;
    error: Key | null;
    updated: number;
  }>({ value: null, busy: false, error: null, updated: 0 });
  let generation = 0;
  return Object.assign(state, {
    async read() {
      const asked = ++generation;
      state.busy = true;
      state.error = null;
      try {
        const result = await fetch();
        if (asked === generation) {
          state.value = result;
          state.updated = Date.now();
        }
      } catch (error) {
        if (asked === generation) state.error = problem(error);
      } finally {
        if (asked === generation) state.busy = false;
      }
    },
    set(value: T | null) {
      generation++;
      Object.assign(state, {
        value,
        busy: false,
        error: null,
        updated: value !== null ? Date.now() : 0,
      });
    },
  });
}
