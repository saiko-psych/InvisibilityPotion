using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using System.Text.RegularExpressions;
using Xunit;

namespace InvisibilityPotion.Tests;

/// <summary>Every language has every text, and the code uses no text that is missing. Reads the repository files.</summary>
public class LocalizationTests
{
    private static string ModDir()
    {
        var dir = new DirectoryInfo(System.AppContext.BaseDirectory);
        while (dir != null && !File.Exists(Path.Combine(dir.FullName, "InvisibilityPotion.sln"))) dir = dir.Parent;
        Assert.NotNull(dir);
        return Path.Combine(dir!.FullName, "InvisibilityPotion");
    }

    private static Dictionary<string, string> Texts(string language)
    {
        var texts = new Dictionary<string, string>();
        using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(ModDir(), "Items", language + ".json")));
        foreach (var p in doc.RootElement.EnumerateObject()) texts.Add(p.Name, p.Value.GetString()!);   // throws on a duplicate key
        return texts;
    }

    [Fact]
    public void German_HasTheSameKeysAsEnglish_AndNoEmptyText()
    {
        var english = Texts("English"); var german = Texts("German");
        Assert.Equal(english.Keys.OrderBy(k => k), german.Keys.OrderBy(k => k));
        Assert.All(german, t => Assert.False(string.IsNullOrWhiteSpace(t.Value), t.Key));
        Assert.All(german, t => Assert.False(t.Value.Contains('$') || t.Value.Contains('\uFFFD'), t.Key));
    }

    [Fact]
    public void EveryLanguageFile_IsEmbeddedAndRegistered()
    {
        var project = File.ReadAllText(Path.Combine(ModDir(), "InvisibilityPotion.csproj"));
        var code = File.ReadAllText(Path.Combine(ModDir(), "Items", "Localization.cs"));
        foreach (var file in Directory.GetFiles(Path.Combine(ModDir(), "Items"), "*.json"))
        {
            Assert.Contains($"EmbeddedResource Include=\"Items\\{Path.GetFileName(file)}\"", project);
            Assert.Contains($"\"{Path.GetFileNameWithoutExtension(file)}\"", code);
        }
    }

    [Fact]
    public void TokensInTheCode_Exist()
    {
        var english = Texts("English");
        foreach (var file in Directory.GetFiles(ModDir(), "*.cs", SearchOption.AllDirectories).Where(f => !f.Contains(Path.DirectorySeparatorChar + "obj" + Path.DirectorySeparatorChar)))
            foreach (Match m in Regex.Matches(File.ReadAllText(file), @"\$(ip_[a-z0-9_]+)(\{t\})?"))
                foreach (var key in m.Groups[2].Success ? new[] { "1", "2", "3" }.Select(t => m.Groups[1].Value + t) : new[] { m.Groups[1].Value })
                    if (!key.StartsWith("ip_fog") && !key.StartsWith("ip_haze") && !key.StartsWith("ip_distortion"))
                        Assert.True(english.ContainsKey(key), $"{Path.GetFileName(file)}: ${key}");
    }
}
