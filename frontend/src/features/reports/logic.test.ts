import { issuesByRegulation } from "./logic";

it("adds up issues per regulation, leaves out passes, and ranks by total", () => {
  const rows = issuesByRegulation([
    { regulation: "UDAAP", severity: "low", cnt: 4 },
    { regulation: "SCRA", severity: "pass", cnt: 9 },
    { regulation: "UDAAP", severity: "high", cnt: 3 },
    { regulation: "TILA", severity: "medium", cnt: 8 },
  ]);
  expect(rows).toEqual([
    { regulation: "TILA", counts: { high: 0, medium: 8, low: 0 }, total: 8 },
    { regulation: "UDAAP", counts: { high: 3, medium: 0, low: 4 }, total: 7 },
  ]);
});
