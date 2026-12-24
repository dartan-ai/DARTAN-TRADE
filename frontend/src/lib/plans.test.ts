import { expect, test } from "vitest";
import { evenly, total } from "./plans";

test("el reparto igual siempre suma 100", () => {
  for (let n = 1; n <= 15; n++) expect(total(evenly(Array.from({ length: n }, (_, i) => `A${i}/USD`)))).toBe(100);
});

test("la suma admite coma decimal y detecta lo que no es un número", () => {
  expect(total([{ symbol: "A", weight: "33,3" }, { symbol: "B", weight: "66.7" }])).toBe(100);
  expect(total([{ symbol: "A", weight: "" }, { symbol: "B", weight: "50" }])).toBeNull();
});
