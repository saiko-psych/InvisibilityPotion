using System;
using System.Collections.Generic;
using System.Linq;
using InvisibilityPotion.Visuals;
using Xunit;

namespace InvisibilityPotion.Tests;

/// <summary>
/// The tier II fog field with its real defaults: large, dense enough to hide in, and its shape must not tell where the player is.
/// The numbers come from playing the field for 25 s with many seeds; the limits leave room around the measured medians.
/// </summary>
public class FogBankFieldTests
{
    private readonly record struct Puff(float X, float Y, float Z, float Born, float Life, float Size, float Alpha);

    private static readonly FogSettings S = FogSettings.Defaults(2);
    private const float Step = 1f / 20f;

    private static FogBankField NewField(int seed, Func<float, float, float, float> ground = null) =>
        new FogBankField(seed, S.OuterRadius, S.OuterLifetime, S.OuterRate, S.OuterEffectiveRateDistance, ground);

    /// <summary>Plays the field like FogVolumeEmission does and returns the living puffs relative to the player.</summary>
    private static List<Puff> Play(int seed, float speed, float seconds)
    {
        var field = NewField(seed);
        var rng = new Random(seed);
        var puffs = new List<Puff>();
        void Emit(int bank, float born, float life)
        {
            var haze = rng.NextDouble() < FogBankField.HazeShare;
            var p = field.Puff(bank, haze, S.OuterHeightSigma);
            var size = S.OuterSize * (FogSettings.BankSizeMinFactor + (FogSettings.BankSizeMaxFactor - FogSettings.BankSizeMinFactor) * (float)rng.NextDouble());
            puffs.Add(new Puff(p.X, p.Y, p.Z, born, life, size, S.BankAlpha(haze, false) * p.AlphaFactor));
        }
        var interval = field.Start(0f, 0f, 0f);
        for (var b = 0; b < FogBankField.Count; b++)
            for (var i = 0; i < S.BankBurst(false) + S.BankBurst(true); i++)
                Emit(b, -(FogBankField.Count - 1 - b) * interval - (float)rng.NextDouble() * interval, S.OuterLifetime);
        float t = 0f, x = 0f, budget = 0f;
        while (t < seconds)
        {
            t += Step; x += speed * Step;
            field.Advance(Step, x, 0f, 0f);
            for (budget += S.OuterRate * field.RateFactor * Step; budget >= 1f; budget--) Emit(field.Banks.Count - 1, t, field.LifeNow);
        }
        return puffs.Where(p => t - p.Born < p.Life).Select(p => p with { X = p.X - x, Born = t - p.Born }).ToList();
    }

    /// <summary>Opacity of the fog column over (x, z), with the mean texture alpha of a puff at that distance from its centre.</summary>
    private static float Opacity(List<Puff> puffs, float x, float z)
    {
        var clear = 1f;
        foreach (var p in puffs)
        {
            var age = p.Born / p.Life;   // Born holds the age here
            var r = (float)Math.Sqrt((p.X - x) * (p.X - x) + (p.Z - z) * (p.Z - z)) / (p.Size * (1f + 0.35f * age) / 2f);
            if (r >= 1f) continue;
            var fade = Math.Min(1f, Math.Min(age / FogSettings.OuterVolumeFadeIn, (1f - age) / FogSettings.OuterVolumeFadeOut));
            clear *= 1f - Math.Min(1f, p.Alpha * fade * FogSprite.Falloff(r));
        }
        return 1f - clear;
    }

    [Theory]
    // speed, seconds, least median cover, least cover in 9 of 10 fields, least area in m2.     Measured 2026-12-22:
    [InlineData(0f, 0f, 0.5f, 0.22f, 140f)]     // just drunk                                      0.56, 0.29, 168
    [InlineData(0f, 25f, 0.55f, 0.28f, 140f)]   // standing still                                  0.64, 0.35, 166
    [InlineData(2f, 25f, 0.5f, 0.25f, 105f)]    // sneaking                                        0.60, 0.32, 126
    [InlineData(5f, 25f, 0.4f, 0.14f, 90f)]     // running: a field left in the world covers less  0.47, 0.20, 113
    public void ThePlayerIsHiddenButNotInTheMiddle(float speed, float seconds, float median, float low, float least)
    {
        const int seeds = 60;
        int marked = 0; var cover = new List<float>(); var area = new List<float>();
        for (var seed = 0; seed < seeds; seed++)
        {
            var puffs = Play(seed, speed, seconds);
            float best = -1f, bx = 0f, bz = 0f; var dense = 0;
            for (var x = -20f; x <= 20f; x += 1f)
                for (var z = -20f; z <= 20f; z += 1f)
                {
                    var o = Opacity(puffs, x, z);
                    if (o > best) { best = o; bx = x; bz = z; }
                    if (o > 0.3f) dense++;
                }
            if (bx * bx + bz * bz < 4f) marked++;   // the densest spot is within 2 m of the player
            cover.Add(Opacity(puffs, 0f, 0f));
            area.Add(dense);
        }
        cover.Sort(); area.Sort();
        var text = $"marked {marked}/{seeds}, cover {cover[seeds / 2]:0.00}, 10 % {cover[seeds / 10]:0.00}, area {area[seeds / 2]:0} m2";
        Assert.True(marked <= seeds / 6, text);   // measured 2 to 4 of 60; the old volume peaked at the player every time
        Assert.True(cover[seeds / 2] >= median, text);
        Assert.True(cover[seeds / 10] >= low, text);
        Assert.True(area[seeds / 2] >= least, text);
    }

    [Theory]
    [InlineData(0f)]
    [InlineData(5f)]
    [InlineData(8f)]
    public void ParticleCount_StaysWithinTheCap(float speed)
    {
        for (var seed = 0; seed < 5; seed++)
        {
            var n = Play(seed, speed, 25f).Count;
            Assert.InRange(n, 120, FogSettings.BankParticleCap);
        }
        Assert.True(S.BankMaxParticles(false) + S.BankMaxParticles(true) <= FogSettings.BankParticleCap);
        Assert.Equal(S.OuterMaxParticles, S.BankMaxParticles(false) + S.BankMaxParticles(true));
        Assert.False(S.ExceedsParticleBudget);
        Assert.Equal(0, S.OuterBurstCount);          // the volume's burst and split do not apply
        Assert.False(S.OuterHasFollow);
    }

    [Fact]
    public void SameSeedSameField_OtherSeedOtherField()
    {
        FogBank First(int seed) { var f = NewField(seed); f.Start(0f, 0f, 0f); return f.Banks[0]; }
        Assert.Equal(First(3).X, First(3).X);
        Assert.NotEqual(First(3).X, First(4).X);
    }

    [Fact]
    public void Teleport_DoesNotCountAsSpeed_AndTheFieldFollows()
    {
        var f = NewField(1);
        f.Start(0f, 0f, 0f);
        f.Advance(Step, 500f, 0f, 500f);
        Assert.Equal(0f, f.Speed);
        Assert.Equal(S.OuterLifetime, f.LifeNow, 4);
        for (var t = 0f; t < S.OuterLifetime + 2f; t += Step) f.Advance(Step, 500f, 0f, 500f);
        Assert.All(f.Banks, b => Assert.True(Math.Abs(b.X - 500f) < 20f && Math.Abs(b.Z - 500f) < 20f));
    }

    [Fact]
    public void Heights_FreeBanksOnTheGround_CoverAtTheFeet()
    {
        // The player stands on a platform 4 m above the ground.
        var f = NewField(2, (x, z, feet) => 10f);
        f.Start(0f, 14f, 0f);
        for (var t = 0f; t < 60f; t += Step)
        {
            f.Advance(Step, 0f, 14f, 0f);
            foreach (var b in f.Banks) Assert.Equal(b.Strength < 1f ? 14f : 10f, b.Y);
        }
        Assert.Contains(f.Banks, b => b.Strength < 1f);
        for (var i = 0; i < 200; i++) Assert.True(f.Puff(0, false, 1f).Y > f.Banks[0].Y);
    }

    [Fact]
    public void DegenerateSettings_DoNotBreak()
    {
        var f = new FogBankField(1, 0f, 0f, 0f, 5f);
        f.Advance(0f, 0f, 0f, 0f);
        f.Advance(-1f, 1f, 0f, 1f);
        for (var i = 0; i < 500; i++) f.Advance(0.5f, i, 0f, 0f);
        Assert.InRange(f.Banks.Count, 1, 40);
        Assert.False(float.IsNaN(f.Puff(0, true, 0f).X));
        Assert.True(f.LifeNow > 0f);
    }
}
