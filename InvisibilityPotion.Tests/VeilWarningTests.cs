using System.Linq;
using InvisibilityPotion.Visuals;
using Xunit;

namespace InvisibilityPotion.Tests;

public class VeilWarningTests
{
    [Theory]
    [InlineData(60f, false)]
    [InlineData(10.01f, false)]
    [InlineData(10f, true)]
    [InlineData(9.8f, true)]
    [InlineData(9.7f, false)]
    [InlineData(0.9f, true)]
    [InlineData(0.5f, false)]   // the veil is whole again before it really ends
    [InlineData(0f, false)]
    [InlineData(-1f, false)]
    [InlineData(float.NaN, false)]
    [InlineData(float.PositiveInfinity, false)]
    public void InGap(float remaining, bool expected) => Assert.Equal(expected, VeilWarning.InGap(remaining));

    [Fact]
    public void GapsGetFaster_ButNeverFlashMoreThanOncePerSecond()
    {
        var steps = VeilWarning.GapsAt.Zip(VeilWarning.GapsAt.Skip(1), (a, b) => a - b).ToArray();
        Assert.All(steps, s => Assert.True(s >= 1f - 1e-4f));
        Assert.True(steps.Zip(steps.Skip(1), (a, b) => b <= a + 1e-4f).All(x => x));
    }

    [Fact]
    public void EveryFrameRateSeesEveryGap()
    {
        var gaps = 0; var last = false;
        for (var i = 0; i <= 12 * 20; i++)   // 20 fps
        {
            var now = VeilWarning.InGap(12f - i / 20f);
            if (now && !last) gaps++;
            last = now;
        }
        Assert.Equal(VeilWarning.GapsAt.Length, gaps);
    }
}
