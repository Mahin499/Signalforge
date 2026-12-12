# AquaQueue — Simple Water Availability and Booking Interface

AquaQueue is a standalone, mobile-friendly React + TypeScript web application for monitoring community tap water availability and booking collection turns with a scannable QR pass.

## Features

- **Header**: AquaQueue logo/name, **Simulation ON/OFF** toggle switch (OFF by default), and exactly two tabs: **Water Status** and **Booking Queue**.
- **Water Status tab**: Flowing/unavailable/idle tap status, animated community tap, simulated water pressure (`bar`), water arrival time, availability duration, live Recharts area graph, notifications (`"Water is now available. Book your collection turn."`), and **Book Water** button.
- **Booking Queue tab**: Four summary cards (*Currently serving*, *Total waiting*, *My queue number*, *People ahead of me*), estimated waiting time, **Book My Turn** button, scannable SVG QR booking pass (`qrcode`), **Cancel Booking** button, simulated QR verification button when your turn arrives (`"It is your turn! Please scan your QR code at the tap."`), and live highlighted queue list.
- **Simulation engine (`frontend/src/simulation.ts`)**: Shared React `useReducer` state across both tabs with clean interval cleanup, 10-second check-in countdowns, randomized present/absent/collection outcomes, and full reset when switched OFF.

## Quick Start

```powershell
npm.cmd install --prefix frontend
powershell -ExecutionPolicy Bypass -File .\scripts\frontend.ps1
```

Open [http://127.0.0.1:5175/](http://127.0.0.1:5175/) and toggle **Simulation** ON in the header.

## Tests & Build

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test.ps1
```
