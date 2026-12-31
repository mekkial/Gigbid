import pytest

from agent.handoffs import Claim
from rag import verify

ECOM = {"id": "recommender", "type": "case_study", "date": "2024-01-01", "text": "# Product recommender\n\nClient industry: e-commerce. I delivered product recommender for a e-commerce client."}
FIN = {"id": "churn", "type": "code", "date": "2023-06-01", "text": "# Customer churn model\n\nClient industry: fintech. I delivered customer churn model for a fintech client."}
REPO = {"id": "repo", "type": "code", "date": "2023-06-01", "text": "# scraper\n\nA Python scraper with tests."}


def run(monkeypatch, text, ids, evidence, verdict="supported"):
    monkeypatch.setattr(verify, "chat_json", lambda *a, **k: verify._Claims(claims=[Claim(text=text, evidence_ids=ids, verdict=verdict)]))
    return verify.verify_claims("draft", evidence)[0].verdict


@pytest.mark.parametrize("text,ids,evidence", [
    ("Built a product recommender for a fintech client", ["recommender"], [ECOM, FIN]),   # another item's industry does not count
    ("Built a product recommender for a fintech client", [], [ECOM]),                     # no ids given: check everything
    ("Built a recommender for a real estate company", ["recommender"], [ECOM]),
])
def test_wrong_client_industry_is_unsupported(monkeypatch, text, ids, evidence):
    assert run(monkeypatch, text, ids, evidence) == "unsupported"


@pytest.mark.parametrize("text,ids,evidence", [
    ("Delivered a churn model for a fintech client", ["churn"], [ECOM, FIN]),
    ("Built a recommender for an ecommerce company", ["recommender"], [ECOM]),            # spelling differs
    ("Built a product recommender with PyTorch", ["recommender"], [ECOM]),                # no industry named
    ("Wrote a scraper for a retail client", ["repo"], [REPO]),                            # evidence is silent: leave it to the model
    ("Built a marketing dashboard", ["recommender"], [ECOM]),                             # a topic, not a client
])
def test_other_claims_keep_the_model_verdict(monkeypatch, text, ids, evidence):
    assert run(monkeypatch, text, ids, evidence) == "supported"
