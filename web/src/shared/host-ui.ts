/** Host-owned component definitions from the v2 runtime, without bundling Vue or UI. */
import type { Component } from "vue";
const components = (globalThis as typeof globalThis & { __hanafubukiRuntime?: { ui?: Record<string, Component> } }).__hanafubukiRuntime?.ui;
if (!components) throw Error("Missing Hanafubuki UI runtime");
function host(name: string): Component {
  const component = components?.[name];
  if (!component) throw Error("Missing host component: " + name);
  return component;
}
export const AsyncRegion = host("AsyncRegion");
export const BaseDropdown = host("BaseDropdown");
export const BaseInput = host("BaseInput");
export const BaseSwitch = host("BaseSwitch");
export const BaseTabs = host("BaseTabs");
export const DescriptionList = host("DescriptionList");
export const FormField = host("FormField");
export const InfoBar = host("InfoBar");
export const LoadingState = host("LoadingState");
export const RefreshButton = host("RefreshButton");
export const SettingsGroup = host("SettingsGroup");
export const SettingsRow = host("SettingsRow");
export const SettingsSwitch = host("SettingsSwitch");
export const StatusBadge = host("StatusBadge");
export type StatusTone = "success" | "danger" | "warning" | "info" | "accent" | "neutral";
