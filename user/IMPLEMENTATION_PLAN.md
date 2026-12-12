# AquaQueue Standalone UI Implementation Plan

## Implemented Architecture

1. **Shared Simulation & Queue State (`frontend/src/simulation.ts`)**
   - React `useReducer` state (`Session | null`) shared across both tabs.
   - Simulation defaults to `null` (OFF) with zero active timers and zero sample data.
   - Toggling ON initializes a fresh seeded session (`crypto.randomUUID()` + `crypto.getRandomValues`), generates pressure readings, water arrival/pause cycles, automated sequential queue turns (`AQ001`..), 10-second check-in countdowns, randomized presence/absence (`No Show` vs `Collected`), and turn notifications.
   - Toggling OFF immediately stops the interval timer (`clearInterval`), clears all readings, queue items, notifications, and QR passes, and rejects stale actions from prior session IDs.

2. **Two-Tab Responsive UI (`frontend/src/App.tsx`, `WaterStatus.tsx`, `BookingQueue.tsx`, `ui.tsx`, `styles.css`)**
   - Header with AquaQueue logo, **Water Status** and **Booking Queue** tabs, and **Simulation ON/OFF** switch.
   - **Water Status**: Animated community tap, water pressure/arrival/duration cards, Recharts live area graph, notifications feed, and **Book Water** CTA.
   - **Booking Queue**: 4 summary metric cards, estimated wait time, single active user booking with scannable SVG QR pass (`qrcode`), **Simulate QR verification** button, **Cancel Booking** button, and highlighted live queue list.

3. **Verification**
   - `frontend/src/simulation.test.ts` (5 tests) and `frontend/src/App.test.tsx` (3 tests, including `jsqr` decoding of rendered SVG QR passes).
   - `powershell -ExecutionPolicy Bypass -File .\scripts\test.ps1` runs `vitest run`, `tsc -b`, and `vite build`.
