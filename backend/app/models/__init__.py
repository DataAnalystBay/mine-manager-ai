from app.models.user import User
from app.models.auth_company import Company

from app.models.company import CompanySettings
from app.models.mine import MineSettings
from app.models.kpi_target import KpiTarget
from app.models.alert_threshold import AlertThreshold
from app.models.shift_pattern import ShiftPattern
from app.models.executive_action import ExecutiveAction
from app.models.report_history import ReportHistory
from app.models.audit_log import AuditLog
from app.models.public_lead import PublicLead
from app.models.module_license import MineModule
from app.models.equipment import Equipment
from app.models.fuel import (
    FuelAction,
    FuelConnector,
    FuelFeedEvent,
    FuelFeedKey,
    FuelAnomaly,
    FuelEmailLog,
    FuelImportAlias,
    FuelImportBatch,
    FuelMonthlyPlan,
    FuelPrice,
    FuelSettings,
    FuelShiftClose,
    FuelTank,
    FuelTankCalibration,
    FuelTankDip,
    FuelTransaction,
    FuelTelematicsReading,
    FuelTransactionRevision,
)

# Data Management (shared data foundation).
from app.models.data_management import DataBatch, DataEmailLog, DataIssue, DataRecordVersion, DataSetupStep, DataSource

# Mine Dispatch (kept apart from the Fuel block so both can grow).
from app.models.dispatch import (
    DispatchAlertRule,
    DispatchCrew,
    DispatchDelayReason,
    DispatchLoadFactor,
    DispatchMaterial,
    DispatchPoint,
    DispatchRoute,
    DispatchSettings,
    DispatchShiftPattern,
)
from app.models.dispatch_records import (
    DispatchAssignment,
    DispatchDelay,
    DispatchDelayRevision,
    DispatchDevice,
    DispatchPlanItem,
    DispatchPlanLoader,
    DispatchPlanTruck,
    DispatchShift,
    DispatchShiftPlan,
    DispatchSyncConflict,
    DispatchSyncOp,
    DispatchTrip,
    DispatchTripEvent,
    DispatchTripRevision,
)
from app.models.dispatch_imports import DispatchImportAlias, DispatchImportBatch
from app.models.dispatch_reports import (
    DispatchAlert,
    DispatchEmailLog,
    DispatchHandoverNote,
    DispatchShiftClose,
    DispatchShiftReport,
)


__all__ = [
    "FuelAction",
    "FuelConnector",
    "FuelFeedEvent",
    "FuelFeedKey",
    "FuelTelematicsReading",
    "FuelAnomaly",
    "FuelEmailLog",
    "FuelImportAlias",
    "FuelMonthlyPlan",
    "FuelImportBatch",
    "FuelShiftClose",
    "MineModule",
    "Equipment",
    "FuelPrice",
    "FuelSettings",
    "FuelTank",
    "FuelTankCalibration",
    "FuelTankDip",
    "FuelTransaction",
    "FuelTransactionRevision",
    "User",
    "Company",
    "CompanySettings",
    "MineSettings",
    "KpiTarget",
    "AlertThreshold",
    "ShiftPattern",
    "ExecutiveAction",
    "ReportHistory",
    "AuditLog",
    "PublicLead",
]

__all__ += [
    "DispatchAlert",
    "DispatchAlertRule",
    "DispatchAssignment",
    "DispatchCrew",
    "DispatchDelay",
    "DispatchDelayReason",
    "DispatchDelayRevision",
    "DispatchDevice",
    "DispatchEmailLog",
    "DispatchHandoverNote",
    "DispatchImportAlias",
    "DispatchImportBatch",
    "DispatchLoadFactor",
    "DispatchMaterial",
    "DispatchPlanItem",
    "DispatchPlanLoader",
    "DispatchPlanTruck",
    "DispatchPoint",
    "DispatchRoute",
    "DispatchSettings",
    "DispatchShift",
    "DispatchShiftClose",
    "DispatchShiftPattern",
    "DispatchShiftPlan",
    "DispatchShiftReport",
    "DispatchSyncConflict",
    "DispatchSyncOp",
    "DispatchTrip",
    "DispatchTripEvent",
    "DispatchTripRevision",
    "DataBatch",
    "DataIssue",
    "DataRecordVersion",
    "DataEmailLog",
    "DataSetupStep",
    "DataSource",
]
