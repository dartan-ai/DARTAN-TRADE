import { describe, expect, it } from "vitest";
import { ago, base, compact, editable, label, money, parseDecimal, pct, price } from "./format";

describe("formato", () => {
  it("adapta los decimales a la magnitud", () => {
    expect(price(98123.456)).toBe("98.123,46");
    expect(price(0.123456)).toBe("0,12346");
    expect(price(null)).toBe("–");
  });
  it("no muestra un cero con signo negativo", () => {
    expect(money(-0.001, true)).toBe("0,00");
    expect(pct(-0.0001, true)).toBe("0,00 %");
    expect(pct(1.5, true)).toBe("+1,50 %");
  });
  it("quita la x de las acciones tokenizadas y no toca lo demás", () => {
    expect([label("AAPLx/USD"), base("BRK.Bx/USD"), base("AAPLx")]).toEqual(["AAPL/USD", "BRK.B", "AAPL"]);
    expect([label("AVAX/USD"), base("BTC/USD")]).toEqual(["AVAX/USD", "BTC"]);
  });
  it("usa la escala numérica española", () => {
    expect(compact(3.21e12)).toBe("3,21 billones");
    expect(compact(85.3e9)).toBe("85,3 mil M");
  });
  it("rechaza números ambiguos o incompletos", () => {
    expect(parseDecimal("95,5")).toBe(95.5);
    expect(parseDecimal("95.5")).toBe(95.5);
    for (const bad of ["", "1.234,5", "abc", "-3", "0", "1e5"]) expect(parseDecimal(bad)).toBeNull();
  });
  it("un valor editable vuelve al mismo número", () => {
    for (const v of [98123.45, 0.12345, 7, 100]) expect(parseDecimal(editable(v))).toBe(v);
  });
  it("calcula el tiempo transcurrido", () => {
    expect(ago(1000, 1000_000 + 125_000)).toBe("hace 2 min");
  });
});
