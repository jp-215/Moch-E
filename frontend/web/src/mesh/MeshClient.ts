/** Agentic-mesh connection point (§11). No agent logic lives here — only the
 * interface the chat drawer talks to, and a stub until the mesh ships. */
import { getConfig } from "../config";

export interface MeshClient {
  send(input: {
    conversationId: string;
    text: string;
    context: { role: "PM" | "DEVELOPER" | "BUSINESS"; projectId?: string; route: string };
  }): AsyncIterable<MeshEvent>;
}

export type MeshEvent =
  | { type: "token"; text: string }
  | { type: "message"; text: string }
  | { type: "error"; message: string }
  | { type: "done" };

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export class StubMeshClient implements MeshClient {
  async *send(_input: {
    conversationId: string;
    text: string;
    context: { role: "PM" | "DEVELOPER" | "BUSINESS"; projectId?: string; route: string };
  }): AsyncIterable<MeshEvent> {
    const tokens = ["The ", "agentic ", "mesh ", "isn't ", "connected ", "yet."];
    for (const text of tokens) {
      await delay(120);
      yield { type: "token", text };
    }
    yield { type: "done" };
  }
}

export function getMeshClient(): MeshClient {
  // meshEnabled/meshUrl will select the real client once the mesh exists;
  // both branches are the stub for now (§11).
  if (getConfig().meshEnabled) {
    return new StubMeshClient();
  }
  return new StubMeshClient();
}
