import { fireEvent, screen, waitFor } from "@testing-library/react";

import { httpError, mockApi, renderApp } from "@/test/render";

import SubmitPage from "./SubmitPage";

const catalog = {
  "GET /regulations": () => ({
    regulations: {
      udaap: { label: "UDAAP", description: "Unfair, deceptive or abusive acts" },
      tila: { label: "TILA / Reg Z", description: "Truth in Lending" },
    },
  }),
  "GET /memory/doc-types": () => ({ doc_types: { marketing: "Marketing Materials", policy: "Policy" } }),
  "GET /memory/stats": () => ({ total: 0, company: "Example Bank" }),
};

const submitButton = () => screen.getByRole("button", { name: "Submit for analysis" });
/** The regulations and the comparison switch are tucked away until asked for. */
const openChoices = async () => fireEvent.click(await screen.findByRole("button", { name: "Change what\u2019s checked" }));

describe("SubmitPage", () => {
  it("says what is missing instead of sending an incomplete form", async () => {
    const calls = mockApi(catalog);
    renderApp(<SubmitPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Submit for analysis" }));

    expect(await screen.findByText("Give the document a title.")).toBeInTheDocument();
    expect(screen.getByText("Paste the text of the document.")).toBeInTheDocument();
    expect(screen.getByLabelText("Title")).toBeInvalid();
    expect(calls.some((call) => call.method === "POST")).toBe(false);
  });

  it("requires at least one regulation", async () => {
    mockApi(catalog);
    renderApp(<SubmitPage />);
    await openChoices();
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.getByText(/No regulation is selected\./)).toBeInTheDocument();
    fireEvent.click(submitButton());
    expect(await screen.findByText("Select at least one regulation.")).toBeInTheDocument();
  });

  it("checks everything by default and keeps the choices out of the way", async () => {
    mockApi(catalog);
    renderApp(<SubmitPage />);
    expect(await screen.findByText(/Checked against all 2 regulations\./)).toBeInTheDocument();
    expect(screen.getByText(/Not compared with earlier company communications\./)).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: /TILA/ })).not.toBeInTheDocument();

    await openChoices();
    fireEvent.click(screen.getByRole("checkbox", { name: /TILA/ }));
    expect(screen.getByText(/Checked against 1 of 2 regulations\./)).toBeInTheDocument();
  });

  it("opens the choices when the problem is inside them", async () => {
    mockApi(catalog);
    renderApp(<SubmitPage />);
    await openChoices();
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    fireEvent.click(screen.getByRole("button", { name: "Hide the choices" }));
    expect(screen.queryByRole("checkbox", { name: /TILA/ })).not.toBeInTheDocument();
    fireEvent.click(submitButton());
    expect(await screen.findByRole("checkbox", { name: /TILA/ })).toBeInTheDocument();
    expect(screen.getByText("Select at least one regulation.")).toBeInTheDocument();
  });

  it("sends the document with the chosen regulations, then opens it", async () => {
    const calls = mockApi({ ...catalog, "POST /submissions": () => ({ id: "sub-1", status: "analyzing" }) });
    renderApp(<SubmitPage />, { at: "/submit", path: "/submit" });

    fireEvent.change(await screen.findByLabelText("Title"), { target: { value: "  Spring mailer " } });
    fireEvent.change(screen.getByLabelText("Document text"), { target: { value: "0% intro APR for 15 months" } });
    await openChoices();
    fireEvent.click(screen.getByRole("checkbox", { name: /TILA/ })); // untick one
    fireEvent.click(submitButton());

    expect(await screen.findByText("other page: /submit")).toBeInTheDocument(); // it navigated away
    const post = calls.find((call) => call.method === "POST")!;
    const form = post.body as FormData;
    expect(form.get("title")).toBe("Spring mailer");
    expect(form.get("regulations")).toBe("udaap");
    expect(form.get("text")).toBe("0% intro APR for 15 months");
    expect(form.get("product")).toBe("general");
    // Comparing with earlier communications is off unless asked for: it adds a minute.
    expect(form.get("run_conflict")).toBe("false");
  });

  it("warns when a comparison is asked for but company memory is empty", async () => {
    mockApi(catalog);
    renderApp(<SubmitPage />);
    await openChoices();
    fireEvent.click(screen.getByRole("switch", { name: /compare with earlier company communications/i }));
    expect(await screen.findByText("Company memory is empty")).toBeInTheDocument();
  });

  it("keeps what was typed and shows the reason when the server refuses", async () => {
    mockApi({
      ...catalog,
      "POST /submissions": () => {
        throw httpError(413, "The file is larger than the 10 MB limit.");
      },
    });
    renderApp(<SubmitPage />);
    fireEvent.change(await screen.findByLabelText("Title"), { target: { value: "Spring mailer" } });
    fireEvent.change(screen.getByLabelText("Document text"), { target: { value: "text" } });
    fireEvent.click(submitButton());
    expect(await screen.findByText("The document could not be submitted")).toBeInTheDocument();
    expect(screen.getByText("The file is larger than the 10 MB limit.")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText("Title")).toHaveValue("Spring mailer"));
  });
});
