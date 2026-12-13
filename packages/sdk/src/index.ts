/**
 * Moch-E TypeScript SDK (§9.3).
 *
 * Framework-agnostic client generated from openapi/moch-e.yaml. The Cognito
 * ID token goes in the Authorization header as the raw token (no Bearer
 * prefix) — the format the REST API Cognito authorizer expects.
 */
import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "./schema";

export interface Problem {
  type?: string;
  title: string;
  status: number;
  detail?: string;
  instance?: string;
  [key: string]: unknown;
}

/** A problem+json response turned into a typed error. */
export class MochEApiError extends Error {
  readonly problem: Problem;
  readonly status: number;

  constructor(problem: Problem) {
    super(problem.detail ?? problem.title);
    this.name = "MochEApiError";
    this.problem = problem;
    this.status = problem.status;
  }
}

export interface MochEClientOptions {
  baseUrl: string;
  /** Returns the current Cognito ID token (refreshing if needed). */
  getIdToken: () => Promise<string>;
}

export function createMochEClient({ baseUrl, getIdToken }: MochEClientOptions) {
  const auth: Middleware = {
    async onRequest({ request }) {
      request.headers.set("Authorization", await getIdToken());
      return request;
    },
    async onResponse({ response }) {
      if (!response.ok) {
        const contentType = response.headers.get("content-type") ?? "";
        if (contentType.includes("application/problem+json")) {
          const problem = (await response.clone().json()) as Problem;
          throw new MochEApiError(problem);
        }
      }
      return response;
    },
  };
  const client = createClient<paths>({ baseUrl });
  client.use(auth);
  return client;
}

export type MochEClient = ReturnType<typeof createMochEClient>;
export type { paths } from "./schema";
