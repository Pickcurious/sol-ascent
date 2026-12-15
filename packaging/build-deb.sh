#!/bin/sh
# Build dist/sol-ascent_<version>_arm64.deb. Pure Python, so no cross compiler.
set -eu
cd "$(dirname "$0")/.."

python3 src/sol_ascent.py --self-test
mkdir -p screenshots assets dist
python3 src/sol_ascent.py --dump-screenshots screenshots
python3 src/sol_ascent.py --write-icon assets/sol-ascent.png

VERSION=$(python3 -c 'import json; print(json.load(open("app-builder.json"))["version"])')
PKG=$(python3 -c 'import json; print(json.load(open("app-builder.json"))["package_name"])')
ARCH=arm64

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT

APP=usr/share/APPLaunch
install -d \
  "$STAGE/DEBIAN" \
  "$STAGE/$APP/bin" \
  "$STAGE/$APP/applications" \
  "$STAGE/$APP/share/images" \
  "$STAGE/$APP/share/sol-ascent"

install -m 0644 src/sol_ascent.py src/font.py src/mazes.py "$STAGE/$APP/share/sol-ascent/"
install -m 0644 assets/sol-ascent.png "$STAGE/$APP/share/images/sol-ascent.png"
install -m 0755 packaging/postinst "$STAGE/DEBIAN/postinst"

cat > "$STAGE/$APP/bin/sol-ascent" << 'EOF'
#!/bin/sh
exec python3 -u /usr/share/APPLaunch/share/sol-ascent/sol_ascent.py "$@"
EOF
chmod 0755 "$STAGE/$APP/bin/sol-ascent"

cat > "$STAGE/$APP/applications/sol-ascent.desktop" << 'EOF'
[Desktop Entry]
Name=Sol Ascent
Exec=/usr/share/APPLaunch/bin/sol-ascent
Terminal=false
Sysplause=true
Icon=share/images/sol-ascent.png
Type=Application
EOF

chmod 755 "$STAGE"
SIZE=$(du -sk "$STAGE/usr" | awk '{print $1}')
cat > "$STAGE/DEBIAN/control" << EOF
Package: ${PKG}
Version: ${VERSION}
Section: games
Priority: optional
Architecture: ${ARCH}
Maintainer: Patrick Danton <pickcurious@users.noreply.github.com>
Depends: python3
Installed-Size: ${SIZE}
Description: BBS-door RPG on CardputerZero
 A text RPG in the style of a BBS door, drawn on the framebuffer.
EOF

DEB="dist/${PKG}_${VERSION}_${ARCH}.deb"
dpkg-deb --build --root-owner-group "$STAGE" "$DEB"

echo
echo "Built $DEB"
dpkg-deb -I "$DEB"
echo
dpkg-deb -c "$DEB"

python3 - "$DEB" << 'PY'
import io
import subprocess
import sys
import tarfile

deb = sys.argv[1]
info = subprocess.check_output(["dpkg-deb", "-I", deb], text=True)
listing = subprocess.check_output(["dpkg-deb", "-c", deb], text=True)
for field in ("Architecture: arm64", "Depends: python3", "Package: sol-ascent", "Version: 0.4.1-1"):
    if field not in info:
        raise SystemExit("control missing " + field)
if "systemd" in listing:
    raise SystemExit("deb must not ship a systemd unit")
maintainer = subprocess.check_output(["dpkg-deb", "-f", deb, "Maintainer"], text=True)
if "pickcurious" not in maintainer.lower() and "Patrick Danton" not in maintainer:
    raise SystemExit("unexpected maintainer")
for path in (
    "./usr/share/APPLaunch/applications/sol-ascent.desktop",
    "./usr/share/APPLaunch/bin/sol-ascent",
    "./usr/share/APPLaunch/share/images/sol-ascent.png",
    "./usr/share/APPLaunch/share/sol-ascent/sol_ascent.py",
    "./usr/share/APPLaunch/share/sol-ascent/font.py",
    "./usr/share/APPLaunch/share/sol-ascent/mazes.py",
):
    if path not in listing:
        raise SystemExit("missing from deb: " + path)

data = tarfile.open(fileobj=io.BytesIO(subprocess.check_output(["dpkg-deb", "--fsys-tarfile", deb])))
entry = data.extractfile("./usr/share/APPLaunch/applications/sol-ascent.desktop").read().decode()
for key in (
    "Name=Sol Ascent",
    "Exec=/usr/share/APPLaunch/bin/sol-ascent",
    "Terminal=false",
    "Sysplause=true",
    "Icon=share/images/sol-ascent.png",
    "Type=Application",
):
    if key not in entry:
        raise SystemExit("desktop missing " + key)
if any(ch in entry for ch in "|&;<>`$"):
    raise SystemExit("desktop Exec is not launcher-safe")
mode = data.getmember("./usr/share/APPLaunch/bin/sol-ascent").mode
if mode & 0o111 == 0:
    raise SystemExit("launcher is not executable")
icon = data.extractfile("./usr/share/APPLaunch/share/images/sol-ascent.png").read()
if not icon.startswith(b"\x89PNG\r\n\x1a\n"):
    raise SystemExit("icon is not a png")

ctrl = tarfile.open(fileobj=io.BytesIO(subprocess.check_output(["dpkg-deb", "--ctrl-tarfile", deb])))
if "./postinst" not in ctrl.getnames():
    raise SystemExit("missing postinst")
postinst = ctrl.extractfile("./postinst").read().decode()
if "video,input" not in postinst:
    raise SystemExit("postinst does not add video and input")
print("package check ok")
PY
