import { createMochEClient, type MochEClient } from "@moch-e/sdk";
import { getConfig } from "./config";
import { getIdTokenOrThrow } from "./auth/AuthProvider";

let client: MochEClient | null = null;

export function api(): MochEClient {
  if (!client) {
    client = createMochEClient({
      baseUrl: getConfig().apiBaseUrl,
      getIdToken: getIdTokenOrThrow,
    });
  }
  return client;
}
