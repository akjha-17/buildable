"""The code check before the critic (D26): no model, so it can be tested exactly."""

from app.agents.pipeline import check_draft, citations


def state(**draft):
    return {
        "passages_water": [{"passage_id": "midc-water-rates-2025#c1"}],
        "tool_numbers_water": {"water_demand.typical_mld": 2.4},
        "water_out": {"water_supply": [{"claim": "MIDC supply", "status": "documented", "url": "https://example.org", "passage_id": "midc-water-rates-2025#c1"}]},
        "community_out": {"concerns": [{"id": "c1", "concern": "water rationing"}]},
        "draft": {"verdict_reasons": [], "commitments": [], "open_questions": [], **draft},
    }


def checks(s):
    return [p["check"] for p in check_draft(s)]


def test_a_supported_draft_passes():
    s = state(verdict_reasons=["Typical demand is 2.4 MLD [water_demand]; MIDC supplies the estate [midc-water-rates-2025#c1]."],
              commitments=[{"commitment": "Use only treated wastewater", "answers_concern": "c1"}])
    assert check_draft(s) == []


def test_citations_are_read_one_text_at_a_time():
    assert citations(["a [x#c1, y#c2]", "b [site_facts]"]) == {"x#c1", "y#c2", "site_facts"}


def test_a_passage_no_search_returned_is_caught():
    assert checks(state(verdict_reasons=["Supply is assured [made-up-doc#c9]."])) == ["Cited passage was retrieved"]


def test_a_number_no_tool_returned_is_caught():
    assert checks(state(verdict_reasons=["Demand is 7.5 MLD [water_demand]."])) == ["Numbers come from tools"]


def test_a_number_quoted_from_the_cited_passage_passes():
    s = state(verdict_reasons=["The zone extends 1.00 km to 9.00 km [esz-draft#c2]."])
    s["passages_policy"] = [{"passage_id": "esz-draft#c2", "text": "an extent of 1 km to 9 km around the sanctuary"}]
    assert check_draft(s) == []
    s["draft"]["verdict_reasons"] = ["The zone extends 1.00 km to 12.50 km [esz-draft#c2]."]
    assert checks(s) == ["Numbers come from tools"]


def test_a_promise_must_answer_a_found_concern():
    s = state(commitments=[{"commitment": "Plant trees", "answers_concern": "c7"}])
    assert checks(s) == ["Each promise answers a found concern"]


def test_documented_water_needs_a_url():
    s = state()
    s["water_out"]["water_supply"][0]["url"] = ""
    assert checks(s) == ["Documented water sources have a URL"]


def test_no_reason_rests_on_opposition():
    """Framing rule 1: concerns are things to address, never a reason for or against a site."""
    s = state(verdict_reasons=["Intense local community opposition makes the site risky [midc-water-rates-2025#c1]."])
    assert checks(s) == ["No reason rests on opposition"]
    s = state(verdict_reasons=["Residents protested water use near Thane [midc-water-rates-2025#c1]."])
    assert checks(s) == ["No reason rests on opposition"]
    # Naming the concern itself is fine
    assert check_draft(state(verdict_reasons=["Residents are concerned about water rationing [midc-water-rates-2025#c1]."])) == []
