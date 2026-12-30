# Patient web app: plan

## Goal

A mobile-first React app where a patient can sign in, find a free slot, book, reschedule, cancel and pay the M-Pesa deposit. The AI receptionist stays as an optional extra.

**Not in this version:** staff or doctor screens, holidays and leave, refunds from the app, reminders, a native mobile app.

## Gaps in the API to close first

| Gap | Why it matters | Change |
|---|---|---|
| `POST /auth/token` needs only an email | Anyone who knows a patient's email can see and cancel their appointments | Email one-time code: request a code, then exchange it for a token. Codes are hashed, expire in 10 minutes and allow limited attempts |
| No sign-up | Only seeded patients can use the app | Create the patient (name, email, phone) after the code is verified |
| No rate limiting on sign-in | Codes can be guessed or spammed | Limit requests per email and per IP |
| Deposit status needs a `payment_id` | After a page reload the app cannot show whether a visit is paid. Calling the deposit `POST` to find out could send a prompt | Add `GET /appointments/{id}/deposit` (read the latest, never prompt) |
| Deposit amount and availability are not exposed | The pay button cannot show the price or hide itself when M-Pesa is off | Add `GET /config`: deposit amount, payments on/off, chat on/off, clinic time zone |
| Only upcoming appointments are listed | No history of past or cancelled visits | Optional: `GET /patients/me/appointments?include=past` |
| CORS allows every origin | Wider than needed | Serve the app from the same origin and restrict CORS |

## Stack

| Need | Choice |
|---|---|
| Build | React, TypeScript, Vite in `frontend/` |
| Routing | React Router |
| Server data | TanStack Query (caching, refetch, payment polling) |
| API types | Generated from `/openapi.json` with `openapi-typescript` |
| UI | Tailwind and shadcn/ui, designed with UI UX Pro Max |
| Animation | `motion`, used sparingly, respecting reduced-motion |
| Tests | Vitest, Testing Library, Playwright |

## Screens

All under `/app`, so they do not collide with API paths such as `/appointments`.

| Route | Screen | API |
|---|---|---|
| `/app/sign-in` | Email, code, first-time details | new auth endpoints |
| `/app` | Next visit and a "Book" button | `GET /patients/me/appointments` |
| `/app/book` | Doctor or specialty, then date, then time | `GET /doctors`, `GET /doctors/{id}/availability` |
| `/app/book/confirm` | Summary and confirm | `POST /appointments` |
| `/app/appointments` | List of visits | `GET /patients/me/appointments` |
| `/app/appointments/:id` | Details, deposit status, actions | `GET /appointments/{id}` and deposit |
| `/app/appointments/:id/reschedule` | New date and time, same doctor | `PATCH .../reschedule` |
| Cancel dialog | Reason is required (1 to 500 characters) | `PATCH .../cancel` |
| Deposit sheet | Send prompt, wait, show result | `POST .../deposit`, `GET /payments/{id}` |
| `/app/assistant` | Chat (replaces `/demo`) | `POST /chat` |

## Design and motion

Frontend quality is a requirement, not a finishing touch.

**UI UX Pro Max** (the `ui-ux-pro-max` skill):

- Before building screens, use it to choose the style, colours, type and spacing for a clinic, and record them as design tokens.
- Use it again to review each screen before its phase counts as done.

**Motion** (the `motion` package, formerly Framer Motion; import from `motion/react`):

| Where | Animation |
|---|---|
| Booking steps | Slide between doctor, date and time, in the direction of travel |
| Time slots and visit lists | Short staggered entrance; smooth removal when a slot is taken or a visit cancelled |
| Sheets and dialogs | Enter and exit transitions |
| Booking confirmed, deposit paid | A brief success check |
| Waiting for M-Pesa | A calm looping indicator |
| Buttons and cards | Subtle press feedback |

Keep transitions around 150 to 300 ms, never make a patient wait for an animation, and honour the reduced-motion setting.

## Behaviour that needs care

- **Time zone:** always show clinic time (`Africa/Nairobi`), whatever the device says. Send `start_time` back exactly as the API returned it.
- **Slot taken (`SLOT_TAKEN`):** say so, reload the slots and keep the chosen doctor and date.
- **Too soon (`SLOT_TOO_SOON`):** a page left open can offer stale times. Refetch when the tab regains focus.
- **Errors:** choose the message from `code`, not from the `detail` text.
- **Expired session:** on `401`, sign in again and return to the same screen.
- **Payment states:**
  - `pending`: "Check your phone". Poll every few seconds, then slow down after 2 minutes, because the API then asks M-Pesa directly.
  - `paid`: show the receipt.
  - `failed`: show the reason and offer to retry.
  - `review`: "Staff are checking this payment". Offer no retry.
- **Cancelling a paid visit:** warn that refunds are manual.
- **Sandbox:** prompts go to Safaricom's test number while `DARAJA_TEST_PHONE` is set, so label the app as a demo.
- **Phones and access:** design for a 360 px screen first, full keyboard use, visible focus, readable contrast.

## Phases

Each phase ends with something that can be run and checked.

| # | Phase | Done when |
|---|---|---|
| 0 | Put the project under its own Git repository (see below) | A branch holds only this project's files |
| 1 | Secure sign-in and sign-up in the API | Tests prove an email alone no longer gets a token |
| 2 | Remaining API additions | Deposit status and config endpoints are tested |
| 3 | App shell and design system | `/app` runs locally against the API, with sign-in |
| 4 | Find and book | A patient books a slot end to end, including the slot-taken case |
| 5 | Manage: list, reschedule, cancel | All three work, with their error cases |
| 6 | Deposits | All four payment states are shown correctly |
| 7 | Assistant screen, accessibility pass, Playwright tests | Main journeys pass in CI |
| 8 | Deploy | The live URL serves the app |

English comes first. Keep all text in one place so Swahili can be added without rewriting screens.

## Deployment

One service, one origin: add a Node build stage to the `Dockerfile`, copy `frontend/dist` into the image and have FastAPI serve it at `/app`, falling back to `index.html` for app routes. Also:

- Point `/` at `/app` instead of `/docs`.
- Add `frontend/node_modules` and `frontend/dist` to `.dockerignore`.
- Add frontend lint, type check and tests to CI.
- Move `motion` from the root `package.json` to `frontend/`.
- Confirm that Render builds from the `Dockerfile`; if it uses the Python runtime, the build command must change instead.

## Phase 0: Git

Git currently treats the whole home folder (`C:/Users/hp`) as one repository, its remote is a different project (`Actnable-AI/SafariBankAgent`), and no file in `clinic-booking-api` is tracked. Committing from here could push work to the wrong place. Clone this project's real repository, or initialise a new one inside the folder, before writing code.

## Open decisions

| Decision | Suggested |
|---|---|
| Sign-in method | Email one-time code. SMS costs per message; Neon Auth is the managed alternative |
| Email provider for codes | Any transactional email service; codes print to the log in development |
| Is the deposit required to keep a slot? | No, optional in this version. Requiring it needs expiry of unpaid bookings |
| Real patients, or a demo? | Demo until sign-in, privacy notice and Kenya Data Protection Act duties are handled |
