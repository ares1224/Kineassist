import { describe, expect, it } from "vitest";

import { cn, formatRelativeDate } from "@/lib/utils";

describe("cn", () => {
  it("merges class names and resolves tailwind conflicts", () => {
    expect(cn("px-2", "px-4")).toBe("px-4");
    expect(cn("text-sm", undefined, "font-bold")).toBe("text-sm font-bold");
  });
});

describe("formatRelativeDate", () => {
  it("returns 'à l'instant' for very recent dates", () => {
    expect(formatRelativeDate(new Date().toISOString())).toBe("à l'instant");
  });

  it("returns minutes for dates within the hour", () => {
    const date = new Date(Date.now() - 5 * 60_000).toISOString();
    expect(formatRelativeDate(date)).toBe("il y a 5 min");
  });

  it("returns hours for dates within the day", () => {
    const date = new Date(Date.now() - 3 * 3_600_000).toISOString();
    expect(formatRelativeDate(date)).toBe("il y a 3 h");
  });
});
