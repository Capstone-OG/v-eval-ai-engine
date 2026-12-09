using System;
using System.Globalization;
using System.Text.Json.Nodes;

namespace V_Eval_Ai_Engine.Application.Helpers;

/// <summary>
/// Chuẩn hóa hệ số phân biệt IRT (Baker Logistic 'a') cho AI Exam Parser & AI Question Generator.
/// 4 mốc mặc định: 0.65 (LOW) / 1.20 (STANDARD) / 1.55 (HIGH) / 1.85 (VERY_HIGH);
/// cho phép giá trị thủ công trong [0.35, 2.50].
/// </summary>
public static class ItemDiscriminationHelper
{
    public const double Low = 0.65;
    public const double Standard = 1.20;
    public const double High = 1.55;
    public const double VeryHigh = 1.85;

    public const double MinValue = 0.35;
    public const double MaxValue = 2.50;

    public static double Normalize(double? rawValue, string? tier)
    {
        if (rawValue.HasValue && !double.IsNaN(rawValue.Value) && !double.IsInfinity(rawValue.Value) && rawValue.Value > 0)
        {
            return Math.Round(Math.Clamp(rawValue.Value, MinValue, MaxValue), 2, MidpointRounding.AwayFromZero);
        }

        return (tier ?? string.Empty).Trim().ToUpperInvariant() switch
        {
            "LOW" => Low,
            "HIGH" => High,
            "VERY_HIGH" => VeryHigh,
            _ => Standard
        };
    }

    public static string NormalizeTier(string? tier, double normalizedValue)
    {
        var clean = (tier ?? string.Empty).Trim().ToUpperInvariant();
        if (clean is "LOW" or "STANDARD" or "HIGH" or "VERY_HIGH")
        {
            return clean;
        }

        if (normalizedValue < 0.90) return "LOW";
        if (normalizedValue < 1.38) return "STANDARD";
        if (normalizedValue < 1.70) return "HIGH";
        return "VERY_HIGH";
    }

    /// <summary>
    /// Giải quyết cặp (ItemDiscriminationA, DiscriminationTier) cho các DTO có giá trị mặc định 1.20.
    /// Nếu tier được chỉ định khác STANDARD mà giá trị số vẫn đang ở mặc định 1.20, ưu tiên neo theo tier.
    /// </summary>
    public static (double Value, string Tier) ResolveParsedPair(double currentValue, string? rawTier)
    {
        var cleanTier = (rawTier ?? string.Empty).Trim().ToUpperInvariant();
        if (currentValue <= 0 || double.IsNaN(currentValue) || double.IsInfinity(currentValue))
        {
            var resolved = Normalize(null, cleanTier);
            return (resolved, NormalizeTier(cleanTier, resolved));
        }

        if (Math.Abs(currentValue - Standard) < 0.001 && cleanTier is "LOW" or "HIGH" or "VERY_HIGH")
        {
            var fromTier = Normalize(null, cleanTier);
            return (fromTier, cleanTier);
        }

        var clamped = Math.Round(Math.Clamp(currentValue, MinValue, MaxValue), 2, MidpointRounding.AwayFromZero);
        return (clamped, NormalizeTier(cleanTier, clamped));
    }

    public static double? TryExtractDouble(JsonNode? qNode, params string[] keys)
    {
        if (qNode is not JsonObject obj) return null;
        foreach (var key in keys)
        {
            if (!obj.TryGetPropertyValue(key, out var node) || node == null) continue;
            if (node is JsonValue val)
            {
                if (val.TryGetValue<double>(out var d)) return d;
                if (val.TryGetValue<int>(out var i)) return i;
                if (val.TryGetValue<string>(out var s) &&
                    double.TryParse(s.Trim().Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out var parsed))
                {
                    return parsed;
                }
            }
        }
        return null;
    }

    public static string? TryExtractString(JsonNode? qNode, params string[] keys)
    {
        if (qNode is not JsonObject obj) return null;
        foreach (var key in keys)
        {
            if (!obj.TryGetPropertyValue(key, out var node) || node == null) continue;
            if (node is JsonValue val && val.TryGetValue<string>(out var s) && !string.IsNullOrWhiteSpace(s))
            {
                return s.Trim();
            }
        }
        return null;
    }
}
