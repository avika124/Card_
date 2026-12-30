/**
 * The reader's choice of text size, kept in this browser.
 *
 * Every size in the interface is in rem, so changing the root size scales text, spacing
 * and controls together, the way browser zoom does, without the layout breakpoints moving.
 */
export const TEXT_SIZES = [
  { value: "standard", label: "Standard" },
  { value: "large", label: "Large" },
  { value: "larger", label: "Larger" },
] as const;

export type TextSize = (typeof TEXT_SIZES)[number]["value"];

const KEY = "complyline.textSize";

export function getTextSize(): TextSize {
  try {
    const stored = window.localStorage.getItem(KEY);
    return TEXT_SIZES.some((size) => size.value === stored) ? (stored as TextSize) : "standard";
  } catch {
    return "standard";
  }
}

/** Put the choice on the page. Called once at start-up and again whenever it changes. */
export function applyTextSize(size: TextSize = getTextSize()): void {
  if (size === "standard") delete document.documentElement.dataset.textSize;
  else document.documentElement.dataset.textSize = size;
}

export function setTextSize(size: TextSize): void {
  try {
    window.localStorage.setItem(KEY, size);
  } catch {
    // Private browsing: the choice lasts for this visit only.
  }
  applyTextSize(size);
}
