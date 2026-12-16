# Releasing drift

How a version goes out. The workflow (`.github/workflows/release.yml`) builds and tests everything; people do what a
workflow can't: try it on a real TV, publish, and submit to the Chrome Web Store.

## One-time setup

- [x] **Chrome Web Store:** a developer account (one-time fee) with 2-step verification. Upload the extension zip from
      a release by hand as the first draft: the store assigns drift's permanent id. Done 2026-12-04: the id is
      `oggklijkemjdmchnglnfodcbicpjcmdn`.
      - Put that id in `host/src/drift_host/install.py` (`STORE_EXTENSION_ID`). Releases refuse to build installers
        without it.
      - Put the item's public key in `extension/build.mjs` (`STORE_KEY`): development builds (`npm run build`) carry it
        as `key`, so unpacked builds share the id; `npm run build:store` (the release's zip) leaves it out. The build
        checks that the key, its id and `STORE_EXTENSION_ID` agree.
      - The listing text, images and privacy answers are in `docs/store/listing.md`.
- [ ] **PyPI:** an account. On the `drift-host` project (or as a pending publisher, before the first upload), add a
      trusted publisher: owner `Alex-Fix`, repository `drift`, workflow `release.yml`, environment `pypi`. Create the
      `pypi` environment in the repository settings, then set the repository variable `PYPI_PUBLISH` to `true`.
- [ ] **Signing (later):** an Apple Developer ID Installer certificate (`APPLE_INSTALLER_IDENTITY`, plus notarization)
      and a Windows code-signing option. The macOS script (`host/packaging/macos/build-pkg.sh`) takes the identity as
      `APPLE_INSTALLER_IDENTITY`; the Windows script (`scripts/build-installer.sh`) has no signing step yet, so Windows
      signing needs script changes as well as the certificate. Importing the certificates in CI comes with the secrets.

## Each release

1. **Version and notes.**
   - [ ] `scripts/set-version.sh X.Y.Z` (or `X.Y.Z-rc.N` for a release candidate).
   - [ ] `CHANGELOG.md`: rename `[Unreleased]` to `[X.Y.Z] — <date>` and add a fresh `[Unreleased]`. The workflow refuses
         a tag without a changelog section.
   - [ ] Commit, open a PR, and merge it once CI is green. The release dry run runs only on pull requests that touch
         `release.yml`, `ci.yml`, `host/packaging/`, `scripts/build-*.sh` or `scripts/release-notes.sh`; a version PR
         (manifest, package files, changelog) gets the CI checks only.
2. **Tag.**
   - [ ] `git tag vX.Y.Z && git push origin vX.Y.Z` on `main`.
   - [ ] Wait for the release workflow. It runs every CI check, builds the installers for the store id, installs and
         verifies each on a fresh machine, builds the store zip and the PyPI packages, and drafts the GitHub Release
         with `SHA256SUMS` and provenance attestations. CI installs and verifies only the `.deb` on Linux; the `.rpm` is
         built and shipped without an install test.
3. **Try it for real** with the draft's files:
   - [ ] macOS: install the `.pkg` (the unsigned prompt included), open the drift popup.
   - [ ] Pair with the TV if needed, then stream an MP4 and an HLS video: pause, seek, ±10 s, replay after the end,
         Bring back.
   - [ ] Mirror a video the TV can't fetch (e.g. YouTube): the page remote, Stats for nerds, stop.
   - [ ] The fallback: a video the TV refuses switches to mirroring.
   - [ ] Windows and Linux: at least install the package and see the popup find drift-host. CI has already checked the
         Windows installer and the `.deb`, and their registrations; nothing has installed the `.rpm` yet.
   - [ ] `uninstall.sh` (macOS) leaves nothing behind.
4. **Publish.**
   - [ ] Publish the draft GitHub Release (it's marked pre-release for `-rc` versions).
   - [ ] PyPI: published by the workflow when `PYPI_PUBLISH` is on.
   - [ ] Chrome Web Store: upload `drift-extension-X.Y.Z.zip` and submit for review. Update the listing if
         `docs/store/` changed (re-render with `scripts/render-store-assets.sh`).
   - [ ] Once the store listing is live: link it in `README.md`, `docs/install.md` and `docs/release-notes-footer.md`.
