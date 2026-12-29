# ComplyLine web app

The single-page app people use: React 19 and TypeScript, built with Vite.

## Run it

```bash
npm install
cp .env.example .env   # VITE_API_URL points at the backend, e.g. http://localhost:8010/api
npm run dev            # http://localhost:5173
```

The backend only accepts browser calls from the address in its `FRONTEND_ORIGIN` setting, so a copy of
the app served from any other address (for example a Vercel preview link) cannot sign in.

## Checks

| Command | What it does |
|---|---|
| `npm run typecheck` | TypeScript, strict mode |
| `npm run lint` | oxlint |
| `npm test` | Vitest and Testing Library |
| `npm run build` | Type-check, then the production build into `dist/` |

CI runs all four on every push.

## How it is organised

```
src/
├── app/             Routes (App.tsx), the page frame (AppShell: a top bar, with a second row of page
│                    links for areas that have several pages), the menu (nav.ts), access rules
│                    (ProtectedRoute)
├── components/ui/   The design system. Every screen is built from these: Button, Field, Table,
│                    Dialog, Tabs, Section, Callout, EmptyState, SegmentedBar…
├── components/      Pieces shared by features, such as status and risk shown as coloured words
├── features/        One folder per area. Each has an api.ts (its server calls) and its pages
│   ├── auth/  dashboard/  submissions/  offers/  pricing/  market/  knowledge/  reports/  admin/  notifications/
│   │                (knowledge/ is shown as "Library" at /library, admin/ as "Settings" at /settings)
├── lib/             api/client.ts (the only place that calls fetch), api/types.ts (the shapes the
│                    backend returns), auth, formatting
├── styles/index.css Design tokens (colours, type scale, radii, shadows) as Tailwind theme values
└── test/            Test set-up and helpers (renderApp, mockApi)
```

## Conventions

- **Server data** goes through TanStack Query hooks in each feature's `api.ts`. Pages do not call
  `fetch` and do not keep copies of server data in state.
- **Every screen handles four states:** loading (skeleton), empty (says what to do next), error (says
  what happened, with a retry), and the data itself.
- **Colour is never the only signal.** Status, severity and risk chips always carry an icon and a
  label. Chart colours are checked for colour-blind separation before they are used.
- **Styling** uses the tokens in `styles/index.css` through Tailwind classes; no one-off colours.
- **Menu and access:** `app/nav.ts` lists each page and the roles that see it. The backend enforces the
  same rules; hiding a menu item is a convenience, not the protection.
- **Destructive actions** ask first (`ConfirmDialog`) and say what will be lost.

## Sign-in and security

- `features/auth/LoginPage.tsx` offers "Sign in with your company account": the API says where that
  address signs in (`POST /auth/sso/start`) and the browser goes there (`lib/browser.ts`).
- `features/auth/SsoReturnPage.tsx` (`/sso`) is where the identity provider's sign-in ends. The API puts a
  one-time code after the `#` of the address; the page removes it from the address and swaps it for a session.
- `features/admin/SecurityPage.tsx` (Settings → Sign-in and security, administrators) connects the
  identity provider, shows the protections in force and downloads the evidence pack.
- `vercel.json` sends the security headers. The Content-Security-Policy allows network calls only to the
  site and to the API address named in it.

## The review screen

`features/submissions/Workbench.tsx` is the screen a reviewer works in. It fills the window and has
three parts: the queue (`QueuePage`, at `/queue/:id`), the document (`DocumentPane`) and the findings
with the decision bar (`Findings`, `DecisionBar`). `/submissions/:id` shows the same screen without
the queue.

- Passages the analysis quoted are numbered in the document; the same number is on the finding.
- **Changes** shows the document as a redline: where a finding carries `suggested_wording`, the quoted
  passage is struck through and the wording written in after it (`redline.ts`). The wording is a draft
  from the analysis and is labelled as one everywhere it appears. Findings analysed before this field
  existed have none, and are underlined only.
- Every decision is confirmed in a dialog. The single-key shortcuts (J/K to move between findings,
  A/R/E to open a decision dialog) do nothing while typing, and can be switched off in the decision bar.

## Look

White and grey surfaces, square corners, one blue for actions, and red, amber and teal for severity
only. IBM Plex Sans for the interface, IBM Plex Mono for rule citations, counts and times, and Source
Serif 4 only for document wording. Body text is 13px. The tokens are in `styles/index.css`.
