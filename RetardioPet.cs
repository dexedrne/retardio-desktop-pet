using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;

[assembly: AssemblyTitle("Retardio Desktop Pet")]
[assembly: AssemblyVersion(Pet.Version)]

partial class Pet : Window
{
    [StructLayout(LayoutKind.Sequential)] struct LII { public uint cb; public uint t; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LII i);
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int i);
    [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr h, int i, int v);

    public const string Version = "1.6.0";  // keep the same as VERSION in retardio_pet.py
    const string Latest = "https://github.com/dexedrne/retardio-desktop-pet/releases/latest";
    const double Aspect = 1, Side = 50, Top_ = 74;
    [DllImport("model.dll", CallingConvention = CallingConvention.Cdecl)]
    static extern int bindRig(IntPtr data, int bytes, int isYellow);
    [DllImport("model.dll", CallingConvention = CallingConvention.Cdecl)]
    static extern void kickRig(float dx, float dy);
    [DllImport("model.dll", CallingConvention = CallingConvention.Cdecl)]
    static extern void drawRig([Out] byte[] pixels, int clip, float dt, float turn, int blink);
    readonly WriteableBitmap frame = new WriteableBitmap(448, 448, 96, 96, PixelFormats.Bgra32, null);
    readonly byte[] pixels = new byte[448 * 448 * 4];
    IntPtr model;
    static readonly string[] Characters = Lines("characters.txt");
    static string Key(string row) { return row.Substring(0, row.IndexOf(' ')); }
    int action;
    double actionUntil, drawAt;
    bool running;
    readonly Random rnd = new Random();
    readonly Canvas root = new Canvas();
    readonly Image pic = new Image();
    readonly ScaleTransform squash = new ScaleTransform(1, 1);
    readonly RotateTransform lean = new RotateTransform();
    readonly Border bubble = new Border();
    readonly TextBlock text = new TextBlock();
    class Bit { public TextBlock el; public double x, y, vx, vy, life; }
    readonly List<Bit> bits = new List<Bit>();

    double petH, x, y, vx, vy, t, last = -1;
    double blinkAt = 2, blinkT = -1, happyUntil, bubbleUntil, thinkAt = 5, land = 9, zAt, targetX;
    bool walking, dragging, moved, wander = true, asleep, manualSleep;
    readonly Stopwatch dragClock = Stopwatch.StartNew();
    bool spokeOnImpact;
    Point grab; double lastMove, lastDx, lastDy, faceTo = 1;
    static readonly string[] Pokes = { "gm cousin", "fist bump", "nice!", "love u cousin", "we ride" };
    static readonly string[] Idle = Lines("quotes.txt");
    static readonly string[] Drops = { "wheee", "oof", "do that again", "i'm ok!" };

    static string[] Lines(string name)
    {
        using (var r = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream(name)))
            return r.ReadToEnd().Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
    }

    // --- updates: ask GitHub for the newest version number, and say so if it isn't this one
    volatile string update; bool told;
    static string Newest()  // like "1.3.0", or null if it can't be known right now
    {
        try
        {
            ServicePointManager.SecurityProtocol |= (SecurityProtocolType)3072;  // TLS 1.2
            var q = (HttpWebRequest)WebRequest.Create(Latest); q.Method = "HEAD"; q.AllowAutoRedirect = false; q.Timeout = 15000; q.UserAgent = "RetardioPet";
            using (var r = q.GetResponse()) { string to = r.Headers["Location"] ?? ""; int i = to.LastIndexOf("/tag/v"); return i < 0 ? null : to.Substring(i + 6); }
        }
        catch (Exception) { return null; }
    }
    static bool Newer(string a, string b) { Version x, y; return System.Version.TryParse(a, out x) && System.Version.TryParse(b, out y) && x > y; }
    void Watch()
    {
        Thread.Sleep(8000);
        for (;;)
        {
            string v = Newest(); if (Newer(v, Version)) { told = false; update = v; }
            Thread.Sleep(v == null ? 3600000 : 86400000);
        }
    }

    Pet(double h)
    {
        petH = h;
        LoadModel(Key(Characters[0]));
        Closed += delegate { Marshal.FreeHGlobal(model); };
        Title = "Retardio"; WindowStyle = WindowStyle.None; AllowsTransparency = true; Background = Brushes.Transparent;
        Topmost = true; ShowInTaskbar = false; ShowActivated = false; ResizeMode = ResizeMode.NoResize;
        RenderOptions.SetBitmapScalingMode(pic, BitmapScalingMode.HighQuality);
        var g = new TransformGroup(); g.Children.Add(squash); g.Children.Add(lean);
        pic.RenderTransform = g; pic.RenderTransformOrigin = new Point(.56, 1); pic.Stretch = Stretch.Fill;
        text.FontFamily = new FontFamily("Segoe UI"); text.FontSize = 14; text.TextWrapping = TextWrapping.Wrap; text.TextAlignment = TextAlignment.Center; text.Foreground = new SolidColorBrush(Color.FromRgb(35, 38, 42));
        bubble.Child = text; bubble.Background = Brushes.White; bubble.BorderBrush = text.Foreground; bubble.BorderThickness = new Thickness(1.5);
        bubble.CornerRadius = new CornerRadius(12); bubble.Padding = new Thickness(11, 5, 11, 6); bubble.Visibility = Visibility.Hidden; bubble.IsHitTestVisible = false;
        root.Children.Add(pic); root.Children.Add(bubble); Content = root;
        pic.Source = frame; Resize(h);
        Loaded += delegate { Microsoft.Win32.SystemEvents.DisplaySettingsChanged += Refit; };
        Closed += delegate { Microsoft.Win32.SystemEvents.DisplaySettingsChanged -= Refit; };
        pic.Cursor = Cursors.Hand;
        pic.MouseLeftButtonDown += Down; pic.MouseMove += Drag; pic.MouseLeftButtonUp += Up;
        pic.LostMouseCapture += delegate { dragging = false; };
        pic.ContextMenu = Menu();
        SourceInitialized += delegate   // keep him out of alt-tab
        { var hw = new WindowInteropHelper(this).Handle; SetWindowLong(hw, -20, GetWindowLong(hw, -20) | 0x80 | 0x08000000); /* Tool window, never activate on click */ };
    }

    Rect Area = SystemParameters.WorkArea;
    readonly List<Rect> displays = new List<Rect>();
    Matrix fromPixels;

    void ReadDisplays()
    {
        fromPixels = PresentationSource.FromVisual(this).CompositionTarget.TransformFromDevice;
        displays.Clear();
        foreach (var screen in System.Windows.Forms.Screen.AllScreens)
        {
            var r = screen.WorkingArea;
            displays.Add(new Rect(fromPixels.Transform(new Point(r.Left, r.Top)),
                                  fromPixels.Transform(new Point(r.Right, r.Bottom))));
        }
    }

    Point Pointer()
    {
        var p = System.Windows.Forms.Cursor.Position;
        return fromPixels.Transform(new Point(p.X, p.Y));
    }

    Rect DisplayAt(Point p)
    {
        // Include the taskbar and gaps by choosing the nearest usable rectangle.
        Rect result = Area;
        double best = double.MaxValue;
        foreach (Rect r in displays)
        {
            double dx = Math.Max(0, Math.Max(r.Left - p.X, p.X - r.Right));
            double dy = Math.Max(0, Math.Max(r.Top - p.Y, p.Y - r.Bottom));
            if (dx * dx + dy * dy < best) { result = r; best = dx * dx + dy * dy; }
        }
        return result;
    }

    void Refit(object sender, EventArgs e)
    {
        Dispatcher.BeginInvoke(new Action(delegate {
            if (!IsLoaded || dragging) return;
            ReadDisplays();
            Area = DisplayAt(new Point(x + Width / 2, y + Height / 2));
            walking = false; vx = vy = 0; y = Floor; Place();
        }));
    }
    double PetW { get { return petH * Aspect; } }
    double Floor { get { return Area.Bottom - Height; } }
    double MinX { get { return Area.Left - Side; } }
    double MaxX { get { return Area.Right - Width + Side; } }

    void Resize(double h)
    {
        double mid = x + Width / 2; petH = h; bool first = double.IsNaN(Width);
        Width = PetW + Side * 2; Height = petH + Top_; pic.Width = PetW; pic.Height = petH;
        Canvas.SetLeft(pic, Side); Canvas.SetTop(pic, Top_);
        x = first ? Area.Left + 60 : mid - Width / 2; y = Floor; vx = vy = 0; walking = false; Place();
    }
    void Place(bool crossing = false)
    {
        if (!dragging && !crossing) x = Math.Max(MinX, Math.Min(MaxX, x));
        Left = x; Top = y;
    }
    void LoadModel(string color)
    {
        using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(color + ".rig"))
        using (var reader = new BinaryReader(s))
        {
            int length = checked((int)s.Length);
            var data = reader.ReadBytes(length);
            if (data.Length != length) throw new EndOfStreamException(color);
            IntPtr next = Marshal.AllocHGlobal(length);
            Marshal.Copy(data, 0, next, length);
            if (bindRig(next, length, 0) != 1)
            {
                Marshal.FreeHGlobal(next);
                throw new InvalidDataException("Invalid Retardio model " + color + " (" + length + ")");
            }
            Marshal.FreeHGlobal(model);
            model = next;
        }
        drawAt = t - .05;
        DrawModel(0);
    }

    static readonly string[] Moves = { "Wave", "Classic Dance", "Cheer", "Hoedown", "Robot", "Disco Point", "Barn Spin", "Hype Shuffle", "Side Swing", "Dab Freeze", "Arm Roll", "Moon Glide", "Victory Hop" };
    static readonly int[] MoveClips = { 2, 3, 4, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18 };
    readonly List<int> playlist = new List<int>();
    int musicClip;
    double nextDance;

    void DanceToMusic()
    {
        walking = false;
        if (t < actionUntil || dragging || asleep || y < Floor - .5 || land < 1.6)
        {
            nextDance = 0;
            return;
        }
        if (t < nextDance) return;
        if (playlist.Count == 0)
        {
            for (int i = 3; i < MoveClips.Length; i++) playlist.Add(MoveClips[i]);
            // Keep the last move out of the next opening draw.
            if (playlist.Remove(musicClip)) playlist.Add(musicClip);
        }
        int count = playlist.Count - (playlist[playlist.Count - 1] == musicClip ? 1 : 0);
        int pick = rnd.Next(count);
        musicClip = playlist[pick];
        playlist.RemoveAt(pick);
        nextDance = t + 8;
    }

    void Perform(int clip)
    {
        walking = manualSleep = asleep = false; land = 9;
        action = clip;
        actionUntil = t + (clip == 2 ? 5.3 : clip == 3 ? 7.95 : clip == 4 ? 9.3 : 8);
        thinkAt = Math.Max(thinkAt, actionUntil + 1);
    }

    bool Music { get { return Playback.Enabled && Playback.Playing; } }
    int IdleClip { get { return t < actionUntil ? action : Music ? musicClip : 0; } }

    void DrawModel(int blink)
    {
        if (t - drawAt < (asleep ? .10 : .015)) return;
        double turn = IsVisible ? Math.Max(-.29, Math.Min(.29, (Mouse.GetPosition(pic).X - PetW / 2) / 950)) : 0;
        int clip;
        if (asleep) { clip = 0; turn = .13; blink = 3; }
        else if (dragging && moved) clip = 5;
        else if (y < Floor - .5) clip = 6;
        else if (land < 1.6) clip = 7;
        else if (walking) { clip = running ? 8 : 1; turn = .68 * faceTo; }
        else clip = IdleClip;
        drawRig(pixels, clip, (float)(t - drawAt), (float)turn, asleep ? 4 : 0);
        frame.WritePixels(new Int32Rect(0, 0, 448, 448), pixels, 448 * 4, 0);
        drawAt = t;
    }

    string Pick(string[] a) { return a[rnd.Next(a.Length)]; }

    void Say(string s, double secs)
    {
        text.Text = s; text.MaxWidth = Width - Side - 32; bubble.InvalidateMeasure(); bubble.Measure(new Size(400, 400)); bubble.Visibility = Visibility.Visible; bubbleUntil = t + secs;
        Canvas.SetTop(bubble, Math.Max(0, Top_ - bubble.DesiredSize.Height - 22)); PlaceBubble();
    }
    void Chat() { Speak("Idle", 2.5); }
    void PlaceBubble()  // centred over him, but never off the edge of the screen
    {
        double w = bubble.DesiredSize.Width, lo = Math.Max(0, Area.Left - x), hi = Math.Min(Width, Area.Right - x) - w;
        Canvas.SetLeft(bubble, Math.Max(lo, Math.Min(hi, (Width - w) / 2)));
    }
    void Emit(string s, Color c, double size, double px, double py, double dx, double dy)
    {
        var b = new Bit { x = px, y = py, vx = dx, vy = dy, life = s == "\u2605" ? .65 : 1.5 };
        b.el = new TextBlock { Text = s, FontSize = size, FontWeight = FontWeights.Bold, Foreground = new SolidColorBrush(c), IsHitTestVisible = false, FontFamily = new FontFamily("Segoe UI Symbol") };
        root.Children.Add(b.el); bits.Add(b); Canvas.SetLeft(b.el, px); Canvas.SetTop(b.el, py);
    }
    void Poke()
    {
        Perform(2); happyUntil = t + 1.8; Speak("Click", 2.2);
        if (!enabled["Hearts"]) return;
        for (int i = 0; i < 6; i++) Emit("\u2665", Color.FromRgb(214, 30, 62), 13 + rnd.Next(10), Side + PetW * rnd.NextDouble(), Top_ + petH * .3 * rnd.NextDouble(), rnd.Next(-25, 26), -35 - rnd.Next(30));
    }

    void Down(object s, MouseButtonEventArgs e)
    {
        ReadDisplays();
        Point p = Pointer();
        grab = new Point(p.X - x, p.Y - y);
        actionUntil = 0; moved = walking = false; lastDx = lastDy = 0;
        lastMove = dragClock.Elapsed.TotalSeconds;
        dragging = pic.CaptureMouse();
        if (dragging) { kickRig(0, 0); vx = vy = 0; }
    }

    void Drag(object s, MouseEventArgs e)
    {
        if (dragging) MoveDrag(Pointer());
    }

    void MoveDrag(Point p)
    {
        double dx = p.X - grab.X - x, dy = p.Y - grab.Y - y;
        if (Math.Abs(dx) + Math.Abs(dy) < (moved ? .01 : 5)) return;
        Area = DisplayAt(p);
        moved = true; asleep = manualSleep = false; x += dx; y += dy;
        double now = dragClock.Elapsed.TotalSeconds;
        double dt = Math.Max(.0001, now - lastMove), keep = Math.Exp(-dt / .035);
        double prevX = lastDx, prevY = lastDy;
        lastDx = lastDx * keep + dx * (1 - keep) / Math.Min(.035, dt);
        lastDy = lastDy * keep + dy * (1 - keep) / Math.Min(.035, dt);
        if (Math.Abs(lastDx-prevX) + Math.Abs(lastDy-prevY) > 120)
            kickRig((float)((lastDx-prevX)*.00055), (float)((lastDy-prevY)*.00055));
        lastMove = now;
        Place();
    }

    void Up(object s, MouseButtonEventArgs e)
    {
        if (!dragging) return;
        MoveDrag(Pointer());
        dragging = false; pic.ReleaseMouseCapture();
        if (!moved) { Poke(); return; }
        y = Math.Max(Area.Top - Top_, Math.Min(Floor, y));
        Place();
        Launch(dragClock.Elapsed.TotalSeconds - lastMove);
    }

    void Launch(double pause)
    {
        spokeOnImpact = false;
        double speed = Math.Sqrt(lastDx * lastDx + lastDy * lastDy);
        vx = vy = 0;
        if (pause > .075 || speed < 850) return;
        double gain = Math.Min(1.55, 4400 / speed);
        vx = lastDx * gain;
        vy = Math.Max(-2850, Math.Min(3100, lastDy * gain));
        // Give a sideways flick enough lift to clear the floor.
        if (Math.Abs(vy) < Math.Abs(vx) * .25) vy = -Math.Max(650, Math.Abs(vx) * .32);
        kickRig((float)(vx * .001), (float)(vy * .001));
    }

    void Impact(double dx, double dy)
    {
        kickRig((float)(dx * .001), (float)(dy * .001));
        if (Math.Abs(dx) + Math.Abs(dy) > 2600)
        {
            for (int i = -2; i <= 2; i++)
                Emit("\u2605", Color.FromRgb(255, 185, 22), 16 + rnd.Next(8),
                    Width / 2 + i * PetW * .19, Top_ + petH * .23, i * 44, -155 + 25 * Math.Abs(i));
        }
        if (!spokeOnImpact && Math.Abs(dx) + Math.Abs(dy) > 1600)
        {
            spokeOnImpact = true;
            Speak("Landing", 1.8);
        }
    }

    ContextMenu Menu()
    {
        var m = new ContextMenu();
        var w = new MenuItem { Header = "Wander around", IsCheckable = true, IsChecked = true }; w.Click += delegate { wander = w.IsChecked; walking = false; };
        var z = new MenuItem { Header = "Take a nap" }; z.Click += delegate { manualSleep = !manualSleep; asleep = manualSleep; walking = false; };
        var top = new MenuItem { Header = "Always on top", IsCheckable = true, IsChecked = true }; top.Click += delegate { Topmost = top.IsChecked; };
        var size = new MenuItem { Header = "Size" };
        foreach (var kv in new[] { new KeyValuePair<string, double>("Small", 150), new KeyValuePair<string, double>("Medium", 230), new KeyValuePair<string, double>("Large", 340) })
        { double h = kv.Value; var i = new MenuItem { Header = kv.Key }; i.Click += delegate { Resize(h); }; size.Items.Add(i); }
        var q = new MenuItem { Header = "Bye (quit)" }; q.Click += delegate { Application.Current.Shutdown(); };
        var up = new MenuItem { FontWeight = FontWeights.Bold }; up.Click += delegate { try { Process.Start(Latest); } catch (Exception) { Say("i couldn't open your browser", 4); } };
        m.Opened += delegate { up.Visibility = update == null ? Visibility.Collapsed : Visibility.Visible; up.Header = "Get the update (" + update + ")"; };
        m.Items.Add(up);
        m.Opened += delegate { z.Header = asleep ? "Wake up" : "Take a nap"; };
        var bro = new MenuItem { Header = "Retardio" };
        foreach (string row in Characters)
        {
            string key = Key(row);
            var choice = new MenuItem { Header = row.Substring(key.Length + 1), IsChecked = row == Characters[0] };
            choice.Click += delegate {
                LoadModel(key);
                foreach (MenuItem item in bro.Items) item.IsChecked = item == choice;
            };
            bro.Items.Add(choice);
        }
        m.Items.Add(bro);
        var actions = new MenuItem { Header = "Animations" };
        foreach (var label in Moves)
        {
            int clip = MoveClips[actions.Items.Count];
            var item = new MenuItem { Header = label };
            item.Click += delegate { Perform(clip); };
            actions.Items.Add(item);
        }
        m.Items.Add(actions);
        m.Items.Add(CryptoMenu());
        var prefs = new MenuItem { Header = "Phrases & behavior..." };
        prefs.Click += delegate { EditPreferences(); };
        m.Items.Add(prefs);
        m.Items.Add(size); m.Items.Add(w); m.Items.Add(z); m.Items.Add(top); m.Items.Add(new Separator()); m.Items.Add(q);
        return m;
    }

    void Step(double dt)
    {
        t += dt;
        bool air = !dragging && y < Floor - .5;
        if (air || (!dragging && vy != 0))
        {
            vy += 2600 * dt; x += vx * dt; y += vy * dt;
            bool crossing = false;
            if (x < MinX || x > MaxX)
            {
                double edge = x < MinX ? Area.Left - 1 : Area.Right + 1;
                double mid = y + Top_ + petH / 2;
                foreach (Rect other in displays)
                {
                    if (!other.Contains(edge, mid)) continue;
                    crossing = true;
                    if (other.Contains(x + Width / 2, mid)) Area = other;
                    break;
                }
                if (!crossing && (x < MinX ? vx < 0 : vx > 0)) { Impact(-1.82 * vx, 0); vx *= -.82; }
            }
            double ceiling = Area.Top - Top_;
            if (y < ceiling)
            {
                y = ceiling;
                if (vy < 0) { Impact(0, -1.72 * vy); vy *= -.72; }
            }
            if (y >= Floor)
            {
                y = Floor;
                if (vy > 350) { land = 0; Impact(0, -1.55 * vy); }
                vy = vy > 600 ? -vy * .56 : 0;
                vx = vy == 0 ? 0 : vx * .78;
            }
            Place(crossing && y < Floor);
        }
        else if (!dragging && y > Floor) { y = Floor; Place(); }

        if (update != null && !told && !asleep && !dragging && bubble.Visibility != Visibility.Visible)
        { told = true; Say("a new version of me is out! right-click me", 12); thinkAt = t + 14; walking = false; }
        if (Music) DanceToMusic();
        else nextDance = 0;
        if (!Music && !asleep && !dragging && !air && t > thinkAt)
        {
            thinkAt = t + 5 + rnd.NextDouble() * 9; double r = rnd.NextDouble();
            if (wander && r < .55) { targetX = Math.Max(MinX + Side, Math.Min(MaxX - Side, x + (rnd.NextDouble() - .5) * 900)); running = Math.Abs(targetX - x) > 300; walking = Math.Abs(targetX - x) > 40; }
            else if (wander && enabled["Auto dances"] && r > .83) Perform(MoveClips[rnd.Next(1, MoveClips.Length)]);
            else if (r < .72) Chat();
        }
        double hop = 0, tilt = Math.Sin(t * 1.1) * 1.3, sq = Math.Sin(t * 2.4) * .009;
        if (walking && !air && !dragging)
        {
            double d = targetX - x; faceTo = d > 0 ? 1 : -1; x += Math.Sign(d) * Math.Min(Math.Abs(d), (running ? 240 : 105) * dt); Place();
            if (Math.Abs(d) < 1) { walking = false; thinkAt = t + 3 + rnd.NextDouble() * 5; }
        }
        if (dragging && moved) { tilt = Math.Max(-16, Math.Min(16, lastDx * .025)) + Math.Sin(t * 9) * 2; sq = .03; }
        if (land < 1.6) { land += dt; sq -= .16 * Math.Exp(-land * 7) * Math.Cos(land * 22); }
        if (asleep) { tilt = 5 + Math.Sin(t * .9); sq = Math.Sin(t * 1.4) * .016; }
        squash.ScaleY = 1 + sq; squash.ScaleX = 1 - sq * .7;
        lean.Angle += (tilt - lean.Angle) * Math.Min(1, dt * 14);
        Canvas.SetTop(pic, Top_ - hop + (dragging || air ? 0 : Math.Sin(Math.Abs(lean.Angle) * Math.PI / 180) * PetW * .4)); // sink a little so a lean never lifts a corner

        if (blinkT < 0 && t > blinkAt) blinkT = 0;
        string f = "open";
        if (blinkT >= 0) { blinkT += dt; f = blinkT < .05 ? "half" : blinkT < .13 ? "closed" : "half"; if (blinkT > .19) { blinkT = -1; blinkAt = t + (rnd.NextDouble() < .2 ? .15 : 2 + rnd.NextDouble() * 4); f = "open"; } }
        if (dragging && moved) f = "open";
        if (t < happyUntil) f = "happy";
        if (asleep) { f = "closed"; if (t > zAt) { zAt = t + 1.3; Emit("z", Color.FromRgb(120, 150, 215), 15 + rnd.Next(9), Side + PetW * .72, Top_ + petH * .05, 12, -30); } }
        DrawModel(f == "closed" ? 2 : f == "half" ? 1 : 0);
        if (bubble.Visibility == Visibility.Visible) { if (t > bubbleUntil) bubble.Visibility = Visibility.Hidden; else PlaceBubble(); }
        for (int i = bits.Count - 1; i >= 0; i--)
        {
            var b = bits[i]; b.life -= dt; b.x += b.vx * dt; b.y += b.vy * dt; Canvas.SetLeft(b.el, b.x); Canvas.SetTop(b.el, b.y); b.el.Opacity = Math.Max(0, Math.Min(1, b.life));
            if (b.life <= 0) { root.Children.Remove(b.el); bits.RemoveAt(i); }
        }
    }
    void Tick(object s, EventArgs e)
    {
        double now = ((RenderingEventArgs)e).RenderingTime.TotalSeconds; if (last < 0) last = now;
        double dt = now - last; if (dt < .015) return; last = now;
        if (!manualSleep && enabled["Auto naps"])
        {
            var l = new LII { cb = 8 }; GetLastInputInfo(ref l); bool idle = !Music && unchecked((uint)Environment.TickCount - l.t) > 180000;
            if (idle && !asleep) { asleep = true; walking = false; } else if (!idle && asleep) { asleep = false; Speak("Wake", 2.5); }
        }
        Step(Math.Min(dt, .05));
    }

    // --shots <dir>: render key poses to PNG for checking, then exit
    void Shot(string file)
    {
        root.Measure(new Size(Width, Height)); root.Arrange(new Rect(0, 0, Width, Height)); root.UpdateLayout();
        var r = new RenderTargetBitmap((int)Width, (int)Height, 96, 96, PixelFormats.Pbgra32); r.Render(root);
        var p = new PngBitmapEncoder(); p.Frames.Add(BitmapFrame.Create(r)); using (var o = File.Create(file)) p.Save(o);
    }
    void Run(double secs) { for (double k = 0; k < secs; k += 1 / 60.0) Step(1 / 60.0); }
    void Shots(string d)
    {
        LoadPreferences(false);
        phrases["Click"] = new[] {"test phrase"};
        enabled["Hearts"] = false;
        Poke();
        if (text.Text != "test phrase" || bits.Count != 0) throw new Exception("Custom click failed");
        enabled["Click"] = false;
        text.Text = "";
        Poke();
        if (text.Text != "") throw new Exception("Muted click failed");
        LoadPreferences(false);
        Run(4);
        var log = new List<string>(); thinkAt = 1e9; wander = false;
        Playback.Enabled = Playback.Playing = true;
        actionUntil = 0; walking = true; Run(.1);
        var seen = new HashSet<int>();
        for (int i = 0; i < Moves.Length - 3; i++)
        {
            if (IdleClip < 9 || IdleClip > MoveClips[MoveClips.Length - 1] || walking || !seen.Add(IdleClip)) throw new Exception("Dance rotation failed");
            int previous = IdleClip;
            nextDance = t; Run(.05);
            if (IdleClip == previous) throw new Exception("Repeated dance");
        }
        Perform(2);
        if (IdleClip != 2) throw new Exception("Wave must override music");
        actionUntil = 0;
        Playback.Enabled = false;
        if (IdleClip != 0) throw new Exception("Music toggle failed");
        Playback.Playing = false;
        log.Add("music dance, wave and toggle: True");
        Rect primary = Area; double startX = x;
        displays.Add(primary);
        var left = new Rect(primary.Left - 1200, primary.Top - 720, 1200, 1920);
        displays.Add(left);
        dragging = true; grab = new Point(150, 125);
        MoveDrag(new Point(left.Left + 350, left.Top + 350));
        if (Area != left || x != left.Left + 200 || y != left.Top + 225) throw new Exception("Drag to left display failed");
        dragging = false; vx = vy = 0; Run(4);
        if (y != left.Bottom - Height) throw new Exception("Wrong landing display");
        x = MaxX; y = primary.Top; vx = 1000; Run(.25);
        if (Area != primary) throw new Exception("Throw across seam failed");
        displays.Clear(); x = MaxX - 5; y = Floor;
        lastDx = 3000; lastDy = 0; Launch(0); Step(.016);
        if (vx >= 0 || vy >= 0 || bits.Count < 5) throw new Exception("Floor flick or wall rebound failed");
        Run(.12); Shot(d + "\\tumble.png");
        y = Area.Top - Top_ + 1; vy = -2200; Step(.016);
        if (vy <= 0 || y < Area.Top - Top_) throw new Exception("Ceiling bounce failed");
        Run(5);
        if (y != Floor || vx != 0 || vy != 0) throw new Exception("Throw did not settle");
        Launch(.2);
        if (vx != 0 || vy != 0) throw new Exception("Paused drag launched");
        log.Add("floor flick, wall, ceiling and recovery: True");
        x = startX; Resize(230);
        log.Add("multi-monitor drag, landing and throw: True");
        foreach (int move in seen)
        {
            Perform(move); Run(.28); Shot(d + "\\dance-" + move + ".png");
        }
        actionUntil = 0;
        log.Add(seen.Count + " distinct music dances: True");
        Run(1); Shot(d + "\\1_idle.png");
        foreach (string row in Characters)
        {
            LoadModel(Key(row)); Perform(3); Run(.95); Shot(d + "\\" + Key(row) + ".png");
        }
        LoadModel(Key(Characters[0])); Poke(); Run(.85); Shot(d + "\\2_poke.png"); Run(3);
        log.Add("bubble hidden after poke: " + (bubble.Visibility == Visibility.Hidden) + ", hearts left: " + bits.Count);
        targetX = x + 200; walking = true; double x0 = x; Run(1.2); Shot(d + "\\3_walk_right.png"); Run(4);
        log.Add("walked: " + Math.Round(x - x0) + " (want 200), stopped: " + !walking); thinkAt = 1e9;
        y = Floor - 500; vx = -300; Run(3); log.Add("after drop, off floor by: " + Math.Round(y - Floor, 2) + ", vy=" + vy);
        y = Floor - 300; vx = -9000; Run(4); log.Add("hard throw stays on screen: " + (x >= MinX && x <= MaxX));
        asleep = manualSleep = true; Run(3); Shot(d + "\\4_sleep.png"); asleep = manualSleep = false;
        foreach (double h in new double[] { 150, 340 }) { Resize(h); Run(.5); log.Add("size " + h + " on floor: " + (Math.Abs(Top + Height - Area.Bottom) < 1)); }
        foreach (double h in new double[] { 150, 230, 340 })  // every line fits, in the middle and at both edges of the screen
        {
            Resize(h); int bad = 0;
            foreach (string q in Idle) foreach (double at in new[] { MinX, Area.Left + 400, MaxX })
            {
                x = at; Place(); Say(q, 1); double l = x + Canvas.GetLeft(bubble), top = Canvas.GetTop(bubble);
                if (l < Area.Left - 1 || l + bubble.DesiredSize.Width > Area.Right + 1 || top + bubble.DesiredSize.Height > Top_ + 1) { bad++; log.Add("  too big: " + q); }
            }
            log.Add("size " + h + ": " + Idle.Length + " lines, too big: " + bad);
            x = Area.Left + 400; Place(); Say("need money for porsche", 1); Shot(d + "\\5_line_" + h + ".png");
        }
        Resize(230); Run(3); thinkAt = 1e9;
        log.Add("version compare: " + (Newer("1.10.0", "1.9.9") && !Newer("1.3.0", "1.3.0") && !Newer("1.2.0", "1.3.0") && !Newer(null, "1.3.0") && !Newer("junk", "1.3.0")));
        log.Add("newest on GitHub: " + Newest() + ", this is " + Version);
        asleep = true; update = "9.9.9"; Run(1); log.Add("update message waits while asleep: " + !told);
        asleep = false; Run(1); Shot(d + "\\6_update.png"); log.Add("update message shown: " + (told && bubble.Visibility == Visibility.Visible));
        pic.ContextMenu.RaiseEvent(new RoutedEventArgs(ContextMenu.OpenedEvent)); var item = (MenuItem)pic.ContextMenu.Items[0];
        log.Add("menu: " + item.Header + ", " + item.Visibility);
        File.WriteAllLines(d + "\\log.txt", log.ToArray());
    }

    [STAThread]
    static void Main(string[] a)
    {
        if (a.Length == 2 && a[0] == "--shots") { new Application(); new Pet(230).Shots(a[1]); return; }
        bool mine; using (var one = new Mutex(true, "RetardioDesktopPet", out mine))
        {
            if (!mine) return;
            var app = new Application(); var p = new Pet(230); p.LoadPreferences(true);
            CompositionTarget.Rendering += p.Tick; p.Loaded += delegate { p.Speak("Startup", 3); new Thread(Playback.Watch) { IsBackground = true }.Start(); new Thread(p.Watch) { IsBackground = true }.Start(); };
            app.Run(p);
        }
    }
}
