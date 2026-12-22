using System;
using System.Collections.Generic;
using InvisibilityPotion.Config;
using InvisibilityPotion.Net;
using UnityEngine;

namespace InvisibilityPotion.Visuals
{
    /// <summary>
    /// Drives the veil for every player from ZDO state, so local and remote players look the same. Attached to the plugin GameObject.
    /// <see cref="Refresh"/> is the only caller of <see cref="FogVeil.Apply"/>: it re-reads <see cref="HiddenState.HiddenTier"/>
    /// for every player and removes the veil for tier 0 before anything is (re)built. Every look change (console, tuning window,
    /// config reload) goes through <see cref="ForceRefresh"/> / <see cref="ForceRefreshAll"/>, which only Remove and then Refresh,
    /// so tuning can never bring back a veil whose effect has ended.
    /// </summary>
    public sealed class VeilController : MonoBehaviour
    {
        private static VeilController _instance;
        private readonly FogVeil _veil = new FogVeil();   // concrete: SuspendBody/ResumeBody/HasVeil/... are not part of IVeil
        private readonly HashSet<Player> _seen = new HashSet<Player>();
        private readonly HashSet<Player> _veiled = new HashSet<Player>();
        private readonly HashSet<string> _loggedErrors = new HashSet<string>();
        /// <summary>Review 2026-11-04: a failed Apply was retried (spawn, throw, remove) on every 0.25 s refresh. It is now retried after
        /// <see cref="ApplyRetrySeconds"/>; not dropped for good, because the veil also carries forceHide for tier III players.</summary>
        private readonly Dictionary<Player, float> _retryAt = new Dictionary<Player, float>();
        private readonly List<Player> _retryGone = new List<Player>();
        private const float ApplyRetrySeconds = 5f;
        private System.Predicate<Player> _removeUnseen;
        private float _timer;

        private void Awake()
        {
            _instance = this;
            _removeUnseen = RemoveIfUnseen;
            FogVeil.LoadFromConfig();
            PluginConfig.Changed += OnConfigChanged;
        }

        private void OnDestroy()
        {
            PluginConfig.Changed -= OnConfigChanged;
            if (_instance == this) _instance = null;
        }

#if DEBUG
        /// <summary>
        /// auto fog dump: the ip_fog dump output of the local veil, logged once FogVeil.AutoDumpDelay after a local veil build
        /// (Plugin.Log only, no console spam). Debug builds only.
        /// </summary>
        private void AutoFogDump()
        {
            FogVeil.AutoDumpAt = -1f;
            var p = Player.m_localPlayer;
            var lines = new List<string>();
            try { if (p != null) _veil.DumpFog(p, lines); }
            catch (Exception e) { Plugin.Log.LogWarning($"auto fog dump failed: {e.Message}"); return; }
            if (lines.Count == 0)
            {
                Plugin.Log.LogInfo($"auto fog dump at {Time.time:F1} s: the local veil built at {FogVeil.AutoDumpBuiltAt:F1} s is gone");
                return;
            }
            Plugin.Log.LogInfo($"auto fog dump at {Time.time:F1} s ({FogVeil.AutoDumpDelay} s after the local veil build at {FogVeil.AutoDumpBuiltAt:F1} s):");
            foreach (var l in lines) Plugin.Log.LogInfo(l);
            Plugin.Log.LogInfo("auto fog dump end");
        }
#endif

        /// <summary>Startup, ip_reload_config, server sync: re-read the look and re-apply it.</summary>
        private static void OnConfigChanged()
        {
            FogVeil.LoadFromConfig();
            ForceRefreshAll();
        }

        private void Update()
        {
#if DEBUG
            if (FogVeil.AutoDumpAt >= 0f && Time.time >= FogVeil.AutoDumpAt) AutoFogDump();
#endif
            FogVeil.AnimateHaze(Time.time);
            UpdateEndWarning();
            _timer += Time.deltaTime;
            if (_timer < 0.25f) return;
            _timer = 0f;
            Refresh();
        }

        /// <summary>The local player's veil flickers before it ends. Remote veils never do: that would give a hidden player away.</summary>
        private void UpdateEndWarning()
        {
            var p = Player.m_localPlayer;
            if (p == null || !_veil.HasVeil(p)) return;
            try
            {
                var effect = PluginConfig.EndWarning ? Effects.SE_Invisibility.ActiveOn(p) : null;
                _veil.SetGap(p, effect != null && VeilWarning.InGap(effect.Remaining));
            }
            catch (Exception e)
            {
                if (_loggedErrors.Add("warning" + e.GetType().Name + e.Message)) Plugin.Log.LogError($"veil end warning failed: {e}");
            }
        }

        /// <summary>
        /// Rebuilds one player's veil (UpdateLodgroup postfix after an equipment change). Order audit (task 10f): vanilla calls
        /// UpdateLodgroup only after every Set*Equipped of the update has run (VisEquipment.cs:812-831), so the new item renderers
        /// already carry their vanilla materials. Remove restores the old renderers (destroyed ones are skipped, renderers vanilla
        /// re-materialised are left alone), then Refresh → Apply snapshots the new renderers' current, vanilla materials. No delay
        /// is needed. The body renderer is not recreated; its armour textures are kept correct by SuspendBody/ResumeBody around
        /// SetChestEquipped/SetLegEquipped (Patches/VisualPatches.cs).
        /// </summary>
        public static void ForceRefresh(Player p)
        {
            if (_instance == null || p == null) return;
            _instance._veil.Remove(p);
            _instance._veiled.Remove(p);
            _instance.Refresh();
        }

        /// <summary>Removes every veil and lets Refresh re-apply from the current state (after a look change).</summary>
        public static void ForceRefreshAll()
        {
            if (_instance == null) return;
            _instance._veil.RemoveAll();
            _instance._veiled.Clear();
            _instance.Refresh();
        }

        /// <summary>A look value changed (console, tuning window): re-tune shared materials, then remove and re-apply from state.</summary>
        public static void LookChanged()
        {
            FogVeil.Bump();
            ForceRefreshAll();
        }

        /// <summary>Prefix of an armour write into the body material: hands the original body materials back (see FogVeil.SuspendBody).</summary>
        public static bool SuspendBody(VisEquipment ve)
        {
            if (_instance == null || ve == null || ve.m_bodyModel == null) return false;
            var p = ve.GetComponent<Player>();
            return p != null && _instance._veil.SuspendBody(p, ve.m_bodyModel);
        }

        /// <summary>Postfix of <see cref="SuspendBody"/>: snapshots the updated body materials and swaps again.</summary>
        public static void ResumeBody(VisEquipment ve)
        {
            if (_instance == null || ve == null) return;
            var p = ve.GetComponent<Player>();
            if (p != null) _instance._veil.ResumeBody(p);
        }

        /// <summary>Live particle count per emitter of a player's veil (Debug tuning window).</summary>
        public static void CollectParticleCounts(Player p, List<KeyValuePair<string, int>> into)
        {
            if (_instance == null) { into.Clear(); return; }
            _instance._veil.CollectParticleCounts(p, into);
        }

#if DEBUG
        /// <summary>Every fact about a player's fog emitters (ip_fog dump, ip_state). Empty when the player has no veil.</summary>
        public static void DumpFog(Player p, List<string> into)
        {
            if (_instance == null) { into.Clear(); return; }
            _instance._veil.DumpFog(p, into);
        }

        /// <summary>Every veil particle system in the scene, tracked or not (ip_fog strays, ip_fog dump without a veil).</summary>
        public static void ScanStrays(List<string> into)
        {
            if (_instance == null) { into.Clear(); return; }
            _instance._veil.ScanStrays(into);
        }
#endif

        private bool RemoveIfUnseen(Player p)
        {
            if (p != null && _seen.Contains(p)) return false;
            _veil.Remove(p);
            return true;
        }

        private void Refresh()
        {
            var seen = _seen;
            seen.Clear();
            var local = Player.m_localPlayer;
            foreach (var p in Player.GetAllPlayers())
            {
                if (p == null) continue;
                seen.Add(p);
                var tier = HiddenState.HiddenTier(p);
                if (!TierRange.IsValid(tier))
                {
                    // Keyed on the veil's own record, not on _veiled: a veil can never outlive its effect, whatever path built it.
                    _veiled.Remove(p);
                    _retryAt.Remove(p);
                    if (_veil.HasVeil(p)) _veil.Remove(p);
                    _veil.SweepStrayFog(p);
                    continue;
                }
                var isLocal = p == local;
                // A remote player hidden from players must not be drawn here either (the listen host gets the real position,
                // the position spoof only applies to forwarded packets). Level III goggles (plan 5) show the tier's veil look instead.
                var forceHide = !isLocal && HiddenState.IsHiddenFromPlayers(p) && !Goggles.GogglesLevel.LocalSeesHiddenPlayers;
                if (_retryAt.TryGetValue(p, out var retryAt) && Time.time < retryAt) continue;
                try
                {
                    _veil.Apply(p, tier, isLocal, forceHide);
                    _veiled.Add(p);
                    _retryAt.Remove(p);
                }
                catch (Exception e)
                {
                    // A half-built veil is removed at once and retried after ApplyRetrySeconds, not on every refresh.
                    if (_loggedErrors.Add(e.GetType().Name + e.Message)) Plugin.Log.LogError($"veil apply T{tier} on {p.GetPlayerName()} failed: {e}");
                    _veil.Remove(p);
                    _veiled.Remove(p);
                    _retryAt[p] = Time.time + ApplyRetrySeconds;
                }
            }
            _veiled.RemoveWhere(_removeUnseen);
            if (_retryAt.Count > 0)
            {
                _retryGone.Clear();
                foreach (var kv in _retryAt) if (kv.Key == null || !seen.Contains(kv.Key)) _retryGone.Add(kv.Key);
                foreach (var gone in _retryGone) _retryAt.Remove(gone);
            }
            _veil.PruneDead();
        }
    }
}
