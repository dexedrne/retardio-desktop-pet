using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

partial class Pet
{
    readonly Dictionary<string, string[]> defaults = new Dictionary<string, string[]> {
        {"Idle", Idle}, {"Click", Pokes}, {"Landing", Drops},
        {"Startup", new[] {Pokes[0]}}, {"Wake", new[] {"oh, you're back!"}}
    };
    readonly Dictionary<string, string[]> phrases = new Dictionary<string, string[]>();
    readonly Dictionary<string, bool> enabled = new Dictionary<string, bool>();
    readonly string[] effects = {"Hearts", "Auto dances", "Auto naps", "Dance to music"};

    void LoadPreferences(bool live)
    {
        foreach (string key in defaults.Keys.Concat(effects))
        {
            int fallback = key == "Dance to music" && !enabled["Auto dances"] ? 0 : 1;
            enabled[key] = !live || !Equals(Registry.GetValue(SettingsKey, "Enable " + key, fallback), 0);
            if (defaults.ContainsKey(key))
                phrases[key] = (live ? Registry.GetValue(SettingsKey, "Lines " + key, null) as string[] : null) ?? defaults[key];
        }
        Playback.Enabled = live && enabled["Dance to music"];
    }

    void Speak(string key, double seconds)
    {
        if (!enabled[key] || phrases[key].Length == 0) return;
        string line = Pick(phrases[key]);
        Say(line, Math.Max(seconds, 1.5 + line.Length * .06));
    }

    void EditPreferences()
    {
        var panel = new StackPanel { Margin = new Thickness(14) };
        var dialog = new Window { Title = Title + " preferences", Owner = this, Content = panel,
            WindowStartupLocation = WindowStartupLocation.CenterScreen, Width = 440,
            SizeToContent = SizeToContent.Height, ResizeMode = ResizeMode.NoResize };
        panel.Children.Add(new TextBlock { Text = "One phrase per line. Blank lists stay silent. Up to 60 characters per line." , TextWrapping = TextWrapping.Wrap });
        var tabs = new TabControl { Margin = new Thickness(0,10,0,10) };
        panel.Children.Add(tabs);
        var checks = new Dictionary<string, CheckBox>();
        var editors = new Dictionary<string, TextBox>();
        var row = new WrapPanel();
        panel.Children.Add(row);
        foreach (string key in defaults.Keys.Concat(effects))
        {
            var check = checks[key] = new CheckBox { Content = key, IsChecked = enabled[key], Margin = new Thickness(6) };
            if (!defaults.ContainsKey(key)) { row.Children.Add(check); continue; }
            var page = new StackPanel();
            check.Content = "Enable " + key.ToLowerInvariant() + " phrases";
            page.Children.Add(check);
            var box = editors[key] = new TextBox { Text = string.Join(Environment.NewLine, phrases[key]),
                AcceptsReturn = true, Height = 180, VerticalScrollBarVisibility = ScrollBarVisibility.Auto,
                HorizontalScrollBarVisibility = ScrollBarVisibility.Auto };
            page.Children.Add(box);
            tabs.Items.Add(new TabItem { Header = key, Content = page });
        }
        var buttons = new WrapPanel { HorizontalAlignment = HorizontalAlignment.Right };
        panel.Children.Add(buttons);
        var reset = new Button { Content = "Restore defaults" };
        var cancel = new Button { Content = "Cancel", IsCancel = true };
        var save = new Button { Content = "Save" };
        foreach (var b in new[] {reset, cancel, save})
        {
            b.Margin = new Thickness(4); b.Padding = new Thickness(10,4,10,4); buttons.Children.Add(b);
        }
        reset.Click += delegate {
            foreach (var item in editors) item.Value.Text = string.Join(Environment.NewLine, defaults[item.Key]);
            foreach (var check in checks.Values) check.IsChecked = true;
        };
        save.Click += delegate {
            var lines = editors.ToDictionary(pair => pair.Key, pair => pair.Value.Text.Split('\n')
                .Select(s => s.Trim()).Where(s => s.Length > 0).ToArray());
            foreach (var pair in lines)
                if (pair.Value.Any(s => s.Length > 60 || s.Contains('\0')))
                { MessageBox.Show(dialog, "Check " + pair.Key + " phrases. Use up to 60 characters per line."); return; }
            foreach (var pair in lines)
                Registry.SetValue(SettingsKey, "Lines " + pair.Key, pair.Value, RegistryValueKind.MultiString);
            foreach (var pair in checks)
                Registry.SetValue(SettingsKey, "Enable " + pair.Key, pair.Value.IsChecked == true ? 1 : 0);
            LoadPreferences(true);
            if (!enabled["Auto naps"] && !manualSleep) asleep = false;
            dialog.DialogResult = true;
        };
        dialog.ShowDialog();
    }
}
