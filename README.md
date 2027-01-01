<h1 align="center">Retardio Desktop Pet</h1>

<p align="center"><strong>Four characters · 19 animations each · Windows, Linux &amp; macOS</strong></p>

<p align="center">
  <a href="#windows-x64">Windows setup</a> ·
  <a href="#linux-and-macos">Linux &amp; macOS setup</a> ·
  <a href="#controls">Controls</a> ·
  <a href="#prices-and-watchlists">Wallets &amp; prices</a> ·
  <a href="RELEASE_NOTES.md">What's new in 1.6.0</a>
</p>

<p align="center"><img src="docs/crew.gif" width="800" alt="Four animated 3D Retardios waving, dancing and cheering"></p>

**“gm cousin”** — Classic #85 is the first one you'll meet. Give him a click and he'll wave back. Grab him mid-dance and fling him onto your other monitor. He can also keep an eye on a public wallet while you work.

You can run him alongside [Radbro Desktop Pet](https://github.com/dexedrne/radbro-desktop-pet). Each app has its own phrases, watchlist, and controls.

**Right-click → Retardio** to swap characters instantly.

Classic #85  ·  Blue Tears #268  ·  British Food #555  ·  Tuna #2214

## Controls

| Try this | How it works |
| --- | --- |
| Say hi | Click for a wave, a reply, and six hearts. Your other app keeps keyboard focus. |
| Move between monitors | Hold the left mouse button and drag across a shared edge. Pause before letting go. |
| Throw him | Shake him to swing his limbs, then flick and release. Fast throws send him tumbling across monitors. Hard impacts knock stars loose. Catch him midair to throw him again. |
| Park him on Linux | Release gently to leave him in place. Right-click → **Wander around** to resume walking. |
| Pick a move | Right-click → **Animations** → **Wave**, **Cheer**, **Classic Dance**, or one of the [ten routines](#dance-to-music). |
| Make room | Right-click → **Size** to resize him or turn off **Always on top**. |
| Take a break | Right-click → **Take a nap**. Click to wake him or choose **Bye (quit)** to close the app. |

On Windows and macOS, he drops to the bottom of the display under your pointer. On Hyprland, see the [window rule](#wayland-and-hyprland) for a transparent background and uninterrupted typing.

## Make him yours

Open **Phrases & behavior** with a right-click. Try adding these two lines under **Landing**, then hit **Save** and give him a good toss.

```text
i was using that monitor
again
```

Give **Idle**, **Click**, **Landing**, **Startup**, and **Wake** their own lines. Each line can be up to 60 characters. A blank list stays silent. Switch a category off to mute it and keep your writing.

**Hearts**, **Auto dances**, and **Auto naps** have separate switches. Manual animations and naps still work. **Restore defaults** resets the whole panel when you save. Preferences stay on this computer.

### Dance to music

![Hype Shuffle, Dab Freeze, Arm Roll, Moon Glide, Victory Hop, Hoedown, Robot, Disco Point, Barn Spin and Side Swing](docs/dances.gif)

Right-click → **Animations** to try a move. **Hoedown**, **Robot**, **Disco Point**, and **Barn Spin** take inspiration from Shuck County’s dance floor. Try **Hype Shuffle** for fast footwork, **Dab Freeze** for held poses, or **Moon Glide** for a sideways slide. **Arm Roll**, **Victory Hop**, and **Side Swing** round out the rotation.

Play a song and give him a few seconds. He shuffles through all ten routines, eight seconds each, even when parked. Pause playback and he settles down. You can still grab him, ask him to wave, or put him to sleep.

Right-click → **Phrases & behavior** → **Dance to music**. This is separate from **Auto dances**, which controls random moves. If you previously disabled random dances, turn music mode on here.

- **Linux** uses `playerctl` for media player status, with `pactl` as a fallback when no player reports a status.
- **Windows** checks the default playback device's output level.
- **macOS** starts with music mode off. Enable it to check Music and Spotify. macOS may ask for Automation permission.

Detection runs locally and never uses the microphone. Videos or other sustained audio can trigger dancing too. The animation loops independently of the beat.

## Prices and watchlists

Right-click the pet and open **Crypto**. Choose **BTC price**, **ETH price**, or **SOL price** for a USD quote now.

- **Frequency** sets the time between bubbles. Choose 1, 5, 15, 30, or 60 minutes, or **Only when asked**. The default is 15 minutes. Each bubble covers one item, rotating through the three coins and your saved watches.
- **Track wallet** accepts a public Ethereum, Solana, or Bitcoin mainnet address. The pet reports its native ETH, SOL, or confirmed BTC balance. Token holdings and total portfolio value are excluded.
- **Track token** accepts an Ethereum contract or Solana mint address. The pet shows the USD price from the matching DEX Screener pool with the most reported liquidity.
- **Watching** lists saved addresses in abbreviated form. Select one to **Check now** or **Remove** it. A new address is saved after its first successful lookup.

> **Privacy**
> Settings are local to each pet and computer. Prices and balances can appear on your screen. Choose **Only when asked** to stop automatic lookups. Never enter a private key or recovery phrase.

[Coinbase](https://docs.cdp.coinbase.com/coinbase-app/track-apis/prices) supplies spot prices. Lookups send the public address to the relevant provider, [PublicNode](https://ethereum-rpc.publicnode.com/) for Ethereum, [Solana RPC](https://solana.com/docs/rpc/http/getbalance) for Solana, [Blockstream](https://github.com/Blockstream/esplora/blob/master/API.md) for Bitcoin, or [DEX Screener](https://docs.dexscreener.com/api/reference) for tokens. The pets never connect to a wallet or sign transactions.

## Run from source

[Download the source ZIP](https://github.com/dexedrne/retardio-desktop-pet/archive/refs/heads/main.zip) and extract it, or clone with Git.

```sh
git clone https://github.com/dexedrne/retardio-desktop-pet.git
cd retardio-desktop-pet
```

Run the commands below from the folder containing `model.c`.

### Windows x64

Install LLVM and make sure `clang` and `lld-link` are on your PATH. The build also uses the .NET Framework C# compiler. Open PowerShell in the project folder.

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
.\RetardioPet.exe
```

Keep **RetardioPet.exe** and **model.dll** in the same folder. After the first build, double-click the executable to launch him again.

### Linux and macOS

Use Python 3.9–3.13 and a C compiler. On Linux, the build enables GPU rendering when `pkg-config` finds the OpenGL and EGL development files. Otherwise it builds the software renderer. On macOS, the build uses the Xcode command line tools.

```sh
sh build-model.sh
python3 -m venv .venv
.venv/bin/python -m pip install PySide6-Essentials==6.8.3
.venv/bin/python retardio_pet.py
```

To launch again, run only the last command. If you see an error about a missing `model.so`, rerun `sh build-model.sh` from the project folder.

### Wayland and Hyprland

Retardio uses XWayland for window positioning. Automatic naps are disabled on Wayland, and some compositors ignore **Always on top**. You can still start a nap from the menu.

<details>
<summary>Remove the box, shadow, or blur around Retardio on Hyprland</summary>

Add this rule to your Hyprland Lua configuration. It covers both desktop pets.

```lua
hl.window_rule({
    match = { class = "^(Radbro|Retardio)$", title = "^(Radbro|Retardio)$" },
    no_focus = true,
    border_size = 0,
    rounding = 0,
    no_blur = true,
    no_shadow = true,
    no_dim = true,
    no_anim = true,
    opacity = "1.0 override 1.0 override 1.0 override"
})
```

Run `hyprctl reload` to apply it.

</details>

## Under the hood

All four characters use [rigged 3D models](models/README.md) with nine baked animations and ten [procedural dances](dances.h) each. The [renderer](model.c) blends between poses as Retardio moves. The [Windows app](RetardioPet.cs) and [Linux and macOS app](retardio_pet.py) share the same models.

## Credits

Based on [Radbro Desktop Pet](https://github.com/dexedrne/radbro-desktop-pet), a fork of [Milady Desktop Pet by luwei9111](https://github.com/luwei9111/milady-desktop-pet). See the [included asset license](sprites/LICENSE). Linux and macOS use Qt through [PySide6](https://doc.qt.io/qtforpython-6/) under the LGPL.

[Default idle phrases](quotes.txt) · [Character list](characters.txt) · [Project cover](docs/cover.png)
