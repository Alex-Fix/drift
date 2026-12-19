import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it } from "vitest";
import { CATALOGS, LANGUAGES, pickLanguage, resetLanguage, setLanguage, t, type Key, type Lang } from "../src/i18n";
import { en } from "../src/locales/en";
import { castSummary, explain, hostCard } from "../src/popup/model";

const placeholders = (text: string): string[] => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1] ?? "").sort();
const keys = Object.keys(en) as Key[];

afterEach(() => {
  setLanguage("en");
});

describe("pickLanguage", () => {
  it("picks the language from the browser's languages by primary subtag", () => {
    expect(pickLanguage(["uk-UA"])).toBe("uk");
    expect(pickLanguage(["de-AT"])).toBe("de");
    expect(pickLanguage(["fr"])).toBe("fr");
    expect(pickLanguage(["pl-PL"])).toBe("pl");
    expect(pickLanguage(["es-MX"])).toBe("es");
    expect(pickLanguage(["en-US"])).toBe("en");
  });

  it("falls back to English for languages drift doesn't have", () => {
    expect(pickLanguage(["pt-BR"])).toBe("en");
    expect(pickLanguage(["ru"])).toBe("en");
    expect(pickLanguage([])).toBe("en");
    expect(pickLanguage([""])).toBe("en");
  });

  it("takes the first language in the list that drift has", () => {
    expect(pickLanguage(["ru-RU", "uk", "en"])).toBe("uk");
    expect(pickLanguage(["pt-BR", "de-DE", "fr"])).toBe("de");
  });

  it("ignores case and underscores", () => {
    expect(pickLanguage(["UK_ua"])).toBe("uk");
  });
});

describe("the catalogs", () => {
  it.each(LANGUAGES)("%s has exactly the keys of English", (lang) => {
    expect(Object.keys(CATALOGS[lang]).sort()).toEqual([...keys].sort());
  });

  it.each(LANGUAGES)("%s uses the same placeholders as English for every key", (lang) => {
    for (const key of keys) {
      expect(placeholders(CATALOGS[lang][key]), `${lang}: ${key}`).toEqual(placeholders(en[key]));
    }
  });

  it.each(LANGUAGES)("%s has no empty value", (lang) => {
    for (const key of keys) expect(CATALOGS[lang][key].trim(), `${lang}: ${key}`).not.toBe("");
  });

  it("keeps the shell command and product names in every language", () => {
    for (const lang of LANGUAGES) {
      expect(CATALOGS[lang]["error.host_missing"]).toContain("scripts/install-host.sh --extension-id");
      expect(CATALOGS[lang]["error.mirror_unsupported"]).toContain("FairPlay");
    }
  });
});

describe("t", () => {
  it("returns the text of the current language", () => {
    setLanguage("de");
    expect(t("ui.cancel")).toBe("Abbrechen");
    setLanguage("uk");
    expect(t("ui.cancel")).toBe("Скасувати");
  });

  it("substitutes {name} placeholders", () => {
    expect(t("status.paired", { name: "Living Room" })).toBe("Paired with Living Room.");
    expect(t("host.outdatedText", { needed: 2, have: "1.0.0" })).toBe(
      "This version of drift needs drift-host 2 or newer (you have 1.0.0).",
    );
  });

  it("substitutes every occurrence and leaves unknown placeholders as written", () => {
    expect(t("status.paired", {})).toBe("Paired with {name}.");
    expect(t("status.paired")).toBe("Paired with {name}.");
  });

  it("doesn't treat the substituted text as a template", () => {
    expect(t("status.paired", { name: "{name}" })).toBe("Paired with {name}.");
  });

  it("returns the key itself when a key is missing at runtime", () => {
    expect(t("no.such.key" as Key)).toBe("no.such.key");
  });

  it("follows the browser's language until one is set, working it out lazily", () => {
    resetLanguage();
    const lang: Lang = pickLanguage(navigator.languages);
    expect(t("ui.cancel")).toBe(CATALOGS[lang]["ui.cancel"]);
  });
});

describe("the model in another language", () => {
  it("speaks Ukrainian when asked to", () => {
    setLanguage("uk");
    expect(
      castSummary(
        {
          kind: "mirror",
          title: "x",
          session: "s",
          device: "d",
          mode: "page",
          codec: "h264",
          width: 1,
          height: 1,
          fps: 1,
        },
        "TV",
      ).title,
    ).toBe("Дзеркалення на TV");
    expect(explain("tab_closed")).toBe("вкладку закрито");
    expect(explain("???")).toBe("Щось пішло не так (???).");
    expect(hostCard({ kind: "missing" }, "Linux").button).toBe("Завантажити для Linux");
  });
});

describe("the popup page", () => {
  it("only refers to keys that exist in every language", () => {
    const html = readFileSync(new URL("../src/popup/popup.html", import.meta.url), "utf8");
    const keys = [...html.matchAll(/data-i18n(?:-[a-z-]+)?="([^"]+)"/g)].map((m) => m[1] ?? "");
    expect(keys.length).toBeGreaterThan(10);
    for (const key of keys) expect(Object.keys(en), key).toContain(key);
  });
});
