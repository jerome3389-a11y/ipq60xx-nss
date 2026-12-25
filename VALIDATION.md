# Validation

What was tested on real hardware, and what was not. A green CI run is
not on-device verification.

- RE-SS-01 (JDCloud AX1800 亚瑟): flash-tested by the maintainer;
  latest stable 51 (2026-12-25). Online update, manual Web upload and
  bare-command PATH on the current line are not yet device-verified.
- RE-CS-02 (JDCloud AX6600 雅典娜): compile-only, no hardware.

Base: laipeng668/immortalwrt openwrt-25.12, kernel 6.18, NSS 12.5.
SQM: sqm-scripts-nss (NSS hardware queue), off by default.
Adblock: anti_ad / AdGuard / yoyo / disconnect, fetch uclient-fetch.
Project-only files: apply_mode/reload, menu.d/zwrt.json, zwrt.js
(mode switching on this hardware; no counterpart in 50/807).
