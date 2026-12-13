import { useQuery } from "@tanstack/react-query";
import { api } from "../api";
import { REQUIREMENT_STATUSES, type Requirement } from "./apiTypes";
import { required } from "./errors";

/**
 * There is no single-requirement getter on the PM API, so query the inbox
 * (no status) and every status bucket in parallel and find the key.
 */
export async function findRequirement(
  projectId: string,
  reqKey: string,
): Promise<Requirement | null> {
  const queries: (string | undefined)[] = [undefined, ...REQUIREMENT_STATUSES];
  const lists = await Promise.all(
    queries.map(async (status) => {
      const { data } = await api().GET("/pm/projects/{projectId}/requirements", {
        params: { path: { projectId }, query: status ? { status } : undefined },
      });
      return required(data).requirements;
    }),
  );
  for (const list of lists) {
    const match = list.find((r) => r.reqKey === reqKey);
    if (match) return match;
  }
  return null;
}

export function useRequirement(projectId: string, reqKey: string) {
  return useQuery({
    queryKey: ["requirement", projectId, reqKey],
    queryFn: () => findRequirement(projectId, reqKey),
  });
}
