# AquaQueue Project Instructions

- Use Node.js with `frontend/package-lock.json` (`npm.cmd --prefix frontend`).
- Run `powershell -ExecutionPolicy Bypass -File .\scripts\test.ps1` before handoff (runs `vitest`, `tsc -b`, and `vite build`).
- Keep the interface strictly limited to two navigation tabs: **Water Status** and **Booking Queue**, with no backend server, login page, admin dashboard, or extra routes.
- Simulation must default to **OFF** on startup, show empty states with no hardcoded sample data when OFF, clean up all timers on stop, and start a fresh randomized session each time toggled ON.
