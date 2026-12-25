from fastapi import Response
import pytest

from api.v1.payments import payment_methods
from services.payment_service import settings


@pytest.mark.parametrize("key,secret,expected", [
    ("sk_live_example", "", []),
    ("sk_test_example", "whsec_example", []),
    ("sk_live_example", "whsec_example", ["stripe"]),
])
def test_methods_filter_unavailable_gateways(monkeypatch, key, secret, expected):
    monkeypatch.setattr(settings, "STRIPE_SECRET_KEY", key)
    monkeypatch.setattr(settings, "STRIPE_WEBHOOK_SECRET", secret)
    monkeypatch.setattr(settings, "DODO_API_KEY", "")
    monkeypatch.setattr(settings, "TAP_API_KEY", "")
    response = Response()
    assert payment_methods("tier_cv_download_10", response) == {"providers": expected}
    assert response.headers["cache-control"] == "no-store"


def test_dodo_requires_specific_live_product(monkeypatch):
    for name, value in dict(STRIPE_SECRET_KEY="", TAP_API_KEY="", DODO_API_KEY="example",
                            DODO_WEBHOOK_SECRET="example", DODO_ENVIRONMENT="live_mode",
                            DODO_PRODUCT_SINGLE="pdt_example", DODO_PRODUCT_BUNDLE="").items():
        monkeypatch.setattr(settings, name, value)
    assert payment_methods("tier_cv_download_10", Response()) == {"providers": ["dodo"]}
    assert payment_methods("tier_bundle_with_manager_20", Response()) == {"providers": []}
