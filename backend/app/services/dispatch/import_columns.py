"""
The Excel columns Dispatch reads and writes, in one place.

Built from the canvas boards (03 shift plan, 04 trip log, 05 delays)
until the mine sends its real sheet (open question D6). When it
arrives, change the header names and the templates here; the import
engine, the page and the tests read everything from this file.

FIELDS: dataset -> field -> (required, header names). Header names are
compared after normalising (lower case, brackets, "/" "_" ":" "." and
extra spaces removed), so "Ачилт/цаг" matches "ачилт цаг". Exact names
win first; then a header that contains one of the names.

The list for the mine is in docs/dispatch/DISPATCH_TECH_PLAN_V1.md,
section 7.1.
"""

from __future__ import annotations

FIELDS: dict[str, dict[str, tuple[bool, tuple[str, ...]]]] = {
    # 03 Shift plan: one row per truck. Loader columns may be filled on
    # the loader's first row only (merged cells); later rows inherit.
    # A truck cell may also list several trucks ("MT86-01, MT86-02").
    "plan": {
        "loader": (True, ("экскаватор", "ачигч", "ачилтын техник", "excavator", "loader", "loading unit")),
        "operator": (False, ("машинист", "оператор", "operator")),
        "checker": (False, ("бүртгэгч", "ачилтын бүртгэгч", "ачилт бүртгэгч", "checker", "load checker")),
        "load_point": (False, ("блок", "ачилтын цэг", "хэвтээ", "block", "bench", "load point")),
        "material": (False, ("материал", "material")),
        "dump_point": (False, ("буулгах цэг", "буулгалт", "dump point", "dump", "destination")),
        "planned_trips": (False, ("рейс", "төлөвлөсөн рейс", "planned trips", "trips")),
        "loads_per_hour": (False, ("ачилт цаг", "ачилт/цаг", "loads per hour", "loads hour", "loads/h")),
        "truck": (True, ("машин", "өөрөө буулгагч", "truck", "trucks", "hauler")),
        "driver": (False, ("жолооч", "driver")),
        "uncertain": (False, ("эргэлзээтэй", "uncertain")),
        "note": (False, ("тэмдэглэл", "тайлбар", "note", "comment")),
    },
    # 04 Trip log: one row per trip. Tonnes are not read: nominal tonnes
    # always come from the load factor in Setup.
    "trips": {
        "date": (False, ("огноо", "date", "өдөр")),
        "loaded_at": (True, ("ачилт", "ачилтын цаг", "ачсан цаг", "load time", "loaded at", "loaded", "time", "цаг")),
        "dumped_at": (False, ("буулгалт", "буулгасан цаг", "dump time", "dumped at", "dumped")),
        "truck": (True, ("машин", "truck", "hauler")),
        "driver": (False, ("жолооч", "driver")),
        "loader": (True, ("экскаватор", "ачигч", "excavator", "loader", "loading unit")),
        "material": (False, ("материал", "material")),
        "dump_point": (False, ("буулгах цэг", "цэг", "dump point", "destination")),
        "note": (False, ("тэмдэглэл", "тайлбар", "note", "comment")),
    },
    # 05 Delays: one row per machine.
    "delays": {
        "date": (False, ("огноо", "date", "өдөр")),
        "started_at": (True, ("эхэлсэн", "эхлэх", "эхэлсэн цаг", "start", "started", "from")),
        "ended_at": (False, ("дууссан", "дуусах", "дууссан цаг", "end", "ended", "to")),
        "equipment": (True, ("техник", "машин", "equipment", "unit")),
        "reason": (True, ("шалтгаан", "шалтгааны код", "reason", "reason code")),
        "note": (False, ("тэмдэглэл", "тайлбар", "note", "comment")),
    },
}

# Templates: the header row and one example row, in canvas wording.
TEMPLATE_HEADERS = {
    "plan": [
        "Экскаватор", "Машинист", "Бүртгэгч", "Блок", "Материал", "Буулгах цэг",
        "Рейс", "Ачилт/цаг", "Машин", "Жолооч", "Эргэлзээтэй", "Тэмдэглэл",
    ],
    "trips": ["Огноо", "Ачилт", "Буулгалт", "Машин", "Жолооч", "Экскаватор", "Материал", "Буулгах цэг", "Тэмдэглэл"],
    "delays": ["Огноо", "Эхэлсэн", "Дууссан", "Техник", "Шалтгаан", "Тэмдэглэл"],
}

TEMPLATE_EXAMPLES = {
    "plan": [
        ["EX-01", "Т.Бат-Очир", "О.Сувд", "B12", "Жоншны хүдэр", "Бутлуур", "40", "13.3", "MT86-01", "А.Ганзориг", "", ""],
        ["", "", "", "", "", "", "", "", "MT86-02", "М.Цогтбаяр", "", ""],
        ["EX-03", "Ш.Алтанхуяг", "", "B15", "Хөрс", "Хөрсний овоолго №1", "75", "13.3", "MT86-06", "Ё.Сүхбат", "тийм", "Засварын дараа"],
    ],
    "trips": [
        ["10.11.2026", "08:42", "09:01", "MT86-01", "А.Ганзориг", "EX-01", "Жоншны хүдэр", "Бутлуур", ""],
    ],
    "delays": [
        ["10.11.2026", "11:05", "11:50", "MT86-06", "Эвдрэл", "Гидравлик хоолой"],
    ],
}

SHEET_TITLES = {"plan": "Ээлжийн төлөвлөгөө", "trips": "Рейсийн бүртгэл", "delays": "Зогсолт"}

# Cell values read as "yes" in the uncertain column.
YES_VALUES = {"тийм", "т", "yes", "y", "1", "x", "✓", "true"}

# Separators between several trucks (or their drivers) in one plan cell.
TRUCK_SEPARATORS = r"[,;/\n]+"
DRIVER_SEPARATORS = r"[,;\n]+"
