import json

import pytest

from dashboard import data, report
from tests.helpers import FIXTURE, ROOT


def test_render_fills_and_rejects_unknown_placeholders():
    assert report.render("a {{x}} b", {"x": "1"}) == "a 1 b"
    with pytest.raises(KeyError):
        report.render("{{missing}}", {})


def test_facts_cover_every_template_placeholder():
    facts = report.compute_facts(data.load(FIXTURE))
    template = (ROOT / report.TEMPLATE_PATH).read_text(encoding="utf-8")
    rendered = report.render(template, facts["text"])
    assert "{{" not in rendered and "nan" not in rendered


def test_committed_readme_matches_committed_facts():
    facts = json.loads((ROOT / report.FACTS_PATH).read_text(encoding="utf-8"))
    template = (ROOT / report.TEMPLATE_PATH).read_text(encoding="utf-8")
    readme = (ROOT / report.README_PATH).read_text(encoding="utf-8")
    assert readme == report.render(template, facts["text"])
