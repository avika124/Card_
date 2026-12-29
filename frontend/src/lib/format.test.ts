import { formatDuration, formatRelative, formatUsd, humanize, initials, plural } from "./format";

describe("formatRelative", () => {
  const now = new Date("2026-06-15T12:00:00Z").getTime();
  it("describes recent times in words", () => {
    expect(formatRelative("2026-06-15T11:59:40Z", "—", now)).toBe("just now");
    expect(formatRelative("2026-06-15T11:15:00Z", "—", now)).toBe("45 minutes ago");
    expect(formatRelative("2026-06-15T09:00:00Z", "—", now)).toBe("3 hours ago");
    expect(formatRelative("2026-06-13T12:00:00Z", "—", now)).toBe("2 days ago");
  });
  it("shows the fallback when there is no time, or it cannot be read", () => {
    expect(formatRelative(null, "Never", now)).toBe("Never");
    expect(formatRelative("not a date", "Never", now)).toBe("Never");
  });
});

describe("small helpers", () => {
  it("counts with the right noun", () => {
    expect(plural(1, "finding")).toBe("1 finding");
    expect(plural(0, "finding")).toBe("0 findings");
    expect(plural(2, "entry", "entries")).toBe("2 entries");
  });
  it("turns codes into words", () => {
    expect(humanize("in_review")).toBe("In review");
    expect(humanize("call-center")).toBe("Call center");
  });
  it("makes initials from a name", () => {
    expect(initials("Riley Reviewer")).toBe("RR");
    expect(initials("  cher ")).toBe("C");
  });
  it("formats money and durations", () => {
    expect(formatUsd(95)).toBe("$95");
    expect(formatUsd(1_250_000, true)).toBe("$1.3M");
    expect(formatDuration(75)).toBe("1m 15s");
    expect(formatDuration(8)).toBe("8s");
  });
});
