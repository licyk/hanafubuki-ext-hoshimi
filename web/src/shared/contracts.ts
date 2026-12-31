import type * as Frame from "@hanafubuki/extension-sdk/frame";
export type Client = Pick<
  typeof Frame,
  | "call"
  | "ready"
  | "onBackend"
  | "onLocale"
  | "onSettings"
  | "onOpenWebuiTab"
  | "patchSettings"
  | "openServiceWebview"
  | "openSettings"
>;
export type Phase =
  | "ready"
  | "starting"
  | "stopping"
  | "restarting"
  | "unreachable"
  | "stopped"
  | "failed";
export interface AgentProvider {
  state:
    | "offline"
    | "waitingForAgent"
    | "disabled"
    | "ready"
    | "connected"
    | "unauthorized"
    | "noModels"
    | "failed";
  credentialConfigured: boolean;
  modelCount: number | null;
}
export interface Service {
  state: Phase;
  issue: string | null;
  autoStart: boolean;
  autoRegister: boolean;
  agentProtocol: "responses" | "chatCompletions";
  provider: AgentProvider;
  configuredPort: number | null;
  port: number | null;
  restartRequired: boolean;
}
export interface Overview {
  baseUrl: string;
  version: string | null;
  managementKey: boolean;
  authorized: boolean;
  modelKey: boolean | null;
  defaultModel: string | null;
  providers: number | null;
  accounts: number | null;
  saved: boolean;
  keyringUnavailable: boolean;
}
export interface Model {
  id: string;
  provider: string;
  name: string;
  context: number | null;
  tools: boolean | null;
  vision: boolean | null;
  unavailable: boolean;
}
export interface Account {
  ref: string;
  label: string;
  needsLogin: boolean;
  loginable: boolean;
  failures: number;
  cooldown: number;
  expires: number | null;
}
export interface Channel {
  id: string;
  name: string;
  status: "ok" | "attention" | "empty" | "disabled";
  enabled: boolean;
  loginable: boolean;
  keyless: boolean;
  accounts: Account[];
}
export interface Stats {
  calls: number;
  failed: number;
  input: number;
  output: number;
  reasoning: number;
  cache_read: number;
  cache_write: number;
  no_usage: number;
}
export interface Preferences {
  defaultModel: string | null;
  checkUpdates: boolean;
  statsKeepDays: number;
  restartRequired: boolean;
  autoClean: boolean;
}
export interface Login {
  state: "idle" | "pending" | "expired" | "succeeded" | "failed" | "cancelled";
  provider?: string;
  waitingFor?: "manual_code" | "personal_token" | "callback_url" | "";
  deviceCode?: string;
  expiresAt?: number;
  browserOpened?: boolean;
  planAuthorized?: boolean | null;
}
