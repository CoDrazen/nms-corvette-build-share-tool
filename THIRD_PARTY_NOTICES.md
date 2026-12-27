# Third-Party Notices

The main application license is in `LICENSE`. The Microsoft helper source
and build script are separately marked GPL-3.0-only in
`microsoft_helper/LICENSE`. Licensing the helper separately does not, by
itself, determine the legal status of the complete distributed bundle.

## libNOM

The bundled libNOM components are GPL-3.0-only according to their upstream
project and NuGet metadata. The license text is in `licenses/GPL-3.0.txt`.
Source snapshots and revision details are in `source-code/README.md`:

- Windows CLI: libNOM.io revision `652aabb0147888776a088909cdb13bccbd3d9588`.
- Linux CLI and Microsoft helper dependency: libNOM.io revision
  `45c290becc38b9ef4c49e5528e5f67905ff616d9` (libNOM.io 0.14.2).
- libNOM.map 0.13.8: revision `99a7d65d69fc563fb3b0ce64f5fb8e1961f0a42c`.

The helper's own source and build instructions are in `microsoft_helper/`.

## Other Components

- The source checkout uses a separately installed Python; its license is
  supplied by that Python distribution. Portable releases include their own
  Python license and runtime-provenance information.
- The Linux dependency package includes the ICU license and provenance at
  `libNOM/Linux/icu/LICENSE.txt` and `libNOM/Linux/icu/README.md`.
- The self-contained .NET binaries include .NET runtime components. The
  license and third-party notices for .NET 8.0.22 and .NET 9.0.8 are in
  `licenses/`.
- Licenses and available notices for CommunityToolkit, Newtonsoft.Json,
  Mnemosyne, System.Memory, System.Runtime.CompilerServices.Unsafe, and K4os
  Compression are in `licenses/`. NuGet metadata (`*.nuspec`) in that directory
  records dependency versions and other license references. Some listed
  packages may be build-time dependencies rather than code in the binaries.
- The dependency metadata identifies LazyCache 2.4.0, Octokit 14.0.0,
  PowerArgs 4.0.3, and SpookilySharp 1.2.0 as MIT licensed. The MIT license
  text is in `licenses/MIT.txt`; their package metadata includes the associated
  copyright statements and project links.

These materials help document the bundle but are not a legal determination
that every distribution obligation has been satisfied. The interaction of the
main application's license with the GPL components, and the completeness of
the corresponding source and notices, should be reviewed before release.
