import * as vue from "vue";
import { strict as assert } from "node:assert";
const src = await Bun.file("../dist/index.js").text();
assert.ok(!/^\s*import\s/m.test(src), "production ESM must not contain unresolved imports");
assert.ok(src.includes("__hanafubukiRuntime"));
assert.ok(src.length < 170_000, "do not duplicate Vue");
const stub = vue.defineComponent({ setup: () => () => null });
const g = globalThis as any;
g.__hanafubukiRuntime = { vue, ui: Object.fromEntries([
 "AsyncRegion", "BaseDropdown", "BaseInput", "BaseSwitch", "BaseTabs", "DescriptionList",
 "FormField", "InfoBar", "LoadingState", "RefreshButton", "SettingsGroup", "SettingsRow",
 "SettingsSwitch", "StatusBadge",
].map(name => [name, stub])) };
g.document = { documentElement: { lang: "zh" } };
let localeChanged: () => void = () => {};
g.MutationObserver = class { constructor(cb: () => void) { localeChanged = cb; } observe() {} disconnect() {} };
const entry = await import(new URL("../../dist/index.js", import.meta.url).href);
const pages: any[] = [], slots: any[] = [], callbacks: any[] = [], disposed: string[] = [];
const api = {
 contribute: {
  page(value: any) { pages.push(value); return { dispose() { disposed.push(value.id); } }; },
  slot(value: any) { slots.push(value); return { dispose() {} }; },
 },
 onDispose(fn: () => void) { callbacks.push(fn); return { dispose() {} }; },
};
await entry.default.activate(api);
assert.deepEqual(pages.map(p => [p.id, p.home, p.titleBar, p.webuiTab]), [
 ["service-ui", false, false, true], ["gateway", true, false, false],
]);
assert.ok(pages[1].description.includes("模型接口"));
assert.deepEqual(slots.map(s => [s.slot, s.title]), [["settings:sections", "Hoshimi"]]);
localeChanged();
assert.equal(pages.filter(p => p.webuiTab).length, 1, "locale changes must not re-register the persistent service tab");
assert.ok(!disposed.includes("service-ui"), "locale changes must not close the persistent service tab");
for (const callback of callbacks.reverse()) await callback();
assert.ok(disposed.includes("service-ui"), "extension disposal releases the tab");
console.log("Production ESM: shared Vue/UI, home/dashboard, service page and settings contribution verified.");
