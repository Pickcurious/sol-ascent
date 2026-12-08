# Sol Ascent

A BBS-door RPG for the M5Stack CardputerZero, in the vein of Legend of the Red Dragon. This build is the store scaffold: it opens on a title screen and leaves the framebuffer blank when it exits.

The device is a Raspberry Pi CM0 running Raspberry Pi OS. APPLaunch starts the app. Drawing goes to the Linux framebuffer (`/dev/fb0`, or `APPLAUNCH_LINUX_FBDEV_DEVICE`). Keys come from evdev, preferring `/dev/input/cardputer-zero-internal`.

## Requirements

- CardputerZero (C154 or C155 Lite) on Raspberry Pi OS
- The `python3` package

The package depends only on `python3`. It draws on the framebuffer and reads the keypad itself.

## Install

`USER` is the username from the first-boot wizard.

```bash
scp dist/sol-ascent_0.1.0-1_arm64.deb USER@DEVICE:/tmp/
ssh USER@DEVICE
sudo apt install /tmp/sol-ascent_0.1.0-1_arm64.deb
systemctl --user restart APPLaunch
```

From the directory that contains the file, `sudo apt install ./sol-ascent_0.1.0-1_arm64.deb` also works.

The install adds each user under `/home` to the `video` and `input` groups. That applies on the next login. If the screen stays black or keys do nothing, reboot once, then open the app again.

**Sol Ascent** shows on HOME. Open it with OK.

## Keys

Hold **ESC** to leave the app. The framebuffer is cleared on the way out.

## Build

On a Debian-like machine with `python3` and `dpkg-deb`:

```bash
sudo apt install python3 dpkg-dev
./packaging/build-deb.sh
```

The script runs the self-test, writes `screenshots/title.png` at 320×170, writes the 256×256 icon, and prints `dpkg-deb -I` / `dpkg-deb -c`. The package is `dist/sol-ascent_0.1.0-1_arm64.deb`. It is pure Python with `Architecture: arm64`. GitHub Actions runs the same script (workflow **Build arm64 deb**).

## Uninstall

```bash
sudo apt remove sol-ascent
systemctl --user restart APPLaunch
```

Screenshots in `screenshots/` are frames the app renders at 320×170. They were not captured on a CardputerZero.

## Hardware notes

The framebuffer path accepts 16 bpp and 32 bpp and reads the channel offsets from the driver. RGB565 is the expected 16 bpp layout on the ST7789, and it is unconfirmed until the package is opened on a device. Menus in later builds accept arrow key codes and the bare F / X / Z / C keys. Which codes Fn+arrow actually emits on the TCA8418 is also unconfirmed on hardware. `SOL_ASCENT_INPUT` can point at a different evdev node.
