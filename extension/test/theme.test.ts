import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { clock } from "../src/clock";
import { clock as popupClock } from "../src/popup/model";
import { THEME_TOKENS, TOKEN_VARS, type ThemeName } from "../src/theme";

const css = readFileSync(new URL("../src/popup/popup.css", import.meta.url), "utf8");

/** The custom properties declared in every rule block whose selector contains `selector`. */
function declared(selector: string): Map<string, string> {
  const found = new Map<string, string>();
  for (const [, selectors, body] of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    if (!selectors?.includes(selector)) continue;
    for (const [, name, value] of (body ?? "").matchAll(/(--[\w-]+):\s*([^;]+?);/g)) {
      if (name !== undefined && value !== undefined) found.set(name, value.trim());
    }
  }
  return found;
}

/** What the popup paints with in a theme: the base block's values, then the theme's own on top. */
function popupTokens(theme: ThemeName): Map<string, string> {
  return new Map([...declared(":root,"), ...declared(`[data-theme="${theme}"]`)]);
}

describe("the page remote's theme values", () => {
  for (const theme of ["midnight", "daylight", "neon"] as const) {
    it(`match popup.css for ${theme}`, () => {
      const popup = popupTokens(theme);
      for (const [key, name] of TOKEN_VARS) {
        if (key === "radius") continue; // the remote's own corner size, not a popup token
        expect(popup.get(name), `${theme} ${name}`).toBe(THEME_TOKENS[theme][key]);
      }
    });
  }

  it("cover every theme popup.css defines", () => {
    const themes = [...css.matchAll(/:root\[data-theme="(\w+)"\]/g)].map((m) => m[1]);
    expect(new Set(themes)).toEqual(new Set(Object.keys(THEME_TOKENS)));
  });
});

describe("popup.css", () => {
  it("states each theme once, with no copy for the system's light theme", () => {
    expect(css).not.toMatch(/prefers-color-scheme/);
    expect(css).not.toMatch(/:not\(\[data-theme\]\)/);
  });

  it("defines no token that no rule uses", () => {
    const defined = new Set([...css.matchAll(/^\s*(--[\w-]+):/gm)].map((m) => m[1]));
    for (const name of defined) {
      if (name === undefined) continue;
      expect(css.includes(`var(${name})`), `${name} is unused`).toBe(true);
    }
  });

  it("gives Daylight a value for every colour token Midnight Glass has", () => {
    const colours = (theme: string) =>
      [...declared(`[data-theme="${theme}"]`).keys()].filter((k) => !/^--(r|fs)-/.test(k));
    const daylight = colours("daylight");
    for (const name of colours("midnight")) {
      if (["--title-font", "--title-size"].includes(name)) continue;
      expect(daylight, name).toContain(name);
    }
  });
});

describe("the shared clock", () => {
  it("is the one the popup uses", () => {
    expect(popupClock).toBe(clock);
    expect(clock(75)).toBe("1:15");
    expect(clock(3723)).toBe("1:02:03");
  });
});
