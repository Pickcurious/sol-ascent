# Sol Ascent

Sol Ascent `1.0.1-1` is a retro BBS-door text RPG for the M5Stack CardputerZero (C154 / C155, 320×170 framebuffer). Create a hero, rest at the Waystation, and portal outward from Mercury to Pluto and beyond. Daily turns, first-person dungeon corridors, ASCII bosses, relics, secret weapons, and on-device saves.

The device is a Raspberry Pi CM0 running Raspberry Pi OS. APPLaunch starts the app. Drawing goes to the Linux framebuffer (`/dev/fb0`, or `APPLAUNCH_LINUX_FBDEV_DEVICE`). Keys come from evdev, preferring `/dev/input/cardputer-zero-internal`.

## Play

The title offers **New game**, **Continue**, and **Quit**. A new hero is letters only, then one of four callings:

- **Vanguard**, a tank. Juggernaut toughness, high defense.
- **Engineer**, an inventor. Tools, and a second tonic.
- **Palmer the Star-Seer**, a mage. Hard hit, thin hide.
- **Wedge**, a thief and pirate. Light fingers, and she runs well.

The Waystation heals for 10 gold, shows stats, saves, and opens the next portal as you earn keys. Floors are walked in first person. A forward step can start a fight, and a fight spends one of the day's 20 turns. The count resets when the local date changes. Each floor hides a tiki totem that appears only if you search that square. Stairs open that floor's sealed door. Bosses wait at the top of each climb. Relics and secret weapons stay with the hero. An older save still opens.

Combat is attack, defend, run, or a tonic. Winning pays gold and XP. Enough XP raises level, hit points, attack, and defense. If you drop, the dock hauls you back with half your gold.

**Save** writes `~/.config/sol-ascent/save.json` by replacing a temp file in that directory. The game also banks a save when the hero is created, when you heal, when a fight ends, when you take a totem, and when you climb back to the dock. `SOL_ASCENT_SAVE` can point at a different file, or at a directory that should contain `save.json`. A damaged save stays on the title with an error instead of crashing. **Continue** reads that file.

## Requirements

- CardputerZero (C154 or C155 Lite) on Raspberry Pi OS
- The `python3` package

The package depends only on `python3`. It draws on the framebuffer and reads the keypad itself.

## Install

`USER` is the username from the first-boot wizard.

```bash
scp dist/sol-ascent_1.0.1-1_arm64.deb USER@DEVICE:/tmp/
ssh USER@DEVICE
sudo apt install /tmp/sol-ascent_1.0.1-1_arm64.deb
systemctl --user restart APPLaunch
```

From the directory that contains the file, `sudo apt install ./sol-ascent_1.0.1-1_arm64.deb` also works.

The install adds each user under `/home` to the `video` and `input` groups. That applies on the next login. If the screen stays black or keys do nothing, reboot once, then open the app again.

**Sol Ascent** shows on HOME. Open it with OK.

## Keys

On a menu, **F** / **X** and the arrow keys move the selection. **Z** and **C** do the same. **OK / Enter** confirms. In the maze, **F** and up step forward, **Z** and left turn left, **C** and right turn right, and **X** and down turn around. **S** searches. **M** opens and closes the automap. On the name screen, F, X, Z, and C are letters, Shift makes capitals, and anything that is not a letter is ignored. A short **ESC** goes back one screen. From a fight, that short press tries to run. Hold **ESC** to leave the app. The framebuffer is cleared on the way out, and the hero is saved.

`SOL_ASCENT_INPUT` can point at a different evdev node.

## Build

On a Debian-like machine with `python3` and `dpkg-deb`:

```bash
sudo apt install python3 dpkg-dev
./packaging/build-deb.sh
```

The script runs the self-test, writes the 320×170 screenshots, writes the 256×256 icon, and prints `dpkg-deb -I` / `dpkg-deb -c`. The package is `dist/sol-ascent_1.0.1-1_arm64.deb`. It is pure Python with `Architecture: arm64`. GitHub Actions runs the same script (workflow **Build arm64 deb**).

## Uninstall

```bash
sudo apt remove sol-ascent
systemctl --user restart APPLaunch
```

`~/.config/sol-ascent/` is left in place.

Screenshots in `screenshots/` are frames the app renders at 320×170. They were not captured on a CardputerZero.

## Hardware notes

The framebuffer path accepts 16 bpp and 32 bpp and reads the channel offsets from the driver. RGB565 is the expected 16 bpp layout on the ST7789, and it is unconfirmed until the package is opened on a device. Menus accept arrow key codes (`KEY_UP` 103, `KEY_DOWN` 108, `KEY_LEFT` 105, `KEY_RIGHT` 106) and the bare F / X / Z / C keys. Which codes Fn+arrow actually emits on the TCA8418 is unconfirmed on hardware. If Fn+arrow does nothing, F and X still move menus.

## License

MIT. See `LICENSE`.
