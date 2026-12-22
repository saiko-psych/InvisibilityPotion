using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using Jotunn.Entities;
using Jotunn.Managers;
using UnityEngine;
using UnityEngine.Rendering;

namespace InvisibilityPotion.Items
{
    /// <summary>
    /// Turns bundle prefabs (root -> attach -> model, see unity/.../Editor/AssetSetup.cs) into game objects: items get ZNetView,
    /// ZSyncTransform, Rigidbody, a BoxCollider and an ItemDrop whose shared data is copied from a vanilla template; plants get a
    /// ZNetView only. Items are Jötunn clones under the item name (the bundle prefab stays untouched); plants are the bundle prefabs.
    /// </summary>
    public static class ModelPrefabs
    {
        public const string MistAnchorName = "MistAnchor";
        public const string MistObjectName = "ip_mist";

        /// <summary>
        /// Clone of <paramref name="bundlePrefab"/> named <paramref name="itemName"/> with the item components; m_shared is a shallow
        /// copy of <paramref name="templateName"/>'s (callers override name, type, effects). Throws when bundle prefab or template is missing.
        /// </summary>
        public static GameObject MakeItem(string bundlePrefab, string itemName, string templateName)
        {
            var source = AssetBundles.Prefab(bundlePrefab) ?? throw new InvalidOperationException($"bundle prefab {bundlePrefab} missing");
            var template = Template(templateName);
            var templateDrop = template.GetComponent<ItemDrop>();

            var go = PrefabManager.Instance.CreateClonedPrefab(itemName, source)
                     ?? throw new InvalidOperationException($"cloning {bundlePrefab} as {itemName} failed (name taken?)");
            SetLayer(go, template.layer);
            // Worn / stand size on the prefab's attach; dropped instances grow to the world size (DroppedItemScale, see ModelScale).
            // Meads and bases: measured against the vanilla template instead (0.5.0), one size everywhere like the vanilla item.
            var modelSize = Largest(LocalMeshBounds(go));
            var vanillaSize = VanillaSize(template);
            var fitted = ModelScale.TryFit(bundlePrefab, vanillaSize, modelSize, out var fit);
            var attachFactor = ApplyScale(go, bundlePrefab, fitted ? fit : ModelScale.AttachFactor(bundlePrefab));
            var ratio = fitted ? 1f : ModelScale.DroppedRatio(bundlePrefab);
            if (!bundlePrefab.StartsWith("Goggles", StringComparison.Ordinal))
            {
                var line = $"assets: size {itemName} {modelSize * attachFactor:0.000} m (x{attachFactor:0.00}), vanilla {templateName} {vanillaSize:0.000} m";
                if (fitted || !bundlePrefab.StartsWith("Mead", StringComparison.Ordinal)) Plugin.Log.LogInfo(line);   // ingredients: fixed size, logged for comparison
                else Plugin.Log.LogWarning(line + ": not measurable, using the fixed factor");
            }

            var tnv = template.GetComponent<ZNetView>();
            var nv = go.AddComponent<ZNetView>();
            nv.m_persistent = tnv == null || tnv.m_persistent;
            if (tnv != null)
            {
                nv.m_type = tnv.m_type;
                nv.m_distant = tnv.m_distant;
                nv.m_syncInitialScale = tnv.m_syncInitialScale;
            }

            var tst = template.GetComponent<ZSyncTransform>();
            var st = go.AddComponent<ZSyncTransform>();
            if (tst != null)
            {
                st.m_syncPosition = tst.m_syncPosition;
                st.m_syncRotation = tst.m_syncRotation;
                st.m_syncScale = tst.m_syncScale;
                st.m_syncBodyVelocity = tst.m_syncBodyVelocity;
                st.m_characterParentSync = tst.m_characterParentSync;
            }

            var trb = template.GetComponent<Rigidbody>();
            var rb = go.AddComponent<Rigidbody>();
            if (trb != null)
            {
                rb.mass = trb.mass;
                rb.linearDamping = trb.linearDamping;
                rb.angularDamping = trb.angularDamping;
                rb.useGravity = trb.useGravity;
                rb.isKinematic = trb.isKinematic;
                rb.interpolation = trb.interpolation;
                rb.collisionDetectionMode = trb.collisionDetectionMode;
                rb.constraints = trb.constraints;
            }

            var box = go.AddComponent<BoxCollider>();
            var bounds = DroppedBounds(go, ratio);                      // the collider only matters for the dropped item
            box.center = bounds.center;
            box.size = Vector3.Max(bounds.size, new Vector3(0.02f, 0.02f, 0.02f));
            var tcol = template.GetComponentInChildren<Collider>(true);
            if (tcol != null) box.sharedMaterial = tcol.sharedMaterial;

            var drop = go.AddComponent<ItemDrop>();
            drop.m_autoPickup = templateDrop.m_autoPickup;
            drop.m_autoDestroy = templateDrop.m_autoDestroy;
            drop.m_itemData.m_shared = CloneShared(templateDrop.m_itemData.m_shared);
            drop.m_itemData.m_dropPrefab = go;
            var shared = drop.m_itemData.m_shared;
            if (shared.m_itemType == ItemDrop.ItemData.ItemType.Helmet)
            {
                // Round L: the HelmetLeather template wears down and shows a durability bar (InventoryGrid/HotkeyBar draw it only
                // when m_useDurability is set); the goggles never break.
                shared.m_useDurability = false;
                shared.m_maxDurability = 100f;
                drop.m_itemData.m_durability = 100f;
            }
            if (!Mathf.Approximately(ratio, 1f)) go.AddComponent<DroppedItemScale>().m_ratio = ratio;

            AssetBundles.Track(go);
            Plugin.Verbose($"assets: item {itemName} <- {bundlePrefab} (template {template.name}: {ComponentList(template)}); " +
                               $"scale world x{attachFactor * ratio:0.##} / attach x{attachFactor:0.##}, durability {shared.m_useDurability}, layer {LayerMask.LayerToName(go.layer)}, rigidbody mass {rb.mass} damping {rb.linearDamping}/{rb.angularDamping}, " +
                               $"box {bounds.size:F3} at {bounds.center:F3}, persistent {nv.m_persistent}");
            return go;
        }

        /// <summary>
        /// The bundle prefab itself (registered under its own name, so no clone: PrefabManager.CreateClonedPrefab refuses a name that
        /// its cache already finds, and the loaded bundle asset carries that name) with a ZNetView, not persistent: look-check
        /// objects vanish with their zone.
        /// </summary>
        public static GameObject MakeProp(string bundlePrefab)
        {
            var go = AssetBundles.Prefab(bundlePrefab) ?? throw new InvalidOperationException($"bundle prefab {bundlePrefab} missing");
            var nv = go.GetComponent<ZNetView>();
            if (nv == null) nv = go.AddComponent<ZNetView>();   // no ?? on Unity objects (fake null)
            nv.m_persistent = false;
            var scale = ApplyScale(go, bundlePrefab, ModelScale.WorldFactor(bundlePrefab));
            Plugin.Verbose($"assets: prop {bundlePrefab}: scale x{scale:0.##}, bounds {LocalMeshBounds(go).size:F3}");
            AssetBundles.Track(go);
            return go;
        }

        /// <summary>
        /// Multiplies the localScale of the prefab's scaled child ("attach" for items, "model" for plants) by
        /// <paramref name="factor"/> (from <see cref="ModelScale"/>). Called once per prefab (items: on the fresh clone with the
        /// attach factor; plants: on the loaded bundle prefab with the world factor).
        /// </summary>
        public static float ApplyScale(GameObject go, string bundlePrefab, float factor)
        {
            if (Mathf.Approximately(factor, 1f)) return 1f;
            var childName = ModelScale.ScaledChild(bundlePrefab);
            var child = go.transform.Find(childName);
            if (child == null)
            {
                Plugin.Log.LogWarning($"assets: {bundlePrefab} has no direct child '{childName}'; size factor {factor} not applied");
                return 1f;
            }
            child.localScale *= factor;
            return factor;
        }

        /// <summary>The vanilla prefab through PrefabManager.Cache, else PrefabManager.GetPrefab; must carry an ItemDrop.</summary>
        public static GameObject Template(string name)
        {
            var t = PrefabManager.Cache.GetPrefab<GameObject>(name);
            if (t == null || t.GetComponent<ItemDrop>() == null) t = PrefabManager.Instance.GetPrefab(name);
            if (t == null || t.GetComponent<ItemDrop>() == null) throw new InvalidOperationException($"vanilla template {name} with ItemDrop not found");
            return t;
        }

        private static readonly MethodInfo MemberwiseCloneMethod = typeof(object).GetMethod("MemberwiseClone", BindingFlags.Instance | BindingFlags.NonPublic);

        /// <summary>Shallow copy (lists, arrays and effect lists stay shared with the template; callers replace what they change).</summary>
        public static ItemDrop.ItemData.SharedData CloneShared(ItemDrop.ItemData.SharedData src) =>
            (ItemDrop.ItemData.SharedData)MemberwiseCloneMethod.Invoke(src, null);

        /// <summary>Mesh bounds of the item as a dropped instance shows it: attach grown by <paramref name="ratio"/> (restored afterwards).</summary>
        private static Bounds DroppedBounds(GameObject item, float ratio)
        {
            var attach = item.transform.Find("attach");
            if (attach == null || Mathf.Approximately(ratio, 1f)) return LocalMeshBounds(item);
            var keep = attach.localScale;
            attach.localScale = keep * ratio;
            try { return LocalMeshBounds(item); }
            finally { attach.localScale = keep; }
        }

        private static float Largest(Bounds b) => Mathf.Max(b.size.x, Mathf.Max(b.size.y, b.size.z));

        /// <summary>
        /// Largest dimension of a vanilla item as it lies in the world: its "attach" child when that holds the mesh (the root may carry
        /// further helper meshes), else the whole prefab; measured in the root's space, because ItemDrop resets the root scale to 1.
        /// </summary>
        private static float VanillaSize(GameObject template)
        {
            var attach = template.transform.Find("attach");
            if (attach != null)
            {
                var size = Largest(LocalMeshBounds(attach.gameObject));
                if (size > 0f) return size * Mathf.Max(Mathf.Abs(attach.localScale.x), Mathf.Max(Mathf.Abs(attach.localScale.y), Mathf.Abs(attach.localScale.z)));
            }
            return Largest(LocalMeshBounds(template));
        }

        /// <summary>Bounds of all enabled MeshRenderers in the root's local space, from mesh bounds (works on inactive prefabs).</summary>
        public static Bounds LocalMeshBounds(GameObject root)
        {
            var toRoot = root.transform.worldToLocalMatrix;
            var first = true;
            var b = new Bounds();
            foreach (var mf in root.GetComponentsInChildren<MeshFilter>(true))
            {
                var r = mf.GetComponent<MeshRenderer>();
                if (mf.sharedMesh == null || r == null || !r.enabled) continue;
                var m = toRoot * mf.transform.localToWorldMatrix;
                var mb = mf.sharedMesh.bounds;
                for (var i = 0; i < 8; i++)
                {
                    var corner = mb.center + Vector3.Scale(mb.extents, new Vector3((i & 1) == 0 ? -1 : 1, (i & 2) == 0 ? -1 : 1, (i & 4) == 0 ? -1 : 1));
                    var p = m.MultiplyPoint3x4(corner);
                    if (first) { b = new Bounds(p, Vector3.zero); first = false; }
                    else b.Encapsulate(p);
                }
            }
            return b;
        }

        private static void SetLayer(GameObject go, int layer)
        {
            foreach (var t in go.GetComponentsInChildren<Transform>(true)) t.gameObject.layer = layer;
        }

        public static string ComponentList(GameObject go) =>
            string.Join(", ", go.GetComponents<Component>().Where(c => c != null).Select(c => c.GetType().Name));

        // ---------- mist ----------

        private static Material _mistSource;

        // Cork wisp (fix round 2, ruling 2): the opaque bottle hides interior mist, so a thin, slow wisp rises from the cork.
        public const float WispRate = 2f;            // particles per second
        public const float WispSizeMin = 0.03f;      // metres (ScalingMode.Shape: the item scale does not change the particle size)
        public const float WispSizeMax = 0.06f;
        public const float WispLifetime = 1.5f;      // seconds
        public const float WispAlpha = 0.5f;
        public const float WispRise = 0.06f;         // m/s upward in world space, so the wisp rises on the ground and on an item stand

        /// <summary>
        /// A thin wisp rising from the cork on every MistAnchor. The anchors are moved to the top centre of the item's renderer bounds
        /// (computed after the size factor), i.e. onto the cork. Colour = the tier colour of the bundle's disabled mist mesh
        /// (bottle_mist_tN), alpha <see cref="WispAlpha"/>. Material: a copy of vfx_swamp_mist's particle material, the same source
        /// FogVeil borrows (Visuals/FogVeil.cs SwampMistMaterial, copied here to keep Items independent of Visuals).
        /// </summary>
        public static int AddMist(GameObject item, int tier)
        {
            var mistRenderer = item.GetComponentsInChildren<MeshRenderer>(true).FirstOrDefault(r => r.name.StartsWith("mist_", StringComparison.Ordinal));
            var color = mistRenderer != null && mistRenderer.sharedMaterial != null && mistRenderer.sharedMaterial.HasProperty("_Color")
                ? mistRenderer.sharedMaterial.color : new Color(0.7f, 0.75f, 0.8f);
            var source = MistSourceMaterial();
            if (source == null)
            {
                Plugin.Log.LogWarning($"assets: T{tier} mist: vfx_swamp_mist material not found; bottle without mist");
                return 0;
            }
            var mat = new Material(source) { name = $"ip_mist_mat_t{tier}" };   // never mutate the vanilla shared material
            if (mat.HasProperty("_Color")) mat.color = new Color(color.r, color.g, color.b, WispAlpha);
            if (mat.HasProperty("_EmissionColor")) mat.SetColor("_EmissionColor", Color.black);

            // Top centre of the visible model (disabled mist mesh excluded), in the item root's space.
            var bounds = LocalMeshBounds(item);
            var top = new Vector3(bounds.center.x, bounds.max.y, bounds.center.z);
            var n = 0;
            foreach (var anchor in item.GetComponentsInChildren<Transform>(true).Where(t => t.name == MistAnchorName).ToList())
            {
                anchor.position = item.transform.TransformPoint(top);
                var go = new GameObject(MistObjectName);
                go.layer = anchor.gameObject.layer;
                go.transform.SetParent(anchor, false);
                ConfigureMist(go, mat);
                n++;
            }
            Plugin.Verbose($"assets: T{tier} cork wisp on {n} anchor(s) at {top:F3} (item space): color {color}, alpha {WispAlpha}, rate {WispRate}/s, " +
                               $"size {WispSizeMin}..{WispSizeMax} m, lifetime {WispLifetime} s, material {source.name} (shader {source.shader?.name})");
            return n;
        }

        private static void ConfigureMist(GameObject go, Material mat)
        {
            var ps = go.AddComponent<ParticleSystem>();
            var main = ps.main;
            main.loop = true;
            main.playOnAwake = true;
            main.prewarm = true;
            main.simulationSpace = ParticleSystemSimulationSpace.Local;
            main.scalingMode = ParticleSystemScalingMode.Shape;
            main.startLifetime = WispLifetime;
            main.startSpeed = 0f;
            main.startSize = new ParticleSystem.MinMaxCurve(WispSizeMin, WispSizeMax);
            main.startRotation = new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f);
            main.startColor = Color.white;   // colour and alpha live on the material
            main.maxParticles = Mathf.CeilToInt(WispRate * WispLifetime) + 2;
            var emission = ps.emission;
            emission.rateOverTime = WispRate;
            var shape = ps.shape;
            shape.shapeType = ParticleSystemShapeType.Sphere;
            shape.radius = 0.005f;
            // Rise straight up in world space with a little sideways sway; all axes in the same curve mode (TwoConstants).
            var vel = ps.velocityOverLifetime;
            vel.enabled = true;
            vel.space = ParticleSystemSimulationSpace.World;
            vel.x = new ParticleSystem.MinMaxCurve(-0.01f, 0.01f);
            vel.y = new ParticleSystem.MinMaxCurve(WispRise * 0.7f, WispRise);
            vel.z = new ParticleSystem.MinMaxCurve(-0.01f, 0.01f);
            var sol = ps.sizeOverLifetime;
            sol.enabled = true;
            sol.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(new Keyframe(0f, 0.6f), new Keyframe(1f, 1f)));
            var rot = ps.rotationOverLifetime;
            rot.enabled = true;
            rot.z = new ParticleSystem.MinMaxCurve(-0.4f, 0.4f);
            var col = ps.colorOverLifetime;
            col.enabled = true;
            var g = new Gradient();
            g.SetKeys(new[] { new GradientColorKey(Color.white, 0f), new GradientColorKey(Color.white, 1f) },
                      new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(1f, 0.25f), new GradientAlphaKey(0.6f, 0.6f), new GradientAlphaKey(0f, 1f) });
            col.color = g;
            var psr = go.GetComponent<ParticleSystemRenderer>();
            psr.sharedMaterial = mat;
            psr.renderMode = ParticleSystemRenderMode.Billboard;
            psr.shadowCastingMode = ShadowCastingMode.Off;
            psr.receiveShadows = false;
            psr.lightProbeUsage = LightProbeUsage.Off;
        }

        private static Material MistSourceMaterial()
        {
            if (_mistSource != null) return _mistSource;
            var prefab = PrefabManager.Instance.GetPrefab("vfx_swamp_mist") ?? PrefabManager.Cache.GetPrefab<GameObject>("vfx_swamp_mist");
            if (prefab == null) return null;
            foreach (var psr in prefab.GetComponentsInChildren<ParticleSystemRenderer>(true))
            {
                if (psr.sharedMaterial == null) continue;
                _mistSource = psr.sharedMaterial;
                return _mistSource;
            }
            return null;
        }

        // ---------- plants ----------

        /// <summary>Every Plant_* prefab of the bundle as a spawnable CustomPrefab (look checks with ip_spawn; no gameplay yet).</summary>
        public static void RegisterPlants()
        {
            var names = AssetBundles.Prefabs.Select(p => p.name).Where(n => n.StartsWith("Plant_", StringComparison.Ordinal)).OrderBy(n => n, StringComparer.Ordinal).ToList();
            var ok = new List<string>();
            foreach (var name in names)
            {
                try
                {
                    var go = MakeProp(name);
                    PrefabManager.Instance.AddPrefab(new CustomPrefab(go, true));
                    ok.Add(name);
                }
                catch (Exception e) { Plugin.Log.LogError($"assets: plant {name} failed: {e}"); }
            }
            Plugin.Log.LogInfo($"assets: {ok.Count} plant prefabs registered: {string.Join(", ", ok)}");
        }
    }

    /// <summary>
    /// On the root of an item whose world size differs from its worn size (ModelScale.DroppedRatio != 1): every world instance
    /// (dropped item, loaded from the ZDO, icon render) multiplies its own "attach" by <see cref="m_ratio"/> in Awake. The prefab
    /// itself never wakes (Jötunn keeps it under an inactive container), and VisEquipment / ItemStand / ArmorStand clone only
    /// "attach", which does not carry this component, so worn and stand views keep the attach size. The root scale cannot carry
    /// it: ItemDrop.SetQuality resets the root localScale to ItemData.GetScale() (docs/decompile-notes.md, round L).
    /// </summary>
    public sealed class DroppedItemScale : MonoBehaviour
    {
        public float m_ratio = 1f;

        private void Awake()
        {
            var attach = transform.Find("attach");
            if (attach != null && !Mathf.Approximately(m_ratio, 1f)) attach.localScale *= m_ratio;
        }
    }
}
