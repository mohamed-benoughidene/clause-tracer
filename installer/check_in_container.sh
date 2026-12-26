#!/usr/bin/env bash
# Check a Linux download on another Linux system, with no network at all (S12C-M2-T2).
#
# Usage: installer/check_in_container.sh ubuntu:rolling dist/clause-tracer_X_amd64.deb REPLIES
#        installer/check_in_container.sh fedora:latest dist/clause-tracer-X-linux-x86_64.tar.gz REPLIES
# It runs the full review three times: X11 with a session bus, X11 without one, and Wayland.
set -euo pipefail
cd "$(dirname "$0")/.."
image="$1" download="$2" replies="$3"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cp "$download" "$work/"
cp "$replies" "$work/replies.json"
file="$(basename "$download")"

case "$file" in
  *.deb) install="apt-get update && apt-get install -y /check/$file python3-psutil xvfb xauth dbus weston" ;;
  *.tar.gz) install="dnf install -y webkit2gtk4.1 gtk3 gobject-introspection openssl3-libs python3-psutil xorg-x11-server-Xvfb xorg-x11-xauth dbus-daemon weston && mkdir -p /opt && tar -xzf /check/$file -C /opt" ;;
  *) echo "unknown download: $file" >&2; exit 2 ;;
esac

cat > "$work/Dockerfile" <<DOCKER
FROM $image
COPY . /check/
RUN $install && useradd --create-home person
USER person
ENV HOME=/home/person XDG_RUNTIME_DIR=/tmp/run
DOCKER
docker build --quiet --tag clause-tracer-check "$work"

failed=0
one() {
  echo "== $image: $1"
  docker run --rm --init --network none --shm-size 1g --volume "$PWD:/repo:ro" clause-tracer-check \
    bash -c "mkdir -m 700 -p /tmp/run && $2" || failed=1
}
echo "== $image: libraries that this system does not have"
docker run --rm clause-tracer-check bash -c \
  "find /opt/clause-tracer -name '*.so*' -type f -exec env LD_LIBRARY_PATH=/opt/clause-tracer/_internal ldd {} + 2>/dev/null | grep 'not found' | sort | uniq -c" || true
check="python3 /repo/installer/check_app.py /opt/clause-tracer/clause-tracer /check/replies.json --window-only"
one "X11 with a session bus" "xvfb-run -a dbus-run-session -- $check"
one "X11 without a session bus" "xvfb-run -a $check"
one "Wayland with a session bus" \
  "(weston --backend=headless --socket=wayland-check --idle-time=0 >/tmp/weston.log 2>&1 &) && sleep 2 && WAYLAND_DISPLAY=wayland-check GDK_BACKEND=wayland dbus-run-session -- $check"
data='$HOME/.local/share/clause-tracer'
one "delete everything" \
  "mkdir -p $data/logs && touch $data/reviews.db $data/key-source.json $data/logs/clause-tracer.log && /opt/clause-tracer/clause-tracer delete-everything --yes && test ! -e $data && echo PASS nothing is left"
exit "$failed"
