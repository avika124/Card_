import { applyTextSize, getTextSize, setTextSize } from "./text-size";

describe("text size", () => {
  afterEach(() => {
    delete document.documentElement.dataset.textSize;
  });

  it("is standard until the reader chooses otherwise, and ignores a stored value it does not know", () => {
    expect(getTextSize()).toBe("standard");
    window.localStorage.setItem("complyline.textSize", "enormous");
    expect(getTextSize()).toBe("standard");
  });

  it("marks the page with the choice and remembers it", () => {
    setTextSize("larger");
    expect(document.documentElement.dataset.textSize).toBe("larger");
    expect(getTextSize()).toBe("larger");
    delete document.documentElement.dataset.textSize;
    applyTextSize();                                  // what start-up does on the next visit
    expect(document.documentElement.dataset.textSize).toBe("larger");
    setTextSize("standard");
    expect(document.documentElement.dataset.textSize).toBeUndefined();
  });
});
