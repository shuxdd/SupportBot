from datetime import datetime, timedelta

from app.db.models import MemoryEvent, UserProfile
from app.services.memory_service import (
    cleanup_expired_events,
    get_profile_staleness,
    EVENT_EXPIRY_DAYS,
    PROFILE_STALE_DAYS,
)


class TestCleanupExpiredEvents:
    def _create_event(self, db, customer, event_time, title="测试事件"):
        event = MemoryEvent(
            customer_id=customer.id,
            event_type="test",
            event_time=event_time,
            title=title,
            source_type="test",
        )
        db.add(event)
        db.commit()
        return event

    def test_deletes_old_events(self, db, customer):
        old_time = datetime.utcnow() - timedelta(days=EVENT_EXPIRY_DAYS + 1)
        self._create_event(db, customer, old_time, "旧事件")
        self._create_event(db, customer, datetime.utcnow(), "新事件")

        deleted = cleanup_expired_events(db, customer.id)
        assert deleted == 1

        remaining = db.query(MemoryEvent).filter_by(customer_id=customer.id).all()
        assert len(remaining) == 1
        assert remaining[0].title == "新事件"

    def test_keeps_recent_events(self, db, customer):
        recent_time = datetime.utcnow() - timedelta(days=10)
        self._create_event(db, customer, recent_time)

        deleted = cleanup_expired_events(db, customer.id)
        assert deleted == 0

    def test_custom_max_age(self, db, customer):
        five_days_ago = datetime.utcnow() - timedelta(days=5)
        self._create_event(db, customer, five_days_ago)

        deleted = cleanup_expired_events(db, customer.id, max_age_days=3)
        assert deleted == 1

        deleted = cleanup_expired_events(db, customer.id, max_age_days=10)
        assert deleted == 0


class TestGetProfileStaleness:
    def test_none_profile_returns_none(self):
        assert get_profile_staleness(None) is None

    def test_fresh_profile_returns_none(self):
        profile = UserProfile(refreshed_at=datetime.utcnow() - timedelta(days=5))
        assert get_profile_staleness(profile) is None

    def test_stale_profile_returns_warning(self):
        profile = UserProfile(
            refreshed_at=datetime.utcnow() - timedelta(days=PROFILE_STALE_DAYS + 10)
        )
        result = get_profile_staleness(profile)
        assert result is not None
        assert "未更新" in result

    def test_boundary_profile_returns_none(self):
        profile = UserProfile(
            refreshed_at=datetime.utcnow() - timedelta(days=PROFILE_STALE_DAYS - 1)
        )
        assert get_profile_staleness(profile) is None

    def test_no_refresh_date_returns_none(self):
        profile = UserProfile(refreshed_at=None)
        assert get_profile_staleness(profile) is None
