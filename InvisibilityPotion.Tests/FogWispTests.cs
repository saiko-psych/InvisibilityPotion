using System;
using System.Collections.Generic;
using System.Linq;
using InvisibilityPotion.Visuals;
using Xunit;

public class FogWispTests
{
    [Fact]
    public void Wisps_AreFewerAndSitLow()
    {
        for (var t = 1; t <= 2; t++)
        {
            var s = FogSettings.Defaults(t);
            Assert.True(s.Wisps);
            Assert.Equal("soft", s.WideFogMaterial);
            float all = 0f, low = 0f;
            foreach (var a in FogSettings.AnchorNames)
            {
                var live = s.Rate * s.InnerRateFactor(a) * s.Lifetime;
                Assert.InRange(live * 1.2f, 0f, s.InnerMaxParticlesFor(s.Rate * s.InnerRateFactor(a)));   // the cap never starves an anchor
                all += live;
                if (a.EndsWith("Leg") || a.EndsWith("Foot")) low += live;
            }
            Assert.InRange(all, 50f, 120f);          // the soft cloud had about 220 (tier I) and 300 (tier II)
            Assert.InRange(low / all, 0.6f, 0.8f);
        }
    }

    [Fact]
    public void WispRateFactor_IsOneForOtherMaterials()
    {
        var s = FogSettings.Defaults(1);
        s.FogMaterial = "swamp_mist";
        Assert.Equal("swamp_mist", s.WideFogMaterial);
        foreach (var a in FogSettings.AnchorNames) Assert.Equal(1f, s.InnerRateFactor(a));
    }

    [Fact]
    public void FogWisp_TilesAreTornDistinctAndClosedAtTheBorder()
    {
        const int n = FogWisp.Tile;
        var means = new List<float>();
        for (var tile = 0; tile < FogWisp.Grid * FogWisp.Grid; tile++)
        {
            int ox = tile % FogWisp.Grid * n, oy = tile / FogWisp.Grid * n, holes = 0, solid = 0, inside = 0;
            var sum = 0f;
            for (var y = 0; y < n; y++)
            for (var x = 0; x < n; x++)
            {
                var a = FogWisp.Alpha(ox + x, oy + y);
                Assert.InRange(a, 0f, 1f);
                if (x == 0 || y == 0 || x == n - 1 || y == n - 1) Assert.Equal(0f, a);
                sum += a;
                if (FogSprite.Radius(x, y, n) > 0.6f) continue;
                inside++;
                if (a < 0.02f) holes++;
                if (a > 0.3f) solid++;
            }
            Assert.InRange((float)holes / inside, 0.15f, 0.7f);   // really torn
            Assert.InRange((float)solid / inside, 0.05f, 0.7f);   // but not empty (thinnest shape: 0.09)
            means.Add(sum / (n * n));
        }
        Assert.Equal(means.Count, new HashSet<float>(means).Count);
    }

    /// <summary>Expected opacity of the body cloud at the feet stays below the old soft cloud's; tier II has none, tier III next to none.</summary>
    [Fact]
    public void Wisps_StayLighterThanTheOldCloud()
    {
        double mean = 0;
        for (var y = 0; y < FogWisp.Size; y++) for (var x = 0; x < FogWisp.Size; x++) mean += FogWisp.Alpha(x, y);
        mean /= FogWisp.Size * FogWisp.Size * Math.PI / 4;   // over the disc, like FogSprite.MeanDiscAlpha
        double Load(int t) { var s = FogSettings.Defaults(t); return FogSettings.AnchorNames.Sum(a => (double)s.InnerRateFactor(a)) * s.Rate * s.Lifetime * s.Alpha * s.Size * s.Size * mean; }
        double Old(float rate, float life, float alpha, float size) => 13 * rate * life * alpha * size * size * FogSprite.MeanDiscAlpha;
        Assert.True(Load(1) < Old(7f, 2.4f, 0.12f, 1.1f), $"{Load(1)} vs {Old(7f, 2.4f, 0.12f, 1.1f)}");
        Assert.Equal(0, Load(2));   // revision 16: the fog banks hide the player, a cloud on the body would show them
        Assert.InRange(Load(3), Load(1) * 0.005, Load(1) * 0.05);
    }
}
