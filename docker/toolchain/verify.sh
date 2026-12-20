#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Offline behavioral checks. Pass a revision to test its scripts instead of the checkout.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
fixture=$(mktemp -d)
trap 'rm -rf "$fixture"' EXIT
mkdir -p "$fixture/bin" "$fixture/repo/.github/workflows" "$fixture/repo/rattle/demo/sift" \
  "$fixture/repo/rattle/build" "$fixture/image/bin" "$fixture/release"

if [ "$#" -eq 0 ]; then
  cp "$here/inputs-hash" "$here/rattle-install" "$fixture/"
else
  for script in inputs-hash rattle-install; do
    git -C "$here" show "$1:docker/toolchain/$script" > "$fixture/$script"
  done
fi
chmod +x "$fixture/inputs-hash"
# Relocate the hard-coded image paths for this offline test; never touch /opt/rattle.
sed "s|/opt/rattle|$fixture/image|g" "$fixture/rattle-install" > "$fixture/install-under-test"

repo=$fixture/repo
git -C "$repo" init -q
git -C "$repo" config user.name Fixture
git -C "$repo" config user.email fixture@example.invalid
git -C "$repo" config commit.gpgsign false
commit() { git -C "$repo" add . && git -C "$repo" commit -qm "$1"; }
printf 'compiler source\n' > "$repo/rattle/MODULE.bazel"
printf 'recipe A\n' > "$repo/.github/workflows/toolchain-image.yml"
printf 'demo A\n' > "$repo/rattle/demo/sift/main.rt"
commit base
base=$(git -C "$repo" rev-parse HEAD)
printf 'recipe B\n' > "$repo/.github/workflows/toolchain-image.yml"
commit workflow
workflow=$(git -C "$repo" rev-parse HEAD)
printf 'demo B\n' > "$repo/rattle/demo/sift/main.rt"
printf 'non-ASCII demo path\n' > "$repo/rattle/demo/sift/café.rt"
commit demo

export HOME_FIXTURE=$fixture
# Pin real utilities under a restricted PATH so we can hide sha256sum on any host.
for tool in git grep cut dirname basename awk tr od cat cmp mktemp mkdir rm ls shasum; do
  ln -s "$(command -v "$tool")" "$fixture/bin/$tool"
done
if command -v sha256sum >/dev/null; then
  ln -s "$(command -v sha256sum)" "$fixture/bin/sha256sum"
else
  printf '#!/bin/bash\nexec shasum -a 256 "$@"\n' > "$fixture/bin/sha256sum"
  chmod +x "$fixture/bin/sha256sum"
fi
export REAL_CHMOD=$(command -v chmod) REAL_MV=$(command -v mv) REAL_INSTALL=$(command -v install)
cat > "$fixture/bin/chmod" <<'SH'
#!/bin/bash
if [ "${INTERRUPT:-0}" = 1 ]; then
  printf 'staged\n' > "$HOME_FIXTURE/interrupted"
  kill -TERM "$PPID"
  exit 0
fi
exec "$REAL_CHMOD" "$@"
SH
cat > "$fixture/bin/mv" <<'SH'
#!/bin/bash
set -eu
[ "$#" -eq 4 ] && [ "$1" = -fT ] && [ "$2" = -- ] || exit 1
shift 2
[ "${1%/*}" = "${2%/*}" ]
cmp "$2" "$HOME_FIXTURE/old"
cmp "$1" "$HOME_FIXTURE/image/bin/rattle"
ls -i "$1" | awk '{print $1}' > "$HOME_FIXTURE/stage-inode"
# The production installer only runs on Linux. Exercise the real same-directory rename on BSD too.
if [ "${MAC_FIXTURE:-0}" = 1 ]; then
  exec "$REAL_MV" -fh "$@"
fi
exec "$REAL_MV" -fT -- "$@"
SH
cat > "$fixture/bin/install" <<'SH'
#!/bin/bash
# BSD install lacks -D on some hosts; the fixture's destination directory already exists.
[ "$1" != -D ] || shift
exec "$REAL_INSTALL" "$@"
SH
cat > "$fixture/bin/uname" <<'SH'
#!/bin/bash
case "$1" in
  -s) printf '%s\n' "${HOST_OS:-Linux}" ;;
  -m) printf '%s\n' "${HOST_ARCH:-x86_64}" ;;
  *) exit 1 ;;
esac
SH
chmod +x "$fixture/bin/"{chmod,mv,install,uname}
if [ "$(uname -s)" = Darwin ]; then export MAC_FIXTURE=1; fi
ln -s "$fixture/inputs-hash" "$fixture/bin/inputs-hash"

hash() { PATH="$fixture/bin" "$fixture/inputs-hash" "$repo" "$@"; }
failures=0
check() {
  local name=$1
  shift
  if "$@"; then printf 'PASS %s\n' "$name"; else
    printf 'FAIL %s\n' "$name"
    failures=$((failures + 1))
  fi
}
workflow_changes() { [ -n "$before" ] && [ -n "$after" ] && [ "$before" != "$after" ]; }
demo_unchanged() { [ -n "$after" ] && [ "$after" = "$demo" ]; }
portable() {
  local fallback
  mv "$fixture/bin/sha256sum" "$fixture/sha256sum"
  fallback=$(hash "$workflow") || return 1
  [[ "$fallback" =~ ^[[:xdigit:]]{32}$ ]] && [ "$fallback" = "$after" ]
}
before=$(hash "$base")
after=$(hash "$workflow")
demo=$(hash HEAD)
check 'workflow edit changes cache key' workflow_changes
check 'demo-only edit preserves cache key' demo_unchanged
check 'shasum fallback matches sha256sum' portable

image=$fixture/image
release=$fixture/release
dest=$repo/rattle/build/rattle
printf 'installed compiler\n' > "$fixture/old"
printf '%s\n' "$after" > "$image/INPUTS"
printf 'test revision\n' > "$image/REVISION"
# ELF64 little endian; ET_EXEC; e_machine supplied by the caller. This test checks
# installed bytes and metadata, not execution of the compiler on the fixture host.
elf() {
  printf '\177ELF\002\001\001\000\000\000\000\000\000\000\000\000\002\000'
  printf '%b\000\001\000\000\000%40s\n' "$1" ''
}
checksum() { (cd "$1" && shasum -a 256 rattle) > "$2"; }
run_installer() {
  PATH="$fixture/bin" /bin/bash "$fixture/install-under-test" "$@" > "$fixture/install.log" 2>&1
}
no_temps() {
  local files=("${dest%/*}"/.rattle.*)
  [ ! -e "${files[0]}" ]
}
rejects_preserving() {
  cp "$fixture/old" "$dest"
  ! run_installer "$@" && cmp -s "$dest" "$fixture/old" && no_temps
}
elf '\076' > "$image/bin/rattle"
checksum "$image/bin" "$image/SHA256SUMS"
printf changed >> "$image/bin/rattle"
check 'checksum mismatch preserves compiler' rejects_preserving "$repo"
printf 'malformed\n' > "$image/SHA256SUMS"
check 'malformed manifest preserves compiler' rejects_preserving "$repo"
elf '\267' > "$image/bin/rattle"
checksum "$image/bin" "$image/SHA256SUMS"
check 'checksum-valid AArch64 ELF preserves compiler' rejects_preserving "$repo"
printf 'not an ELF file\n' > "$image/bin/rattle"
checksum "$image/bin" "$image/SHA256SUMS"
check 'checksum-valid non-ELF preserves compiler' rejects_preserving "$repo"
elf '\076' > "$image/bin/rattle"
checksum "$image/bin" "$image/SHA256SUMS"
HOST_ARCH=aarch64 check 'unsupported host architecture preserves compiler' rejects_preserving "$repo"
HOST_OS=Darwin check 'unsupported host OS preserves compiler' rejects_preserving "$repo"
interrupted() {
  INTERRUPT=1 rejects_preserving "$repo" && [ -f "$fixture/interrupted" ]
}
check 'TERM after staging preserves compiler and removes temporary file' interrupted

valid_install() {
  cp "$fixture/old" "$dest"
  rm -f "$fixture/stage-inode"
  run_installer "$@" && [ -x "$dest" ] && cmp -s "$dest" "$image/bin/rattle" && no_temps &&
    [ "$(ls -i "$dest" | awk '{print $1}')" = "$(cat "$fixture/stage-inode")" ]
}
mv "$fixture/sha256sum" "$fixture/bin/sha256sum"
valid_image() {
  valid_install "$repo" && grep -q 'has the same compiler sources' "$fixture/install.log"
}
check 'image install renames a verified sibling atomically' valid_image
rm "$fixture/bin/sha256sum"
cp "$image/bin/rattle" "$release/rattle"
checksum "$release" "$release/rattle.sha256"
check 'standalone release install renames a verified sibling atomically' valid_install --release "$release" "$repo/rattle"
printf changed >> "$release/rattle"
corrupt_release() {
  rejects_preserving --release "$release" "$repo" && grep -q 'checksum mismatch' "$fixture/install.log"
}
check 'corrupt release preserves compiler' corrupt_release

printf '%s failing checks\n' "$failures"
[ "$failures" -eq 0 ]
