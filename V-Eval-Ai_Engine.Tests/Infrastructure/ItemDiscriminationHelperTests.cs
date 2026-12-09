using System.Text.Json;
using System.Text.Json.Nodes;
using V_Eval_Ai_Engine.Application.DTOs;
using V_Eval_Ai_Engine.Application.Helpers;
using V_Eval_Ai_Engine.Infrastructure.Services;

namespace V_Eval_Ai_Engine.Tests.Infrastructure;

public class ItemDiscriminationHelperTests
{
    [Theory]
    [InlineData(null, "LOW", 0.65, "LOW")]
    [InlineData(null, "STANDARD", 1.20, "STANDARD")]
    [InlineData(null, "HIGH", 1.55, "HIGH")]
    [InlineData(null, "VERY_HIGH", 1.85, "VERY_HIGH")]
    [InlineData(0.10, "LOW", 0.35, "LOW")]
    [InlineData(2.90, "HIGH", 2.50, "HIGH")]
    [InlineData(1.62, null, 1.62, "HIGH")]
    public void NormalizeAndTier_EnforcesBoundsAndTierAnchors(double? rawA, string? rawTier, double expectedA, string expectedTier)
    {
        double a = ItemDiscriminationHelper.Normalize(rawA, rawTier);
        string tier = ItemDiscriminationHelper.NormalizeTier(rawTier, a);

        a.Should().BeApproximately(expectedA, 0.001);
        tier.Should().Be(expectedTier);
    }

    [Fact]
    public void ResolveParsedPair_PrefersExplicitTierWhenValueIsDefault()
    {
        var (value, tier) = ItemDiscriminationHelper.ResolveParsedPair(1.20, "VERY_HIGH");
        value.Should().BeApproximately(1.85, 0.001);
        tier.Should().Be("VERY_HIGH");

        var (manualValue, manualTier) = ItemDiscriminationHelper.ResolveParsedPair(2.15, null);
        manualValue.Should().BeApproximately(2.15, 0.001);
        manualTier.Should().Be("VERY_HIGH");
    }

    [Fact]
    public void ParsedQuestionDto_JsonRoundTrip_PreservesDiscriminationFields()
    {
        string json = """
        {
          "question_number": 12,
          "page_number": 3,
          "content": "Cho hàm số $y = x^3 - 3x$",
          "options": { "A": "1", "B": "2", "C": "3", "D": "4" },
          "correct_option": "B",
          "explanation": "Đạo hàm $y' = 3x^2 - 3$",
          "difficulty_level": 3,
          "discrimination_tier": "HIGH",
          "item_discrimination_a": 1.55,
          "discrimination_reason": "Bẫy dấu đạo hàm cấp 1."
        }
        """;

        var dto = JsonSerializer.Deserialize<ParsedQuestionDto>(json);
        dto.Should().NotBeNull();
        dto!.DiscriminationTier.Should().Be("HIGH");
        dto.ItemDiscriminationA.Should().BeApproximately(1.55, 0.001);
        dto.DiscriminationReason.Should().Be("Bẫy dấu đạo hàm cấp 1.");
    }

    [Fact]
    public void TryExtractHelpers_ParseNumericAndStringFieldsFromJsonNode()
    {
        var node = JsonNode.Parse("""
        {
          "difficultyLevel": 4,
          "discriminationTier": "VERY_HIGH",
          "itemDiscriminationA": 1.85,
          "discriminationReason": "Chống bấm máy Casio"
        }
        """);

        ItemDiscriminationHelper.TryExtractString(node, "discriminationTier", "discrimination_tier").Should().Be("VERY_HIGH");
        ItemDiscriminationHelper.TryExtractDouble(node, "itemDiscriminationA", "item_discrimination_a").Should().BeApproximately(1.85, 0.001);
        ItemDiscriminationHelper.TryExtractString(node, "discriminationReason", "discrimination_reason").Should().Be("Chống bấm máy Casio");
    }

    [Fact]
    public void PdfPigLocalExamParser_AssignsDefaultStandardDiscrimination()
    {
        string examText = """
        --- PAGE_1 ---
        Câu 1: Giá trị của $2 + 3$ là:
        A. 4
        B. 5
        C. 6
        D. 7
        """;

        var parsed = PdfPigLocalExamParser.ParseExamText(examText, "sample.pdf", 1);
        parsed.SingleQuestions.Should().HaveCount(1);
        parsed.SingleQuestions[0].DiscriminationTier.Should().Be("STANDARD");
        parsed.SingleQuestions[0].ItemDiscriminationA.Should().BeApproximately(1.20, 0.001);
    }
}

