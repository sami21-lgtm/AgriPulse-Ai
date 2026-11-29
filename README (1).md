# Platform Modes (PC / Android / Apple)

One web app, three looks. A bar at the top lets the user pick **Auto | PC | Android | Apple**.
The choice is saved in `localStorage` (`ap_platform`).

- **Auto** detects the device (Android, iPhone/iPad/Mac touch = Apple, otherwise PC).
- **Android / Apple** force the phone layout (bottom tab bar, one column) even on a PC.
- **PC** forces the desktop layout (sidebar) even on a phone.

## Files
- `platform-modes.js`: detection, switch bar, layout forcing
- `platform-modes.css`: per-platform styles (`html[data-platform=android|apple|pc]`)
- `demo.html`: small test page

## Use
```html
<head>
  <meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
  <link rel="stylesheet" href="platform-modes.css">
  <script src="platform-modes.js"></script> <!-- no defer -->
</head>
```

## How layout forcing works
`platform-modes.js` rewrites every `@media (min/max-width)` rule to use a virtual width
(`window.__apVW()`): 430px for Android/Apple, 1280px for PC. If your own JS checks
`innerWidth` for layout, use `(window.__apVW ? __apVW() : innerWidth)` instead.

## API
```js
__apPlatform.set("android"); // "pc" | "android" | "apple" | anything else = auto
__apPlatform.get();          // current mode
__apPlatform.auto();         // detected device
```

## Note
Some selectors in the CSS (`#tab10`, `#side10`, `.h19-card`...) belong to AgriPulse. Change them to your own.
