namespace InvisibilityPotion.Visuals
{
    /// <summary>
    /// End warning (0.5.0): in the last ten seconds the veil fails for a moment now and then, faster towards the end. Pure timing.
    /// The gaps start at least one second apart, well below the three flashes per second that can trigger photosensitive seizures.
    /// </summary>
    public static class VeilWarning
    {
        /// <summary>Seconds before the end at which a gap starts.</summary>
        public static readonly float[] GapsAt = { 10f, 8f, 6.2f, 4.6f, 3.2f, 2f, 1f };
        public const float GapSeconds = 0.25f;

        /// <summary>True while the veil is in a gap, <paramref name="remaining"/> seconds before it ends.</summary>
        public static bool InGap(float remaining)
        {
            foreach (var at in GapsAt)
                if (remaining <= at && remaining > at - GapSeconds) return true;
            return false;
        }
    }
}
