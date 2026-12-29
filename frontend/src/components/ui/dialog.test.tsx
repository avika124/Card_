import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";

import { ConfirmDialog, Dialog } from "./dialog";

function Harness({ kind }: { kind: "dialog" | "confirm" }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button onClick={() => setOpen(true)}>Open</button>
      {kind === "dialog" ? (
        <Dialog open={open} onOpenChange={setOpen} title="Add a document">
          <input aria-label="Name" />
        </Dialog>
      ) : (
        <ConfirmDialog open={open} onOpenChange={setOpen} title="Remove it?" description="This cannot be undone." confirmLabel="Remove" onConfirm={() => setOpen(false)} />
      )}
    </>
  );
}

describe.each(["dialog", "confirm"] as const)("%s", (kind) => {
  it("moves focus inside when it opens and back to the opener when it closes", async () => {
    render(<Harness kind={kind} />);
    const opener = screen.getByRole("button", { name: "Open" });
    opener.focus();
    fireEvent.click(opener);

    const dialog = await screen.findByRole(kind === "dialog" ? "dialog" : "alertdialog");
    await waitFor(() => expect(dialog.contains(document.activeElement)).toBe(true));

    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole(kind === "dialog" ? "dialog" : "alertdialog")).not.toBeInTheDocument());
    expect(opener).toHaveFocus();
  });
});

it("a confirmation starts on Cancel, so Enter does not remove anything by accident", async () => {
  render(<Harness kind="confirm" />);
  fireEvent.click(screen.getByRole("button", { name: "Open" }));
  await screen.findByRole("alertdialog");
  await waitFor(() => expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus());
});
