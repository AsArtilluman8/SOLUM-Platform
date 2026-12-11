# MakeHuman hm08 — data only

These two authored geometric assets are the explicitly CC0 data portion of
[MakeHuman](https://github.com/makehumancommunity/makehuman/tree/a8bc2d54ff0ac92e78ff71431b1023eda42bf482).
See the originals' headers and the bundled upstream LICENSE.md. No Python,
engine code, plugins, textures or third-party community assets are included.

- `base.obj` from `makehuman/data/3dobjs/base.obj`,
  SHA-256 `8e761e6624b8f54536409135d1636da63b32486a90d4897f84e121d144f6fb4c`.
- `torso-width.target` from
  `makehuman/data/targets/torso/torso-scale-horiz-incr.target`,
  SHA-256 `73f278c2be9c6eebead7ac4cd206879810a9e0202519493af0ed8b2e3842fbb5`.

The Anvil C++ loader consumes the numeric data and preserves source vertex
order for morphs. The current MCP host checks the exact hashes before using
them. The Android editor's admission and runtime binding have not been built.
