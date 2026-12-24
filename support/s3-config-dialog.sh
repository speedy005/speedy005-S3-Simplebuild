#!/bin/bash
# OSCam config.sh runs its DIALOG command in the source directory.
# Leave stdout on the terminal and stderr on OSCam's selection file.
sdir=$(cd -- "$(dirname -- "$0")" && pwd -P) || exit 1
workdir=${sdir%/*}
source "$sdir/functions/_logos" || exit 1
_s3_dialog_bin=$(type -pf dialog) || exit 1
_s3_rgb_theme=${S3_DIALOG_RGB:-}
_s3_graphics=${S3_GRAPHICS:-}
_s3_cw=${S3_CELL_W:-8}
_s3_ch=${S3_CELL_H:-16}
_s3_logo_menu --backtitle "$S3_DIALOG_HEADER" --title " OSCam " "$@"
