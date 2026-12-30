import { describe, expect, it } from "vitest";
import { dateOf, timeOf, upcomingDays } from "./time";

describe("clinic time", () => {
  it("shows Nairobi time whatever the offset", () => {
    expect(timeOf("2030-01-08T07:00:00Z")).toBe("10:00");
    expect(dateOf("2030-01-07T22:00:00Z")).toBe("2030-01-08");
  });

  it("starts the date list on the clinic's today", () => {
    const days = upcomingDays(3, new Date("2030-01-31T22:30:00Z"));
    expect(days.map((d) => d.iso)).toEqual(["2030-02-01", "2030-02-02", "2030-02-03"]);
    expect(days[0].weekday).toBe("Today");
  });
});
