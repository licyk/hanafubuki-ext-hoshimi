<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  BaseDropdown,
  InfoBar,
  StatusBadge,
} from "@hanafubuki/extension-sdk/ui";
import type { Gateway } from "../../app/gateway";
import SecretInput from "../../shared/SecretInput.vue";
import CopyValue from "../../shared/CopyValue.vue";
const { page } = defineProps<{ page: Gateway }>();
const { t, providers, login, channels } = page;
const selected = ref("");
const answer = ref("");
const options = computed(() =>
  (providers.value ?? []).map((id) => ({
    value: id,
    label: channels.value?.find((c) => c.id === id)?.name ?? id,
  })),
);
const title = computed(
  () =>
    options.value.find((o) => o.value === login.current.provider)?.label ??
    login.current.provider,
);
watch(
  options,
  (items) => {
    if (!items.some((i) => i.value === selected.value))
      selected.value = items[0]?.value ?? "";
  },
  { immediate: true },
);
watch(
  () => login.current.waitingFor,
  () => (answer.value = ""),
);
function send() {
  const value = answer.value;
  answer.value = "";
  void login.call("input", { value });
}
</script>
<template>
  <div class="stack">
    <InfoBar v-if="login.error" severity="error" :message="t(login.error)">
      <template #action
        ><button type="button" class="btn" @click="login.call('poll')">
          {{ t("refresh") }}
        </button></template
      >
    </InfoBar>
    <div
      role="group"
      v-if="login.current.state === 'pending'"
      class="stack block surface-card"
    >
      <div class="line spread">
        <h3>{{ title }}</h3>
        <StatusBadge tone="accent" dot pulse>{{ t("pending") }}</StatusBadge>
      </div>
      <p>{{ t("waiting") }}</p>
      <div v-if="login.current.deviceCode">
        <p class="text-secondary">{{ t("device") }}</p>
        <CopyValue
          :label="t('device')"
          :text="login.current.deviceCode"
          :t="t"
        />
      </div>
      <div v-if="login.current.waitingFor" class="line">
        <SecretInput
          :t="t"
          @keydown.enter.prevent="send"
          v-model="answer"
          class="search"
          :aria-label="t(login.current.waitingFor)"
          :placeholder="t(login.current.waitingFor)"
        />
        <button
          class="btn btn-primary"
          type="button"
          @click="send"
          :disabled="!answer.trim() || login.busy"
        >
          {{ t("send") }}
        </button>
      </div>
      <div class="line spread">
        <span class="caption text-secondary"
          >{{ t("timeLeft") }} · {{ login.seconds }}</span
        >
        <div class="line">
          <button
            v-if="login.current.browserOpened"
            class="btn"
            type="button"
            :disabled="login.busy"
            @click="login.call('reopen')"
          >
            {{ t("reopen") }}
          </button>
          <button
            class="btn"
            type="button"
            :disabled="login.busy"
            @click="login.call('cancel')"
          >
            {{ t("cancel") }}
          </button>
        </div>
      </div>
    </div>
    <template v-else>
      <InfoBar
        v-if="login.current.state !== 'idle'"
        :severity="
          login.current.state === 'succeeded'
            ? 'success'
            : login.current.state === 'cancelled'
              ? 'info'
              : 'warning'
        "
        :message="
          t(
            login.current.state === 'failed'
              ? 'loginFailed'
              : login.current.state,
          )
        "
        :dismiss-label="t('cancel')"
        @dismiss="login.clear()"
      />
      <InfoBar
        v-if="login.current.planAuthorized === false"
        severity="warning"
        :message="t('planDenied')"
      />
      <InfoBar
        v-if="providers.error"
        severity="warning"
        :message="t(providers.error)"
      >
        <template #action
          ><button type="button" class="btn" @click="providers.read()">
            {{ t("retry") }}
          </button></template
        >
      </InfoBar>
      <div class="surface-card row line spread">
        <h3>{{ t("authTitle") }}</h3>
        <div class="line picker">
          <BaseDropdown
            v-model="selected"
            :label="t('loginProvider')"
            :options="options"
            :loading="providers.busy"
            searchable
          />
          <button
            class="btn btn-primary"
            type="button"
            :disabled="!selected || login.busy"
            @click="login.call('start', { provider: selected })"
          >
            {{ t("authorize") }}
          </button>
        </div>
      </div>
    </template>
  </div>
</template>
<style scoped>
.picker {
  flex: 1 1 270px;
  max-width: 440px;
}
.picker > :first-child {
  flex: 1 1 155px;
  min-width: 0;
}
</style>
