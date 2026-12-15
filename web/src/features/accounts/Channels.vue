<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { BaseInput, BaseTabs, StatusBadge } from "@hanafubuki/extension-sdk/ui";
import type { Gateway } from "../../app/gateway";
import type { Channel } from "../../shared/contracts";
import Authorization from "./Authorization.vue";
import ResultPanel from "../../shared/ResultPanel.vue";
const { page } = defineProps<{ page: Gateway }>();
const { t, channels, providers, login } = page;
const query = ref("");
const which = ref("active");
const limit = ref(12);
const form = ref<HTMLElement>();
const filters = computed(() => [
  { value: "active", label: t("activeOnly") },
  { value: "all", label: t("all") },
]);
const ready = (c: Channel) =>
  c.enabled && (c.accounts.length || c.status !== "empty");
const matches = computed(() => {
  const term = query.value.trim().toLowerCase();
  return (channels.value ?? []).filter(
    (c) =>
      (which.value === "all" || ready(c)) &&
      [c.id, c.name].some((v) => v.toLowerCase().includes(term)),
  );
});
watch([query, which], () => (limit.value = 12));
async function begin(provider: string, account?: string) {
  await login.call("start", { provider, account });
  form.value?.scrollIntoView({ block: "nearest" });
}
if (login.current.state === "idle") void login.call("poll");
</script>
<template>
  <div class="stack">
    <div ref="form"><Authorization :page="page" /></div>
    <div class="line spread">
      <BaseInput
        v-model="query"
        class="search"
        type="search"
        :aria-label="t('searchChannel')"
        :placeholder="t('searchChannel')"
      />
      <BaseTabs
        v-model="which"
        :items="filters"
        :label="t('channels')"
        selection-mode="radio"
      />
    </div>
    <ResultPanel :data="channels" :t="t">
      <p v-if="!matches.length" class="text-secondary empty">
        {{ t("noMatch") }}
      </p>
      <ul class="card-list">
        <li
          v-for="c in matches.slice(0, limit)"
          :key="c.id"
          class="stack surface-card row"
        >
          <div class="line spread">
            <div class="line">
              <h3>{{ c.name }}</h3>
              <StatusBadge
                :tone="
                  c.status === 'ok'
                    ? 'success'
                    : c.status === 'attention'
                      ? 'warning'
                      : 'neutral'
                "
                >{{ t(c.status) }}</StatusBadge
              >
              <span class="text-secondary caption">{{
                c.keyless
                  ? t("keyless")
                  : t("accounts") + " · " + c.accounts.length
              }}</span>
            </div>
            <button
              v-if="c.loginable && providers.value?.includes(c.id)"
              class="btn btn-sm"
              type="button"
              :disabled="login.busy || login.current.state === 'pending'"
              @click="begin(c.id)"
            >
              {{ t("login") }}
            </button>
          </div>
          <div
            v-for="account in c.accounts"
            :key="account.ref"
            class="line spread"
          >
            <span>{{ account.label }}</span>
            <div class="line">
              <StatusBadge v-if="account.needsLogin" tone="warning">{{
                t("attention")
              }}</StatusBadge>
              <StatusBadge v-if="account.cooldown > 0" tone="warning">{{
                t("cooldown")
              }}</StatusBadge>
              <span v-if="account.failures" class="caption"
                >{{ t("failures") }} · {{ account.failures }}</span
              >
              <button
                v-if="account.loginable"
                type="button"
                class="btn btn-sm"
                :disabled="login.busy || login.current.state === 'pending'"
                @click="begin(c.id, account.ref)"
              >
                {{ t("relogin") }}
              </button>
            </div>
          </div>
        </li>
      </ul>
      <button
        v-if="limit < matches.length"
        type="button"
        class="btn"
        @click="limit += 24"
      >
        {{ t("more") }} · {{ matches.length - limit }}
      </button>
    </ResultPanel>
  </div>
</template>
