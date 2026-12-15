<script setup lang="ts">
import { AsyncRegion, InfoBar } from "@hanafubuki/extension-sdk/ui";
import type { Resource } from "./resource";
import type { Translate } from "./i18n";
defineProps<{
  data: Pick<Resource<unknown>, "value" | "busy" | "error" | "read">;
  retry?: () => Promise<void>;
  t: Translate;
}>();
</script>
<template>
  <AsyncRegion
    :state="data.value === null ? (data.error ? 'error' : 'loading') : 'ready'"
    :loading-text="t('loading')"
  >
    <template #error>
      <InfoBar severity="error" :message="t(data.error ?? 'requestFailed')"
        ><template #action
          ><button type="button" class="btn" @click="(retry ?? data.read)()">
            {{ t("retry") }}
          </button></template
        ></InfoBar
      >
    </template>
    <div class="stack">
      <InfoBar v-if="data.error" severity="warning" :message="t(data.error)"
        ><template #action
          ><button class="btn" type="button" @click="(retry ?? data.read)()">
            {{ t("retry") }}
          </button></template
        ></InfoBar
      >
      <slot v-if="data.value !== null" />
    </div>
  </AsyncRegion>
</template>
