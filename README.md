# LED Animator

A web interface for a Raspberry Pi with the Adafruit RGB Matrix HAT + RTC and chained 32×32 panels. Use it to draw animations, play effects, show the clock or the weather, and run a playlist. It works from any phone or computer on your network.

## Install

On a fresh Raspberry Pi OS (Lite is fine), copy this folder to the Pi and run the installer:

```bash
# on your computer
scp -r led-animator <user>@<pi-name>.local:~/

# on the Pi
cd ~/led-animator
chmod +x install.sh run.sh
./install.sh
```

The installer asks a few questions: how many panels you have, whether you soldered the jumper on the HAT, whether to use the clock chip, and whether to start automatically at boot. It then sets everything up and reboots if needed.

Open **http://\<pi-name\>.local:8080** in a browser.

## Use

| Area | What it does |
|---|---|
| Editor | Draw frames, add/duplicate/reorder them, preview, save. Tick **Live on matrix** to draw directly on the panels |
| Effects | Plasma, Fire, Matrix rain, Fireworks, Snowfall and more. **→ Editor** copies an effect into editable frames |
| Views | Clock, Weather, Clock + weather. Set the city for the weather here (free data from Open-Meteo, no account needed) |
| openSenseMap | Paste an openSenseMap box ID (or its link from opensensemap.org), tick the sensors to show, pick **One at a time** or **List**, then **Show on matrix**. Values update every minute; values older than an hour are dimmed. The **openSenseMap** view can also go in the playlist |
| Games | Players open **http://\<pi-name\>.local:8080/play** on their phones (the matrix shows this address), pick a game and press Start. The phone becomes the controller and shows the score. **Paddle Duel** (1–2): a paddle at each end; hits speed the ball up, green orbs make your paddle bigger, first to 7 wins. **Glow Trails** (1–4): steer a trail of light, don't hit a wall or any trail; last one moving wins the round, first to 3 rounds wins. **Brick Storm** (1): a sideways brick breaker with levels, tougher bricks and capsules (green = longer paddle, cyan = extra balls, yellow = slower ball). **Meteor Drift** (1): drag to steer a ship through drifting rocks that split when shot, hold FIRE to shoot. **Swarm Siege** (1): slide along the left edge and hold FIRE against a marching swarm of drones that steps closer at every turn; watch for divers, and hit the golden drone for double shots. **Flutter Gates** (1–4): tap anywhere on the phone to flap a firefly through gaps in scrolling gates; with friends everybody flies the same course and the last one in the air wins. **Rocket Run** (1): hold to fire a rocket pack through an endless lab, dodge laser bars and missiles (a blinking "!" shows where they come in), collect coins and grab a shield bubble. **Gem Clash** (1–2): gem pairs fall into two wells side by side; move and turn them with the buttons on your phone. Blinking crash gems shatter every touching gem of their color, same-colored rectangles fuse into power gems that are worth more, and chains multiply the damage. Damage lands on the other player as counter gems that turn into normal gems after a few pieces. Before each match, pick your attack pattern on the phone: it decides which colors land in which columns (Bands hits harder but is easy to clear, Checker is hard to clear but sends fewer gems). A prism every 25 pieces clears one whole color. Whoever's well overflows loses. In Paddle Duel, Glow Trails and Gem Clash the computer fills empty spots. Best scores are kept in `data/highscores.json` |
| Playlist | Rotates through animations, effects and views |
| Image / GIF, Text | Import pictures or animated GIFs, or create scrolling text |

After a reboot, the matrix shows whatever was showing before.

## Start, stop, update

```bash
./run.sh                                  # start by hand (Ctrl+C to stop)
sudo systemctl restart led-animator       # restart (with autostart)
sudo systemctl stop led-animator          # stop
journalctl -u led-animator -f             # view the log
```

To update, copy the new files over the old ones and restart. Your animations and settings in `data/` are kept.

## Settings

Settings are in `config.env`. Change them by running `./install.sh` again or by editing the file, then restart.

| Setting | Meaning |
|---|---|
| `CHAIN` | Number of panels |
| `MAPPING` | `adafruit-hat`, or `adafruit-hat-pwm` if GPIO4 and GPIO18 are soldered together |
| `SLOWDOWN` | 1–4. Raise it if you see glitches or random pixels |
| `EXTRA_ARGS` | e.g. `--pwm-bits 8` against flicker. See `./run.sh --help` |

## Troubleshooting

- **The page says "SIMULATOR"**: the matrix driver isn't installed. Run `./install.sh` again.
- **Flicker**: use `MAPPING=adafruit-hat-pwm` (needs the solder jumper) or add `--pwm-bits 8` to `EXTRA_ARGS`.
- **Wrong colors, garbled or duplicated content**: open **Views → Test pattern**. Each panel should show a white border, a white dot in the top-left corner and a big number: 1 red, 2 green, 3 blue (left to right). Fix what's off by adding options to `EXTRA_ARGS` in `config.env`, then restart:
  - Wrong colors: `--rgb-sequence RBG` (or `BGR`, `GRB`, `GBR`, `BRG`). The R/G/B bars at the top show which color appears where.
  - Garbled characters, repeated rows or blocks: `--multiplexing 1` (try 1 to 18), then `--row-addr-type 1` to `4`, then `--scan-mode 1`.
  - Everything upside down: `--pixel-mapper "Rotate:180"`.
  - Panels stay dark or flicker oddly: `--panel-type FM6126A`.
- **Weather shows an error**: the Pi needs internet access. Check the spelling of the city.
- **Phones can't join a game** ("Reconnecting…"): phone controllers use a second port, 8081 by default (the web port + 1, or `--game-port` in `EXTRA_ARGS`). The phone must be on the same network as the Pi, and guest Wi‑Fi networks often block devices from reaching each other.

## Project layout

```
app.py              web server + API
run.sh              starts the app with config.env
install.sh          installer
ledanim/            display engine: driver, scenes, effects, weather, openSenseMap,
                    games, WebSocket server for phone controllers, pixel font
static/             web interface
data/               your animations, playlist and saved state
```
