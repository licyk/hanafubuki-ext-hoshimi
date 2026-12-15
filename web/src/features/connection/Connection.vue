<script setup lang="ts">
import { ref } from "vue";
import {
  BaseInput,
  FormField,
  InfoBar,
  StatusBadge,
  BaseSwitch,
} from "@hanafubuki/extension-sdk/ui";
import type { Gateway } from "../../app/gateway";
import type { Overview } from "../../shared/contracts";
import CopyValue from "../../shared/CopyValue.vue";
const { page, meta } = defineProps<{ page: Gateway; meta: Overview }>();
const { ui, t } = page;
const token = ref("");
const remember = ref(false);
function unlock() {
  const value = token.value;
  token.value = "";
  void page.access({ token: value, remember: remember.value });
}
</script>
<template>
  <section class="surface-card stack block">
    <div class="line spread">
      <div class="address">
        <h2>{{ t("address") }}</h2>
        <CopyValue :text="meta.baseUrl" :t="t" :label="t('address')" />
      </div>
      <button
        class="btn"
        type="button"
        :disabled="ui.busy"
        @click="page.agent()"
      >
        {{ t("agent") }}
      </button>
    </div>
    <div class="line protocols">
      <span class="caption">OpenAI · Responses / Chat Completions</span>
      <span class="caption">Anthropic · Messages</span>
    </div>
    <p class="text-secondary">{{ t("guide") }}</p>
    <div class="line access">
      <span>{{ t("modelKey") }}</span><StatusBadge
        :tone="meta.modelKey ? 'success' : 'neutral'"
        >{{
          meta.modelKey === null
            ? t("unknown")
            : meta.modelKey
              ? t("enabled")
              : t("notNeeded")
        }}</StatusBadge
      >
      <span>{{ t("adminKey") }}</span><StatusBadge
        :tone="
          !meta.managementKey
            ? 'neutral'
            : meta.authorized
              ? 'success'
              : 'warning'
        "
        >{{
          !meta.managementKey
            ? t("notNeeded")
            : meta.authorized
              ? meta.saved
                ? t("stored")
                : t("session")
              : t("enabled")
        }}</StatusBadge
      >
      <button
        v-if="meta.saved || (meta.authorized && meta.managementKey)"
        type="button"
        class="btn btn-sm btn-subtle"
        :disabled="ui.busy"
        @click="page.access()"
      >
        {{ t("forget") }}
      </button>
    </div>
    <InfoBar
      v-if="meta.keyringUnavailable"
      severity="warning"
      :message="t('keyring')"
    />
    <div role="group" v-if="!meta.authorized" class="stack">
      <FormField :label="t('adminKey')" :help="t('accessHelp')"
        ><template #default="{ controlId }">
          <BaseInput
            @keydown.enter.prevent="unlock"
            :id="controlId"
            v-model="token"
            type="password"
            autocomplete="off"
            required
          /> </template
      ></FormField>
      <div class="line spread">
        <label class="line"
          ><BaseSwitch
            v-model="remember"
            :aria-label="t('remember')"
            :disabled="meta.keyringUnavailable"
          />{{ t("remember") }}</label
        >
        <button
          class="btn btn-primary"
          type="button"
          @click="unlock"
          :disabled="!token.trim() || ui.busy"
        >
          {{ t("unlock") }}
        </button>
      </div>
    </div>
  </section>
</template>
<style scoped>
.address {
  display: grid;
  gap: var(--space-1);
  min-width: 0;
}
.address :deep(code) {
  font-size: var(--font-size-body);
  color: var(--accent-text);
}
.protocols span {
  font-weight: var(--weight-semibold);
}
.protocols span + span {
  border-inline-start: 1px solid var(--stroke-divider);
  padding-inline-start: var(--space-3);
}
.access {
  border-top: 1px solid var(--stroke-divider);
  padding-top: var(--space-3);
}
.access :deep(.status-badge) {
  margin-inline-end: var(--space-2);
}
</style>
