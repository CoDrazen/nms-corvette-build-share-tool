# NMS Corvette Build Share Tool 1.1.0-beta

This is a testing build, not the stable 1.0.1 release. Please keep your own
separate backup of your saves before testing. Do not send your save files to
anyone unless you are comfortable sharing their contents.

## Launch

- Source checkout: follow the platform-specific dependency setup in
  `README.md` first. Python and prebuilt converters are not tracked in Git.
- Windows: double-click `run.vbs`. Use `run_debug.bat` for a console window.
- Linux x86-64: run `./run.sh`, or `./run_debug.sh` for diagnostic output.
  If necessary, make the shell launchers executable first.
- Complete portable release packages include Python and the converters;
  some Linux distributions may still require compatible system libraries.

Linux export/import has also been tested on one native Debian system, but not
across a range of distributions or on Steam Deck. The newer Linux single-file
wrapper still needs native testing. Double-click behavior depends on the desktop.

## Before Importing

1. In the game, switch away from the Corvette you want to overwrite and exit
   the ship to create a fresh restore point. Confirm it saved, then close the game.
2. Select the save folder and slot, and load the restore point in the app.
3. Choose a Corvette whose existing build you are willing to replace. The app
   does not create a new Corvette.
4. Read the confirmation carefully. The modified restore-point state replaces
   both the restore point and autosave, so autosave-only progress may be lost.

Microsoft XGS/WGS support is experimental. It requires both matching account
folders and a complete, synchronized autosave/restore-point pair. Let Xbox
sync finish before testing. Cloud conflicts may still occur; don't guess which
copy to choose if the conflict screen appears. Recovery may be offered if an
import was interrupted; keep the backup until the save is verified.

## Feedback And Logs

Please report your operating system and version, game/save platform, what you
tried, and any error message. If a save was modified, say whether it loaded in
the game and, for Microsoft saves, whether Xbox sync completed.

The debug launchers show console output; they do not create a log automatically.
On Linux, to capture a log in your home folder, run:

```sh
./run_debug.sh 2>&1 | tee "$HOME/nms-corvette-beta-debug.log"
```

Review the log before sending it: it may contain user names, save paths, or
other identifying data. You can remove or redact those details. Please do not
send save files or backups unless they are specifically needed and you agree.

See `README.md` for the full workflow and `THIRD_PARTY_NOTICES.md` for bundled
dependency information.
