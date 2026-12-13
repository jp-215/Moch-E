# web/src — application map

| Folder / file | Responsibility |
|---|---|
| `main.tsx` | Bootstraps Amplify (Cognito), TanStack Query, and the router |
| `App.tsx` | Route table: `/sign-in`, role landings, nested `/p/:projectId/*` project routes with role guards |
| `config.ts` | Reads the runtime config injected by `/config.js` |
| `api.ts` | Singleton `@moch-e/sdk` client wired to the Cognito ID token |
| `auth/` | `AuthProvider` (session, groups, active-role switcher, `homeFor`) and `SignInPage` (SRP sign-in, new-password, TOTP, forgot-password) |
| `components/` | `Layout` (header, project switcher, role-specific project tabs), `Badge` (RAG/status/flag chips), `Form` (inputs, cards, errors), `ReportSections`, `SourceCaptureForm` |
| `pages/` | One file per §10 view — PM: Portfolio, Overview, Inbox, Requirement, Board, Health, Governance, Traceability, Reports, Audit; Developer: MyTasks, Task; Business: EpicStatus, SubmitRequirement, Tracker, PendingActions, BizReports; shared: Sources |
| `mesh/` | §11 chat shell: `MeshClient` interface + `StubMeshClient` + `ChatDrawer` (mounted on every authenticated page) |
| `lib/` | `apiTypes` (types derived from the SDK schema), `errors` (problem+json → messages), `format`, `useProject` / `useRequirement` hooks |

Routing shape: top-level landings (`/portfolio`, `/my-tasks`) plus
project-scoped tabs under `/p/:projectId/…`; the tab set shown depends on the
active role (see `components/Layout.tsx`).
