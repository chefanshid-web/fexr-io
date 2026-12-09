"""
tests/test_reviews_and_comments.py
----------------------------------
End-to-end tests for verified candidate reviews, nested comments,
HTML sanitization, public showcase aggregation, and Super-Admin moderation.
"""

from uuid import UUID, uuid4
from sqlalchemy.orm import Session

from models import ReviewComment, User, UserReview
from services.auth_service import create_access_token, get_password_hash


def _create_admin_headers(db_session: Session) -> tuple[User, dict[str, str]]:
    admin = User(
        email="chefanshid@gmail.com",
        hashed_password=get_password_hash("AdminPass123!"),
        role="admin",
        is_admin=True,
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    token = create_access_token(subject=str(admin.id))
    return admin, {"Authorization": f"Bearer {token}"}


def test_create_review_sanitization_and_validation(client, auth_headers):
    # Reject out-of-range rating
    bad_resp = client.post(
        "/api/v1/community/reviews",
        json={
            "display_name": "Sara M.",
            "target_role": "Product Manager",
            "city": "Dubai",
            "rating": 6,
            "comment_text": "Great tailored CV pack for Dubai hiring managers.",
        },
        headers=auth_headers,
    )
    assert bad_resp.status_code == 422

    # Reject empty/tag-only review after sanitization
    script_only_resp = client.post(
        "/api/v1/community/reviews",
        json={
            "display_name": "Sara M.",
            "target_role": "Product Manager",
            "city": "Dubai",
            "rating": 5,
            "comment_text": "<script>alert(1)</script>",
        },
        headers=auth_headers,
    )
    assert script_only_resp.status_code == 422

    # Valid review strips HTML tags and defaults is_featured to False
    ok_resp = client.post(
        "/api/v1/community/reviews",
        json={
            "display_name": "<b>Sara M.</b>",
            "target_role": "Product Manager",
            "city": "Dubai",
            "rating": 5,
            "comment_text": "<script>xss()</script>Landed <b>3 interviews</b> in Dubai within two weeks.",
        },
        headers=auth_headers,
    )
    assert ok_resp.status_code == 201
    data = ok_resp.json()
    assert data["display_name"] == "Sara M."
    assert data["target_role"] == "Product Manager"
    assert data["city"] == "Dubai"
    assert data["rating"] == 5
    assert data["is_featured"] is False
    assert "<script>" not in data["comment_text"]
    assert "<b>" not in data["comment_text"]
    assert "Landed 3 interviews in Dubai within two weeks." == data["comment_text"]


def test_nested_comments_and_missing_review(client, db_session, auth_headers):
    create_resp = client.post(
        "/api/v1/community/reviews",
        json={
            "display_name": "Omar R.",
            "target_role": "Data Analyst",
            "city": "Riyadh",
            "rating": 4,
            "comment_text": "ATS keywords matched Riyadh fintech roles cleanly.",
        },
        headers=auth_headers,
    )
    assert create_resp.status_code == 201
    review_id = create_resp.json()["id"]

    # Non-existent review returns 404
    missing_resp = client.post(
        f"/api/v1/community/reviews/{uuid4()}/comments",
        json={"comment_text": "Helpful insight!"},
        headers=auth_headers,
    )
    assert missing_resp.status_code == 404

    # Post reply as candidate
    reply_resp = client.post(
        f"/api/v1/community/reviews/{review_id}/comments",
        json={"display_name": "Layla H.", "comment_text": "<b>Agree</b>, mock interviews boosted confidence."},
        headers=auth_headers,
    )
    assert reply_resp.status_code == 201
    reply_data = reply_resp.json()
    assert reply_data["display_name"] == "Layla H."
    assert "<b>" not in reply_data["comment_text"]
    assert "Agree" in reply_data["comment_text"]
    assert "mock interviews boosted confidence." in reply_data["comment_text"]
    assert reply_data["role_badge"] is None

    # Admin reply shows Super-Admin badge
    _, admin_headers = _create_admin_headers(db_session)
    admin_reply = client.post(
        f"/api/v1/community/reviews/{review_id}/comments",
        json={"display_name": "Platform Team", "comment_text": "Thanks for sharing constructive feedback!"},
        headers=admin_headers,
    )
    assert admin_reply.status_code == 201
    assert admin_reply.json()["role_badge"] == "Super-Admin"

    # Verify nested comments returned on GET /api/v1/community/reviews
    feed_resp = client.get("/api/v1/community/reviews", headers=auth_headers)
    assert feed_resp.status_code == 200
    feed = feed_resp.json()
    assert len(feed) == 1
    assert len(feed[0]["comments"]) == 2


def test_public_featured_reviews_and_admin_moderation(client, db_session, auth_headers):
    # Create two reviews: 5-star and 3-star
    r1 = client.post(
        "/api/v1/community/reviews",
        json={
            "display_name": "Tariq A.",
            "target_role": "Civil Engineer",
            "city": "Abu Dhabi",
            "rating": 5,
            "comment_text": "White-label cover letter helped me get shortlisted.",
        },
        headers=auth_headers,
    ).json()

    r2 = client.post(
        "/api/v1/community/reviews",
        json={
            "display_name": "Nadia F.",
            "target_role": "HR Specialist",
            "city": "Doha",
            "rating": 3,
            "comment_text": "Good start, looking forward to more Doha listings.",
        },
        headers=auth_headers,
    ).json()

    # Non-admin user cannot feature or delete reviews
    forbidden_feature = client.patch(
        f"/api/v1/admin/reviews/{r1['id']}/feature",
        json={"is_featured": True},
        headers=auth_headers,
    )
    assert forbidden_feature.status_code == 403

    forbidden_delete = client.delete(
        f"/api/v1/admin/reviews/{r2['id']}",
        headers=auth_headers,
    )
    assert forbidden_delete.status_code == 403

    # Admin features r1
    _, admin_headers = _create_admin_headers(db_session)
    list_admin = client.get("/api/v1/admin/reviews", headers=admin_headers)
    assert list_admin.status_code == 200
    assert len(list_admin.json()) == 2

    feat_resp = client.patch(
        f"/api/v1/admin/reviews/{r1['id']}/feature",
        json={"is_featured": True},
        headers=admin_headers,
    )
    assert feat_resp.status_code == 200
    assert feat_resp.json()["is_featured"] is True

    # Public endpoint aggregates all ratings (avg 4.0) and serves featured reviews
    pub_resp = client.get("/api/v1/public/reviews")
    assert pub_resp.status_code == 200
    pub_data = pub_resp.json()
    assert pub_data["total_reviews"] == 2
    assert pub_data["featured_count"] == 1
    assert pub_data["average_rating"] == 4.0
    assert len(pub_data["reviews"]) == 1
    assert pub_data["reviews"][0]["id"] == r1["id"]

    # Add a nested comment to r2, then delete r2 as admin and verify cascade deletion
    c_resp = client.post(
        f"/api/v1/community/reviews/{r2['id']}/comments",
        json={"comment_text": "Doha roles update daily."},
        headers=auth_headers,
    )
    assert c_resp.status_code == 201

    del_resp = client.delete(f"/api/v1/admin/reviews/{r2['id']}", headers=admin_headers)
    assert del_resp.status_code == 200
    assert del_resp.json() == {"deleted": True, "review_id": r2["id"]}

    assert db_session.query(UserReview).filter(UserReview.id == UUID(r2["id"])).first() is None
    assert db_session.query(ReviewComment).filter(ReviewComment.review_id == UUID(r2["id"])).count() == 0
