# Microsoft Save Helper

The helper source and build script in this directory are licensed under
GPL-3.0-only; see `LICENSE`. The main Python application's existing license
remains unchanged and is described in the project-level `LICENSE` file.

This helper reads Microsoft WGS containers and writes only to a marked
staging copy. The Python application validates paired XGS/WGS files, creates
the backup, and controls the live transaction and recovery journal.

From Windows, `build_helpers.ps1` uses the .NET 8 SDK and NuGet packages to
publish self-contained Windows x64 and Linux x64 helpers into the existing
`libNOM` platform folders. Linux also needs the bundled ICU libraries already
used by the app. Platform-specific system-library compatibility still needs
testing on real Linux distributions.

The helper references `libNOM.io` 0.14.2, which is distributed under GPL-3.0.
Review its license, source and notice obligations, and compatibility with the
project's license before redistributing a release containing the helper.
