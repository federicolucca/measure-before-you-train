# mbyt — brand guide

Same visual identity as the book *Measure Before You Train* and the newsletter.

## The mark
A tall blue bar crosses a dashed line; a short mint bar stays below it.
The dashed line is the no-input baseline: the agent only counts if it clears it.

## Colours
| Name   | Hex       | Use |
|--------|-----------|-----|
| Band blue | `#2456C8` | agent bar, links, accents, top band |
| Ink    | `#12324A` | text, dark backgrounds, the baseline line on light |
| Cream  | `#F6F1E4` | light backgrounds, text on ink |
| Mint   | `#99D5CC` | baseline bar, secondary text on ink |
| Teal   | `#1E9E8A` | optional secondary accent |
| Grey   | `#6d6a60` | captions, small labels |
| Rule   | `#b9b3a3` | thin dividers |

Never use other palettes (no gold/navy from the talk deck).

## Type
- Headings and wordmark: **Gillius ADF No2** (Bold), small labels in caps with wide tracking.
- Body/serif: **Crimson Text**.
- Code, URLs, CLI: **DejaVu Sans Mono**.
In the SVGs the text is already converted to paths: no fonts needed to use them.

## Files
| File | Use |
|------|-----|
| `mbyt-mark-light.svg/png`, `mbyt-mark-dark.svg/png` | symbol only, transparent, on light / on dark |
| `mbyt-logo-light.*`, `mbyt-logo-dark.*` | horizontal logo, transparent (README header: light, with `<picture>` for dark mode) |
| `mbyt-logo-*-onbg.*` | horizontal logo on its own background |
| `mbyt-avatar-cream.*`, `mbyt-avatar-ink.*` | rounded app/profile icon 512 px |
| `mbyt-avatar-cream-square.*` | square avatar for GitHub/PyPI (platform crops it) |
| `favicon.svg/png`, `apple-touch-icon.png` | docs site |
| `github-social-preview.png` | Settings → Social preview (1280×640) |
| `result-card-template.svg/png` | layout for the card produced by `mbyt report` (1200×630) |

## Result card
Fill only the bracketed fields from the actual run: run name, decision (SHOWN / NOT SHOWN),
agent accuracy with interval, baseline accuracy, costly errors, judge agreement, date.
Bar lengths are proportional to the real values; the dashed vertical line sits at the baseline value.
Decision pill: ink background. Never invent or round numbers beyond what the run outputs.

## Don'ts
No gradients, shadows, or recolouring the mark; keep clear space of at least the mint bar's width around it.
