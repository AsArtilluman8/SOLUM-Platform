// Language-boundary fixture derived from UE5.1.1 GetSharedInputsMaterialCode:
// MP_Opacity declares float and receives its translated expression by assignment.
// Distinct channels expose incorrect averaging/max/last-channel translations.
float4 main() : SV_Target0 {
    float opacity = float3(0.25, 0.75, 0.875);
    return float4(opacity, 0.0, 0.0, 1.0);
}
