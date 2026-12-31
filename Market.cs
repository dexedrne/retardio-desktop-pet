using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using Microsoft.Win32;
using Map = System.Collections.Generic.Dictionary<string, object>;

partial class Pet
{
    static readonly CultureInfo US = CultureInfo.InvariantCulture;
    static readonly string[] Coins = { "BTC", "ETH", "SOL" };
    static readonly int[] Intervals = { 1, 5, 15, 30, 60, 0 };
    readonly List<string> markets = new List<string>(Coins);
    readonly DispatcherTimer prices = new DispatcherTimer();
    readonly MenuItem watching = new MenuItem { Header = "Watching" };
    int minutes, marketIndex, serial;
    string SettingsKey { get { return @"HKEY_CURRENT_USER\Software\DesktopPets\" + Title; } }

    static bool Valid(string chain, string address)
    {
        if (chain == "ETH") return Regex.IsMatch(address, @"\A0x[0-9a-fA-F]{40}\z");
        if (chain == "BTC") return Regex.IsMatch(address, @"\A([13][1-9A-HJ-NP-Za-km-z]{25,34}|bc1[ac-hj-np-z02-9]{11,71})\z");
        if (chain != "SOL" || address.Length < 32 || address.Length > 44) return false;
        const string alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
        var n = System.Numerics.BigInteger.Zero;
        foreach (char c in address)
        {
            int digit = alphabet.IndexOf(c);
            if (digit < 0) return false;
            n = n * 58 + digit;
        }
        int size = address.Length - address.TrimStart('1').Length;
        while (n > 0) { size++; n >>= 8; }
        return size == 32;
    }

    static object Fetch(string url, string body = null)
    {
        ServicePointManager.SecurityProtocol |= (SecurityProtocolType)3072;
        var req = (HttpWebRequest)WebRequest.Create(url);
        req.AllowAutoRedirect = false;
        req.Timeout = req.ReadWriteTimeout = 9000;
        req.UserAgent = "DesktopPet/1";
        if (body != null)
        {
            req.Method = "POST"; req.ContentType = "application/json";
            using (var writer = new StreamWriter(req.GetRequestStream(), new UTF8Encoding(false))) writer.Write(body);
        }
        using (var response = req.GetResponse())
        using (var reader = new StreamReader(response.GetResponseStream()))
        {
            var data = new StringBuilder();
            var buffer = new char[8192];
            int n;
            while ((n = reader.Read(buffer, 0, buffer.Length)) > 0)
            {
                if (data.Length + n > 2000000) throw new InvalidDataException();
                data.Append(buffer, 0, n);
            }
            return new JavaScriptSerializer().DeserializeObject(data.ToString());
        }
    }

    static decimal Number(object raw)
    {
        return decimal.Parse(Convert.ToString(raw, US), NumberStyles.Float, US);
    }

    static string Usd(object raw)
    {
        decimal n = Number(raw);
        if (n <= 0 || n >= 1e20m) throw new InvalidDataException();
        return "$" + n.ToString(n >= 1 ? "N2" : "G4", US);
    }

    internal static string Quote(string key)
    {
        if (Array.IndexOf(Coins, key) >= 0)
        {
            var data = (Map)((Map)Fetch("https://api.coinbase.com/v2/prices/" + key + "-USD/spot"))["data"];
            if ((string)data["base"] != key || (string)data["currency"] != "USD") throw new InvalidDataException();
            return key + " " + Usd(data["amount"]);
        }
        var parts = key.Split(' ');
        if (parts.Length != 3 || !Valid(parts[1], parts[2])) throw new InvalidDataException();
        string chain = parts[1], address = parts[2];
        bool eth = chain == "ETH";
        if (parts[0] == "Token" && chain != "BTC")
        {
            string net = eth ? "ethereum" : "solana";
            var pairs = (object[])Fetch("https://api.dexscreener.com/token-pairs/v1/" + net + "/" + address);
            decimal best = -1;
            string quote = null;
            foreach (Map pair in pairs)
            {
                var token = (Map)pair["baseToken"];
                if ((string)pair["chainId"] != net || !string.Equals((string)token["address"], address,
                    eth ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal)) continue;
                object price, liquidity, dollars;
                if (!pair.TryGetValue("priceUsd", out price) || price == null) continue;
                decimal depth = pair.TryGetValue("liquidity", out liquidity) && liquidity is Map &&
                    ((Map)liquidity).TryGetValue("usd", out dollars) && dollars != null ? Number(dollars) : 0;
                if (depth <= best) continue;
                string symbol = Regex.Replace((string)token["symbol"], "[^A-Za-z0-9]", "");
                if (symbol.Length == 0) symbol = "Token";
                quote = symbol.Substring(0, Math.Min(10, symbol.Length)) + " " + Usd(price);
                best = depth;
            }
            if (quote == null) throw new InvalidDataException();
            return quote;
        }
        if (parts[0] != "Wallet") throw new InvalidDataException();
        decimal balance;
        if (chain == "BTC")
        {
            var stats = (Map)((Map)Fetch("https://blockstream.info/api/address/" + address))["chain_stats"];
            balance = (Number(stats["funded_txo_sum"]) - Number(stats["spent_txo_sum"])) / 1e8m;
        }
        else
        {
            var body = new JavaScriptSerializer().Serialize(new {
                jsonrpc = "2.0", id = 1, method = eth ? "eth_getBalance" : "getBalance",
                @params = eth ? new[] { address, "latest" } : new[] { address }
            });
            object result = ((Map)Fetch(eth ? "https://ethereum-rpc.publicnode.com" : "https://api.mainnet-beta.solana.com", body))["result"];
            if (eth)
            {
                string hex = (string)result;
                if (!Regex.IsMatch(hex, @"\A0x[0-9a-fA-F]+\z")) throw new InvalidDataException();
                balance = (decimal)System.Numerics.BigInteger.Parse("0" + hex.Substring(2), NumberStyles.HexNumber, US) / 1e18m;
            }
            else balance = Number(((Map)result)["value"]) / 1e9m;
        }
        if (balance < 0) throw new InvalidDataException();
        return "…" + address.Substring(address.Length - 4) + "  " + balance.ToString("G7", US) + " " + chain;
    }

    static MenuItem Option(MenuItem parent, string label, Action run)
    {
        var item = new MenuItem { Header = label };
        item.Click += delegate { run(); };
        parent.Items.Add(item);
        return item;
    }

    MenuItem CryptoMenu()
    {
        var crypto = new MenuItem { Header = "Crypto" };
        foreach (string coin in Coins)
        {
            string key = coin;
            Option(crypto, key + " price", delegate { Lookup(key, false); });
        }
        marketIndex = Title == "Retardio" ? 1 : 0;
        string saved = Registry.GetValue(SettingsKey, "Watch", "") as string;
        foreach (string key in (saved ?? "").Split('\n'))
        {
            var parts = key.Split(' ');
            if (parts.Length == 3 && (parts[0] == "Wallet" || parts[0] == "Token") && Valid(parts[1], parts[2]) && !markets.Contains(key))
                markets.Add(key);
        }
        crypto.Items.Add(watching); RefreshWatches();
        foreach (string type in new[] { "Wallet", "Token" })
        {
            string kind = type;
            var add = new MenuItem { Header = "Track " + kind.ToLowerInvariant() };
            Option(add, "Ethereum…", delegate { AskAddress(kind, "ETH"); });
            Option(add, "Solana…", delegate { AskAddress(kind, "SOL"); });
            if (kind == "Wallet") Option(add, "Bitcoin…", delegate { AskAddress(kind, "BTC"); });
            crypto.Items.Add(add);
        }
        var frequency = new MenuItem { Header = "Frequency" };
        crypto.Items.Add(frequency);
        if (!int.TryParse(Convert.ToString(Registry.GetValue(SettingsKey, "Minutes", 15)), out minutes)
            || Array.IndexOf(Intervals, minutes) < 0) minutes = 15;
        foreach (int value in Intervals)
        {
            int n = value;
            var item = Option(frequency, n == 0 ? "Only when asked" : n == 1 ? "Every minute" : "Every " + n + " minutes", delegate {
                minutes = n; serial++;
                Registry.SetValue(SettingsKey, "Minutes", n);
                foreach (MenuItem entry in frequency.Items) entry.IsChecked = (int)entry.Tag == n;
                Schedule();
            });
            item.Tag = n; item.IsChecked = n == minutes;
        }
        prices.Tick += delegate {
            if (asleep || dragging || bubble.Visibility == Visibility.Visible || pic.ContextMenu.IsOpen)
            { prices.Interval = TimeSpan.FromSeconds(10); return; }
            Schedule();
            Lookup(markets[marketIndex++ % markets.Count], true);
        };
        Schedule();
        return crypto;
    }

    void Schedule()
    {
        prices.Stop();
        if (minutes > 0) { prices.Interval = TimeSpan.FromMinutes(minutes); prices.Start(); }
    }

    void SaveWatches()
    {
        Registry.SetValue(SettingsKey, "Watch", string.Join("\n", markets.GetRange(3, markets.Count-3).ToArray()));
        RefreshWatches();
    }

    void RefreshWatches()
    {
        watching.Items.Clear(); watching.IsEnabled = markets.Count > 3;
        for (int i = 3; i < markets.Count; i++)
        {
            string key = markets[i];
            var parts = key.Split(' '); string a = parts[2];
            var sub = new MenuItem { Header = parts[1] + " " + parts[0].ToLowerInvariant() + " " + a.Substring(0,5) + "…" + a.Substring(a.Length-4) };
            Option(sub, "Check now", delegate { Lookup(key, false); });
            Option(sub, "Remove", delegate { serial++; markets.Remove(key); SaveWatches(); Say("Removed from watchlist", 3); });
            watching.Items.Add(sub);
        }
    }

    void AskAddress(string kind, string chain)
    {
        string service = kind == "Token" ? "DEX Screener" : chain == "BTC" ? "Blockstream" : chain == "ETH" ? "PublicNode" : "Solana RPC";
        var panel = new StackPanel { Margin = new Thickness(16) };
        var dialog = new Window { Title = chain + " " + kind, Owner = this, Topmost = true,
            WindowStartupLocation = WindowStartupLocation.CenterScreen, Width = 450, SizeToContent = SizeToContent.Height, Content = panel };
        panel.Children.Add(new TextBlock { TextWrapping = TextWrapping.Wrap,
            Text = "Public address only. Never enter a private key or seed phrase.\nSaved locally and sent to " + service + " for lookups. Results can appear on your desktop." });
        var input = new TextBox { Margin = new Thickness(0,12,0,12) };
        panel.Children.Add(input);
        var button = new Button { Content = "Check and track", IsDefault = true, Padding = new Thickness(8) };
        button.Click += delegate { dialog.DialogResult = true; };
        panel.Children.Add(button);
        dialog.Loaded += delegate { input.Focus(); };
        if (dialog.ShowDialog() != true) return;
        string address = input.Text.Trim();
        if (chain == "ETH" || (chain == "BTC" && address.StartsWith("BC1") && address == address.ToUpperInvariant()))
            address = address.ToLowerInvariant();
        if (!Valid(chain, address)) { Say("Check address and network", 5); return; }
        Lookup(kind + " " + chain + " " + address, false);
    }

    void Lookup(string key, bool automatic)
    {
        int id = ++serial;
        if (!automatic) Say("Checking…", 10);
        ThreadPool.QueueUserWorkItem(delegate {
            string result = null;
            try { result = Quote(key); }
            catch (Exception) { /* Fail closed on network errors or unexpected provider data. */ }
            Dispatcher.BeginInvoke(new Action(delegate {
                if (id != serial || (automatic && (result == null || asleep || dragging || bubble.Visibility == Visibility.Visible))) return;
                if (result != null && !markets.Contains(key))
                { markets.Add(key); SaveWatches(); marketIndex = markets.Count - 1; }
                Say(result ?? "No data. Check network or address.", 7);
            }));
        });
    }
}
