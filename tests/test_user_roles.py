import pytest
from models import User, Profile, JobApplication

def test_user_role_and_free_unlock_defaults(db_session):
    user = User(email="applicant@gmail.com", credits=0)
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    
    assert hasattr(user, "role"), "User must have 'role' column"
    assert user.role == "user", "User role must default to 'user'"
    assert hasattr(user, "free_unlocks_used"), "User must have 'free_unlocks_used' column"
    assert user.free_unlocks_used == 0, "free_unlocks_used must default to 0"
    assert not user.is_admin, "Regular user must not be admin"

def test_admin_email_sets_admin_role_property(db_session):
    admin_user = User(email="chefanshid@gmail.com", role="admin", credits=0)
    db_session.add(admin_user)
    db_session.commit()
    db_session.refresh(admin_user)
    
    assert admin_user.is_admin is True

def test_admin_prefix_email_does_not_escalate(db_session):
    """Security regression: 'admin'-prefixed emails must NOT gain admin or credits."""
    from api.deps import guarantee_superuser_if_admin_email

    for email in ("admin@gmail.com", "admin@flexir.ai", "admin.x@example.com", "administrator@gmail.com"):
        user = User(email=email, credits=0)
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)

        assert user.is_admin is False, f"{email} must not be treated as admin"
        assert user.is_superuser is False, f"{email} must not be superuser"

        # The per-request guarantee must not promote prefix-matching users either
        promoted = guarantee_superuser_if_admin_email(user, db_session)
        assert promoted.is_superuser is False
        assert (promoted.vacancy_credits or 0) < 9999, f"{email} must not receive 9999 credits"

def test_profile_photo_data_attribute(db_session):
    user = User(email="photo_test@gmail.com", credits=0)
    db_session.add(user)
    db_session.commit()
    
    profile = Profile(user_id=user.id, first_name="John", last_name="Doe", photo_data="data:image/png;base64,mock")
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)
    
    assert hasattr(profile, "photo_data"), "Profile must have photo_data column"
    assert profile.photo_data == "data:image/png;base64,mock"
