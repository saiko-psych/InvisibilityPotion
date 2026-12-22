using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEngine;

// Builds every material and prefab of the bundle from Assets/Models/*.fbx (written by `make models`), headless:
//   Unity -batchmode -nographics -quit -projectPath unity/InvisibilityPotionAssets -executeMethod AssetSetup.Create
//
// Per FBX:
//   1. Importer: scale 1, no cameras/lights/animation/colliders, read/write off.
//   2. Import once with embedded Standard materials to read the Blender colours (_Color, alpha, emission).
//   3. Create or update one Assets/Materials/<name>.mat per material name (shared across FBX files) with a JVLmock_ stump
//      shader (see ShaderFor), then remap the FBX materials to those .mat files by name and reimport. A material with a pixel
//      texture (Assets/Textures/<name>.png, 0.5.0; <name>_e.png = emission map) gets it with a white _Color; the others stay
//      flat colours on ip_white.
//   4. Prefab Assets/Prefabs/<PrefabName>.prefab:
//        items (bottle_, bowl_, goggles_, ingredient_):  root -> attach -> model (FBX hierarchy, anchors as imported)
//        plants:                            root -> model
//      Valheim shows only the direct child named "attach" of an item prefab (VisEquipment.AttachItem, ItemStand.SetVisualItem),
//      placed with an identity local transform at the joint; so the model sits inside it, shifted so that the FBX's own
//      "attach" empty (the grip point) lands on the attach origin. Mist meshes (mist_*) keep their material but get a
//      disabled renderer: the mist is a code-built particle system on MistAnchor.
// Materials and prefabs that no FBX produces any more are deleted. Every step is logged with the prefix [AssetSetup].
public static class AssetSetup
{
    const string ModelDir = "Assets/Models";
    const string MaterialDir = "Assets/Materials";
    const string PrefabDir = "Assets/Prefabs";
    const string TextureDir = "Assets/Textures";
    const string WhitePath = TextureDir + "/ip_white.asset";

    // Blender GLASS_ALPHA / lens alphas (tools/blender/make_bottle.py, make_goggles.py), used only when the FBX import
    // carries no alpha (logged).
    static readonly Dictionary<string, float> AlphaFallback = new Dictionary<string, float>
    {
        ["bottle_glass_t1"] = 0.45f, ["bottle_glass_t2"] = 0.45f, ["bottle_glass_t3"] = 0.45f,
        ["amber_lens"] = 0.6f, ["crystal_lens"] = 0.35f, ["obsidian_lens"] = 0.88f,
    };

    // Blender's FBX exporter writes EmissiveColor (0,0,0) for Principled emission, so the strength is read from the MATS tables
    // of tools/blender/make_*.py: "name": ((r, g, b, a), roughness, metallic, emission[, alpha]). Emission = colour x strength.
    static readonly Regex MatsEntry = new Regex(@"""(\w+)"":\s*\(\(([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*[\d.]+\),\s*([\d.]+),\s*[\d.]+,\s*([\d.]+)");
    static Dictionary<string, Color> _emission;
    static readonly Dictionary<string, float> _strength = new Dictionary<string, float>();
    static readonly Dictionary<string, float> _roughness = new Dictionary<string, float>();

    static Dictionary<string, Color> EmissionTable()
    {
        if (_emission != null) return _emission;
        _emission = new Dictionary<string, Color>();
        var dir = Path.GetFullPath(Path.Combine(Application.dataPath, "..", "..", "..", "tools", "blender"));
        if (!Directory.Exists(dir)) { Debug.LogWarning("[AssetSetup] " + dir + " missing: no emission"); return _emission; }
        foreach (var file in Directory.GetFiles(dir, "make_*.py").OrderBy(f => f, StringComparer.Ordinal))
        foreach (Match m in MatsEntry.Matches(File.ReadAllText(file)))
        {
            float F(int g) => float.Parse(m.Groups[g].Value, System.Globalization.CultureInfo.InvariantCulture);
            _roughness[m.Groups[1].Value] = F(5);
            var strength = F(6);
            if (strength <= 0f) continue;
            _strength[m.Groups[1].Value] = strength;
            _emission[m.Groups[1].Value] = new Color(F(2) * strength, F(3) * strength, F(4) * strength, 1f);
        }
        Debug.Log("[AssetSetup] emission from " + dir + ": " + string.Join(", ", _emission.Keys.OrderBy(k => k, StringComparer.Ordinal)));
        return _emission;
    }

    // Fix round 2 (ruling 2): Custom/Distortion read as broken on a bottle in game; the bottle glass is opaque Custom/Creature
    // like the vanilla potions (MeadHealthMinor: potion mesh with weapons1, Custom/Creature), its Blender colour lerped
    // GlassLighten toward white. true restores the Distortion glass (alpha and refraction as before) for later experiments.
    const bool UseDistortionGlass = false;
    const float GlassLighten = 0.25f;

    static bool IsGlass(string name) => name.Contains("_glass");

    static readonly string[] FoliageWords = { "strand", "tip", "leaf", "petal", "frond" };

    // 0.4.2 (size): tools/blender/make_plants.py exports variant "a" a second time under the older file names (compatibility
    // files). The prefab of such a file is built from the variant's FBX, so the bundle holds one mesh instead of two identical
    // ones (plant_t1_s3 was in three times). The compatibility FBX files stay in the project for their materials and names.
    static readonly Dictionary<string, string> MeshAlias = new Dictionary<string, string>
    {
        ["plant_t1"] = "plant_t1_s3_a", ["plant_t1_s3"] = "plant_t1_s3_a", ["plant_t1_flat"] = "plant_t1_flat_a",
        ["plant_t2"] = "plant_t2_a", ["plant_t3"] = "plant_t3_a",
    };

    // Wind (plan 5 round N, ruling 5). Vanilla Custom/Vegetation sway properties and values, read from the game's shader and
    // materials (decompressed SoftRef bundle c4210710, Valheim 1.0.16): the shader declares _SwaySpeed (default 15),
    // _SwayDistance (0.5), _RippleSpeed (100), _RippleDistance (0.5), _RippleDeadzoneMin (0.3), _RippleDeadzoneMax (2),
    // _PushDistance (0), _Height (15), driven by the global _GlobalWind* vectors that EnvMan sets. Materials: Bush01 ripple
    // 0.5/150, sway 3/30, height 3, push 2; shrub ripple 3/200, sway 2/30, height 1, push 3; CarrotLeafMat (crop leaves, the size
    // of our plants) ripple 0.3/100, deadzone 0.1/0.1, sway 0.5/20, height 2, push 0.3. Our foliage takes the CarrotLeafMat
    // values. Every value is set explicitly: a property missing from the material would take the shader default (height 15,
    // ripple 0.5 at speed 100) once Jötunn swaps the stub for the real shader. The fern fronds sway too (ruling 5: T2 and T3).
    static readonly (string name, float value)[] Wind =
    {
        ("_RippleDistance", 0.3f), ("_RippleSpeed", 100f), ("_RippleDeadzoneMin", 0.1f), ("_RippleDeadzoneMax", 0.1f),
        ("_SwayDistance", 0.5f), ("_SwaySpeed", 20f), ("_PushDistance", 0.3f), ("_Height", 2f),
    };

    public static void Create()
    {
        try
        {
            Directory.CreateDirectory(MaterialDir);
            Directory.CreateDirectory(PrefabDir);
            Directory.CreateDirectory(TextureDir);
            AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);

            var white = WhiteTexture();
            var models = Directory.GetFiles(ModelDir, "*.fbx").Select(p => p.Replace('\\', '/')).OrderBy(p => p, StringComparer.Ordinal).ToList();
            if (models.Count == 0) throw new Exception("No FBX in " + ModelDir + " (run `make models`)");

            var materials = new Dictionary<string, Material>();
            foreach (var path in models) ImportWithMaterials(path, white, materials);

            var prefabs = new List<string>();
            foreach (var path in models) prefabs.Add(BuildPrefab(path));

            RemoveStale(MaterialDir, "*.mat", materials.Keys);
            RemoveStale(TextureDir, "*.png", materials.Keys.Concat(materials.Keys.Select(k => k + "_e")));
            RemoveStale(PrefabDir, "*.prefab", prefabs);
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            Debug.Log("[AssetSetup] Done: " + models.Count + " models, " + materials.Count + " materials, " + prefabs.Count + " prefabs.");
        }
        catch (Exception e)
        {
            Debug.LogError("[AssetSetup] Failed: " + e);
            EditorApplication.Exit(1);
        }
    }

    // ---------- import and materials ----------

    static void ImportWithMaterials(string path, Texture2D white, Dictionary<string, Material> materials)
    {
        var imp = AssetImporter.GetAtPath(path) as ModelImporter;
        if (imp == null) throw new Exception("No ModelImporter for " + path);
        imp.globalScale = 1f;
        imp.useFileScale = true;
        imp.importCameras = false;
        imp.importLights = false;
        imp.importVisibility = false;
        imp.importBlendShapes = false;
        imp.importAnimation = false;
        imp.animationType = ModelImporterAnimationType.None;
        imp.addCollider = false;
        imp.isReadable = false;
        imp.importNormals = ModelImporterNormals.Import;
        // 0.4.2 (size): no material has a normal map, so tangents (16 of 40 bytes per vertex) are never read; and Unity's mesh
        // compression packs positions/normals with fewer bits (sub-millimetre at our object sizes). Together about half the bundle.
        imp.importTangents = ModelImporterTangents.None;
        imp.meshCompression = ModelImporterMeshCompression.High;
        imp.materialImportMode = ModelImporterMaterialImportMode.ImportStandard;
        imp.materialLocation = ModelImporterMaterialLocation.InPrefab;
        imp.materialName = ModelImporterMaterialName.BasedOnMaterialName;

        // Pass 1: no remaps, so the embedded materials carry the Blender values.
        foreach (var kv in imp.GetExternalObjectMap())
            if (kv.Key.type == typeof(Material)) imp.RemoveRemap(kv.Key);
        imp.SaveAndReimport();

        var embedded = AssetDatabase.LoadAllAssetsAtPath(path).OfType<Material>().OrderBy(m => m.name, StringComparer.Ordinal).ToList();
        if (embedded.Count == 0) throw new Exception("No materials imported from " + path);
        var names = embedded.Select(m => m.name).ToList();   // the embedded materials are destroyed by the reimport below
        foreach (var src in embedded)
        {
            if (!materials.TryGetValue(src.name, out var mat))
            {
                mat = WriteMaterial(src, white);
                materials[src.name] = mat;
            }
            imp.AddRemap(new AssetImporter.SourceAssetIdentifier(typeof(Material), src.name), mat);
        }
        // Pixel textures need exact UVs: High compression stores them in few bits and shifts whole texels.
        if (names.Any(HasTexture)) imp.meshCompression = ModelImporterMeshCompression.Low;
        // Pass 2: the FBX now uses our .mat files.
        imp.SaveAndReimport();
        Debug.Log("[AssetSetup] " + path + ": " + string.Join(", ", names));
    }

    /// <summary>Stump shader for a material name (vanilla name without the JVLmock_ prefix).</summary>
    static string ShaderFor(string name)
    {
        if (IsGlass(name)) return UseDistortionGlass ? "Custom/Distortion" : "Custom/Creature";
        if (name.Contains("lens")) return "Custom/Distortion";
        if (name.StartsWith("bottle_mist", StringComparison.Ordinal)) return "Custom/Creature";   // renderer disabled in the prefab
        var plant = name.StartsWith("huldra_", StringComparison.Ordinal) || name.StartsWith("baldr_", StringComparison.Ordinal) || name.StartsWith("helfern_", StringComparison.Ordinal);
        if (plant && FoliageWords.Any(w => name.Contains(w))) return "Custom/Vegetation";
        return "Custom/Creature";   // wood, metal, leather, cork, brew, stones: Custom/Piece is the alternative (stump exists)
    }

    static bool HasTexture(string name) => File.Exists(TextureDir + "/" + name + ".png");

    /// <summary>Pixel texture of a material (tools/blender/textures.py): point filtered, uncompressed, repeating; null when there is none.</summary>
    static Texture2D PixelTexture(string name)
    {
        var path = TextureDir + "/" + name + ".png";
        if (!File.Exists(path)) return null;
        var imp = AssetImporter.GetAtPath(path) as TextureImporter;
        if (imp == null) throw new Exception("No TextureImporter for " + path);
        imp.textureType = TextureImporterType.Default;
        imp.sRGBTexture = true;
        // Foliage cards carry the leaf shape in the alpha channel; keep its coverage in the mip levels or leaves thin out with distance.
        var cutout = imp.DoesSourceTextureHaveAlpha();
        imp.alphaSource = cutout ? TextureImporterAlphaSource.FromInput : TextureImporterAlphaSource.None;
        imp.alphaIsTransparency = false;                 // the cut-away texels already hold leaf colour
        imp.mipMapsPreserveCoverage = cutout;
        imp.alphaTestReferenceValue = 0.5f;
        imp.npotScale = TextureImporterNPOTScale.None;   // sizes follow the texel density, not powers of two
        imp.mipmapEnabled = true;                        // calms the texels at a distance
        imp.filterMode = FilterMode.Point;
        imp.wrapMode = TextureWrapMode.Repeat;
        imp.textureCompression = TextureImporterCompression.Uncompressed;   // block compression smears single texels
        imp.isReadable = false;
        imp.SaveAndReimport();
        var tex = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        if (tex == null) throw new Exception("Texture not loadable: " + path);
        return tex;
    }

    static Material WriteMaterial(Material src, Texture2D white)
    {
        var pixel = PixelTexture(src.name);
        var vanilla = ShaderFor(src.name);
        var shader = MockShader(vanilla);
        var color = src.HasProperty("_Color") ? src.GetColor("_Color") : Color.white;
        var mode = src.HasProperty("_Mode") ? src.GetFloat("_Mode") : 0f;
        var alphaSource = "fbx";
        if (vanilla == "Custom/Distortion" && color.a >= 0.999f && AlphaFallback.TryGetValue(src.name, out var fallback))
        {
            color.a = fallback;
            alphaSource = "fallback table";
        }
        else if (vanilla != "Custom/Distortion")
        {
            color.a = 1f;
            alphaSource = "opaque";
        }
        if (pixel != null)
        {
            color = Color.white;
            alphaSource = "pixel texture " + pixel.width + "x" + pixel.height;
        }
        else if (IsGlass(src.name) && vanilla != "Custom/Distortion")
        {
            color = Color.Lerp(color, Color.white, GlassLighten);
            color.a = 1f;
            alphaSource = "opaque glass, lightened " + GlassLighten.ToString("0.##") + " toward white";
        }
        var emission = EmissionTable().TryGetValue(src.name, out var e) ? e : Color.black;

        var path = MaterialDir + "/" + src.name + ".mat";
        var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
        if (mat == null)
        {
            mat = new Material(shader) { name = src.name };
            AssetDatabase.CreateAsset(mat, path);
        }
        else mat.shader = shader;
        mat.SetColor("_Color", color);
        mat.SetTexture("_MainTex", pixel != null ? pixel : white);
        if (pixel != null)
        {
            // Colour comes from the maps: emission = strength x (<name>_e.png, else the texture itself).
            if (_strength.TryGetValue(src.name, out var glow))
            {
                emission = new Color(glow, glow, glow, 1f);
                var map = PixelTexture(src.name + "_e");
                mat.SetTexture("_EmissionMap", map != null ? map : pixel);
            }
            else mat.SetTexture("_EmissionMap", null);
            // Cut-out cards (ingredients) are single quads: visible from both sides.
            var cutout = (AssetImporter.GetAtPath(TextureDir + "/" + src.name + ".png") as TextureImporter)?.alphaSource == TextureImporterAlphaSource.FromInput;
            if (mat.HasProperty("_Cull")) mat.SetFloat("_Cull", cutout ? 0f : 2f);
            if (mat.HasProperty("_TwoSidedNormals")) mat.SetFloat("_TwoSidedNormals", cutout ? 1f : 0f);
            mat.SetFloat("_Cutoff", 0.5f);
            mat.SetFloat("_Metallic", 0f);               // shine is painted; metal turned flat white or black in game light
            mat.SetFloat("_Glossiness", _roughness.TryGetValue(src.name, out var rough) ? Mathf.Clamp01(1f - rough) * 0.6f : 0.1f);
        }
        if (mat.HasProperty("_EmissionColor"))
        {
            mat.SetColor("_EmissionColor", emission);
            if (emission.maxColorComponent > 0.001f) mat.EnableKeyword("_EMISSION"); else mat.DisableKeyword("_EMISSION");
        }
        if (vanilla == "Custom/Distortion")
        {
            mat.SetFloat("_RefractionIntensity", 0.02f);
            mat.SetFloat("_Glossiness", 0.9f);
        }
        var wind = "";
        if (vanilla == "Custom/Vegetation")
        {
            foreach (var (prop, value) in Wind)
            {
                if (!mat.HasProperty(prop)) throw new Exception("Stub shader lacks wind property " + prop + " (Assets/Shaders/JVLmock_Custom_Vegetation.shader)");
                mat.SetFloat(prop, value);
            }
            mat.SetFloat("_Cull", 0f);
            mat.SetFloat("_TwoSidedNormals", 1f);   // petals have no cut-out texture but are single faces too
            mat.SetFloat("_Cutoff", 0.5f);
            wind = " wind " + string.Join(" ", Wind.Select(w => w.name + " " + mat.GetFloat(w.name)));
        }
        EditorUtility.SetDirty(mat);
        Debug.Log("[AssetSetup]   material " + src.name + " -> JVLmock_" + vanilla + " color " + Fmt(color) + " (alpha: " + alphaSource +
                  ", fbx _Mode " + mode + ") emission " + Fmt(emission) + wind);
        return mat;
    }

    static Shader MockShader(string vanillaName)
    {
        var path = "Assets/Shaders/JVLmock_" + vanillaName.Replace('/', '_') + ".shader";
        var shader = AssetDatabase.LoadAssetAtPath<Shader>(path);
        if (shader == null) throw new Exception("Shader not found: " + path);
        if (shader.name != "JVLmock_" + vanillaName) throw new Exception("Unexpected shader name " + shader.name + " in " + path);
        return shader;
    }

    // White 4x4 albedo so the vanilla shaders never sample a missing _MainTex (their default texture is unknown).
    static Texture2D WhiteTexture()
    {
        var tex = AssetDatabase.LoadAssetAtPath<Texture2D>(WhitePath);
        if (tex != null) return tex;
        tex = new Texture2D(4, 4, TextureFormat.RGBA32, false) { name = "ip_white" };
        var px = new Color32[16];
        for (int i = 0; i < px.Length; i++) px[i] = new Color32(255, 255, 255, 255);
        tex.SetPixels32(px);
        tex.Apply(false, false);
        AssetDatabase.CreateAsset(tex, WhitePath);
        return tex;
    }

    // ---------- prefabs ----------

    static bool IsItem(string file) =>
        file.StartsWith("bottle_", StringComparison.Ordinal) || file.StartsWith("bowl_", StringComparison.Ordinal) || file.StartsWith("goggles_", StringComparison.Ordinal) ||
        file.StartsWith("ingredient_", StringComparison.Ordinal);

    /// <summary>bottle_t1 -> MeadBottle_T1, bowl_t2 -> MeadBowl_T2, goggles_t3 -> Goggles_T3, ingredient_t1 -> Ingredient_T1, plant_t1_flat_a -> Plant_T1_Flat_a, plant_t2_picked -> Plant_T2_picked.</summary>
    public static string PrefabName(string file)
    {
        var parts = file.Split('_');
        var head = parts[0] == "bottle" ? "MeadBottle" : parts[0] == "bowl" ? "MeadBowl" : parts[0] == "goggles" ? "Goggles" :
                   parts[0] == "ingredient" ? "Ingredient" : parts[0] == "plant" ? "Plant" : null;
        if (head == null) throw new Exception("No prefab name rule for " + file);
        var outParts = new List<string> { head };
        for (int i = 1; i < parts.Length; i++)
        {
            var p = parts[i];
            if (p.Length == 2 && (p[0] == 't' || p[0] == 's') && char.IsDigit(p[1])) outParts.Add(p.ToUpperInvariant());
            else if (p == "flat") outParts.Add("Flat");
            else outParts.Add(p);
        }
        return string.Join("_", outParts);
    }

    static string BuildPrefab(string path)
    {
        var file = Path.GetFileNameWithoutExtension(path);
        var name = PrefabName(file);
        if (MeshAlias.TryGetValue(file, out var aliasFile))
        {
            var aliasPath = ModelDir + "/" + aliasFile + ".fbx";
            if (File.Exists(aliasPath)) { Debug.Log("[AssetSetup] " + name + ": mesh shared with " + aliasPath); path = aliasPath; }
            else Debug.LogWarning("[AssetSetup] " + name + ": alias " + aliasPath + " missing, own mesh used");
        }
        var asset = AssetDatabase.LoadAssetAtPath<GameObject>(path);
        if (asset == null) throw new Exception("Model not loadable: " + path);

        var root = new GameObject(name);
        var model = (GameObject)UnityEngine.Object.Instantiate(asset);
        model.name = "model";
        var t = model.transform;
        Debug.Log("[AssetSetup] " + name + " <- " + path + ": imported root rot " + t.localEulerAngles + " scale " + t.localScale +
                  ", children " + string.Join(",", Children(t)));

        if (IsItem(file))
        {
            var attach = new GameObject("attach");
            attach.transform.SetParent(root.transform, false);
            t.SetParent(attach.transform, false);
            var grip = FindDeep(t, "attach");
            if (grip == null) Debug.LogWarning("[AssetSetup] " + name + ": no attach empty in " + path + "; grip = model origin");
            else
            {
                var offset = grip.position;   // attach is at the world origin with identity rotation here
                t.localPosition -= offset;
                Debug.Log("[AssetSetup]   grip at " + Fmt(offset) + " m -> model shifted by " + Fmt(-offset));
            }
        }
        else t.SetParent(root.transform, false);

        foreach (var r in model.GetComponentsInChildren<Renderer>(true))
        {
            if (!r.name.StartsWith("mist_", StringComparison.Ordinal)) continue;
            r.enabled = false;
            Debug.Log("[AssetSetup]   " + r.name + ": renderer disabled (code-built mist)");
        }

        var b = MeshBounds(root);
        Debug.Log("[AssetSetup]   bounds size " + Fmt(b.size) + " centre " + Fmt(b.center) + ", anchors " +
                  string.Join(",", new[] { "attach", "MistAnchor", "PickAnchor", "EmberAnchor" }.Where(a => FindDeep(root.transform, a) != null)));

        var prefabPath = PrefabDir + "/" + name + ".prefab";
        PrefabUtility.SaveAsPrefabAsset(root, prefabPath, out var ok);
        UnityEngine.Object.DestroyImmediate(root);
        if (!ok) throw new Exception("Saving prefab failed: " + prefabPath);
        return name;
    }

    static IEnumerable<string> Children(Transform t)
    {
        foreach (Transform c in t) yield return c.name;
    }

    static Transform FindDeep(Transform t, string name)
    {
        foreach (Transform c in t)
        {
            if (c.name == name) return c;
            var f = FindDeep(c, name);
            if (f != null) return f;
        }
        return null;
    }

    static Bounds MeshBounds(GameObject root)
    {
        var first = true;
        var b = new Bounds();
        foreach (var r in root.GetComponentsInChildren<MeshRenderer>(true))
        {
            if (!r.enabled) continue;
            if (first) { b = r.bounds; first = false; }
            else b.Encapsulate(r.bounds);
        }
        return b;
    }

    static void RemoveStale(string dir, string pattern, IEnumerable<string> keep)
    {
        var keepSet = new HashSet<string>(keep);
        foreach (var f in Directory.GetFiles(dir, pattern))
        {
            var n = Path.GetFileNameWithoutExtension(f);
            if (keepSet.Contains(n)) continue;
            AssetDatabase.DeleteAsset(f.Replace('\\', '/'));
            Debug.Log("[AssetSetup] removed stale " + f);
        }
    }

    static string Fmt(Color c) => "(" + c.r.ToString("0.###") + ", " + c.g.ToString("0.###") + ", " + c.b.ToString("0.###") + ", " + c.a.ToString("0.###") + ")";
    static string Fmt(Vector3 v) => "(" + v.x.ToString("0.###") + ", " + v.y.ToString("0.###") + ", " + v.z.ToString("0.###") + ")";
}
