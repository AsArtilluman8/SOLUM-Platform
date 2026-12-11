# Launcher repair — bounded Qt review

## Latest owner feedback after Telegram390/391 (supersedes appearance proposal)

Not accepted: Continue arrow, typography, generic button style, icon/line language
do not belong to the accepted background/SOLUM metallic angular mark. Keep header.
Next revision uses precise Cyrillic-capable Exo2, metal/navy button faces with
restrained teal edge lighting, no Play/arrow/plus and coordinated fine line icons.
Not an excuse to add decorative labels or replace genuine Qt UI with bitmap UI.

Implemented revision4: LauncherText (Exo2 only here, accepted loader keeps Onest),
LauncherSurface native QtQuick.Shapes fine cut-corner face, metallic/navy fill,
silver-white labels, restrained teal rim. Continue is text without any arrow.
Navigation/search/back use the official Phosphor light family, not mixed weights.
Same22 actual pointer/key checks PASS. No Android proof or owner acceptance yet.
Font is unmodified Google Fonts Exo2, OFL1.1; EXO2-OFL.txt distributed alongside.
https://github.com/google/fonts/tree/main/ofl/exo2
Phosphor light sources: assets/light/{user-circle,squares-four,magnifying-glass,
arrow-left}-light.svg, same upstream MIT license as existing editor icons.

Subject: mobile game-engine projects, not a video player or website dashboard.
Keep the accepted ocean header byte-for-byte. Preserve accepted loading and SVGs.

## Tokens / composition

- Abyss #061724; raised navy #102b3a; edge #294553; readable secondary #a8bfca;
  paper-white #f2f7fa; ocean teal #126f82 (primary fill, not a neon outline).
- Bundled Onest: 22 page heading, 17 project title, 13 controls, 11–12 metadata.
- Left-aligned content, 18px gutters, 12px gaps. Recent project is image-led;
  the remaining projects form a two-column grid instead of empty horizontal rows.
- One memorable visual: the accepted ocean header. Everything else is restrained.
  No glow tubes, repeated outlines, gratuitous icons or label-only fake controls.

```text
accepted ocean / SOLUM
Projects count                 New project
[ recent project preview + name          ]
[date / size                  Continue   ]
Other projects                    search
[ preview / title ][ preview / title ]
Projects icon                    Account icon (future)
```

Create uses the same visual language: Back, project type, real editable name,
read-only location with accepted faceted folder SVG, target, one primary Create.
No decorative Advanced row and no folder/plus/S used as Create branding.

## Brief review before implementation

Rejected initial idea: another full-width menu of glowing icon actions; it repeats
the exact problem. Replaced with one labelled creation action, recent project as
an entry to the editor (not Play), compact cards and separate actual form.
Project artworks are explicit fixtures, NOT genuine map thumbnails. Future binding
must use existing project/main-map preview owner; no new Store or project runtime.
Account is intentionally disabled, no auth work. No engine project is written by
this review. In preview: filtering, choice, text input, validation and Back work.

Self-review: replaced low-resolution A/B card crops with a sharp generated alpine
placeholder and the existing empty-template illustration. The header crop is
unchanged. Fixed image identity to project.image, so filtering never swaps covers.
Revision3 button text contrast (not final revision4 gradient): normal 5.37:1,
hover 4.70:1, pressed >5.37:1; secondary
metadata #a8bfca on #102b3a 7.68:1 (computed sRGB flat-color pairs, not image text).
The disabled future Account destination is not claimed as working authentication.

Account symbol: Phosphor Icons user-circle (regular), MIT, matching existing
Phosphor family; only currentColor replaced with #b1c9d5 in preview SVG.
https://github.com/phosphor-icons/core/blob/main/assets/regular/user-circle.svg
https://github.com/phosphor-icons/core/blob/main/LICENSE

## Primary design guidance consulted

- Android touch targets: at least 48dp, single owner for selectable rows:
  https://developer.android.com/develop/ui/compose/accessibility/api-defaults
- Readable contrast (4.5:1 normal text); thin antialiased type needs care:
  https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html
- Clear button action and hierarchy:
  https://developer.apple.com/design/human-interface-guidelines/buttons
- Destination icons with concise labels:
  https://developer.apple.com/design/human-interface-guidelines/tab-bars

Guidance informs choices; it does not certify aesthetics, device performance or
complete accessibility. Final appearance remains subject to owner approval.
