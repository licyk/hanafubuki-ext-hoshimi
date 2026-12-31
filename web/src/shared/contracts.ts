export interface Client {
  call<T>(method: string, payload?: unknown): Promise<T>;
  ready(): void;
  onBackend(listener: (state: {state: string}) => void): () => void;
  onLocale(listener: (locale: string) => void): () => void;
  onSettings(listener: () => void): () => void;
  onOpenWebuiTab(listener: () => void): () => void;
  patchSettings(values: Record<string, unknown>): Promise<void>;
  openServiceWebview(url: string): Promise<void>;
  openSettings(section: string): Promise<void>;
}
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
