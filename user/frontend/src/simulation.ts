import { useEffect, useReducer } from "react";

export type BookingStatus = "Waiting" | "Checking in" | "Collecting" | "Collected" | "No Show" | "Cancelled";
export type Booking = {
  number: number;
  mine: boolean;
  status: BookingStatus;
  remaining: number;
  autoCheckInAt: number;
};
export type Notice = { at: number; text: string; kind: "arrival" | "pause" | "booking" };
export type Reading = { at: number; pressure: number };
export type Session = {
  id: string;
  seed: number;
  now: number;
  flowing: boolean;
  pressure: number;
  arrival: number;
  changesAt: number;
  nextBookingAt: number;
  nextNumber: number;
  bookings: Booking[];
  readings: Reading[];
  notices: Notice[];
};

export const arrivalMessage = "Water is now available. Book your collection turn.";
export const turnMessage = "It is your turn! Please scan your QR code at the tap.";
export const queueNumber = (number: number) => "AQ" + String(number).padStart(3, "0");
export const isActive = (b: Booking) => ["Waiting", "Checking in", "Collecting"].includes(b.status);
export const serving = (s: Session) => s.bookings.find(b => b.status === "Checking in" || b.status === "Collecting");
export const myBooking = (s: Session) => s.bookings.find(b => b.mine && isActive(b));

// The seed belongs to the session. Replaying a React reducer action has the same result.
function between(s: Session, min: number, max: number) {
  s.seed = (Math.imul(s.seed, 1664525) + 1013904223) >>> 0;
  return min + Math.floor((s.seed / 4294967296) * (max - min + 1));
}

function notify(s: Session, kind: Notice["kind"], text: string) {
  s.notices = [{ at: s.now, text, kind }, ...s.notices].slice(0, 24);
}

function addBooking(s: Session, mine: boolean) {
  const present = !mine && between(s, 1, 100) <= 75;
  s.bookings.push({
    number: s.nextNumber++, mine, status: "Waiting", remaining: 0,
    autoCheckInAt: present ? between(s, 2, 7) : -1,
  });
}

function callNext(s: Session) {
  if (!s.flowing || serving(s)) return;
  const next = s.bookings.find(b => b.status === "Waiting");
  if (!next) return;
  next.status = "Checking in";
  next.remaining = 10;
  if (next.mine) notify(s, "booking", turnMessage);
}

function collect(s: Session, b: Booking) {
  b.status = "Collecting";
  b.remaining = between(s, 4, 7);
  if (b.mine) notify(s, "booking", "Simulated QR verified. Your water collection has started.");
}

function tick(s: Session) {
  if (s.now >= s.changesAt) {
    s.flowing = !s.flowing;
    if (s.flowing) s.arrival = s.now;
    s.changesAt = s.now + 1000 * (s.flowing ? between(s, 65, 100) : between(s, 8, 16));
    notify(s, s.flowing ? "arrival" : "pause", s.flowing ? arrivalMessage : "Water flow has stopped. The queue will resume when water returns.");
  }
  s.pressure = s.flowing ? Math.min(3.6, Math.max(1.5, (s.pressure || 2.5) + between(s, -22, 22) / 100)) : 0;
  s.pressure = Math.round(s.pressure * 100) / 100;
  s.readings = [...s.readings.filter(r => r.at > s.now - 300000), { at: s.now, pressure: s.pressure }];
  if (!s.flowing) return;

  if (s.now >= s.nextBookingAt) {
    if (s.bookings.filter(isActive).length < 8) addBooking(s, false);
    s.nextBookingAt = s.now + between(s, 7, 19) * 1000;
  }
  const current = serving(s);
  if (current) {
    current.remaining -= 1;
    if (current.status === "Checking in" && current.remaining === current.autoCheckInAt) {
      collect(s, current);
    } else if (current.remaining <= 0) {
      current.status = current.status === "Collecting" ? "Collected" : "No Show";
      if (current.mine) notify(s, "booking", current.status === "Collected"
        ? "Your water collection is complete."
        : "Your check-in expired. You can book another turn.");
    }
  }
  callNext(s);
  // Keep a short history while preserving every active turn.
  s.bookings = s.bookings.filter((b, i) => isActive(b) || i >= s.bookings.length - 30);
}

export type Action =
  | { type: "start"; id: string; now: number; seed: number }
  | { type: "tick"; id: string; now: number }
  | { type: "stop" | "book" | "cancel" | "verify"; id: string };

export function simulationReducer(state: Session | null, action: Action): Session | null {
  if (action.type === "start") {
    if (state) return state;
    const s: Session = {
      id: action.id, seed: action.seed, now: action.now, flowing: true, pressure: 0,
      arrival: action.now, changesAt: 0, nextBookingAt: 0, nextNumber: 1,
      bookings: [], readings: [], notices: [],
    };
    s.pressure = between(s, 180, 330) / 100;
    s.readings.push({ at: s.now, pressure: s.pressure });
    s.changesAt = s.now + between(s, 65, 100) * 1000;
    s.nextBookingAt = s.now + between(s, 5, 12) * 1000;
    const count = between(s, 2, 4);
    for (let i = 0; i < count; i++) addBooking(s, false);
    notify(s, "arrival", arrivalMessage);
    callNext(s);
    return s;
  }
  if (!state || state.id !== action.id) return state;
  if (action.type === "stop") return null;
  const s = { ...state, bookings: state.bookings.map(b => ({ ...b })) };
  const mine = myBooking(s);
  switch (action.type) {
    case "tick":
      s.now = action.now;
      tick(s);
      break;
    case "book":
      if (!s.flowing || mine) return state;
      addBooking(s, true);
      callNext(s);
      break;
    case "cancel":
      if (!mine || mine.status === "Collecting") return state;
      mine.status = "Cancelled";
      callNext(s);
      break;
    case "verify":
      if (!s.flowing || mine?.status !== "Checking in") return state;
      collect(s, mine);
      break;
  }
  return s;
}

export function useSimulation() {
  const [session, dispatch] = useReducer(simulationReducer, null);
  const id = session?.id;
  useEffect(() => {
    if (!id) return;
    const timer = window.setInterval(() => dispatch({ type: "tick", id, now: Date.now() }), 1000);
    return () => window.clearInterval(timer);
  }, [id]);
  function toggle() {
    if (id) dispatch({ type: "stop", id });
    else dispatch({ type: "start", id: crypto.randomUUID(), seed: crypto.getRandomValues(new Uint32Array(1))[0], now: Date.now() });
  }
  function act(type: "book" | "verify" | "cancel") {
    if (id) dispatch({ type, id });
  }
  return { session, toggle, act };
}
