#!/bin/sh
# Installs Retardio Desktop Pet on Mac or Linux, for your user only (no sudo).
#   install:  curl -fsSL https://raw.githubusercontent.com/dexedrne/retardio-desktop-pet/main/install.sh | sh
#   remove:   curl -fsSL https://raw.githubusercontent.com/dexedrne/retardio-desktop-pet/main/install.sh | sh -s -- --uninstall
set -eu

BASE="${RETARDIO_BASE:-https://github.com/dexedrne/retardio-desktop-pet/releases/latest/download}"

die() { echo "Error: $*" >&2; exit 1; }

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d ' ' -f 1
}

stop_pet() {  # only this user's copy
  if command -v pkill >/dev/null 2>&1; then pkill -u "$(id -u)" -x RetardioPet 2>/dev/null || true; sleep 1; fi
}

main() {
  case "$(uname -s)" in
    Darwin)
      os=mac
      file=RetardioPet-mac.zip  # one app for Apple chip and Intel
      if [ -w /Applications ]; then dir=/Applications; else dir="$HOME/Applications"; fi
      ;;
    Linux)
      os=linux
      case "$(uname -m)" in x86_64|amd64) ;; *) die "the Linux version needs a 64-bit Intel or AMD computer." ;; esac
      file=RetardioPet-linux-x64.tar.gz
      dir="$HOME/.local/share/retardio-desktop-pet"
      menu="$HOME/.local/share/applications/retardio-desktop-pet.desktop"
      ;;
    *) die "this installer is for Mac and Linux. On Windows, download RetardioPet-windows.zip instead." ;;
  esac

  if [ "${1:-}" = --uninstall ]; then
    stop_pet
    if [ "$os" = mac ]; then rm -rf "$dir/RetardioPet.app"
    else rm -f "$dir/RetardioPet" "$dir/RetardioPet.png" "$menu"; rmdir "$dir" 2>/dev/null || true; fi
    echo "Retardio has been removed. Bye!"
    return
  fi

  command -v curl >/dev/null 2>&1 || die "curl is needed."
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT

  echo "Downloading $file"
  curl -fL --progress-bar -o "$tmp/$file" "$BASE/$file" || die "the download failed."
  curl -fsSL -o "$tmp/SHA256SUMS" "$BASE/SHA256SUMS" || die "couldn't download the checksums."
  want="$(awk -v f="$file" '$2 == f || $2 == "*" f { print $1 }' "$tmp/SHA256SUMS")"
  [ -n "$want" ] && [ "$want" = "$(sha256 "$tmp/$file")" ] || die "the download is damaged, so nothing was installed. Please try again."

  mkdir -p "$dir" "$tmp/new"
  if [ "$os" = mac ]; then
    ditto -x -k "$tmp/$file" "$tmp/new"
    [ -d "$tmp/new/RetardioPet.app" ] || die "the download didn't contain the app."
    stop_pet
    rm -rf "$dir/RetardioPet.app"
    ditto "$tmp/new/RetardioPet.app" "$dir/RetardioPet.app"
    [ -n "${RETARDIO_NO_LAUNCH:-}" ] || open "$dir/RetardioPet.app"
    echo "Installed in $dir. Open RetardioPet from there next time."
  else
    tar -xzf "$tmp/$file" -C "$tmp/new"
    [ -f "$tmp/new/RetardioPet" ] || die "the download didn't contain the app."
    stop_pet
    mv -f "$tmp/new/RetardioPet" "$tmp/new/RetardioPet.png" "$dir/"
    chmod 755 "$dir/RetardioPet"
    mkdir -p "$(dirname "$menu")"
    cat > "$menu" <<EOF
[Desktop Entry]
Type=Application
Name=Retardio Desktop Pet
Comment=A little Retardio who lives on your desktop
Exec="$dir/RetardioPet"
Icon=$dir/RetardioPet.png
Terminal=false
Categories=Amusement;
EOF
    if [ -z "${RETARDIO_NO_LAUNCH:-}" ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
      nohup "$dir/RetardioPet" >/dev/null 2>&1 </dev/null &
    fi
    echo "Installed. Find Retardio Desktop Pet in your app menu next time."
  fi
}

main "$@"
