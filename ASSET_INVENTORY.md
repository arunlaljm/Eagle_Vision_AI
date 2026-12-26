# Asset inventory

## Brand images

| App | File | Properties | Use |
|---|---|---|---|
| Eagle Vision | `frontend/eagle-vision/public/assets/branding/eagle-vision-logo.png` | 800 × 768 RGBA PNG; alpha preserved | Intro and staff dashboard brand. |
| Vice Banks | `frontend/vice-banks/public/assets/branding/vice-banks-logo.png` | 768 × 768 RGBA PNG; alpha preserved | Intro, navigation, and branded panel. The user-selected source watermark remains unchanged. |

Both logos are the supplied originals; neither was cropped, masked, recolored, or redrawn.

## Vice Banks supplied asset pack

| Source | Bundled copy | Runtime use |
|---|---|---|
| `frontend/vice-banks/vice-banks-asset-pack/assets/img/skyline.svg` | `frontend/vice-banks/public/assets/vice-bank-pack/img/skyline.svg` | Animated city artwork in the intro and dashboard hero. |
| `frontend/vice-banks/vice-banks-asset-pack/assets/icons/*.svg` | `frontend/vice-banks/public/assets/vice-bank-pack/icons/` | 22 local line icons for navigation and dashboard controls. |

The reference-only `full-ui.png`, `hero-banner.png`, `promo-banner.png`, `sidebar-logo.png`, and `avatar.png` remain in the source asset pack but are not used as runtime UI. In particular, reference crops contain the static sample identity “Alex Carter” or a separate logo rendering; the live app uses the authenticated user's name and the exact supplied PNG logo instead.

## Fonts and audio

- Manrope variable font: bundled locally in each app under `public/assets/fonts/Manrope-Variable.ttf`, with its `OFL.txt`.
- Sound cues in each app: `click.wav`, `error.wav`, `intro.wav`, `pending.wav`, and `success.wav`, stored in `public/assets/sounds/`. Playback is opt-in, with a master volume and per-cue controls.

## External asset status

No third-party stock image, music, or font is hotlinked. No paid assets were purchased and no external media downloads were performed for this implementation. The user-provided asset pack has no license metadata in the repository; see `ASSET_CREDITS.md`.
