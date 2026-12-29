import { locate, navigationFor, SETTINGS_TABS, tabsFor } from "./nav";

const labels = (role: Parameters<typeof navigationFor>[0]) => navigationFor(role).flatMap((group) => group.items.map((item) => item.label));

describe("navigationFor", () => {
  it("shows a submitter only what they can open", () => {
    expect(labels("submitter")).toEqual(["Dashboard", "Submit a document", "My submissions", "Offer builder", "Offer template", "Industry pricing", "Industry wording", "Library"]);
  });
  it("adds review, market and the audit log for reviewers, but not settings", () => {
    const seen = labels("compliance");
    expect(seen).toEqual(expect.arrayContaining(["Review queue", "All submissions", "Reports", "Pricing check", "Industry pricing", "Industry wording", "Library", "Audit log"]));
    expect(seen).not.toContain("Settings");
  });
  it("gives administrators settings", () => {
    expect(labels("admin")).toContain("Settings");
    expect(labels("admin")).not.toContain("Audit log");
  });
});

describe("tabsFor", () => {
  const settings = (role: Parameters<typeof navigationFor>[0]) => tabsFor(SETTINGS_TABS, role).map((tab) => tab.label);
  it("gives administrators every settings page and other reviewers only the audit log", () => {
    expect(settings("admin")).toEqual(["People", "Organisation", "Sign-in and security", "Market sources", "System status", "Audit log"]);
    expect(settings("legal")).toEqual(["Audit log"]);
    expect(settings("submitter")).toEqual([]);
  });
});

describe("locate", () => {
  it("names the page for an address, including pages beneath a menu item", () => {
    expect(locate("/", "admin")).toEqual({ group: null, label: "Dashboard" });
    expect(locate("/submissions/abc", "compliance")).toEqual({ group: "Review", label: "All submissions" });
    expect(locate("/submissions/abc", "submitter")).toEqual({ group: "Review", label: "My submissions" });
    expect(locate("/market/wording/late_fee", "submitter")).toEqual({ group: "Market", label: "Industry wording" });
    expect(locate("/offers/abc", "submitter")).toEqual({ group: "Build", label: "Offer builder" });
    expect(locate("/offers/template", "submitter")).toEqual({ group: "Build", label: "Offer template" });
    expect(locate("/library/monitor", "submitter")).toEqual({ group: "Reference", label: "Library" });
    expect(locate("/settings/audit-log", "legal")).toEqual({ group: "Reference", label: "Audit log" });
  });
  it("returns nothing for an address outside the menu", () => {
    expect(locate("/nowhere", "admin")).toBeNull();
    expect(locate("/settings/people", "submitter")).toBeNull();
  });
});
