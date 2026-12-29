import { locate, navigationFor } from "./nav";

const labels = (role: Parameters<typeof navigationFor>[0]) => navigationFor(role).flatMap((group) => group.items.map((item) => item.label));

describe("navigationFor", () => {
  it("shows a submitter only what they can open", () => {
    expect(labels("submitter")).toEqual([
      "Dashboard",
      "Submit a document",
      "My submissions",
      "Regulations",
      "Company memory",
      "Regulator monitor",
    ]);
  });
  it("adds review, market and the audit log for reviewers, but not user management", () => {
    const seen = labels("compliance");
    expect(seen).toEqual(expect.arrayContaining(["Review queue", "All submissions", "Reports", "Pricing check", "Competitor pricing", "Audit log"]));
    expect(seen).not.toContain("Users");
    expect(seen).not.toContain("System status");
  });
  it("gives administrators everything", () => {
    expect(labels("admin")).toEqual(expect.arrayContaining(["Users", "Settings", "System status"]));
  });
});

describe("locate", () => {
  it("names the page for an address, including pages beneath a menu item", () => {
    expect(locate("/", "admin")).toEqual({ group: null, label: "Dashboard" });
    expect(locate("/submissions/abc", "compliance")).toEqual({ group: "Review", label: "All submissions" });
    expect(locate("/submissions/abc", "submitter")).toEqual({ group: "Review", label: "My submissions" });
    expect(locate("/pricing/market", "legal")).toEqual({ group: "Market", label: "Competitor pricing" });
  });
  it("returns nothing for an address outside the menu", () => {
    expect(locate("/nowhere", "admin")).toBeNull();
    expect(locate("/admin/users", "submitter")).toBeNull();
  });
});
