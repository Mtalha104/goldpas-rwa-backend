"""Unit tests for public explorer privacy scrubbing."""

from backend.src.platform.chain_explorer.public_routes import mask_email, scrub


def test_mask_email_hides_identity_but_keeps_domain():
    assert mask_email("investor1@goldpas.pk") == "i•••@goldpas.pk"
    assert mask_email("Registered by maker@goldpas.pk today") == "Registered by m•••@goldpas.pk today"
    assert mask_email("no email here") == "no email here"


def test_scrub_masks_nested_structures():
    data = {
        "actor_email": "checker@goldpas.pk",
        "lifecycle": [{"actor": "treasury@goldpas.pk", "detail": "ok"}],
        "amount_grams": "1.0",
        "block": 12,
    }
    out = scrub(data)
    assert out["actor_email"] == "c•••@goldpas.pk"
    assert out["lifecycle"][0]["actor"] == "t•••@goldpas.pk"
    assert out["amount_grams"] == "1.0"
    assert out["block"] == 12
