NMS Corvette Build Share Tool
=============================

App version: 1.1.0-beta (testing build). The build-file schema version is 1.

A portable desktop tool for exporting and importing Corvette base builds
in No Man's Sky.


Support Boundary
----------------

Officially supported and verified:
- Windows 10 / 11
- Steam saves

Available in the UI as manual or compatibility options, but not yet officially
verified end-to-end:
- GOG
- Paired Microsoft Store / PC Game Pass XGS and WGS saves (experimental)
- PlayStation save imports
- Switch save imports

Notes:
- Find Local Saves searches common Windows Steam, DefaultUser and Microsoft
  locations, and common Linux Steam / Proton libraries. You can still select
  other locations manually. DefaultUser may belong to GOG or another setup.
- Microsoft support requires matching XGS and WGS account folders, a complete
  autosave/restore-point pair, and the bundled Microsoft helper. Standalone
  or incomplete containers are not supported. The account must be fully
  synchronized before an import. A local experimental import was tested in
  game and synced, but the integrated app workflow still needs broader testing.
- Microsoft platform is selected automatically for a paired container. Close
  the game and allow Xbox synchronization to finish before using the tool.
  Cloud conflicts are still possible; inspect any conflict before choosing.
- Platform auto-detection attempts to identify the format after a save folder
  is selected; it is separate from finding local save folders.
- If detection is unclear, you can choose the platform manually in the UI.
- If you use multiple save formats, double-check the platform before writing.


What The Tool Does
------------------

- Export a Corvette's `Objects[]` into a shareable build JSON wrapper
- Import a build into another Corvette by replacing its `Objects[]`
- Back up save files before any import write. Microsoft backups include both
  account containers and use a recovery journal for interrupted writes.
- Run from a prepared source checkout or a portable Windows or Linux release

This tool imports build parts, placement, and colors only.
It does not change ship class, stats, inventory, upgrades, or ownership.


Requirements And Downloads
--------------------------

- Windows 10/11 or Linux on an x86-64 desktop; Linux compatibility varies by
  distribution and requires compatible system libraries and a graphical desktop.
- A valid No Man's Sky save folder containing `save*.hg` files, or an
  experimental matching Microsoft XGS/WGS account pair.
- For a Git checkout: Python 3.11 or later with Tkinter, plus this beta's
  platform-specific dependency package. A complete release includes Python
  and its converters and does not need this source-checkout setup.

Find release downloads at:
https://github.com/CoDrazen/nms-corvette-build-share-tool/releases

The 1.1.0-beta release and dependency assets must be uploaded by the
maintainer before they appear there. The Windows and Linux converter and helper
binaries in those dependency packages contain their .NET runtime; they may
still need compatible operating-system libraries.


Run From A Git Checkout
-----------------------

The repository does not include the portable Python runtime or prebuilt
converters. First obtain the 1.1.0-beta source on the beta branch and download
the matching dependency package from the release page once it is published.
Keep the archive intact; the setup command checks its SHA-256 and installs only
the required files. It does not download anything or overwrite an existing
`libNOM/Windows` or `libNOM/Linux` directory.

Windows x86-64:

1. Install Python 3.11 or later with Tkinter; verify it with
   `py -3 -c "import tkinter"`.
2. In PowerShell opened at the checkout root, run the following, replacing
   the example path with the downloaded archive's location:

   ```powershell
   py -3 setup_dependencies.py "$HOME\Downloads\NMS-CBST_v1.1.0-beta-dependencies-windows-x86_64.zip"
   ```

3. Double-click `run.vbs`. For diagnostic output, run `run_debug.bat`.

Linux x86-64:

1. Install Python 3.11 or later with Tkinter; verify it with
   `python3 -c 'import tkinter'`. On Debian/Ubuntu, Tkinter may be supplied separately
   by the `python3-tk` package.
2. In a terminal opened at the checkout root, run:

   ```sh
   python3 setup_dependencies.py "$HOME/Downloads/NMS-CBST_v1.1.0-beta-dependencies-linux-x86_64.tar.gz"
   ./run.sh
   ```

   Use `./run_debug.sh` for diagnostic output. If needed, first run
   `chmod +x run.sh run_debug.sh`. Linux save discovery searches common
   Steam/Proton locations; other save folders may be selected manually.
   With some system Tk versions, the folder list may have a light background
   even though the rest of the app uses a dark theme.

The launchers prefer an optional bundled `python/` runtime, then `.venv/`,
then a system Python. If dependencies are already installed, back them up or
move them before running setup again. The complete portable release is an
alternative for people who do not want to set up Python.

Building the Windows EXE from the prepared checkout requires PyInstaller in
the `py -3` Python environment. Run `build_release.ps1`; its default output is
`C:\NMS-App-Release\NMS-CBST`. Distribute the applicable source and license
materials with any executable; see `THIRD_PARTY_NOTICES.md`.


Basic Workflow
--------------

Export: save a Corvette build from a game save as a JSON file.
- Choose the source No Man's Sky save folder and select a slot.
- Leave Platform on `Auto-detect` or choose it manually if needed. A paired
  Microsoft account automatically selects `Microsoft`.
- Click `Convert + Load Corvettes` to read that slot's restore point.
- Select a Corvette that is not your active ship.
- Click `Export Build to JSON` and choose where to save the file.

Import: apply a Corvette build from a JSON file to a game save.
- The target save must already contain a Corvette whose build you are willing
  to replace. The app does not create a Corvette.
- Choose the target No Man's Sky save folder and select a slot.
- Leave Platform on `Auto-detect` or choose it manually if needed. A paired
  Microsoft account automatically selects `Microsoft`.
- Click `Convert + Load Corvettes` to read that slot's restore point.
- Select the target Corvette, which must not be your active ship.
- Click `Import JSON (Replace Build)` and choose the build JSON file.
- Read and confirm the backup and overwrite prompt.

To transfer a build between slots in the same save folder, use that folder in
both tabs and select the appropriate slot in each. If the saves are in separate
folders, select the source folder when exporting and the target folder when
importing. If you already received a build JSON, you can import it directly.


Workspace Root
--------------

By default, the app creates a workspace next to the selected save folder:

- `<save parent>\NMS_CorvetteTool\`

For Microsoft containers, the default workspace is `MicrosoftWorkspace`
under the app's settings directory, outside the Xbox-managed save folder.

Inside that workspace it creates:
- `Backups\`
- `Builds\`
- `Work\Export\<save_id>\`
- `Work\Import\<save_id>\`

You can override the workspace root from the UI with `Choose Workspace Root`.
Use `Use Default` to go back to the standard location.
`Builds` is the default location offered when saving or opening a build JSON;
you may choose a different location. Keep build files outside `Work`, because
the app cleans temporary files from that folder.


Slot Map
--------

For file-based saves, No Man's Sky stores each slot as a pair:

- Slot 1: `save.hg` + `save2.hg`
- Slot 2: `save3.hg` + `save4.hg`
- Slot 3: `save5.hg` + `save6.hg`

Microsoft account folders use `Slot1Auto` / `Slot1Manual`,
`Slot2Auto` / `Slot2Manual`, and so on, with corresponding WGS containers.

The app converts from the restore-point file by default and writes both files
for the selected slot during import. Both the restore point and autosave are
overwritten with the modified restore-point state, so progress present only in
a newer autosave may be lost. For file-based saves, backups contain the
original top-level save files; subfolders are not included. Microsoft backups
contain both matching XGS and WGS account folders.


Build File Format
-----------------

Official exported builds use this wrapper:

- `format`: `NMS-CorvetteBuild`
- `version`: `1`
- `name`: build name
- `author`: optional
- `created_utc`: timestamp
- `objects`: the Corvette `Objects[]` list

Import rules:
- Official wrapper files must contain the expected `format` and a supported `version`
- Raw JSON `Objects[]` lists are still accepted as compatibility input
- Wrappers containing `Objects` are still accepted as compatibility input


Safety Notes
------------

- Always close No Man's Sky before exporting or importing
- Do not export from or import into your active Corvette
- If the app cannot verify whether the selected Corvette is active, it warns
  you and lets you cancel or continue at your own risk
- Before closing the game, switch to a different ship and exit it to create a
  fresh restore point. Confirm it was saved, then fully close the game.
- Use a dummy or disposable Corvette when testing imports
- Make sure the required Corvette parts are unlocked in-game
- The app stops import if the backup cannot be completed
- If a Microsoft operation was interrupted, the app offers recovery on the
  next launch. Preserve the backup and do not start the game or another editor
  until recovery is complete. Recovery refuses to overwrite external changes.
- This tool modifies save files. Use it carefully


Known Limitations
-----------------

- Official support is currently scoped to Windows + Steam saves
- Microsoft XGS/WGS support and Xbox cloud synchronization remain experimental
- Microsoft imports require a synchronized, matching XGS/WGS pair; the app
  cannot coordinate or lock out Xbox cloud synchronization
- Platform auto-detection may not succeed for every save source
- Corvette names depend on a direct link in the save; an unmatched name is
  shown as unknown instead of guessed
- Some imported builds may not look correct if the target save lacks parts


Feedback And Issues
-------------------

Report bugs or compatibility issues here:

https://github.com/CoDrazen/nms-corvette-build-share-tool/issues

Helpful details:
- Save platform
- Windows version
- Whether export worked
- Whether import worked
- Any warnings or errors shown
- Whether the save loaded correctly in-game

Acknowledgments
---------------

This tool was inspired by Corvette export/import research by:

- Weenzo (T-rash_raccoon)
- "I managed to export and import a Corvette build"
- https://www.reddit.com/r/NoMansSkyTheGame/comments/1npis7l

Also thanks to the `libNOM` project for save parsing and conversion.
The Microsoft helper references GPL-3.0 `libNOM.io`; see
`microsoft_helper/README.md` and review licensing before redistribution.


Disclaimer
----------

This is a community-made tool.
Not affiliated with Hello Games.

No Man's Sky is a trademark of Hello Games Ltd.


License
-------

License: Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International
(`CC BY-NC-SA 4.0`).

You may use, modify, and share this tool freely for non-commercial purposes.
Commercial use is not permitted without explicit permission from the author.
