// Bundles each extension entry point with esbuild and copies the static files into dist/ ("Load unpacked" target).
import { context, build } from "esbuild";
import { Buffer } from "node:buffer";
import { createHash } from "node:crypto";
import { cp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import process from "node:process";

const watch = process.argv.includes("--watch");
// --store: the Chrome Web Store zip, without `key` (the store holds the private key and sets the id itself).
const store = process.argv.includes("--store");

// The Chrome Web Store item's public key. Development builds carry it, so an unpacked drift has the store's id and
// one drift-host registration (STORE_EXTENSION_ID in host/src/drift_host/install.py) serves both.
const STORE_KEY =
  "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAxJXwUIgqqQRNw0kX3BM2/yVx1OBNYNnwUo+6bJm2b+N9KB+abmE88nw2aYTgiVLw+LE7" +
  "gJq5JZmce+mUnD7y9qcKETiYkqvYdjkhzWasrR0QtP08LI6EH4mIGrLxx9UGl3VDvZFSZ37pTjoT4gzjrQhF+i2xbtjnf/CjAndRndQ/Re/h5EF3" +
  "pS2rV60j9y4nKumLqWBbgn86CWf3BpAEqdXE0BqDzqc+49ZSBwnCvvYgbCMmiI/ZydLpee8QwhxVntlgEabwgkfSxDcTib2EZhVN5HEXzh5J8mLL" +
  "0tHEE/cpyR9/V/ZA+/eeoBlPqj+fcjoMIAOy2oxlCrgIWlnsnQIDAQAB";
const STORE_ID = "oggklijkemjdmchnglnfodcbicpjcmdn";

/** Chrome's extension id for a public key: the first 32 hex digits of its SHA-256, written with the letters a-p. */
function extensionId(key) {
  const hex = createHash("sha256").update(Buffer.from(key, "base64")).digest("hex").slice(0, 32);
  return [...hex].map((digit) => String.fromCharCode(97 + parseInt(digit, 16))).join("");
}

if (extensionId(STORE_KEY) !== STORE_ID) throw new Error("STORE_KEY doesn't belong to the store extension id");
const hostId = /STORE_EXTENSION_ID: str \| None = "([a-p]{32})"/.exec(
  await readFile("../host/src/drift_host/install.py", "utf8"),
)?.[1];
if (hostId !== STORE_ID) throw new Error(`drift-host's STORE_EXTENSION_ID (${String(hostId)}) isn't ${STORE_ID}`);
const options = {
  entryPoints: {
    background: "src/background/index.ts",
    popup: "src/popup/popup.ts",
    offscreen: "src/offscreen/offscreen.ts",
  },
  outdir: "dist",
  bundle: true,
  format: "esm",
  target: "chrome120",
  sourcemap: true,
  logLevel: "info",
};

await rm("dist", { recursive: true, force: true });
await mkdir("dist", { recursive: true });
for (const file of ["manifest.json", "popup/popup.html", "popup/popup.css", "offscreen/offscreen.html"]) {
  await cp(`src/${file}`, `dist/${file.split("/").at(-1)}`);
}
if (!store) {
  const manifest = JSON.parse(await readFile("dist/manifest.json", "utf8"));
  await writeFile("dist/manifest.json", JSON.stringify({ ...manifest, key: STORE_KEY }, null, 2) + "\n");
}
// Translated manifest strings (name, description) for chrome.i18n; everything else is in src/locales (bundled).
await cp("src/_locales", "dist/_locales", { recursive: true });
// Icons: the PNGs scripts/render-icons.sh renders from the SVG sources (committed, so the build needs no renderer).
await mkdir("dist/icons", { recursive: true });
for (const size of [16, 32, 48, 128])
  await cp(`src/icons/icon-${String(size)}.png`, `dist/icons/icon-${String(size)}.png`);

// Injected with executeScript({ files }), which runs classic scripts: bundled as an IIFE, not a module.
const content = {
  ...options,
  entryPoints: { capture: "src/content/capture.ts", overlay: "src/content/overlay.ts" },
  format: "iife",
};

if (watch) {
  await Promise.all([options, content].map(async (o) => (await context(o)).watch()));
} else {
  await Promise.all([build(options), build(content)]);
}
