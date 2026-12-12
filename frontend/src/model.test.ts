import { describe, expect, it } from "vitest";
import { number, pageFromHash, pages, route, title } from "./model";
describe("station presentation", () => {
  it("keeps unavailable measurements distinct from zero", () => {
    expect(number(null)).toBe("—");
    expect(number(0)).toBe("0.0");
  });
  it("resolves every operator view", () => {
    for (const p of pages) expect(pageFromHash("#" + route(p))).toBe(p);
    expect(pageFromHash("#other")).toBe("Overview");
  });
  it("renders the controller state", () =>
    expect(title("WAITING_FOR_SUPPLY")).toBe("Waiting for supply"));
});
