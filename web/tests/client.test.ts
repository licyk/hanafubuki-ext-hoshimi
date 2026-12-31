import { expect, test } from "bun:test";
import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import { backendClient, loopback } from "../src/app/client";
test("bearer sent only to supervisor loopback, no credentials or redirects", async () => {
  const calls: [string, RequestInit][] = [];
  const api = {
    meta: { host: { bridgeToken: "fixture" } },
    backend: {
      url: "http://127.0.0.1:32100",
      fetch: async (path: string, init: RequestInit) => {
        calls.push([path, init]);
        return new Response(JSON.stringify({ result: { status: "ready" } }));
      },
    },
  } as unknown as ExtensionApi;
  const opened: string[] = [];
  const client = backendClient(api, async url => { opened.push(url); });
  expect(await client.call("service.status")).toEqual({ status: "ready" });
  expect(calls[0]?.[0]).toBe("/rpc");
  expect(calls[0]?.[1].headers).toEqual({ "Content-Type":"application/json", Authorization:"Bearer fixture" });
  expect(calls[0]?.[1].redirect).toBe("error");
  expect(calls[0]?.[1].credentials).toBe("omit");
  await client.openServiceWebview("http://127.0.0.1:10600/");
  expect(opened).toEqual(["http://127.0.0.1:10600/"]);
  for (const url of ["https://127.0.0.1:10600/", "http://evil.invalid:10600", "http://127.0.0.1:10600/?token=x", "http://name@127.0.0.1:10600/"]) {
    expect(() => loopback(url)).toThrow();
    await expect(client.openServiceWebview(url)).rejects.toThrow();
  }
  const evil = backendClient({ ...api, backend: { ...api.backend, url: "http://evil.invalid:32100" } }, async () => {});
  await expect(evil.call("service.status")).rejects.toThrow();
  expect(calls.length).toBe(1);
});
