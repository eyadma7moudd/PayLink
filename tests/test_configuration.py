from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from src.audit.service import record
from src.configuration.service import ConfigurationService


def test_record_creates_audit_log():
    db = MagicMock()
    actor_id = uuid4()

    result = record(
        db,
        action="CONFIG_UPDATED",
        entity_type="CONFIG_SETTING",
        entity_id="MAX_PAYMENT_LIMIT",
        actor_id=actor_id,
        details={"setting_key": "MAX_PAYMENT_LIMIT"},
    )

    assert result.action == "CONFIG_UPDATED"
    assert result.entity_type == "CONFIG_SETTING"
    assert result.entity_id == "MAX_PAYMENT_LIMIT"
    assert result.actor_id == actor_id
    assert result.details == {
        "setting_key": "MAX_PAYMENT_LIMIT",
    }

    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()
    db.commit.assert_not_called()


def test_record_supports_system_actions_without_actor():
    db = MagicMock()

    result = record(
        db,
        action="SYSTEM_ACTION",
        entity_type="CONFIG_SETTING",
    )

    assert result.actor_id is None
    assert result.entity_id is None

    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()
    db.commit.assert_not_called()


def test_record_converts_uuid_entity_id_to_string():
    db = MagicMock()
    entity_id = uuid4()

    result = record(
        db,
        action="PAYMENT_UPDATED",
        entity_type="PAYMENT",
        entity_id=entity_id,
    )

    assert result.entity_id == str(entity_id)


@patch("src.configuration.service.record")
@patch("src.configuration.service.repository.create_or_update_setting")
def test_set_setting_creates_audit_record(
    mock_create_setting,
    mock_record,
):
    db = MagicMock()
    admin_id = uuid4()

    setting = MagicMock()
    setting.setting_key = "MAX_PAYMENT_LIMIT"
    setting.setting_value = "5000"

    mock_create_setting.return_value = setting

    service = ConfigurationService(db)

    result = service.set_setting(
        setting_key="max_payment_limit",
        setting_value="5000",
        updated_by=admin_id,
    )

    assert result is setting

    mock_record.assert_called_once_with(
        db,
        action="CONFIG_UPDATED",
        entity_type="CONFIG_SETTING",
        entity_id="MAX_PAYMENT_LIMIT",
        actor_id=admin_id,
        details={"setting_key": "MAX_PAYMENT_LIMIT"},
    )

    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(setting)


@patch(
    "src.configuration.service.record",
    side_effect=RuntimeError("Audit database error"),
)
@patch("src.configuration.service.repository.create_or_update_setting")
def test_set_setting_does_not_commit_when_audit_fails(
    mock_create_setting,
    mock_record,
):
    db = MagicMock()
    setting = MagicMock()

    mock_create_setting.return_value = setting

    service = ConfigurationService(db)

    with pytest.raises(RuntimeError, match="Audit database error"):
        service.set_setting(
            setting_key="MAX_PAYMENT_LIMIT",
            setting_value="5000",
            updated_by=uuid4(),
        )

    db.commit.assert_not_called()
    db.refresh.assert_not_called()
    db.rollback.assert_called_once()