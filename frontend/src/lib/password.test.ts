import { expect, test } from "vitest";
import { newPassword } from "./password";

test("propone contraseñas distintas y fáciles de copiar", () => {
  const many = Array.from({ length: 200 }, newPassword);
  expect(new Set(many).size).toBe(200);
  for (const p of many) expect(p).toMatch(/^([a-hjkmnp-z2-9]{4}-){3}[a-hjkmnp-z2-9]{4}$/);
});
