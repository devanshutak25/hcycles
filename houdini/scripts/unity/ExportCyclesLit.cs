// SPDX-License-Identifier: Apache-2.0
// Place in Assets/Editor in the source Unity project.
using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

public static class ExportCyclesLit
{
    [Serializable]
    class Property
    {
        public string name, type, file;
        public float value;
        public float[] rgba, st;
        public bool srgb;
    }

    [Serializable]
    class Export
    {
        public string format = "unity-lit-v1";
        public string name, shader;
        public string[] keywords;
        public List<Property> properties = new List<Property>();
    }

    [MenuItem("Assets/Export Cycles Lit JSON")]
    static void Save()
    {
        var material = Selection.activeObject as Material;
        if (!material || !material.shader ||
            (material.shader.name != "Universal Render Pipeline/Lit" && material.shader.name != "HDRP/Lit"))
        {
            Debug.LogError("Select a URP Lit or HDRP Lit material.");
            return;
        }
        string path = EditorUtility.SaveFilePanel("Export Cycles Lit", "", material.name, "json");
        if (string.IsNullOrEmpty(path)) return;
        var data = new Export {
            name = material.name, shader = material.shader.name, keywords = material.shaderKeywords
        };
        foreach (string key in new[] {
            "_Metallic", "_Smoothness", "_SmoothnessTextureChannel", "_WorkflowMode",
            "_BumpScale", "_NormalScale", "_OcclusionStrength", "_MetallicRemapMin",
            "_MetallicRemapMax", "_SmoothnessRemapMin", "_SmoothnessRemapMax",
            "_AORemapMin", "_AORemapMax", "_CoatMask", "_MaterialID", "_Surface",
            "_SurfaceType", "_AlphaClip", "_Cutoff", "_AlphaCutoffEnable", "_AlphaCutoff"
        })
            if (material.HasProperty(key))
                data.properties.Add(new Property { name = key, type = "float", value = material.GetFloat(key) });

        foreach (string key in new[] { "_BaseColor", "_EmissionColor", "_EmissiveColor", "_SpecColor" })
        {
            if (!material.HasProperty(key)) continue;
            Color c = material.GetColor(key);
            if (key == "_BaseColor" || key == "_SpecColor") c = c.linear;
            data.properties.Add(new Property { name = key, type = "color", rgba = new[] { c.r, c.g, c.b, c.a } });
        }
        foreach (string key in material.GetTexturePropertyNames())
        {
            Texture tex = material.GetTexture(key);
            if (!tex || key == "_MainTex") continue;
            string asset = AssetDatabase.GetAssetPath(tex);
            var importer = AssetImporter.GetAtPath(asset) as TextureImporter;
            Vector2 s = material.GetTextureScale(key), t = material.GetTextureOffset(key);
            data.properties.Add(new Property {
                name = key, type = "texture", st = new[] { s.x, s.y, t.x, t.y },
                file = importer && tex is Texture2D ? Path.GetFullPath(asset) : "",
                srgb = importer && importer.sRGBTexture && importer.textureType != TextureImporterType.NormalMap
            });
        }
        File.WriteAllText(path, JsonUtility.ToJson(data, true));
        Debug.Log("Wrote " + path);
    }
}
