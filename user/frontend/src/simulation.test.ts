import { describe, expect, it } from "vitest";
import { isActive, myBooking, serving, simulationReducer as reduce, type Session } from "./simulation";

function start(seed = 19) {
  return reduce(null, { type: "start", id: "a", seed, now: 100000 })!;
}
function tick(s: Session) {
  return reduce(s, { type: "tick", id: s.id, now: s.now + 1000 })!;
}

describe("queue transitions", () => {
  it("expires check-in at ten seconds and calls the next number in order", () => {
    let s = start();
    const first = serving(s)!;
    first.autoCheckInAt = -1;
    for (let i = 0; i < 9; i++) s = tick(s);
    expect(serving(s)?.remaining).toBe(1);
    s = tick(s);
    expect(s.bookings[0].status).toBe("No Show");
    expect(serving(s)?.number).toBe(first.number + 1);
    expect(serving(s)?.remaining).toBe(10);
  });
  it("can only book once, and rejects verification before the user's turn", () => {
    const s = reduce(start(), { type: "book", id: "a" })!;
    expect(reduce(s, { type: "book", id: "a" })).toBe(s);
    expect(reduce(s, { type: "verify", id: "a" })).toBe(s);
    expect(myBooking(s)?.status).toBe("Waiting");
  });
  it("pauses check-in during supply loss and reopens booking at arrival", () => {
    let s = start();
    s.changesAt = s.now + 1000;
    s = tick(s);
    expect(s.flowing).toBe(false);
    expect(reduce(s, { type: "book", id: "a" })).toBe(s);
    const remaining = serving(s)?.remaining;
    while (s.now + 1000 < s.changesAt) s = tick(s);
    expect(serving(s)?.remaining).toBe(remaining);
    s = tick(s);
    expect(s.flowing).toBe(true);
    expect(myBooking(reduce(s, { type: "book", id: "a" })!)).toBeDefined();
  });
  it("rejects late ticks and actions after stopping or restarting", () => {
    const stopped = reduce(start(), { type: "stop", id: "a" });
    expect(reduce(stopped, { type: "tick", id: "a", now: 400000 })).toBeNull();
    const fresh = reduce(stopped, { type: "start", id: "b", seed: 8, now: 401000 });
    expect(reduce(fresh, { type: "tick", id: "a", now: 402000 })).toBe(fresh);
    expect(reduce(fresh, { type: "book", id: "a" })).toBe(fresh);
  });
  it("processes both simulated outcomes, bounds history, and preserves order across water cycles", () => {
    let s = start();
    const outcomes = new Set<string>();
    for (let i = 0; i < 1200; i++) {
      s = tick(s);
      const active = s.bookings.filter(isActive);
      active.forEach((b, i) => expect(b.status === "Waiting" || i === 0).toBe(true));
      s.bookings.forEach(b => outcomes.add(b.status));
    }
    expect(outcomes.has("Collected")).toBe(true);
    expect(outcomes.has("No Show")).toBe(true);
    expect(s.readings.length).toBeLessThanOrEqual(300);
    expect(s.bookings.length).toBeLessThanOrEqual(38);
  });
});
