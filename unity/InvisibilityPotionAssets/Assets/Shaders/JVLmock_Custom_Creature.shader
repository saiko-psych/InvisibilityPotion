Shader "JVLmock_Custom/Creature"
{
    // Dummy stump: Jötunn replaces this shader with the vanilla "Custom/Creature" at runtime
    // (fixReference: true). Only the name line matters; properties set on the material are kept.
    Properties
    {
        _Color ("Color", Color) = (1,1,1,1)
        _MainTex ("Albedo", 2D) = "white" {}
        _EmissionColor ("Emission", Color) = (0,0,0,1)
        _EmissionMap ("Emission map", 2D) = "white" {}
        _Glossiness ("Smoothness", Range(0,1)) = 0.2
        _Metallic ("Metallic", Range(0,1)) = 0
        _BumpMap ("Normal", 2D) = "bump" {}
        _Cutoff ("Alpha cutoff", Range(0,1)) = 0.5
        _Cull ("Cull", Float) = 2   // 2 = back (as before); 0 = off for cut-out cards (0.5.0)
        _TwoSidedNormals ("Twosided normals", Float) = 0   // 1 on cut-out cards: light the back like a front (0.5.0)
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        CGPROGRAM
        #pragma surface surf Lambert
        sampler2D _MainTex;
        fixed4 _Color;
        struct Input { float2 uv_MainTex; };
        void surf (Input IN, inout SurfaceOutput o)
        {
            o.Albedo = tex2D(_MainTex, IN.uv_MainTex).rgb * _Color.rgb;
        }
        ENDCG
    }
    Fallback "Diffuse"
}
