import { expect, it } from "vitest";

import { displayLabel, outcomeLabel, statusTone } from "./presentation";


it("maps authoritative outcomes to Chinese and preserves unknown values", () => {
  expect(outcomeLabel("done")).toBe("已完成");
  expect(outcomeLabel("partial")).toBe("部分完成");
  expect(outcomeLabel("deferred")).toBe("已延期");
  expect(outcomeLabel("blocked")).toBe("已阻塞");
  expect(outcomeLabel("custom_state")).toBe("custom_state");
});


it("formats missing values without inventing facts", () => {
  expect(displayLabel(null)).toBe("未记录");
  expect(displayLabel("", { "": "空值" })).toBe("未记录");
  expect(displayLabel("passed", { passed: "已通过" })).toBe("已通过");
});


it("assigns stable semantic tones", () => {
  expect(statusTone("passed")).toBe("success");
  expect(statusTone("running")).toBe("info");
  expect(statusTone("not_passed")).toBe("warning");
  expect(statusTone("blocked")).toBe("danger");
  expect(statusTone("none")).toBe("neutral");
});
