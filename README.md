# Sol Ascent

A BBS-door RPG for the M5Stack CardputerZero, in the vein of Legend of the Red Dragon. One hero. Twenty fights a day. Mercury has two floors; this slice is floor 1, and the door to floor 2 is locked.

The device is a Raspberry Pi CM0 running Raspberry Pi OS. APPLaunch starts the app. Drawing goes to the Linux framebuffer (`/dev/fb0`, or `APPLAUNCH_LINUX_FBDEV_DEVICE`). Keys come from evdev, preferring `/dev/input/cardputer-zero-internal`.

## Play

The title offers **New game**, **Continue**, and **Quit**. A new hero is letters only, then one of four callings:

- **Vanguard**, a tank. Juggernaut toughness, high defense.
- **Engineer**, an inventor. Tools, and a second tonic.
- **Palmer the Star-Seer**, a mage. Hard hit, thin hide.
- **Wedge**, a thief and pirate. Light fingers, and she runs well.

The waystation heals for 10 gold, shows stats, saves, and opens the Mercury portal. With the Mercury key, the Venus portal is live. With the Venus key, the Mars portal is live and Drake offers to climb. After Saturn, Uranus, Neptune, and Pluto open in turn. The 8th key opens Vigil at the galactic center. Floors are walked in first person. **F** or up steps forward. **Z** or left turns left. **C** or right turns right. **X** or down turns around. **S** searches the square you are standing on. **M** shows the squares you have visited. A forward step can start a fight, and a fight spends one of the day's 20. The count resets when the local date changes. Each floor hides one tiki totem, and it only appears if you search that square. A floor's sealed door opens after you step on that floor's stairs. Venus has three floors. Mars has three floors. The Dust Colossus waits at the top of Mars. The save remembers each floor, the keys, the relics, Drake, and the half star-ring. Fit that ring in the Countess's room to open Earth. Earth has no fights. Three shrines each offer a relic, and you may keep only one. The Home Lens waits in the inner room. An older save still opens.

Combat is attack, defend, run, or a tonic. One enemy, the Brass Scarab, has an ASCII portrait. Winning pays gold and XP. Enough XP raises level, hit points, attack, and defense. If you drop, the dock hauls you back with half your gold.

**Save** writes `~/.config/sol-ascent/save.json` by replacing a temp file in that directory. The game also banks a save when the hero is created, when you heal, when a fight ends, when you take the totem, and when you climb back to the dock. `SOL_ASCENT_SAVE` can point at a different file, or at a directory that should contain `save.json`. A damaged save stays on the title with an error instead of crashing. **Continue** reads that file.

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
