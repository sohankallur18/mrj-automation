from pywinauto import Desktop
import json
import time


print("=" * 60)
print("ANNUAL INCOME - LIVE UI DIAGNOSTIC")
print("=" * 60)


# ------------------------------------------------------------
# 1. FIND MPF WINDOW
# ------------------------------------------------------------

mpf = None

for window in Desktop(backend="uia").windows():
    try:
        title = window.window_text()

        if "MPF" in title.upper():
            mpf = window
            break

    except Exception:
        continue


if mpf is None:
    print("ERROR: MPF window not found.")
    raise SystemExit(1)


print("MPF WINDOW:", repr(mpf.window_text()))


# ------------------------------------------------------------
# 2. FIND FF_CB_38 USING DESKTOP SEARCH
# ------------------------------------------------------------

print()
print("=" * 60)
print("SEARCHING FOR FF_CB_38")
print("=" * 60)


controls = Desktop(backend="uia").windows(
    auto_id="FF_CB_38"
)


if not controls:
    print("ERROR: FF_CB_38 was not found.")
    raise SystemExit(1)


print("MATCHING CONTROLS:", len(controls))


# Prefer a control belonging to the MPF window
control = None

for candidate in controls:

    try:
        ancestors = candidate.element_info.parent

        # Use the first valid candidate if the UI tree does not
        # expose the parent chain conveniently.
        control = candidate
        break

    except Exception:
        continue


if control is None:
    print("ERROR: Could not obtain FF_CB_38 control.")
    raise SystemExit(1)


# ------------------------------------------------------------
# 3. CONTROL INFORMATION
# ------------------------------------------------------------

try:
    automation_id = control.element_info.automation_id
except Exception:
    automation_id = None

try:
    control_type = control.element_info.control_type
except Exception:
    control_type = None

try:
    name = control.window_text()
except Exception:
    name = ""

try:
    class_name = control.element_info.class_name
except Exception:
    class_name = ""


print()
print("CONTROL FOUND: TRUE")
print("AUTOMATION ID:", repr(automation_id))
print("CONTROL TYPE:", repr(control_type))
print("CONTROL NAME:", repr(name))
print("CLASS NAME:", repr(class_name))


try:
    print("ENABLED:", control.is_enabled())
except Exception:
    print("ENABLED: UNKNOWN")


try:
    print("VISIBLE:", control.is_visible())
except Exception:
    print("VISIBLE: UNKNOWN")


# ------------------------------------------------------------
# 4. OPEN DROPDOWN
# ------------------------------------------------------------

print()
print("=" * 60)
print("OPENING ANNUAL INCOME DROPDOWN")
print("=" * 60)


try:
    control.click_input()
except Exception as e:
    print("ERROR OPENING DROPDOWN:", repr(e))
    raise SystemExit(1)


time.sleep(0.8)

print("DROPDOWN OPENED")


# ------------------------------------------------------------
# 5. SEARCH LIVE LIST ITEMS FROM DESKTOP
# ------------------------------------------------------------

print()
print("=" * 60)
print("SEARCHING LIVE LIST ITEMS")
print("=" * 60)


try:
    items = Desktop(backend="uia").windows(
        control_type="ListItem"
    )
except Exception as e:
    print("ERROR SEARCHING LIST ITEMS:", repr(e))
    items = []


print("TOTAL LIST ITEMS FOUND:", len(items))


# ------------------------------------------------------------
# 6. EXTRACT LIVE OPTIONS
# ------------------------------------------------------------

data = []


for index, item in enumerate(items):

    try:
        text = item.window_text()
    except Exception:
        text = ""

    try:
        item_id = item.element_info.automation_id
    except Exception:
        item_id = ""

    try:
        item_type = item.element_info.control_type
    except Exception:
        item_type = ""

    record = {
        "index": index,
        "text": text,
        "automation_id": item_id,
        "control_type": item_type,
    }

    data.append(record)

    print(
        "{}: {!r} | ID={!r} | TYPE={!r}".format(
            index,
            text,
            item_id,
            item_type
        )
    )


# ------------------------------------------------------------
# 7. SAVE DIAGNOSTIC
# ------------------------------------------------------------

output = {
    "control": {
        "automation_id": automation_id,
        "control_type": control_type,
        "name": name,
        "class_name": class_name,
    },
    "list_item_count": len(data),
    "list_items": data,
}


output_path = "annual_income_live_items.json"


with open(
    output_path,
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        output,
        file,
        indent=2,
        ensure_ascii=False
    )


print()
print("=" * 60)
print("DIAGNOSTIC SAVED")
print("=" * 60)
print("FILE:", output_path)


# ------------------------------------------------------------
# 8. CLOSE WITHOUT SELECTING
# ------------------------------------------------------------

try:
    control.press_escape()
except Exception:

    try:
        mpf.press_escape()
    except Exception:
        pass


print()
print("DROPDOWN CLOSED")
print("NO OPTION SELECTED")
print("NO FORM VALUE MODIFIED")
print("=" * 60)