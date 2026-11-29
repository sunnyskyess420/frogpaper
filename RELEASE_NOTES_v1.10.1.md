One-click updates — install the latest release without leaving the app.

**Updates**
- The update popup's **Install Update** button now downloads the installer straight from the latest GitHub release, with a progress bar and Cancel button.
- After the download, FrogPaper asks to confirm, closes itself, and the setup launches automatically once the app exits — no hunting for files, no "file in use" errors.
- Your wallpapers, settings and API keys are kept; the installer upgrades in place.
- Source runs and releases without a direct installer still open the release page in your browser, and a failed download falls back to the same page.

**Under the hood**
- Edition-defaults tests now mock the edition name, so they keep covering seasonal builds on normal releases.

**Install:** `FrogPaper-Setup-1.10.1.exe`
