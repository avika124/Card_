import { render, screen } from "@testing-library/react";

import { Field, Input } from "./field";

describe("Field", () => {
  it("connects the label and the help text to the control", () => {
    render(
      <Field label="Title" hint="Shown to reviewers.">
        <Input />
      </Field>,
    );
    const input = screen.getByLabelText("Title");
    expect(input).toHaveAccessibleDescription("Shown to reviewers.");
    expect(input).not.toBeInvalid();
  });

  it("marks the control invalid and announces the problem in place of the help text", () => {
    render(
      <Field label="Title" hint="Shown to reviewers." error="Give the document a title.">
        <Input />
      </Field>,
    );
    const input = screen.getByLabelText("Title");
    expect(input).toBeInvalid();
    expect(input).toHaveAccessibleDescription("Give the document a title.");
    expect(screen.getByRole("alert")).toHaveTextContent("Give the document a title.");
    expect(screen.queryByText("Shown to reviewers.")).not.toBeInTheDocument();
  });

  it("says when a field is optional", () => {
    render(
      <Field label="Product" optional>
        <Input />
      </Field>,
    );
    expect(screen.getByText("Optional")).toBeInTheDocument();
  });
});
