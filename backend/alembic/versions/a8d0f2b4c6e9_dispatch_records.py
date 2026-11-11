"""dispatch D2: shifts, plans, assignments, trips, delays and phone sync

Revision ID: a8d0f2b4c6e9
Revises: f7c9e1a3b5d8
Create Date: 2026-11-11

Mine Dispatch V1, Phase D2 (tech plan section 2.2-2.4, migration DM2).
Only the new Dispatch tables: nothing else in the schema changes.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a8d0f2b4c6e9"
down_revision: Union[str, Sequence[str], None] = "f7c9e1a3b5d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('dispatch_devices',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('device_id', sa.String(length=64), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('user_name', sa.String(length=255), nullable=True),
    sa.Column('label', sa.String(length=120), nullable=True),
    sa.Column('app_version', sa.String(length=30), nullable=True),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_sync_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('pending_reported', sa.Integer(), nullable=True),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('company_id', 'mine_id', 'device_id', name='uq_dispatch_devices_tenant_device')
    )
    op.create_index(op.f('ix_dispatch_devices_id'), 'dispatch_devices', ['id'], unique=False)
    op.create_index('ix_dispatch_devices_tenant', 'dispatch_devices', ['company_id', 'mine_id'], unique=False)
    op.create_table('dispatch_sync_conflicts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('op_client_uuid', sa.String(length=64), nullable=False),
    sa.Column('device_id', sa.String(length=64), nullable=True),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('record_type', sa.String(length=20), nullable=False),
    sa.Column('record_id', sa.Integer(), nullable=True),
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('detail', sa.JSON(), nullable=False),
    sa.Column('status', sa.String(length=10), nullable=False),
    sa.Column('resolution', sa.String(length=20), nullable=True),
    sa.Column('resolved_by_name', sa.String(length=255), nullable=True),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dispatch_sync_conflicts_id'), 'dispatch_sync_conflicts', ['id'], unique=False)
    op.create_index('ix_dispatch_sync_conflicts_tenant_status', 'dispatch_sync_conflicts', ['company_id', 'mine_id', 'status'], unique=False)
    op.create_table('dispatch_sync_ops',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('client_uuid', sa.String(length=64), nullable=False),
    sa.Column('device_id', sa.String(length=64), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=True),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('op_type', sa.String(length=30), nullable=False),
    sa.Column('device_time', sa.DateTime(timezone=True), nullable=True),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('result', sa.String(length=20), nullable=False),
    sa.Column('response', sa.JSON(), nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('company_id', 'mine_id', 'client_uuid', name='uq_dispatch_sync_ops_tenant_client_uuid')
    )
    op.create_index('ix_dispatch_sync_ops_device', 'dispatch_sync_ops', ['company_id', 'mine_id', 'device_id'], unique=False)
    op.create_index(op.f('ix_dispatch_sync_ops_id'), 'dispatch_sync_ops', ['id'], unique=False)
    op.create_table('dispatch_shifts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('pattern_id', sa.Integer(), nullable=False),
    sa.Column('crew_id', sa.Integer(), nullable=True),
    sa.Column('shift_date', sa.Date(), nullable=False),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ends_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('supervisor_user_id', sa.Integer(), nullable=True),
    sa.Column('supervisor_name', sa.String(length=255), nullable=True),
    sa.Column('dispatcher_user_id', sa.Integer(), nullable=True),
    sa.Column('dispatcher_name', sa.String(length=255), nullable=True),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['crew_id'], ['dispatch_crews.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['pattern_id'], ['dispatch_shift_patterns.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('company_id', 'mine_id', 'pattern_id', 'shift_date', name='uq_dispatch_shifts_tenant_pattern_date')
    )
    op.create_index(op.f('ix_dispatch_shifts_id'), 'dispatch_shifts', ['id'], unique=False)
    op.create_index('ix_dispatch_shifts_tenant', 'dispatch_shifts', ['company_id', 'mine_id'], unique=False)
    op.create_index('ix_dispatch_shifts_time', 'dispatch_shifts', ['company_id', 'mine_id', 'starts_at'], unique=False)
    op.create_table('dispatch_assignments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('shift_id', sa.Integer(), nullable=False),
    sa.Column('truck_equipment_id', sa.Integer(), nullable=False),
    sa.Column('loader_equipment_id', sa.Integer(), nullable=True),
    sa.Column('route_id', sa.Integer(), nullable=True),
    sa.Column('material_id', sa.Integer(), nullable=True),
    sa.Column('dump_point_id', sa.Integer(), nullable=True),
    sa.Column('valid_from', sa.DateTime(timezone=True), nullable=False),
    sa.Column('valid_to', sa.DateTime(timezone=True), nullable=True),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('suggestion_id', sa.Integer(), nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('created_by_user_id', sa.Integer(), nullable=True),
    sa.Column('created_by_name', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['dump_point_id'], ['dispatch_points.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['loader_equipment_id'], ['equipment.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['material_id'], ['dispatch_materials.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['route_id'], ['dispatch_routes.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['shift_id'], ['dispatch_shifts.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['truck_equipment_id'], ['equipment.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dispatch_assignments_id'), 'dispatch_assignments', ['id'], unique=False)
    op.create_index('ix_dispatch_assignments_tenant', 'dispatch_assignments', ['company_id', 'mine_id'], unique=False)
    op.create_index('ix_dispatch_assignments_truck', 'dispatch_assignments', ['shift_id', 'truck_equipment_id', 'valid_from'], unique=False)
    op.create_table('dispatch_delays',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('shift_id', sa.Integer(), nullable=False),
    sa.Column('equipment_id', sa.Integer(), nullable=False),
    sa.Column('group_uuid', sa.String(length=64), nullable=True),
    sa.Column('reason_id', sa.Integer(), nullable=False),
    sa.Column('category', sa.String(length=20), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('recorded_by_user_id', sa.Integer(), nullable=True),
    sa.Column('recorded_by_name', sa.String(length=255), nullable=True),
    sa.Column('device_id', sa.String(length=64), nullable=True),
    sa.Column('client_uuid', sa.String(length=64), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('flags', sa.JSON(), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('maintenance_notified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('maintenance_ack_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('maintenance_ack_by_name', sa.String(length=255), nullable=True),
    sa.Column('expected_ready_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['equipment_id'], ['equipment.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['reason_id'], ['dispatch_delay_reasons.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['shift_id'], ['dispatch_shifts.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('company_id', 'mine_id', 'client_uuid', name='uq_dispatch_delays_tenant_client_uuid')
    )
    op.create_index('ix_dispatch_delays_equipment_time', 'dispatch_delays', ['equipment_id', 'started_at'], unique=False)
    op.create_index(op.f('ix_dispatch_delays_id'), 'dispatch_delays', ['id'], unique=False)
    op.create_index('ix_dispatch_delays_tenant_shift', 'dispatch_delays', ['company_id', 'mine_id', 'shift_id'], unique=False)
    op.create_table('dispatch_shift_plans',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('shift_id', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('copied_from_plan_id', sa.Integer(), nullable=True),
    sa.Column('saved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('published_by_user_id', sa.Integer(), nullable=True),
    sa.Column('published_by_name', sa.String(length=255), nullable=True),
    sa.Column('checks', sa.JSON(), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['shift_id'], ['dispatch_shifts.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('shift_id', 'version', name='uq_dispatch_shift_plans_shift_version')
    )
    op.create_index(op.f('ix_dispatch_shift_plans_id'), 'dispatch_shift_plans', ['id'], unique=False)
    op.create_index('ix_dispatch_shift_plans_tenant', 'dispatch_shift_plans', ['company_id', 'mine_id'], unique=False)
    op.create_table('dispatch_delay_revisions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('delay_id', sa.Integer(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('before', sa.JSON(), nullable=False),
    sa.Column('after', sa.JSON(), nullable=False),
    sa.Column('changed_by_user_id', sa.Integer(), nullable=True),
    sa.Column('changed_by_name', sa.String(length=255), nullable=True),
    sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('channel', sa.String(length=20), nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['delay_id'], ['dispatch_delays.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_dispatch_delay_revisions_delay', 'dispatch_delay_revisions', ['delay_id'], unique=False)
    op.create_index(op.f('ix_dispatch_delay_revisions_id'), 'dispatch_delay_revisions', ['id'], unique=False)
    op.create_index('ix_dispatch_delay_revisions_tenant', 'dispatch_delay_revisions', ['company_id', 'mine_id'], unique=False)
    op.create_table('dispatch_plan_items',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('plan_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('reason_id', sa.Integer(), nullable=True),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ends_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('scope', sa.String(length=10), nullable=False),
    sa.Column('equipment_ids', sa.JSON(), nullable=True),
    sa.Column('text', sa.Text(), nullable=True),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['plan_id'], ['dispatch_shift_plans.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['reason_id'], ['dispatch_delay_reasons.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dispatch_plan_items_id'), 'dispatch_plan_items', ['id'], unique=False)
    op.create_index('ix_dispatch_plan_items_tenant', 'dispatch_plan_items', ['company_id', 'mine_id'], unique=False)
    op.create_table('dispatch_plan_loaders',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('plan_id', sa.Integer(), nullable=False),
    sa.Column('loader_equipment_id', sa.Integer(), nullable=False),
    sa.Column('operator_name', sa.String(length=255), nullable=True),
    sa.Column('operator_user_id', sa.Integer(), nullable=True),
    sa.Column('checker_user_id', sa.Integer(), nullable=True),
    sa.Column('checker_name', sa.String(length=255), nullable=True),
    sa.Column('load_point_id', sa.Integer(), nullable=True),
    sa.Column('material_id', sa.Integer(), nullable=True),
    sa.Column('dump_point_id', sa.Integer(), nullable=True),
    sa.Column('route_id', sa.Integer(), nullable=True),
    sa.Column('planned_trips', sa.Integer(), nullable=True),
    sa.Column('planned_loads_per_hour', sa.Numeric(precision=6, scale=2), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['dump_point_id'], ['dispatch_points.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['load_point_id'], ['dispatch_points.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['loader_equipment_id'], ['equipment.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['material_id'], ['dispatch_materials.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['plan_id'], ['dispatch_shift_plans.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['route_id'], ['dispatch_routes.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('plan_id', 'loader_equipment_id', name='uq_dispatch_plan_loaders_plan_loader')
    )
    op.create_index(op.f('ix_dispatch_plan_loaders_id'), 'dispatch_plan_loaders', ['id'], unique=False)
    op.create_index('ix_dispatch_plan_loaders_tenant', 'dispatch_plan_loaders', ['company_id', 'mine_id'], unique=False)
    op.create_table('dispatch_trips',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('shift_id', sa.Integer(), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('truck_equipment_id', sa.Integer(), nullable=False),
    sa.Column('loader_equipment_id', sa.Integer(), nullable=False),
    sa.Column('load_point_id', sa.Integer(), nullable=True),
    sa.Column('material_id', sa.Integer(), nullable=False),
    sa.Column('dump_point_id', sa.Integer(), nullable=True),
    sa.Column('route_id', sa.Integer(), nullable=True),
    sa.Column('driver_name', sa.String(length=255), nullable=True),
    sa.Column('driver_user_id', sa.Integer(), nullable=True),
    sa.Column('assignment_id', sa.Integer(), nullable=True),
    sa.Column('loaded_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('dumped_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('closed_by', sa.String(length=30), nullable=True),
    sa.Column('lifecycle', sa.String(length=10), nullable=False),
    sa.Column('nominal_t', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('load_factor_id', sa.Integer(), nullable=True),
    sa.Column('weighed_t', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('weighed_source', sa.String(length=30), nullable=True),
    sa.Column('weighed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('recorded_by_user_id', sa.Integer(), nullable=True),
    sa.Column('recorded_by_name', sa.String(length=255), nullable=True),
    sa.Column('device_id', sa.String(length=64), nullable=True),
    sa.Column('client_uuid', sa.String(length=64), nullable=True),
    sa.Column('device_loaded_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('received_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('import_batch_id', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('flags', sa.JSON(), nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('prev_trip_id', sa.Integer(), nullable=True),
    sa.Column('cycle_min', sa.Numeric(precision=7, scale=2), nullable=True),
    sa.Column('cycle_spans_delay', sa.Boolean(), nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['assignment_id'], ['dispatch_assignments.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['dump_point_id'], ['dispatch_points.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['load_factor_id'], ['dispatch_load_factors.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['load_point_id'], ['dispatch_points.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['loader_equipment_id'], ['equipment.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['material_id'], ['dispatch_materials.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['route_id'], ['dispatch_routes.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['shift_id'], ['dispatch_shifts.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['truck_equipment_id'], ['equipment.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('company_id', 'mine_id', 'client_uuid', name='uq_dispatch_trips_tenant_client_uuid')
    )
    op.create_index(op.f('ix_dispatch_trips_id'), 'dispatch_trips', ['id'], unique=False)
    op.create_index('ix_dispatch_trips_loader_time', 'dispatch_trips', ['loader_equipment_id', 'loaded_at'], unique=False)
    op.create_index('ix_dispatch_trips_tenant_shift', 'dispatch_trips', ['company_id', 'mine_id', 'shift_id'], unique=False)
    op.create_index('ix_dispatch_trips_truck_time', 'dispatch_trips', ['truck_equipment_id', 'loaded_at'], unique=False)
    op.create_table('dispatch_plan_trucks',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('plan_loader_id', sa.Integer(), nullable=False),
    sa.Column('truck_equipment_id', sa.Integer(), nullable=False),
    sa.Column('driver_name', sa.String(length=255), nullable=True),
    sa.Column('driver_user_id', sa.Integer(), nullable=True),
    sa.Column('uncertain', sa.Boolean(), nullable=False),
    sa.Column('uncertain_note', sa.String(length=255), nullable=True),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['plan_loader_id'], ['dispatch_plan_loaders.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['truck_equipment_id'], ['equipment.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('plan_loader_id', 'truck_equipment_id', name='uq_dispatch_plan_trucks_line_truck')
    )
    op.create_index(op.f('ix_dispatch_plan_trucks_id'), 'dispatch_plan_trucks', ['id'], unique=False)
    op.create_index('ix_dispatch_plan_trucks_tenant', 'dispatch_plan_trucks', ['company_id', 'mine_id'], unique=False)
    op.create_table('dispatch_trip_events',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('trip_id', sa.Integer(), nullable=True),
    sa.Column('truck_equipment_id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('client_uuid', sa.String(length=64), nullable=True),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['trip_id'], ['dispatch_trips.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['truck_equipment_id'], ['equipment.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('company_id', 'mine_id', 'client_uuid', name='uq_dispatch_trip_events_tenant_client_uuid')
    )
    op.create_index(op.f('ix_dispatch_trip_events_id'), 'dispatch_trip_events', ['id'], unique=False)
    op.create_index('ix_dispatch_trip_events_tenant', 'dispatch_trip_events', ['company_id', 'mine_id'], unique=False)
    op.create_index('ix_dispatch_trip_events_truck_time', 'dispatch_trip_events', ['truck_equipment_id', 'at'], unique=False)
    op.create_table('dispatch_trip_revisions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('trip_id', sa.Integer(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('before', sa.JSON(), nullable=False),
    sa.Column('after', sa.JSON(), nullable=False),
    sa.Column('changed_by_user_id', sa.Integer(), nullable=True),
    sa.Column('changed_by_name', sa.String(length=255), nullable=True),
    sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('channel', sa.String(length=20), nullable=False),
    sa.Column('company_id', sa.Integer(), nullable=False),
    sa.Column('mine_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['mine_id'], ['mine_settings.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['trip_id'], ['dispatch_trips.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dispatch_trip_revisions_id'), 'dispatch_trip_revisions', ['id'], unique=False)
    op.create_index('ix_dispatch_trip_revisions_tenant', 'dispatch_trip_revisions', ['company_id', 'mine_id'], unique=False)
    op.create_index('ix_dispatch_trip_revisions_trip', 'dispatch_trip_revisions', ['trip_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_dispatch_trip_revisions_trip', table_name='dispatch_trip_revisions')
    op.drop_index('ix_dispatch_trip_revisions_tenant', table_name='dispatch_trip_revisions')
    op.drop_index(op.f('ix_dispatch_trip_revisions_id'), table_name='dispatch_trip_revisions')
    op.drop_table('dispatch_trip_revisions')
    op.drop_index('ix_dispatch_trip_events_truck_time', table_name='dispatch_trip_events')
    op.drop_index('ix_dispatch_trip_events_tenant', table_name='dispatch_trip_events')
    op.drop_index(op.f('ix_dispatch_trip_events_id'), table_name='dispatch_trip_events')
    op.drop_table('dispatch_trip_events')
    op.drop_index('ix_dispatch_plan_trucks_tenant', table_name='dispatch_plan_trucks')
    op.drop_index(op.f('ix_dispatch_plan_trucks_id'), table_name='dispatch_plan_trucks')
    op.drop_table('dispatch_plan_trucks')
    op.drop_index('ix_dispatch_trips_truck_time', table_name='dispatch_trips')
    op.drop_index('ix_dispatch_trips_tenant_shift', table_name='dispatch_trips')
    op.drop_index('ix_dispatch_trips_loader_time', table_name='dispatch_trips')
    op.drop_index(op.f('ix_dispatch_trips_id'), table_name='dispatch_trips')
    op.drop_table('dispatch_trips')
    op.drop_index('ix_dispatch_plan_loaders_tenant', table_name='dispatch_plan_loaders')
    op.drop_index(op.f('ix_dispatch_plan_loaders_id'), table_name='dispatch_plan_loaders')
    op.drop_table('dispatch_plan_loaders')
    op.drop_index('ix_dispatch_plan_items_tenant', table_name='dispatch_plan_items')
    op.drop_index(op.f('ix_dispatch_plan_items_id'), table_name='dispatch_plan_items')
    op.drop_table('dispatch_plan_items')
    op.drop_index('ix_dispatch_delay_revisions_tenant', table_name='dispatch_delay_revisions')
    op.drop_index(op.f('ix_dispatch_delay_revisions_id'), table_name='dispatch_delay_revisions')
    op.drop_index('ix_dispatch_delay_revisions_delay', table_name='dispatch_delay_revisions')
    op.drop_table('dispatch_delay_revisions')
    op.drop_index('ix_dispatch_shift_plans_tenant', table_name='dispatch_shift_plans')
    op.drop_index(op.f('ix_dispatch_shift_plans_id'), table_name='dispatch_shift_plans')
    op.drop_table('dispatch_shift_plans')
    op.drop_index('ix_dispatch_delays_tenant_shift', table_name='dispatch_delays')
    op.drop_index(op.f('ix_dispatch_delays_id'), table_name='dispatch_delays')
    op.drop_index('ix_dispatch_delays_equipment_time', table_name='dispatch_delays')
    op.drop_table('dispatch_delays')
    op.drop_index('ix_dispatch_assignments_truck', table_name='dispatch_assignments')
    op.drop_index('ix_dispatch_assignments_tenant', table_name='dispatch_assignments')
    op.drop_index(op.f('ix_dispatch_assignments_id'), table_name='dispatch_assignments')
    op.drop_table('dispatch_assignments')
    op.drop_index('ix_dispatch_shifts_time', table_name='dispatch_shifts')
    op.drop_index('ix_dispatch_shifts_tenant', table_name='dispatch_shifts')
    op.drop_index(op.f('ix_dispatch_shifts_id'), table_name='dispatch_shifts')
    op.drop_table('dispatch_shifts')
    op.drop_index(op.f('ix_dispatch_sync_ops_id'), table_name='dispatch_sync_ops')
    op.drop_index('ix_dispatch_sync_ops_device', table_name='dispatch_sync_ops')
    op.drop_table('dispatch_sync_ops')
    op.drop_index('ix_dispatch_sync_conflicts_tenant_status', table_name='dispatch_sync_conflicts')
    op.drop_index(op.f('ix_dispatch_sync_conflicts_id'), table_name='dispatch_sync_conflicts')
    op.drop_table('dispatch_sync_conflicts')
    op.drop_index('ix_dispatch_devices_tenant', table_name='dispatch_devices')
    op.drop_index(op.f('ix_dispatch_devices_id'), table_name='dispatch_devices')
    op.drop_table('dispatch_devices')
