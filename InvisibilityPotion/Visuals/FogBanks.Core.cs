using System;
using System.Collections.Generic;

namespace InvisibilityPotion.Visuals
{
    /// <summary>One fog bank: a dense patch of puffs at a fixed place in the world (x/z), standing on the ground at Y.</summary>
    public struct FogBank
    {
        public float X, Y, Z;
        /// <summary>Sigma in metres of the Gaussian ground density of its puffs.</summary>
        public float Sigma;
        /// <summary>Alpha factor of its puffs: covering banks are fainter, see <see cref="FogBankField.CoverStrength"/>.</summary>
        public float Strength;
        /// <summary>Time it was created and the seconds its puffs live (shorter while the player moves fast).</summary>
        public float Born, Life;
    }

    /// <summary>One puff of a fog bank, in world coordinates.</summary>
    public struct FogBankPuff
    {
        public float X, Y, Z, AlphaFactor;
    }

    /// <summary>
    /// Tier II fog field (0.5.0, user: "a really large field of fog in which the player is hard to make out, and it must not be easy
    /// to say the player is simply in the middle"). The former <see cref="FogVolumeShape"/> has its peak exactly at the player. Here
    /// the field is made of <see cref="Count"/> banks that stay where they were dropped:
    /// - most banks land anywhere in a disc of Radius whose centre is <see cref="OffsetMin"/>..<see cref="OffsetMax"/> m away from the
    ///   player and slowly turns around them;
    /// - only when no bank would cover the player soon, the next one is placed next to them (<see cref="CoverMin"/>..<see
    ///   cref="CoverMax"/> m aside, never centred), so they always stand in fog, on the flank of a bank;
    /// - while the player walks, banks also appear ahead of them, and banks come faster and live shorter, so the particle count stays
    ///   the same.
    /// Every client draws its own field, as with every other veil fog. Pure: positions in, positions out.
    /// </summary>
    public sealed class FogBankField
    {
        /// <summary>Banks alive at the same time.</summary>
        public const int Count = 8;
        public const float MinSpacing = 2.2f;
        /// <summary>Free banks keep this distance from the player, so they do not pile up on the covering ones.</summary>
        public const float PlayerSpacing = 3f;
        public const float SigmaMin = 1.5f, SigmaMax = 2.6f;
        /// <summary>Distance of the field's centre from the player.</summary>
        public const float OffsetMin = 3f, OffsetMax = 5f;
        /// <summary>Distance of a covering bank's centre from the player.</summary>
        public const float CoverMin = 0.8f, CoverMax = 1.5f;
        /// <summary>A bank covers the player up to this distance from its centre.</summary>
        public const float CoverReach = 1.8f;
        /// <summary>
        /// Alpha factor of a covering bank. Two of them overlap most of the time; at full strength their sum was the densest spot of
        /// the field, i.e. it marked a player who stands still (simulation 2026-12-22: 48 % of the fields).
        /// </summary>
        public const float CoverStrength = 0.6f;
        /// <summary>Part of a bank's life in which it is dense: its puffs are past the fade-in and not yet fading out.</summary>
        public const float DenseFrom = 0.2f, DenseTo = 0.7f;
        /// <summary>The covering check looks this fraction of a life ahead: a new bank needs that long to become dense.</summary>
        public const float LeadFraction = 0.25f;
        /// <summary>Turn of the field's centre around the player per bank, radians.</summary>
        public const float TurnPerBank = 0.35f;
        /// <summary>Shortest puff life while running.</summary>
        public const float MinLife = 5f;
        /// <summary>A jump farther than this in one step (teleport, respawn) does not count as movement.</summary>
        public const float TeleportDistance = 10f;

        /// <summary>Share of the puffs that are soft haze between the wisps, and their alpha relative to a wisp (a soft puff covers its whole disc, a wisp has holes).</summary>
        public const float HazeShare = 0.4f, HazeAlpha = 0.27f;
        /// <summary>Share of the haze puffs that do not belong to a bank: thin fog over the whole field, up to StrayReach x Radius.</summary>
        public const float StrayShare = 0.35f, StrayReach = 1.3f, StrayAlpha = 0.7f;

        private readonly Random _rng;
        private readonly Func<float, float, float, float> _groundAt;
        private readonly List<FogBank> _banks = new List<FogBank>();
        private readonly float _radius, _life, _rate, _rateDistance, _offset;
        private float _angle, _time, _progress, _px, _py, _pz, _vx, _vz;
        private bool _started;

        /// <param name="groundAt">Ground height at (x, z) near the player's height y, or null for flat ground at the player's feet.</param>
        public FogBankField(int seed, float radius, float life, float rate, float rateDistance, Func<float, float, float, float> groundAt = null)
        {
            _rng = new Random(seed);
            _radius = Math.Max(0f, radius); _life = Math.Max(0.5f, life); _rate = Math.Max(0f, rate); _rateDistance = Math.Max(0f, rateDistance);
            _groundAt = groundAt;
            _angle = (float)(_rng.NextDouble() * 2.0 * Math.PI);
            _offset = Range(OffsetMin, OffsetMax);
        }

        /// <summary>Living banks, oldest first; the last one receives the new puffs.</summary>
        public IReadOnlyList<FogBank> Banks => _banks;
        public float Speed => (float)Math.Sqrt(_vx * _vx + _vz * _vz);

        /// <summary>
        /// Puffs per second now, relative to standing still: 1 + extra puffs per metre x speed / rate, at most what the shortest life
        /// (<see cref="MinLife"/>) makes up for.
        /// </summary>
        public float RateFactor => _rate > 0f ? Math.Min(Math.Max(1f, _life / MinLife), 1f + _rateDistance * Speed / _rate) : 1f;

        /// <summary>Seconds a puff emitted now lives: shorter by the rate factor, so the number of living puffs stays about the same.</summary>
        public float LifeNow => Math.Min(_life, Math.Max(MinLife, _life / RateFactor));

        /// <summary>Puts the whole field around the player at once, with banks of every age. Returns the seconds between two banks.</summary>
        public float Start(float x, float y, float z)
        {
            _banks.Clear();
            _px = x; _py = y; _pz = z; _vx = _vz = _progress = 0f;
            _started = true;
            var interval = _life / Count;
            var end = _time;
            for (var i = Count - 1; i >= 0; i--)
            {
                _time = end - (i + 1) * interval;
                AddBank();
            }
            _time = end;
            return interval;
        }

        /// <summary>Moves the field on by <paramref name="dt"/> seconds with the player now at (x, y, z); drops a new bank when it is due.</summary>
        public void Advance(float dt, float x, float y, float z)
        {
            if (!_started) { Start(x, y, z); return; }
            if (!(dt > 0f)) return;
            float dx = x - _px, dz = z - _pz;
            _px = x; _py = y; _pz = z;
            if (dx * dx + dz * dz > TeleportDistance * TeleportDistance) _vx = _vz = 0f;
            else
            {
                var k = Math.Min(1f, dt * 2f);   // about half a second of smoothing
                _vx += (dx / dt - _vx) * k;
                _vz += (dz / dt - _vz) * k;
            }
            _time += dt;
            _progress += dt * Count / LifeNow;
            if (_progress < 1f) return;
            _progress = Math.Min(_progress - 1f, 1f);
            AddBank();
        }

        /// <summary>A puff of bank <paramref name="index"/>; haze puffs are partly spread over the whole field.</summary>
        public FogBankPuff Puff(int index, bool haze, float heightSigma)
        {
            var b = _banks[index];
            if (haze && _rng.NextDouble() < StrayShare)
            {
                Centre(out var cx, out var cz);
                var r = _radius * StrayReach * (float)Math.Sqrt(_rng.NextDouble());
                var a = _rng.NextDouble() * 2.0 * Math.PI;
                float sx = cx + r * (float)Math.Cos(a), sz = cz + r * (float)Math.Sin(a);
                return new FogBankPuff { X = sx, Y = Ground(sx, sz) + Height(heightSigma), Z = sz, AlphaFactor = StrayAlpha };
            }
            return new FogBankPuff { X = b.X + b.Sigma * Gauss(), Y = b.Y + Height(heightSigma), Z = b.Z + b.Sigma * Gauss(), AlphaFactor = b.Strength };
        }

        /// <summary>True when a bank will be dense within <see cref="CoverReach"/> of (x, z) at <paramref name="time"/>.</summary>
        private bool Covered(float x, float z, float time)
        {
            foreach (var b in _banks)
            {
                var age = (time - b.Born) / b.Life;
                if (age < DenseFrom || age > DenseTo) continue;
                float dx = b.X - x, dz = b.Z - z;
                if (dx * dx + dz * dz <= CoverReach * CoverReach) return true;
            }
            return false;
        }

        private void AddBank()
        {
            _banks.RemoveAll(b => _time - b.Born >= b.Life);
            _angle += TurnPerBank;
            var life = LifeNow;
            var lead = LeadFraction * life;
            float tx = _px + _vx * lead, tz = _pz + _vz * lead;
            float x, z;
            var cover = !Covered(tx, tz, _time + lead);
            if (cover)
            {
                var a = _rng.NextDouble() * 2.0 * Math.PI;
                var d = Range(CoverMin, CoverMax);
                x = tx + d * (float)Math.Cos(a);
                z = tz + d * (float)Math.Sin(a);
            }
            else
            {
                Centre(out var cx, out var cz);
                x = cx; z = cz;
                for (var i = 0; i < 30; i++)
                {
                    var r = _radius * (float)Math.Sqrt(_rng.NextDouble());
                    var a = _rng.NextDouble() * 2.0 * Math.PI;
                    x = cx + r * (float)Math.Cos(a);
                    z = cz + r * (float)Math.Sin(a);
                    if (Free(x, z, tx, tz)) break;
                }
            }
            // The covering bank stands at the player's feet, whatever the terrain does (upper floor, bridge, slope).
            _banks.Add(new FogBank { X = x, Y = cover ? _py : Ground(x, z), Z = z, Sigma = Range(SigmaMin, SigmaMax), Strength = cover ? CoverStrength : 1f, Born = _time, Life = life });
        }

        /// <summary>Centre of the field: beside the player, ahead of them while they walk.</summary>
        private void Centre(out float x, out float z)
        {
            var lead = LeadFraction * LifeNow;
            x = _px + _vx * lead + _offset * (float)Math.Cos(_angle);
            z = _pz + _vz * lead + _offset * (float)Math.Sin(_angle);
        }

        private bool Free(float x, float z, float playerX, float playerZ)
        {
            float px = x - playerX, pz = z - playerZ;
            if (px * px + pz * pz < PlayerSpacing * PlayerSpacing) return false;
            foreach (var b in _banks)
            {
                float dx = b.X - x, dz = b.Z - z;
                if (dx * dx + dz * dz < MinSpacing * MinSpacing) return false;
            }
            return true;
        }

        private float Ground(float x, float z) => _groundAt != null ? _groundAt(x, z, _py) : _py;

        private float Height(float sigma)
        {
            var sg = Math.Max(FogVolumeShape.HeightFloor, sigma);
            return Math.Max(FogVolumeShape.HeightFloor, Math.Min(2.6f, Math.Abs(Gauss())) * sg);
        }

        private float Range(float min, float max) => min + (max - min) * (float)_rng.NextDouble();

        /// <summary>Standard normal value (Box-Muller).</summary>
        private float Gauss() => (float)(Math.Sqrt(-2.0 * Math.Log(1.0 - _rng.NextDouble())) * Math.Cos(2.0 * Math.PI * _rng.NextDouble()));
    }
}
