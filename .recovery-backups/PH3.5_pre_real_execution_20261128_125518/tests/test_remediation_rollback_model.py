from backend.app.db.remediation_rollback import RemediationRollbackRecord


def test_rollback_table_name():
    assert RemediationRollbackRecord.__tablename__ == "remediation_rollback_records"


def test_rollback_primary_key():
    column = RemediationRollbackRecord.__table__.c.rollback_id
    assert column.primary_key is True


def test_rollback_execution_id_is_required_and_unique():
    table = RemediationRollbackRecord.__table__
    column = table.c.execution_id

    assert column.nullable is False
    assert any(
        constraint.name == "uq_rollback_execution"
        for constraint in table.constraints
    )


def test_rollback_idempotency_key_is_required_and_unique():
    table = RemediationRollbackRecord.__table__
    column = table.c.idempotency_key

    assert column.nullable is False
    assert any(
        constraint.name == "uq_rollback_idempotency_key"
        for constraint in table.constraints
    )


def test_rollback_foreign_keys_use_restrict():
    table = RemediationRollbackRecord.__table__

    execution_fk = next(iter(table.c.execution_id.foreign_keys))
    verification_fk = next(iter(table.c.verification_id.foreign_keys))

    assert execution_fk.target_fullname == (
        "remediation_execution_records.execution_id"
    )
    assert execution_fk.ondelete == "RESTRICT"

    assert verification_fk.target_fullname == (
        "health_verification_records.verification_id"
    )
    assert verification_fk.ondelete == "RESTRICT"


def test_rollback_status_constraint_exists():
    table = RemediationRollbackRecord.__table__

    constraint = next(
        constraint
        for constraint in table.constraints
        if constraint.name == "ck_rollback_status"
    )

    assert "PENDING" in str(constraint.sqltext)
    assert "AUTHORIZED" in str(constraint.sqltext)
    assert "RUNNING" in str(constraint.sqltext)
    assert "SUCCEEDED" in str(constraint.sqltext)
    assert "FAILED" in str(constraint.sqltext)
    assert "CANCELLED" in str(constraint.sqltext)


def test_rollback_authorization_audit_fields_exist():
    table = RemediationRollbackRecord.__table__

    assert "authorized_by" in table.c
    assert "authorized_at" in table.c
    assert table.c.authorized_by.nullable is True
    assert table.c.authorized_at.nullable is True


def test_rollback_result_and_error_fields_exist():
    table = RemediationRollbackRecord.__table__

    assert "result" in table.c
    assert "error_code" in table.c
    assert "error_message" in table.c


def test_rollback_indexes_exist():
    index_names = {
        index.name for index in RemediationRollbackRecord.__table__.indexes
    }

    assert "ix_rollback_incident_id" in index_names
    assert "ix_rollback_verification_id" in index_names
    assert "ix_rollback_status" in index_names
    assert "ix_rollback_requested_at" in index_names
