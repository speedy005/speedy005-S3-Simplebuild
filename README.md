![S3 Simplebuild](speedy_s3_banner_01.png)

# S3_Speedy005 · 2026.12.6

Build OSCam for your own machine or a cross-compilation target. The SpeedyNitro terminal menu brings together source selection, patch creation, toolchains and build profiles.

[Quick start](#quick-start) · [Patch creation](#patch-creation) · [Commands](#commands) · [Release history](AENDERUNGEN.txt) · [License](LICENSE)

## Quick start

This release updates **2026.12.5**. Start from that installation or extract the 2026.12.5 FULL archive into an empty directory first. Back up your local files, then verify the update in your download directory.

```bash
sha256sum -c S3-Simplebuild-2026.12.6-SHA256SUMS.txt
```

Extract `S3-Simplebuild-2026.12.6-UPDATE.zip` directly into the directory containing `s3`. Review any local edits before replacing files. The archive has no enclosing folder.

### Reading the interface

SpeedyNitro uses the font and zoom level of your terminal. Use a monospaced font with UTF-8 support. For a larger display, increase the terminal zoom. The number of visible rows and columns will decrease accordingly.

- **80 × 24 or larger** is recommended. The main menu and short prompts have a maximum width of 88 columns on wide screens.
- **40 × 14 or larger** supports the compact main menu. Below 60 columns, shorter labels keep the action codes visible. Use the arrow keys to reach additional rows.
- Bold titles and selection highlights distinguish the active row. Yellow hotkeys and scroll arrows remain visible on the dark background.
- Patch reports wrap at spaces when possible. Long paths and hashes continue on the next line. Wrapping affects the display only.

Use a Linux terminal with Bash, including Ubuntu on WSL. Run the following in the extracted project directory. Make the launcher executable if your extractor did not preserve permissions.

```bash
chmod +x s3
./s3 version
./s3 syscheck
./s3 checkout
./s3 menu
```

The version command works before build dependencies are installed. Review the system check before installing missing tools. The menu uses `dialog`. Patch creation requires Git, Python 3 and network access to the selected public repositories.

## Patch creation

The Speedy005 patch entries appear when the source in [oscamsource.url](oscamsource.url) is `https://github.com/speedy005/oscam-git` and the local checkout is named `oscam-git`. Select a method and enter the name you want in the patch header.

| Menu item | Comparison |
| --- | --- |
| **CLASSIC** | Compares the local checkout’s commit with a selected GitHub EMU project and branch. Leave the commit field blank for the latest branch tip, or enter a full 40-character commit ID from that branch. |
| **COMPARE** | Compares the current master branches of `speedy005/oscam-git` and `speedy005/oscam-emu-new`. Excludes the top-level `.github`, `.gitlab` and `emu` directories. The local base must match upstream master. |
| **SPATCH** | Controls the existing Speedy005 metadata settings and when they are applied. |

Both generators validate the Git diff in a separate repository, check the reconstructed tree and test whether the patch applies to the local checkout. The progress log shows the revisions, source, destination and backup status.

**Output** · `support/patches/oscam-emu.patch`

Creating a patch leaves the checkout untouched. To apply it later, review the patches in that directory first. Running `./s3 repopatch` without a filter can apply multiple patch files.

### Backup and recovery

When the output changes, S3 verifies the previous file against its SHA-256 digest before replacing it. After reading back the new output, it removes older verified automatic backups. Keep manual copies under distinct names outside the reserved `oscam-emu.patch.auto.<sha256>.bak` pattern.

If a check fails, read the final scrollable log. Check your selected branch, the local revision and any existing patches or metadata edits before retrying. An empty comparison leaves the current output in place.

## Commands

| Command | Purpose |
| --- | --- |
| `./s3 menu` | Open the SpeedyNitro menu and select a revision or a build target. |
| `./s3 native` | Start a native build. |
| `./s3 tccheck NAME` | Inspect a toolchain. Replace `NAME` with its local name. |
| `./s3 tcupdate NAME` | Update the selected toolchain. |
| `./s3 update_me` | Check the configured remote for a published S3 update. |
| `./s3 help` | Show available commands. |

For additional software integrations, see [support/software](support/software), including the [vlmcsd example](support/software/_vlmcsd).

## Languages

Choose **LANG** to switch languages. The main menu and patch creation tools support Bulgarian, Dutch, English, French, German, Italian, Polish, Portuguese, Spanish and Turkish. The menu order stays the same across languages.

## Credits and license

Developed by Gorgone and speedy005. In memory of Gorgone.

Distributed under the [GNU General Public License, version 3](LICENSE).
