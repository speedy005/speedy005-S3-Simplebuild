![S3 Simplebuild](speedy_s3_banner_01.png)

# S3_Speedy005 · 2026.12.8

Build OSCam for your own machine or a cross-compilation target. The SpeedyNitro terminal menu brings together source selection, patch creation, toolchains and build profiles.

[Quick start](#quick-start) · [Patch creation](#patch-creation) · [Commands](#commands) · [Release history](AENDERUNGEN.txt) · [License](LICENSE)

## Quick start

### Install 2026.12.8

Obtain the checksum list and both ZIPs from a trusted source. Check the SHA-256 values before extracting or running any code. The checksum list detects changed files. It does not authenticate its own origin.

```bash
sha256sum -c S3-Simplebuild-2026.12.8-SHA256SUMS.txt
```

**New installation** — Extract `S3-Simplebuild-2026.12.8-FULL.zip` into an empty folder. Both archives start at the project root.

**Upgrade from 2026.12.4, 2026.12.5, 2026.12.6 or 2026.12.7** — Stop S3 and back up your installation. Extract `S3-Simplebuild-2026.12.8-UPDATE.zip` into a separate empty directory outside your existing S3 installation. Run the new installer there. Replace the example path with the directory containing your existing `s3` launcher.

```bash
python3 -IBu support/s3-update.py --install-to "/path/to/existing/s3_speedy005"
```

Do not unpack the update directly over your files. Doing so bypasses the opportunity to check and back up the old files before replacement. The installer uses the pinned 2026.12.6 Git snapshot plus the verified update files. For a 2026.12.7 installation it also verifies the completed 2026.12.7 snapshot and its manifest. If the required history is missing from the S3 cache, the installer fetches it from the public repository. It never pushes to GitHub. Under WSL use a path such as `/mnt/c/Users/NAME/Downloads/s3_speedy005`.

### Git updates and previously installed ZIPs

Run `./s3 update_me` from the installation directory for published versions. The updater verifies the Git ancestry, the exact version file and the contents of all managed files. A version number by itself is insufficient. A verified ZIP installation can be recognized even when the last installed Git reference is older. For the early 2026.12.4 checkout, the two later banner images may be absent after a manual 2026.12.5 or 2026.12.6 update.

A local ZIP install leaves the installed Git reference in place. If GitHub is behind your ZIP, the updater refuses to downgrade. Once the matching complete release is in the Git history, the updater can reconcile the reference after checking the files. There is no need to change VERSION or edit Git references by hand.

- Local configuration, source selection, profiles, patches, toolchain settings and user files are preserved. Missing or edited managed program files stop the update. Keep local code changes separately and review any conflict before retrying.
- The updater stores originals, checksums and a transaction record under `support/logs/update_backup_*`. It verifies the staged files, checks the installed files again and advances the Git reference last.
- On interruption, rerun the same verified installer or updater. If a changed file or a damaged backup prevents safe recovery, keep the backup and pending record for inspection. Do not overwrite the affected files.
- For maintainers, 2026.12.7 introduces `support/s3-release.sha256`. Prepare future versions in a clean release checkout with all intended files tracked. The existing `--prepare-release` command now generates the digest list together with VERSION. Include both files in the release commit. The list covers all distributed files except itself.

### Reading the interface

SpeedyNitro uses the font and zoom level of your terminal. Use a monospaced font with UTF-8 support. For a larger display, increase the terminal zoom. The number of visible rows and columns will decrease accordingly.

- **80 × 24 or larger** is recommended. The main menu and short prompts have a maximum width of 88 columns on wide screens.
- **40 × 14 or larger** supports the compact main menu. Below 60 columns, shorter labels keep the action codes visible. Use the arrow keys to reach additional rows.
- Selected entries, active buttons and titles use bold white on dark blue. The private RGB palette uses #FFFFFF on #103366. In ANSI mode your terminal controls the exact shades.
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

Choose **LANG** to switch languages. The main menu, patch creation tools and updater messages support Bulgarian, Dutch, English, French, German, Italian, Polish, Portuguese, Spanish and Turkish. The menu order stays the same across languages.

## Credits and license

Developed by Gorgone and speedy005. In memory of Gorgone.

Distributed under the [GNU General Public License, version 3](LICENSE).
