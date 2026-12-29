import re

from dashboard import data, insights
from tests.helpers import FIXTURE

LEFTOVER = re.compile(r"\{|\}|\bnan\b|\bNone\b|\binf\b", re.IGNORECASE)


def test_insights_are_complete_sentences_without_placeholders():
    df = data.load(FIXTURE).orders
    narrow = df[(df["Region"] == "West") & (df["Category"] == "Technology")]
    for subset in (df, df[df["Region"] == "West"], df[df["Category"] == "Technology"], narrow):
        sentences = insights.generate(subset)
        assert 4 <= len(sentences) <= 6
        for sentence in sentences:
            assert not LEFTOVER.search(sentence), sentence
            assert sentence.endswith(".")


def test_insights_name_the_weakest_subcategory_from_the_data():
    df = data.load(FIXTURE).orders
    weakest = df.groupby("Sub-Category")["Profit"].sum().idxmin()
    assert weakest in insights.generate(df)[0]


def test_empty_selection_gives_a_message():
    df = data.load(FIXTURE).orders
    assert insights.generate(df.iloc[0:0]) == ["No orders match the current filters."]


def test_formatting_helpers():
    assert insights.money(-1234.4) == "-$1,234" and insights.money(5) == "$5"
    assert insights.pct(0.1234) == "12.3%"
