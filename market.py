"""Read-only quotes and public balances. Settings belong to this pet on this computer."""
import json
import re
import threading
from decimal import Decimal
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, QSettings, QTimer, Signal
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QInputDialog, QMessageBox

COINS = ("BTC", "ETH", "SOL")
INTERVALS = (1, 5, 15, 30, 60, 0)
NETWORKS = {"ETH": "Ethereum", "SOL": "Solana", "BTC": "Bitcoin"}
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def valid(chain, address):
    if chain == "ETH":
        return bool(re.fullmatch(r"0x[0-9a-fA-F]{40}", address))
    if chain == "SOL":
        if not 32 <= len(address) <= 44 or any(c not in BASE58 for c in address):
            return False
        n = 0
        for c in address:
            n = n * 58 + BASE58.index(c)
        return len(address) - len(address.lstrip("1")) + (n.bit_length()+7)//8 == 32
    return chain == "BTC" and bool(re.fullmatch(
        r"[13][1-9A-HJ-NP-Za-km-z]{25,34}|bc1[ac-hj-np-z02-9]{11,71}", address))


def request(url, payload=None):
    body = json.dumps(payload).encode() if payload else None
    req = Request(url, body, {"Content-Type": "application/json", "User-Agent": "DesktopPet/1"})
    with urlopen(req, timeout=9) as response:
        return json.loads(response.read(2_000_000), parse_float=Decimal)


def usd(raw):
    n = Decimal(str(raw))
    if not n.is_finite() or not 0 < n < Decimal("1e20"):
        raise ValueError("invalid price")
    if n >= 1:
        return f"${n:,.2f}"
    return "$" + (format(n, ".4g") if n >= Decimal("1e-8") else format(n, ".3e"))


def quote(key):
    if key in COINS:
        data = request(f"https://api.coinbase.com/v2/prices/{key}-USD/spot")["data"]
        if data["base"] != key or data["currency"] != "USD":
            raise ValueError("wrong market")
        return key + " " + usd(data["amount"])
    kind, chain, addr = key.split()
    if not valid(chain, addr):
        raise ValueError("invalid address")
    if kind == "Token" and chain in ("ETH", "SOL"):
        net = NETWORKS[chain].lower()
        pairs = request(f"https://api.dexscreener.com/token-pairs/v1/{net}/{addr}")
        def match(pair):
            base = pair["baseToken"]["address"]
            return pair.get("priceUsd") and pair["chainId"] == net and (
                base.lower() == addr.lower() if chain == "ETH" else base == addr)
        pair = max(filter(match, pairs), key=lambda p: Decimal(str((p.get("liquidity") or {}).get("usd") or 0)))
        ticker = re.sub("[^A-Za-z0-9]", "", pair["baseToken"]["symbol"])[:10] or "Token"
        return ticker + " " + usd(pair["priceUsd"])
    if kind != "Wallet":
        raise ValueError("unsupported watch")
    if chain == "BTC":
        stats = request("https://blockstream.info/api/address/" + addr)["chain_stats"]
        units = stats["funded_txo_sum"] - stats["spent_txo_sum"]
    else:
        eth = chain == "ETH"
        result = request("https://ethereum-rpc.publicnode.com" if eth else "https://api.mainnet-beta.solana.com",
                         {"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance" if eth else "getBalance",
                          "params": [addr, "latest"] if eth else [addr]})["result"]
        units = int(result, 16) if eth else result["value"]
    if type(units) is not int or units < 0:
        raise ValueError("invalid balance")
    amount = Decimal(units).scaleb(-{"ETH": 18, "BTC": 8, "SOL": 9}[chain])
    return f"…{addr[-4:]}  {amount.normalize():.7g} {chain}"


class Market(QObject):
    finished = Signal(str, str, int)

    def __init__(self, pet, menu):
        super().__init__(pet)
        self.pet = pet
        self.settings = QSettings("DesktopPets", pet.windowTitle())
        self.items = list(COINS)
        for key in self.settings.value("watch", "", str).splitlines():
            parts = key.split()
            if len(parts) == 3 and parts[0] in ("Wallet", "Token") and valid(*parts[1:]) and key not in self.items:
                self.items.append(key)
        self.index = int(pet.windowTitle() == "Retardio")
        self.serial = 0
        self.finished.connect(self.deliver)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.announce)
        self.menu = menu.addMenu("Crypto")
        for coin in COINS:
            self.menu.addAction(coin + " price").triggered.connect(lambda _, c=coin: self.lookup(c))
        self.watches = self.menu.addMenu("Watching")
        self.refresh()
        for kind in ("Wallet", "Token"):
            add = self.menu.addMenu("Track " + kind.lower())
            for chain, name in NETWORKS.items():
                if kind == "Token" and chain == "BTC":
                    continue
                add.addAction(name + "…").triggered.connect(lambda _, k=kind, c=chain: self.add(k, c))
        freq = self.menu.addMenu("Frequency")
        group = QActionGroup(freq)
        minutes = self.settings.value("minutes", 15, int)
        minutes = minutes if minutes in INTERVALS else 15
        for n in INTERVALS:
            a = freq.addAction(("Every minute" if n == 1 else f"Every {n} minutes") if n else "Only when asked")
            a.setCheckable(True); a.setChecked(n == minutes); group.addAction(a)
            a.triggered.connect(lambda _, m=n: self.schedule(m))
        self.minutes = minutes
        if minutes:
            self.timer.start(minutes * 60000)

    def schedule(self, minutes):
        self.serial += 1
        self.settings.setValue("minutes", minutes)
        self.settings.sync()
        self.timer.stop()
        self.minutes = minutes
        if minutes:
            self.timer.start(minutes * 60000)

    def refresh(self):
        self.watches.clear()
        self.watches.setEnabled(len(self.items) > 3)
        for key in self.items[3:]:
            kind, chain, addr = key.split()
            sub = self.watches.addMenu(f"{chain} {kind.lower()} {addr[:5]}…{addr[-4:]}")
            sub.addAction("Check now").triggered.connect(lambda _, k=key: self.lookup(k))
            sub.addAction("Remove").triggered.connect(lambda _, k=key: self.remove(k))

    def save(self):
        self.settings.setValue("watch", "\n".join(self.items[3:]))
        self.settings.sync()
        self.refresh()

    def remove(self, key):
        self.serial += 1
        self.items.remove(key)
        self.save()
        self.pet.say("Removed from watchlist", 3)

    def add(self, kind, chain):
        service = "DEX Screener" if kind == "Token" else {"ETH": "PublicNode", "SOL": "Solana RPC", "BTC": "Blockstream"}[chain]
        addr, ok = QInputDialog.getText(self.pet, f"{NETWORKS[chain]} {kind.lower()}",
            f"Public {kind.lower()} address only. Never enter a private key or seed phrase.\n"
            f"Saved on this device and sent to {service} for lookups.\nResults can appear on your desktop.")
        if not ok:
            return
        addr = addr.strip()
        if chain == "ETH" or (chain == "BTC" and addr.startswith("BC1") and addr.isupper()):
            addr = addr.lower()
        if not valid(chain, addr):
            QMessageBox.warning(self.pet, "Invalid address", "Check the public address and network.")
            return
        self.lookup(f"{kind} {chain} {addr}")

    def announce(self):
        if self.pet.asleep or self.pet.dragging or self.pet.bubble or self.pet.menu.isVisible():
            self.timer.start(10000)
            return
        self.timer.start(self.minutes * 60000)
        key = self.items[self.index % len(self.items)]
        self.index += 1
        self.lookup(key, automatic=True)

    def lookup(self, key, automatic=False):
        self.serial += 1
        serial = self.serial
        if not automatic:
            self.pet.say("Checking…", 10)
        def work():
            try:
                text = quote(key)
            except (OSError, ValueError, KeyError, TypeError, ArithmeticError, IndexError):
                text = ""
            self.finished.emit(key, text, -serial if automatic else serial)
        threading.Thread(target=work, daemon=True).start()

    def deliver(self, key, text, serial):
        if abs(serial) != self.serial or (serial < 0 and (not text or self.pet.asleep or self.pet.dragging or self.pet.bubble)):
            return
        if text and key not in self.items:
            self.items.append(key)
            self.save()
            self.index = len(self.items)-1
        self.pet.say(text or "No data. Check network or address.", 7)
