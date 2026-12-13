import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api } from "../api";
import { required } from "./errors";
import type { Member, ProjectOverview } from "./apiTypes";

/** projectId from the /p/:projectId/* route params. */
export function useProjectId(): string {
  const { projectId } = useParams<{ projectId: string }>();
  if (!projectId) throw new Error("Missing projectId in the route.");
  return projectId;
}

export function useProjectOverview(projectId: string) {
  return useQuery({
    queryKey: ["project", projectId, "overview"],
    queryFn: async (): Promise<ProjectOverview> => {
      const { data } = await api().GET("/projects/{projectId}", {
        params: { path: { projectId } },
      });
      return required(data);
    },
  });
}

export function membersOf(overview: ProjectOverview | undefined): Member[] {
  return (overview?.members ?? []) as unknown as Member[];
}

export function useMe(enabled = true) {
  return useQuery({
    queryKey: ["me"],
    enabled,
    queryFn: async () => {
      const { data } = await api().GET("/me");
      return required(data);
    },
  });
}

export function useSources(projectId: string) {
  return useQuery({
    queryKey: ["project", projectId, "sources"],
    queryFn: async () => {
      const { data } = await api().GET("/projects/{projectId}/sources", {
        params: { path: { projectId } },
      });
      return required(data).sources;
    },
  });
}
