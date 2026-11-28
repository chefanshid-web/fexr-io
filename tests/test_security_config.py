import os
import pytest

def test_security_settings_defaults(monkeypatch):
    monkeypatch.delenv("JSEARCH_API_KEY", raising=False)
    monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("ACCESS_TOKEN_EXPIRE_MINUTES", raising=False)
    
    from config import Settings
    s = Settings(_env_file=None)
    assert s.JSEARCH_API_KEY == "", "JSEARCH_API_KEY must not have hardcoded secret default"
    assert s.ACCESS_TOKEN_EXPIRE_MINUTES == 60, "Access token expiry must be reduced to 60 minutes"
    assert hasattr(s, "ADMIN_EMAIL"), "ADMIN_EMAIL must exist on Settings"
    assert s.ADMIN_EMAIL == "chefanshid@gmail.com", "ADMIN_EMAIL default must be chefanshid@gmail.com"
