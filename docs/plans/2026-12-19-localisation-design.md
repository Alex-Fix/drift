# Localisation of the extension

## Decision

The extension speaks English, Ukrainian (`uk`), German (`de`), Spanish (`es`), French (`fr`) and Polish (`pl`). The
language is the browser's: `chrome.i18n.getUILanguage()`, then `navigator.languages`, matched by primary subtag
(`uk-UA` → `uk`, `de-AT` → `de`); anything else (`pt-BR`, `ru`) shows English. There is no language setting yet.

Everything is in the bundle: no runtime dependency, no network, no remote code.

## How it works

- `src/locales/en.ts` is the source catalog and defines the keys. Every other `src/locales/<lang>.ts` is typed
  `Record<keyof typeof en, string>`, so a missing or extra key is a compile error.
- `src/i18n.ts`: `t(key, params?)` fills `{name}` placeholders, `pickLanguage(browserLangs)`, `setLanguage(lang)`.
  The language is worked out on first use (so tests can set it first). A key missing at runtime returns the key itself.
- `popup.html` marks static text with `data-i18n`, and attributes with `data-i18n-aria-label`, `data-i18n-title`,
  `data-i18n-placeholder`; `popup.ts` applies them at start (`applyTranslations`).
- `popup/model.ts` stays pure: it calls `t()` and is tested in English (`test/setup.ts` pins English).
- Plurals are avoided by wording (`frames skipped: {count}`, `{seconds} s`), so there is no plural machinery. If a
  sentence ever needs one, add a small per-language helper (uk and pl have three forms, the others two).
- Receiver names are never declined. Sentences put the name after a preposition (`Playing on {receiver}`), and the
  fallback when the name is unknown (`status.theTv`) is written in the case that fits that slot.

Not translated: protocol values and error codes, log and console text, product names (drift, AirPlay, Chromecast,
Android TV, Google TV, FairPlay), the theme names Midnight Glass, Daylight and Neon Cinema, shell commands, units
(`s`, `ms`, `Mbit/s`), and text that comes from the page (video titles).

## Why not `chrome.i18n` for the UI strings

- Typed catalogs give typed keys and compile-time checks that every language has every key; `chrome.i18n.getMessage`
  takes a string and returns `""` for a typo.
- Placeholders are named (`{name}`) in one place and checked by a test (the same placeholders in every language), instead
  of `$1`-style positions declared in JSON.
- One code path for the popup, the content script (the remote) and the service worker, and plain Vitest tests with no
  `chrome` mock.

## Why `_locales` exists anyway

The browser, not our code, reads the manifest's `name` and `description` (`__MSG_extName__`, `__MSG_extDescription__`,
`default_locale: en`) and shows them in `chrome://extensions` and the store. Only those two strings are in
`src/_locales/<lang>/messages.json`; `build.mjs` copies the folder into `dist/`.

## Adding a language

1. Copy `src/locales/en.ts` to `src/locales/<lang>.ts`, type it `Catalog`, translate the values. Keep the `{placeholders}`
   and the untranslated items above.
2. Add it to `LANGUAGES` and `CATALOGS` in `src/i18n.ts`.
3. Add `src/_locales/<lang>/messages.json` (`extName`, `extDescription`).
4. `npm run check`: the tests compare keys and placeholders with English.
