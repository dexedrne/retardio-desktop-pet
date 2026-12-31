# Retardio Desktop Pet

A 3D desktop companion with four characters. **Classic #85** appears on the left at launch. Right-click **Retardio** to switch to **Blue Tears #268**, **British Food #555**, or **Tuna #2214**.

![The four Retardios waving, cheering and dancing](docs/crew.gif)

This is a separate app from [Radbro Desktop Pet](https://github.com/dexedrne/radbro-desktop-pet). You can run one of each together. They have independent character, size, movement and sleep controls.

[Prices and watchlists](#prices-and-watchlists) · [Windows setup](#windows-x64) · [Linux and macOS setup](#linux-and-macos) · [Hyprland tips](#wayland-and-hyprland) · [Release notes](RELEASE_NOTES.md)

## Play with Retardio

| What you want | What to do |
| --- | --- |
| Say hi | Click him for a wave, a reply, and six hearts. |
| Pick him up | Hold the left mouse button and drag across the shared edge between monitors. Pause briefly before releasing to avoid a throw. |
| Throw him | Flick and release. He falls, bounces, and lands. |
| Park him on Linux | Drag to a spot on either monitor, pause, then release. This turns off wandering. |
| Let him roam again | Right-click → **Wander around**. He walks short distances and runs longer ones. |
| Pick a move | Right-click → **Animations** → **Wave**, **Dance**, or **Cheer**. |
| Resize him | Right-click → **Size** → **Small**, **Medium**, or **Large**. |
| Put him to sleep | Right-click → **Take a nap**. Click him to wake him up. |
| Change window behavior | Right-click → **Always on top**. |
| Close the app | Right-click → **Bye (quit)**. |

On Windows and macOS, letting go drops Retardio to the bottom of the monitor under your pointer. On Linux, a gentle release leaves him where you put him.

## Prices and watchlists

Right-click the pet and open **Crypto**. Choose **BTC price**, **ETH price**, or **SOL price** for a USD quote now.

- **Frequency** sets the time between bubbles. Choose 1, 5, 15, 30, or 60 minutes, or **Only when asked**. The default is 15 minutes. Each bubble covers one item, rotating through the three coins and your saved watches.
- **Track wallet** accepts a public Ethereum, Solana, or Bitcoin mainnet address. The pet reports its native ETH, SOL, or confirmed BTC balance. Token holdings and total portfolio value are excluded.
- **Track token** accepts an Ethereum contract or Solana mint address. The pet shows the USD price from the matching DEX Screener pool with the most reported liquidity.
- **Watching** lists saved addresses in abbreviated form. Select one to **Check now** or **Remove** it. A new address is saved after its first successful lookup.

Settings are local to each pet and computer. Prices and balances can appear on your screen. Choose **Only when asked** to stop automatic lookups. Never enter a private key or recovery phrase.

[Coinbase](https://docs.cdp.coinbase.com/coinbase-app/track-apis/prices) supplies spot prices. Lookups send the public address to the relevant provider, [PublicNode](https://ethereum-rpc.publicnode.com/) for Ethereum, [Solana RPC](https://solana.com/docs/rpc/http/getbalance) for Solana, [Blockstream](https://github.com/Blockstream/esplora/blob/master/API.md) for Bitcoin, or [DEX Screener](https://docs.dexscreener.com/api/reference) for tokens. The pets never connect to a wallet or sign transactions.

## Run from source

Clone the repository with GitHub CLI.

```sh
gh repo clone dexedrne/retardio-desktop-pet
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
./build-model.sh
python3 -m venv .venv
.venv/bin/python -m pip install PySide6-Essentials==6.8.3
.venv/bin/python retardio_pet.py
```

To launch again, run only the last command. If you see an error about a missing `model.so`, rerun `./build-model.sh` from the project folder.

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

## Make him yours

Right-click the pet and choose **Phrases & behavior**. Edit **Idle**, **Click**, **Landing**, **Startup**, or **Wake**. Enter one phrase per line, up to 60 characters. Turn a category off to keep its lines for later. A blank list stays silent.

Toggle **Hearts**, **Auto dances**, or **Auto naps** independently. You can still start an animation or take a nap from the menu. Choose **Save** to apply changes immediately. **Restore defaults** resets the whole panel once you save. Each app stores its own preferences on this computer.

To silence scheduled price and wallet updates, choose **Crypto → Frequency → Only when asked**. For a custom build, [quotes.txt](quotes.txt) supplies the default idle lines.

All four characters use [rigged 3D models](models/README.md) with nine animations each. The [renderer](model.c) blends between poses as Retardio moves. The [Windows app](RetardioPet.cs) and [Linux and macOS app](retardio_pet.py) share the same models.

## Credits

Based on [Radbro Desktop Pet](https://github.com/dexedrne/radbro-desktop-pet), a fork of [Milady Desktop Pet by luwei9111](https://github.com/luwei9111/milady-desktop-pet). See the [included asset license](sprites/LICENSE). Linux and macOS use Qt through [PySide6](https://doc.qt.io/qtforpython-6/) under the LGPL.
