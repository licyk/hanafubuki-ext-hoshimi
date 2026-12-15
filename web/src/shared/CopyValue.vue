<script setup lang="ts">
import { onScopeDispose, ref } from "vue";
import type { Translate } from "./i18n";
const props = defineProps<{ text: string; label: string; t: Translate }>();
const content = ref<HTMLElement>();
const state = ref<"copy" | "copied" | "manualCopy">("copy");
let timer: ReturnType<typeof setTimeout>;
async function copy() {
  clearTimeout(timer);
  try {
    await navigator.clipboard.writeText(props.text);
    state.value = "copied";
  } catch {
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(content.value!);
    selection?.removeAllRanges();
    selection?.addRange(range);
    try {
      state.value = document.execCommand("copy") ? "copied" : "manualCopy";
    } catch {
      state.value = "manualCopy";
    }
    if (state.value === "copied") selection?.removeAllRanges();
  }
  timer = setTimeout(() => (state.value = "copy"), 2600);
}
onScopeDispose(() => clearTimeout(timer));
</script>
<template>
  <div class="copy-value">
    <code ref="content">{{ text }}</code>
    <button
      class="btn btn-sm"
      type="button"
      :aria-label="t('copy') + ' ' + label"
      @click="copy"
    >
      {{ state === "copied" ? t("copied") : t("copy") }}
    </button>
    <span
      v-if="state === 'manualCopy'"
      class="caption text-secondary"
      role="status"
      >{{ t(state) }}</span
    >
  </div>
</template>
<style scoped>
.copy-value {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
  flex-wrap: wrap;
}
code {
  font-family: var(--font-mono);
  user-select: text;
  overflow-wrap: anywhere;
}
</style>
