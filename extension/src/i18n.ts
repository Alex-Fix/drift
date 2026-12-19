// Localisation without dependencies: typed catalogs (src/locales/<lang>.ts), one `t()` for the popup, the page remote
// and the service worker alike. English is the source; every other catalog is typed against it, so a missing key is a
// compile error. Only the manifest's name and description live in chrome.i18n's _locales (the browser reads those).
import { de } from "./locales/de";
import { en } from "./locales/en";
import { es } from "./locales/es";
import { fr } from "./locales/fr";
import { pl } from "./locales/pl";
import { uk } from "./locales/uk";

export const LANGUAGES = ["en", "uk", "de", "es", "fr", "pl"] as const;
export type Lang = (typeof LANGUAGES)[number];
export type Key = keyof typeof en;
export type Catalog = Record<Key, string>;

export const CATALOGS: Record<Lang, Catalog> = { en, uk, de, es, fr, pl };

/** The language for the first browser language we have (matched by primary subtag: "uk-UA" → uk), else English. */
export function pickLanguage(browserLangs: readonly string[]): Lang {
  for (const tag of browserLangs) {
    const primary = tag.trim().toLowerCase().split(/[-_]/)[0];
    const found = LANGUAGES.find((lang) => lang === primary);
    if (found !== undefined) return found;
  }
  return "en";
}

/** The browser's languages, most preferred first: the UI language of the browser, then the Accept-Language list. */
function browserLanguages(): string[] {
  const langs: string[] = [];
  try {
    if (typeof chrome !== "undefined") langs.push(chrome.i18n.getUILanguage());
  } catch {
    // no chrome.i18n (tests, a plain page)
  }
  if (typeof navigator !== "undefined") langs.push(...navigator.languages, navigator.language);
  return langs.filter((tag) => typeof tag === "string" && tag !== "");
}

let current: Lang | undefined;

/** Pin the language (tests; a future language setting). */
export function setLanguage(lang: Lang): void {
  current = lang;
}

/** Go back to following the browser. */
export function resetLanguage(): void {
  current = undefined;
}

/** The language in use: the pinned one, else the browser's, worked out on first use (so tests can set it first). */
export function language(): Lang {
  current ??= pickLanguage(browserLanguages());
  return current;
}

/** The text for `key` with `{name}` placeholders filled from `params`. A key missing at runtime (the types prevent
 * it) comes back as the key itself, so a gap is visible rather than a crash; an unknown `{name}` is left as written. */
export function t(key: Key, params?: Readonly<Record<string, string | number>>): string {
  const text = CATALOGS[language()][key] as string | undefined;
  if (text === undefined) return key;
  return params === undefined
    ? text
    : text.replace(/\{(\w+)\}/g, (whole, name: string) => {
        const value = params[name];
        return value === undefined ? whole : String(value);
      });
}

/** Fill the static text of a page: `data-i18n` (text), `data-i18n-aria-label`, `data-i18n-title`,
 * `data-i18n-placeholder`. Also sets the document's `lang`. */
export function applyTranslations(root: Document): void {
  root.documentElement.lang = language();
  const attributes = ["aria-label", "title", "placeholder"] as const;
  for (const element of root.querySelectorAll("[data-i18n]")) {
    element.textContent = t(element.getAttribute("data-i18n") as Key);
  }
  for (const attribute of attributes) {
    for (const element of root.querySelectorAll(`[data-i18n-${attribute}]`)) {
      element.setAttribute(attribute, t(element.getAttribute(`data-i18n-${attribute}`) as Key));
    }
  }
}
