import { locate, navigationFor, place, SETTINGS_TABS, tabsFor } from "./nav";

type RoleName = Parameters<typeof navigationFor>[0];
const labels = (role: RoleName) => navigationFor(role).map((item) => item.label);
const pages = (role: RoleName, label: string) => (navigationFor(role).find((item) => item.label === label)?.pages ?? []).map((page) => page.label);

describe("navigationFor", () => {
  it("shows a submitter only what they can open", () => {
    expect(labels("submitter")).toEqual(["Home", "My submissions", "Offers", "Market", "Library"]);
    expect(pages("submitter", "Market")).toEqual(["Industry pricing", "Industry wording"]);
  });
  it("adds review, reports, the pricing check and the audit log for reviewers, but not settings", () => {
    expect(labels("compliance")).toEqual(["Home", "Review", "Submissions", "Offers", "Market", "Library", "Reports", "Records"]);
    expect(pages("compliance", "Market")).toEqual(["Industry pricing", "Industry wording", "Pricing check"]);
  });
  it("gives administrators settings", () => {
    expect(labels("admin")).toContain("Settings");
    expect(labels("admin")).not.toContain("Records");
  });
});

describe("tabsFor", () => {
  const settings = (role: RoleName) => tabsFor(SETTINGS_TABS, role).map((tab) => tab.label);
  it("gives administrators every settings page and other reviewers only the audit log", () => {
    expect(settings("admin")).toEqual(["People", "Organisation", "Sign-in and security", "Market sources", "System status", "Audit log", "Accuracy check"]);
    expect(settings("legal")).toEqual(["Audit log", "Accuracy check"]);
    expect(settings("submitter")).toEqual([]);
  });
});

describe("place", () => {
  it("finds the item in the bar and the page inside it", () => {
    expect(place("/offers/abc", "submitter")).toMatchObject({ item: { label: "Offers" }, page: { label: "Offer builder" } });
    expect(place("/offers/template", "submitter")).toMatchObject({ item: { label: "Offers" }, page: { label: "Offer template" } });
    expect(place("/pricing/check", "legal")).toMatchObject({ item: { label: "Market" }, page: { label: "Pricing check" } });
    expect(place("/queue/abc", "legal")).toMatchObject({ item: { label: "Review" }, page: null });
  });
});

describe("locate", () => {
  it("names the page for an address, including pages beneath an item", () => {
    expect(locate("/", "admin")).toEqual({ group: null, label: "Home" });
    expect(locate("/submissions/abc", "compliance")).toEqual({ group: null, label: "Submissions" });
    expect(locate("/submissions/abc", "submitter")).toEqual({ group: null, label: "My submissions" });
    expect(locate("/market/wording/late_fee", "submitter")).toEqual({ group: "Market", label: "Industry wording" });
    expect(locate("/offers/abc", "submitter")).toEqual({ group: "Offers", label: "Offer builder" });
    expect(locate("/offers/template", "submitter")).toEqual({ group: "Offers", label: "Offer template" });
    expect(locate("/library/monitor", "submitter")).toEqual({ group: "Library", label: "Regulator monitor" });
    expect(locate("/settings/audit-log", "legal")).toEqual({ group: "Records", label: "Audit log" });
    expect(locate("/settings/accuracy", "admin")).toEqual({ group: "Settings", label: "Accuracy check" });
  });
  it("returns nothing for an address outside the bar", () => {
    expect(locate("/nowhere", "admin")).toBeNull();
    expect(locate("/settings/people", "submitter")).toBeNull();
    expect(locate("/pricing/check", "submitter")).toBeNull();
  });
});
