import { describe, expect, it } from "vitest";

import { sourceLabel } from "./format";

describe("source labels", () => {
  it("preserves well-known company spelling", () => {
    expect(sourceLabel("simplify")).toBe("Simplify (SWE)");
    expect(sourceLabel("simplify_ai")).toBe("Simplify (AI/Data/ML)");
    expect(sourceLabel("speedyapply")).toBe("SpeedyApply (SWE)");
    expect(sourceLabel("speedyapply_ai")).toBe("SpeedyApply (AI/Data/ML)");
    expect(sourceLabel("ashby:openai")).toBe("OpenAI (Ashby)");
    expect(sourceLabel("lever:shieldai")).toBe("Shield AI (Lever)");
    expect(sourceLabel("lever:palantir")).toBe("Palantir (Lever)");
  });
});
