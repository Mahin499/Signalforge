import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import jsQR from "jsqr";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { arrivalMessage, turnMessage } from "./simulation";

function decodePass(svg: HTMLElement) {
  const modules = Number(svg.getAttribute("viewBox")!.split(" ")[2]);
  const scale = 5;
  const width = modules * scale;
  const pixels = new Uint8ClampedArray(width * width * 4).fill(255);
  const squares = svg.querySelector("path")!.getAttribute("d")!.matchAll(/M(\d+) (\d+)h1v1h-1z/g);
  for (const [, x, y] of squares) {
    for (let dy = 0; dy < scale; dy++) {
      for (let dx = 0; dx < scale; dx++) {
        const index = ((Number(y) * scale + dy) * width + Number(x) * scale + dx) * 4;
        pixels.fill(0, index, index + 3);
      }
    }
  }
  return jsQR(pixels, width, width)?.data;
}

describe("standalone AquaQueue", () => {
  const toggle = () => fireEvent.click(screen.getByRole("switch", { name: "Simulation" }));
  const queue = () => fireEvent.click(screen.getByRole("tab", { name: "Booking Queue" }));
  const water = () => fireEvent.click(screen.getByRole("tab", { name: "Water Status" }));
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { cleanup(); vi.useRealTimers(); });

  it("starts off with two tabs, no readings, and booking disabled", () => {
    render(<App/>);
    expect(screen.getAllByRole("tab")).toHaveLength(2);
    expect(screen.getByRole("switch")).not.toBeChecked();
    expect(screen.getByText("No readings yet")).toBeVisible();
    expect(screen.getByRole("button", { name: "Book Water" })).toBeDisabled();
    queue();
    expect(screen.getByText("The queue is empty")).toBeVisible();
    expect(screen.getByRole("button", { name: "Book My Turn" })).toBeDisabled();
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("generates a decodable, session-specific pass, supports cancellation, and clears both tabs on stop", () => {
    render(<App/>);
    toggle();
    expect(screen.getByText(arrivalMessage)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Book Water" }));
    const book = () => fireEvent.click(screen.getByRole("button", { name: "Book My Turn" }));
    book();
    const pass = () => decodePass(screen.getByRole("img", { name: "Scannable QR booking pass" }));
    const first = pass();
    expect(first).toMatch(/^AquaQueue:SIM:.+:AQ\d+$/);
    expect(screen.queryByRole("button", { name: "Book My Turn" })).toBeNull();
    water(); queue();
    expect(pass()).toBe(first);
    fireEvent.click(screen.getByRole("button", { name: "Cancel Booking" }));
    expect(screen.queryByRole("img")).toBeNull();
    book();
    expect(pass()).not.toBe(first);
    toggle();
    act(() => vi.advanceTimersByTime(30000));
    expect(screen.queryByText(/AQ\d+/)).toBeNull();
    expect(screen.queryByRole("img")).toBeNull();
    water();
    expect(screen.getByText("All quiet here")).toBeVisible();
    expect(screen.getByText("No readings yet")).toBeVisible();
    queue(); toggle(); book();
    expect(pass()?.split(":")[2]).not.toBe(first?.split(":")[2]);
  });

  it("calls the user, accepts simulated check-in, and completes collection", () => {
    render(<App/>); queue(); toggle();
    fireEvent.click(screen.getByRole("button", { name: "Book My Turn" }));
    for (let i = 0; i < 90 && !screen.queryByText(turnMessage); i++) {
      act(() => vi.advanceTimersByTime(1000));
    }
    expect(screen.getByText(turnMessage)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Simulate QR verification" }));
    expect(screen.getByText("Pass verified")).toBeVisible();
    act(() => vi.advanceTimersByTime(25000));
    expect(screen.getByText("Collection complete")).toBeVisible();
    expect(screen.queryByRole("img")).toBeNull();
    toggle();
    expect(vi.getTimerCount()).toBe(0);
  });
});
