"""
Mine Dispatch routers. main.py includes every router listed here, so
new Dispatch routers are added in this file, never in main.py.
"""

from app.routers.dispatch import analytics, imports, records, reports, setup

routers = [
    setup.router,
    records.router,
    imports.router,
    reports.router,
    analytics.router,
]
