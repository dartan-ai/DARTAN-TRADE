import { readdirSync } from "node:fs";
import { expect, test } from "vitest";
import { GROUPS, searchTerms, TERMS } from "./glossary";
import { helpFor, SCREENS } from "./screens";

test("cada pantalla de la aplicación tiene su ayuda", () => {
  const screens = readdirSync("src/app/(app)", { withFileTypes: true }).filter((d) => d.isDirectory() && d.name !== "help").map((d) => `/${d.name}`);
  expect(["/", ...screens].filter((s) => !SCREENS[s])).toEqual([]);
});

test("cada término está en un solo grupo del diccionario", () => {
  expect(GROUPS.flatMap((g) => g.terms).sort()).toEqual(Object.keys(TERMS).sort());
});

test("la búsqueda no distingue acentos ni mayúsculas y encuentra otros nombres", () => {
  expect(searchTerms("COMISION")[0]).toBe("comision");
  expect(searchTerms("stop-loss")).toEqual(["stop"]);
  expect(searchTerms("a favor")[0]).toBe("confluencia");
  expect(searchTerms("  ")).toEqual([]);
  expect(searchTerms("zzz")).toEqual([]);
});

test("la ayuda se elige por la dirección", () => {
  expect(helpFor("/")?.name).toBe("Inicio");
  expect(helpFor("/risk/algo")?.name).toBe("Límites de riesgo");
  expect(helpFor("/help")).toBeUndefined();
});
