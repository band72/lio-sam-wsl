#!/bin/bash
# Builds dist/lio-sam-studio-<version>.wsl: Ubuntu 24.04, ROS 2 Jazzy and LIO-SAM-V2 with patches/ applied.
#
#   sudo image/build.sh [--work DIR] [--out DIR] [--version NAME] [--mirror URL]
#
# Runs on any x86_64 Linux as root, GitHub Actions and WSL included; needs curl, patch, tar and pigz.
# --work (default /var/tmp/lio-sam-image) must be on a Linux disk, not /mnt/c. It is kept, so that a second
# build only repeats the steps whose inputs changed. Delete it for a build from scratch.
# --mirror downloads Ubuntu's packages from another mirror, such as http://us.archive.ubuntu.com/ubuntu/.
# The finished image always uses Ubuntu's own servers.
set -euo pipefail
# Mounts are made in a private mount namespace: they cannot affect this machine, and are gone when the script ends,
# however it ends.
if [ "$(id -u)" = 0 ] && [ -z "${LIO_SAM_PRIVATE_MOUNTS:-}" ]; then
  LIO_SAM_PRIVATE_MOUNTS=1 exec unshare --mount --propagation private bash "$(readlink -f "$0")" "$@"
fi
repo="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
work=/var/tmp/lio-sam-image out="$repo/dist" version=dev mirror=
while [ $# -gt 0 ]; do
  case "$1" in
    --work) work="$2"; shift 2 ;;
    --out) out="$2"; shift 2 ;;
    --version) version="$2"; shift 2 ;;
    --mirror) mirror="$2"; shift 2 ;;
    *) sed -n '2,12p' "$0" >&2; exit 2 ;;
  esac
done
[ "$(id -u)" = 0 ] || { echo "error: run as root (sudo)" >&2; exit 1; }
[ -f "$repo/upstream/package.xml" ] || { echo "error: upstream/ is empty: git submodule update --init" >&2; exit 1; }
source "$repo/image/versions.env"
mkdir -p "$work" "$out"
work="$(cd "$work" && pwd)" out="$(cd "$out" && pwd)"
build="$work/build" run="$work/run"  # two systems: one to compile in, one that ships

step() { printf '\n== %s (%ss)\n' "$1" "$SECONDS"; }
packages() { sed 's/#.*//' "$1" | xargs; }
in_root() {
  local root="$1"; shift
  chroot "$root" /usr/bin/env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 \
    DEBIAN_FRONTEND=noninteractive "$@"
}
# apt can hang for good when the network or DNS drops out, WSL's in particular. Only downloading is cut off and
# repeated (it resumes); installing is never interrupted.
retry() {  # retry ROOT SECONDS COMMAND...
  local root="$1" limit="$2" try; shift 2
  for try in 1 2 3 4 5; do
    in_root "$root" timeout -k 5 "$limit" "$@" && return
    echo "attempt $try of 5 failed or stalled: $*"
    sleep 2
  done
  return 1
}
apt_update() { retry "$1" 120 apt-get update -qq --error-on=any; }
apt_install() {  # apt_install ROOT PACKAGE...
  local root="$1"; shift
  retry "$root" 600 apt-get install -qq -y --no-install-recommends --download-only "$@"
  in_root "$root" apt-get install -qq -y --no-install-recommends "$@"
}
fetch() {  # fetch URL SHA256 FILE
  if ! echo "$2  $3" | sha256sum -c --status 2>/dev/null; then
    curl -4fsSL --retry 5 --retry-all-errors --connect-timeout 15 --speed-limit 1000 --speed-time 30 -o "$3" "$1"
    echo "$2  $3" | sha256sum -c --quiet
  fi
}

# Creates a system from Ubuntu's base with ROS 2's package source, then installs the packages in FILE.
# Skipped if nothing it depends on has changed.
make_root() {  # make_root ROOT FILE
  local root="$1" list="$2" key
  key="$(cat "$repo/image/versions.env" "$list" | sha256sum)"
  if [ "$(cat "$root.key" 2>/dev/null)" != "$key" ]; then
    rm -rf --one-file-system "$root" "$root.key" "$root.sources"
    mkdir -p "$root"
    tar -xzf "$work/base.tar.gz" -C "$root"
  fi
  rm -f "$root/etc/resolv.conf"
  cp -L /etc/resolv.conf "$root/etc/resolv.conf"
  # WSL's DNS server may never answer over TCP, which Linux uses for long answers such as archive.ubuntu.com's.
  # edns0 lets them come over UDP.
  echo 'options edns0' >> "$root/etc/resolv.conf"
  # For the same reason, no SRV queries, which hang apt there.
  printf 'Acquire::ForceIPv4 "true";\nAcquire::Retries "5";\nAcquire::http::Timeout "20";\nAcquire::EnableSrvRecords "false";\n' > "$root/etc/apt/apt.conf.d/80build"
  mount -t proc proc "$root/proc"
  mount --bind /dev "$root/dev"
  mount --bind /dev/pts "$root/dev/pts"
  [ -e "$root.key" ] && return
  printf '#!/bin/sh\nexit 101\n' > "$root/usr/sbin/policy-rc.d"  # do not start services while installing
  chmod +x "$root/usr/sbin/policy-rc.d"
  # Manuals and translations are not used in the app. Licences (copyright files) are kept.
  printf 'path-exclude=/usr/share/%s\n' 'man/*' 'info/*' 'doc/*' 'locale/*' > "$root/etc/dpkg/dpkg.cfg.d/80small"
  echo 'path-include=/usr/share/doc/*/copyright' >> "$root/etc/dpkg/dpkg.cfg.d/80small"
  cp "$work/ros-apt-source.deb" "$root/tmp/"
  if [ -n "$mirror" ]; then
    cp "$root/etc/apt/sources.list.d/ubuntu.sources" "$root.sources"
    sed -i "s|^URIs:.*|URIs: $mirror|" "$root/etc/apt/sources.list.d/ubuntu.sources"
  fi
  apt_update "$root"
  apt_install "$root" ca-certificates /tmp/ros-apt-source.deb
  apt_update "$root"
  retry "$root" 300 apt-get upgrade -qq -y --download-only
  in_root "$root" apt-get upgrade -qq -y
  # shellcheck disable=SC2046
  apt_install "$root" $(packages "$list")
  echo "$key" > "$root.key"
}

step "Download the base"
fetch "$UBUNTU_BASE_URL" "$UBUNTU_BASE_SHA256" "$work/base.tar.gz"
fetch "$ROS_APT_SOURCE_URL" "$ROS_APT_SOURCE_SHA256" "$work/ros-apt-source.deb"

step "Install packages (two systems at once; logs: $work/*.log)"
make_root "$build" "$repo/image/build-packages.txt" > "$work/build.log" 2>&1 & build_pid=$!
make_root "$run" "$repo/image/runtime-packages.txt" > "$work/run.log" 2>&1 & run_pid=$!
failed=
wait $build_pid || { failed=1; tail -20 "$work/build.log"; }
wait $run_pid || { failed=1; tail -20 "$work/run.log"; }
[ -z "$failed" ] || { echo "error: package installation failed" >&2; exit 1; }

step "Patch the source"
src="$build/ws/src/lio_sam" new="$work/src"
rm -rf "$new"; mkdir -p "$new" "$build/ws/src" "$build/opt/lio-sam"
tar -C "$repo/upstream" --exclude=.git --exclude='*.pdf' -cf - . | tar -C "$new" --no-same-owner -xf -
# On Windows git checks files out with CRLF, which breaks scripts and patches here. grep fails when there are none.
{ grep -rlIZ $'\r' "$new" || true; } | xargs -0r sed -i 's/\r$//'
for p in "$repo"/patches/*.patch; do
  tr -d '\r' < "$p" | patch -d "$new" -p1 --no-backup-if-mismatch --fuzz=0 -s
done
for f in "$repo"/image/scripts/*.py; do tr -d '\r' < "$f" > "$new/scripts/${f##*/}"; done
mkdir -p "$src"
# Only changed files get a new time, so colcon recompiles only what it must.
(cd "$new" && find . -type f -print0) | while IFS= read -r -d '' f; do
  cmp -s "$new/$f" "$src/$f" || install -D -m "$(stat -c %a "$new/$f")" "$new/$f" "$src/$f"
done

step "Compile"
# libgtsam-dev names a test library that it does not ship; CMake then refuses GTSAM.
[ -e "$build/usr/lib/x86_64-linux-gnu/libCppUnitLite.a" ] || in_root "$build" ar rcs /usr/lib/x86_64-linux-gnu/libCppUnitLite.a
jobs=$(nproc); by_memory=$(( $(awk '/MemAvailable/{print $2}' /proc/meminfo) / 3000000 ))  # PCL needs up to 3 GB a file
[ "$by_memory" -ge "$jobs" ] || jobs=$(( by_memory > 0 ? by_memory : 1 ))
in_root "$build" bash -c "source /opt/ros/jazzy/setup.bash && cd /ws && MAKEFLAGS=-j$jobs colcon build \
  --install-base /opt/lio-sam/install --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF" > "$work/compile.log" 2>&1 \
  || { tail -40 "$work/compile.log"; exit 1; }
wheels="$repo/image/python-wheels.txt"
if ! cmp -s "$wheels" "$build/opt/lio-sam/python-wheels.txt"; then
  rm -rf "$build/tmp/wheels" "$build/opt/lio-sam/python"
  mkdir -p "$work/wheels" "$build/tmp/wheels"
  while read -r sum url; do
    fetch "$url" "$sum" "$work/wheels/${url##*/}"
    cp "$work/wheels/${url##*/}" "$build/tmp/wheels/"
  done < <(tr -d '\r' < "$wheels" | grep -v '^#')
  in_root "$build" bash -c 'pip install -q --root-user-action=ignore --no-compile --no-index --no-deps --target /opt/lio-sam/python /tmp/wheels/*.whl'
  cp "$wheels" "$build/opt/lio-sam/"
fi

step "Libraries the programs need"
in_root "$build" bash -c 'source /opt/ros/jazzy/setup.bash; source /opt/lio-sam/install/setup.bash
  find /opt/lio-sam/install -type f \( -name "*.so" -o -path "*/lib/lio_sam/*" \) -exec ldd {} + | tee /tmp/ldd.txt |
    awk "/=> \//{print \$3}" | grep -v ^/opt/lio-sam | sort -u | xargs readlink -f | sort -u | while read -r lib; do
      dpkg -S "$lib" 2>/dev/null || dpkg -S "${lib#/usr}"; done | cut -d: -f1 | sort -u' > "$work/libraries.txt"
if grep "not found" "$build/tmp/ldd.txt"; then echo "error: missing libraries" >&2; exit 1; fi
# shellcheck disable=SC2046
apt_install "$run" $(cat "$work/libraries.txt") >> "$work/run.log" 2>&1 \
  || { tail -20 "$work/run.log"; exit 1; }

step "Install the app"
app="$run/opt/lio-sam"
rm -rf "$app"; mkdir -p "$app"
cp -a "$build/opt/lio-sam/install" "$build/opt/lio-sam/python" "$app/"
cp -a "$src/app" "$src/scripts" "$src/config" "$src/lio_sam_gui.py" "$src/LICENSE" "$src/NOTICE.md" "$src/licenses" "$app/"
rm -rf "$app/config/doc"
(cd "$repo" && find plugins -name '*.py' -print0) | while IFS= read -r -d '' f; do
  tr -d '\r' < "$repo/$f" > "$work/file"
  install -D -m 644 "$work/file" "$app/$f"
done
chmod +x "$app"/app/*.sh
(cd "$repo/image/rootfs" && find . -type f -print0) | while IFS= read -r -d '' f; do
  mode=644; case "$f" in ./usr/local/bin/*) mode=755 ;; esac
  tr -d '\r' < "$repo/image/rootfs/$f" > "$work/file"
  install -D -m $mode "$work/file" "$run/$f"
done
in_root "$run" bash -c 'id lio >/dev/null 2>&1 || useradd --create-home --uid 1000 --shell /bin/bash lio'
chown -R 0:0 "$app"
in_root "$run" python3 -m compileall -q /opt/lio-sam || true
upstream_commit="$(git -c safe.directory='*' -C "$repo/upstream" rev-parse HEAD 2>/dev/null || echo unknown)"
printf 'version=%s\nupstream=%s\n' "$version" "$upstream_commit" > "$run/etc/lio-sam-release"
in_root "$run" dpkg-query -W -f '${Package} ${Version}\n' > "$app/packages.txt"

step "Check"
in_root "$run" su lio -c 'set -e; source /usr/lib/lio-sam/env.sh; cd /opt/lio-sam/scripts
  python3 -c "import rosbags.highlevel, laspy, lazrs, scipy, pyproj, tkinter, rosbag2_py, numpy; assert numpy.__version__ < \"2\", numpy.__file__"
  (cd .. && python3 -c "import plugins.params.tab, plugins.recordings.picker")
  ros2 pkg executables lio_sam; ros2 pkg prefix rviz2; rm -r ~/LIO-SAM'

step "Pack"
if [ -f "$run.sources" ]; then cp "$run.sources" "$run/etc/apt/sources.list.d/ubuntu.sources"; fi
# Pack a cleaned copy of the list of files, not a cleaned system, so the next build can start from this one.
name="lio-sam-studio-$version"
tar -C "$run" --numeric-owner --sort=name --one-file-system -cf - \
  --exclude='./var/cache/apt/*' --exclude='./var/lib/apt/lists/*' --exclude='./tmp/*' --exclude='./var/log/*' --exclude='./root/.cache' \
  --exclude=./etc/resolv.conf --exclude=./usr/sbin/policy-rc.d --exclude=./etc/apt/apt.conf.d/80build \
  --exclude='./usr/include/*' --exclude='./opt/ros/jazzy/include/*' --exclude='*.a' . | pigz -9 > "$out/$name.wsl.part"
mv "$out/$name.wsl.part" "$out/$name.wsl"
(cd "$out" && sha256sum "$name.wsl" > "$name.wsl.sha256")
step "Done: $out/$name.wsl ($(du -h "$out/$name.wsl" | cut -f1))"
