from collections import Counter, defaultdict
from csv import DictReader, DictWriter
from datetime import date
from functools import reduce
import json
from os import getenv
from pathlib import Path
from sys import platform, stderr


def _get_base_path():
    if platform == "win32":
        root = Path(getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path(getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return root / "repair_system"


def _err(msg):
    print(msg, file=stderr)


def _parse_date(val):
    try:
        return date.fromisoformat(str(val).strip())
    except ValueError:
        return None


def _num(val, cast=float, default=0):
    try:
        return cast(val)
    except (TypeError, ValueError):
        return default


class RepairSystem:
    BASE_PATH = _get_base_path()
    TAX_RATE = 0.18
    COMPLETED = ("Completed", "Delivered")
    CLOSED = ("Completed", "Delivered", "Cancelled")
    PRIORITIES = ("Low", "Medium", "High")
    AVAILABILITY = ("Available", "Busy", "On Leave")
    CUSTOMER_FMT = ("Customer ID", "Name", "Contact Number", "Email ID", "Address")
    DEVICE_FMT = (
        "Device ID",
        "Customer ID",
        "Device Type",
        "Brand",
        "Model",
        "Serial Number",
        "Purchase Date",
    )
    TECHNICIAN_FMT = (
        "Technician ID",
        "Name",
        "Specialization",
        "Contact Number",
        "Availability",
    )
    PARTS_FMT = (
        "Part ID",
        "Part Name",
        "Unit Price",
        "Available Quantity",
        "Reorder Level",
    )
    STATUS_FMT = (
        "Received",
        "Diagnosed",
        "Awaiting Parts",
        "In Progress",
        "Completed",
        "Delivered",
        "Cancelled",
    )

    def __init__(self, base_path=None):
        base = Path(base_path) if base_path else self.BASE_PATH
        base.mkdir(parents=True, exist_ok=True)
        self.status_path = base / "status.json"
        self.customers_file = self._load_csv(base / "customers.csv", self.CUSTOMER_FMT)
        self.device_file = self._load_csv(base / "devices.csv", self.DEVICE_FMT)
        self.technicians_file = self._load_csv(
            base / "technicians.csv", self.TECHNICIAN_FMT
        )
        self.parts_file = self._load_csv(base / "parts.csv", self.PARTS_FMT)
        self.status_file = self._load_json(self.status_path)
        self._tables = (
            (base / "customers.csv", self.customers_file, self.CUSTOMER_FMT),
            (base / "devices.csv", self.device_file, self.DEVICE_FMT),
            (base / "technicians.csv", self.technicians_file, self.TECHNICIAN_FMT),
            (base / "parts.csv", self.parts_file, self.PARTS_FMT),
        )

    def _load_csv(self, path, fields):
        if not path.exists():
            return {}
        try:
            with path.open("r", newline="", encoding="utf-8-sig") as f:
                reader = DictReader(f)
                if not reader.fieldnames:
                    return {}
                key = (
                    fields[0]
                    if fields[0] in reader.fieldnames
                    else reader.fieldnames[0]
                )
                return {
                    r[key].strip(): {
                        **{k: (r.get(k) or "").strip() for k in fields},
                        fields[0]: r[key].strip(),
                    }
                    for r in reader
                    if (r.get(key) or "").strip()
                }
        except (OSError, UnicodeDecodeError) as e:
            _err(f"Could not read {path.name}: {e}")
            return {}

    def _load_json(self, path):
        if not path.exists():
            return {}
        try:
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
            if isinstance(data, list):
                return {
                    str(r["service_id"]): r
                    for r in data
                    if isinstance(r, dict) and r.get("service_id")
                }
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
            _err(f"Could not read {path.name}: {e}")
        return {}

    def _save(self):
        try:
            for path, store, fields in self._tables:
                with path.open("w", newline="", encoding="utf-8") as f:
                    w = DictWriter(f, fields, extrasaction="ignore")
                    w.writeheader()
                    w.writerows(store.values())
            with self.status_path.open("w", encoding="utf-8") as f:
                json.dump(self.status_file, f, indent=2)
        except OSError as e:
            _err(f"Save failed: {e}")

    def _run_menu(self, items, actions):
        exit_choice = len(items) + 1
        menu = (
            "\n".join(f"{i}. {lbl}" for i, lbl in enumerate((*items, "Exit"), 1))
            + "\nChoice: "
        )
        while True:
            try:
                choice = int(input(menu).strip())
                if choice == exit_choice:
                    break
                action = actions.get(choice)
                action() if action else _err("Invalid Choice.")
            except ValueError:
                _err("Invalid Choice.")
            except (KeyboardInterrupt, EOFError):
                break

    def _print_table(self, rows, cols=None):
        if not rows:
            print("No records found.")
            return
        headers = list(cols or rows[0].keys())
        widths = {
            c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in headers
        }
        print(" | ".join(c.ljust(widths[c]) for c in headers))
        print("-+-".join("-" * widths[c] for c in headers))
        for row in rows:
            print(" | ".join(str(row.get(c, "")).ljust(widths[c]) for c in headers))

    def _validate(self, field, val, current_id=None):
        if field == "Customer ID" and val not in self.customers_file:
            return _err("Customer ID not found.")
        if field == "Email ID":
            local, sep, dom = val.partition("@")
            if not sep or not local or "." not in dom:
                return _err("Invalid Email ID.")
        if field == "Contact Number" and sum(c.isdigit() for c in val) < 7:
            return _err("Invalid Contact Number.")
        if field == "Serial Number" and any(
            did != current_id and d.get("Serial Number", "").lower() == val.lower()
            for did, d in self.device_file.items()
        ):
            return _err("Serial Number already registered.")
        if field == "Purchase Date" and not _parse_date(val):
            return _err("Invalid Purchase Date (YYYY-MM-DD).")
        if field == "Availability":
            norm = val.title()
            return (
                norm
                if norm in self.AVAILABILITY
                else _err(f"Invalid Availability ({'/'.join(self.AVAILABILITY)}).")
            )
        if field in ("Unit Price", "Available Quantity", "Reorder Level"):
            num = _num(val, float if field == "Unit Price" else int, -1)
            if num < 0:
                return _err(f"Invalid {field}.")
            return f"{num:.2f}" if field == "Unit Price" else str(num)
        return val

    def _can_delete(self, id_key, target):
        reqs = self.status_file.values()
        active = [r for r in reqs if r.get("status") not in self.CLOSED]
        rules = {
            "Customer ID": (
                any(d.get("Customer ID") == target for d in self.device_file.values()),
                "Customer has devices.",
            ),
            "Device ID": (
                any(r.get("device_id") == target for r in reqs),
                "Device has service requests.",
            ),
            "Technician ID": (
                any(r.get("technician_id") == target for r in active),
                "Technician has active requests.",
            ),
            "Part ID": (
                any(
                    p.get("part_id") == target
                    for r in active
                    for p in r.get("parts_used", [])
                ),
                "Part used in active requests.",
            ),
        }
        blocked, msg = rules.get(id_key, (False, ""))
        if blocked:
            _err(f"Cannot delete: {msg}")
        return not blocked

    def _crud_edit(self, file, fmt, update=False):
        item_id = input(f"{fmt[0]}{' to update' if update else ''}: ").strip()
        if (item_id not in file) if update else (not item_id or item_id in file):
            return _err("Not found." if update else "Invalid or duplicate ID.")
        rec = file[item_id].copy() if update else {fmt[0]: item_id}
        for field in fmt[1:]:
            val = input(
                f"{field} [{rec.get(field, '')}]: " if update else f"{field}: "
            ).strip()
            if not val:
                if update:
                    continue
                return _err(f"{field} required.")
            checked = self._validate(field, val, item_id if update else None)
            if checked is None:
                return
            rec[field] = checked
        file[item_id] = rec
        self._save()
        print("Updated." if update else "Added.")

    def _crud_search(self, file, fmt, cols=None):
        col = None
        if cols:
            menu = (
                "\n".join(f"{i}. {c or 'All Fields'}" for i, c in enumerate(cols, 1))
                + "\nChoice: "
            )
            idx = _num(input(menu).strip(), int, 0) - 1
            if idx not in range(len(cols)):
                return _err("Invalid Choice.")
            col = cols[idx]
        q = input("Search: ").strip().lower()
        if not q:
            return _err("Search query required.")
        pred = (
            (lambda r: q in r.get(col, "").lower())
            if col
            else (lambda r: any(q in v.lower() for v in r.values()))
        )
        self._print_table(list(filter(pred, file.values())), fmt)

    def _crud_delete(self, file, id_key):
        target = input(f"{id_key} to delete: ").strip()
        if target not in file:
            return _err("Not found.")
        if self._can_delete(id_key, target):
            file.pop(target)
            self._save()
            print("Deleted.")

    def _crud(self, file, fmt, search_cols=None, extra_items=(), extra_actions=None):
        actions = {
            1: lambda: self._crud_edit(file, fmt, False),
            2: lambda: self._print_table(list(file.values()), fmt),
            3: lambda: self._crud_search(file, fmt, search_cols),
            4: lambda: self._crud_edit(file, fmt, True),
            5: lambda: self._crud_delete(file, fmt[0]),
            **(extra_actions or {}),
        }
        self._run_menu(
            ("Add", "Display", "Search", "Update", "Delete", *extra_items), actions
        )

    def customers(self):
        self._crud(self.customers_file, self.CUSTOMER_FMT)

    def devices(self):
        self._crud(
            self.device_file,
            self.DEVICE_FMT,
            ("Device ID", "Serial Number", "Customer ID", "Device Type", None),
        )

    def technicians(self):
        self._crud(self.technicians_file, self.TECHNICIAN_FMT)

    def _restock_part(self):
        self._print_table(list(self.parts_file.values()), self.PARTS_FMT)
        part = self.parts_file.get(input("Part ID to restock: ").strip())
        if not part:
            return _err("Part not found.")
        qty = _num(input("Quantity to add: ").strip(), int, -1)
        if qty <= 0:
            return _err("Invalid quantity.")
        part["Available Quantity"] = str(
            _num(part.get("Available Quantity"), int) + qty
        )
        self._save()
        print(f"Restocked {part['Part Name']} -> {part['Available Quantity']}.")

    def spare_parts(self):
        low = lambda: self._print_table(
            [
                p
                for p in self.parts_file.values()
                if _num(p.get("Available Quantity"), int)
                <= _num(p.get("Reorder Level"), int)
            ],
            self.PARTS_FMT,
        )
        self._crud(
            self.parts_file,
            self.PARTS_FMT,
            extra_items=("Restock Part", "Low Stock Alerts"),
            extra_actions={6: self._restock_part, 7: low},
        )

    def _dev(self, req):
        return self.device_file.get(req.get("device_id", ""), {})

    def _bill(self, req):
        parts = round(
            reduce(
                lambda a, p: a + _num(p.get("qty"), int) * _num(p.get("unit_price")),
                req.get("parts_used", []),
                0.0,
            ),
            2,
        )
        labour = round(_num(req.get("labour_charge")), 2)
        tax = round((labour + parts) * self.TAX_RATE, 2)
        return {
            "labour": labour,
            "parts": parts,
            "tax": tax,
            "total": round(labour + parts + tax, 2),
        }

    def _log(self, req, status, note):
        req.setdefault("repair_updates", []).append(
            {"date": date.today().isoformat(), "status": status, "note": note}
        )

    def _workload(self, tid):
        return sum(
            1
            for r in self.status_file.values()
            if r.get("technician_id") == tid and r.get("status") not in self.CLOSED
        )

    def _restore_parts(self, req):
        for p in req.get("parts_used", []):
            part = self.parts_file.get(p.get("part_id", ""))
            if part:
                part["Available Quantity"] = str(
                    _num(part.get("Available Quantity"), int) + _num(p.get("qty"), int)
                )
        req["parts_used"] = []

    def _service_new(self):
        sid = input("Service ID: ").strip()
        if not sid or sid in self.status_file:
            return _err("Invalid or duplicate Service ID.")
        did = input("Device ID: ").strip()
        dev = self.device_file.get(did)
        if not dev or dev.get("Customer ID") not in self.customers_file:
            return _err("Registered customer device required.")
        today = date.today().isoformat()
        rep_date = input(f"Reported Date (YYYY-MM-DD) [{today}]: ").strip() or today
        fault = input("Fault Description: ").strip()
        priority = (
            input("Priority (Low/Medium/High) [Medium]: ").strip().title() or "Medium"
        )
        if not _parse_date(rep_date) or not fault or priority not in self.PRIORITIES:
            return _err("Invalid date, fault, or priority.")
        req = {
            "service_id": sid,
            "device_id": did,
            "reported_date": rep_date,
            "fault": fault,
            "priority": priority,
            "status": self.STATUS_FMT[0],
            "diagnosis": "",
            "estimated_cost": 0.0,
            "technician_id": "",
            "expected_date": "",
            "completed_date": "",
            "approval": "Pending",
            "parts_used": [],
            "labour_charge": 0.0,
        }
        self._log(req, self.STATUS_FMT[0], "Request created.")
        self.status_file[sid] = req
        self._save()
        print("Service request created.")

    def _service_diagnose(self):
        req = self.status_file.get(input("Service ID: ").strip())
        if not req or req.get("status") in self.CLOSED or not self.technicians_file:
            return _err("Active request or technicians not found.")
        dtype = self._dev(req).get("Device Type", "").lower()
        is_match = lambda t: bool(
            dtype and dtype in t.get("Specialization", "").lower()
        )
        techs = sorted(
            self.technicians_file.values(),
            key=lambda t: (
                not is_match(t),
                t.get("Availability", "").lower() != "available",
                self._workload(t["Technician ID"]),
            ),
        )
        self._print_table(
            [
                {
                    "Technician ID": t["Technician ID"],
                    "Name": t["Name"],
                    "Specialization": t["Specialization"],
                    "Availability": t["Availability"],
                    "Active": self._workload(t["Technician ID"]),
                    "Match": "Yes" if is_match(t) else "No",
                }
                for t in techs
            ]
        )
        tid = input("Technician ID: ").strip()
        tech = self.technicians_file.get(tid)
        if not tech:
            return _err("Technician not found.")
        if (
            tech.get("Availability", "").lower() != "available"
            or (dtype and not is_match(tech))
        ) and input(
            "Unavailable or non-matching specialization. Assign anyway? (y/n): "
        ).strip().lower() != "y":
            return
        diag = input("Diagnosis: ").strip()
        exp_str = input("Expected Completion Date (YYYY-MM-DD): ").strip()
        est = _num(input("Estimated Repair Cost: ").strip(), float, -1.0)
        exp_d, rep_d = _parse_date(exp_str), _parse_date(req.get("reported_date"))
        if not diag or est < 0 or not exp_d or (rep_d and exp_d < rep_d):
            return _err("Invalid diagnosis, cost, or date.")
        req.update(
            {
                "technician_id": tid,
                "diagnosis": diag,
                "estimated_cost": round(est, 2),
                "expected_date": exp_str,
            }
        )
        if req.get("status") == "Received":
            req["status"] = "Diagnosed"
        self._log(
            req,
            req["status"],
            f"Assigned {tid}; estimate {est:.2f}; expected {exp_str}.",
        )
        self._save()
        print("Diagnosis & technician recorded.")

    def _service_approval(self):
        req = self.status_file.get(input("Service ID: ").strip())
        if not req or req.get("status") in self.CLOSED or not req.get("diagnosis"):
            return _err("Active diagnosed request not found.")
        print(
            f"Diagnosis: {req['diagnosis']} | Estimate: {_num(req.get('estimated_cost')):.2f}"
        )
        dec = input("Approve estimate? (y/n): ").strip().lower()
        if dec not in ("y", "n"):
            return _err("Enter y or n.")
        req["approval"] = "Approved" if dec == "y" else "Rejected"
        if dec == "n":
            req["status"] = "Cancelled"
            self._restore_parts(req)
        self._log(req, req["status"], f"Estimate {req['approval'].lower()}.")
        self._save()
        print(f"Estimate {req['approval']}.")

    def _service_add_parts(self):
        req = self.status_file.get(input("Service ID: ").strip())
        if (
            not req
            or req.get("status") in self.CLOSED
            or req.get("approval") == "Rejected"
        ):
            return _err("Active non-rejected request not found.")
        self._print_table(list(self.parts_file.values()), self.PARTS_FMT)
        pid = input("Part ID: ").strip()
        part = self.parts_file.get(pid)
        if not part:
            return _err("Part not found.")
        qty, avail = _num(input("Quantity: ").strip(), int, -1), _num(
            part.get("Available Quantity"), int
        )
        if qty <= 0 or qty > avail:
            return _err(f"Invalid or insufficient stock ({avail} available).")
        rem = avail - qty
        part["Available Quantity"] = str(rem)
        req.setdefault("parts_used", []).append(
            {
                "part_id": pid,
                "part_name": part["Part Name"],
                "qty": qty,
                "unit_price": _num(part.get("Unit Price")),
                "date": date.today().isoformat(),
            }
        )
        self._log(req, req["status"], f"Used {part['Part Name']} x{qty}.")
        self._save()
        print("Part recorded.")
        if rem <= _num(part.get("Reorder Level"), int):
            print(f"Low stock alert: {part['Part Name']} ({rem} left)")

    def _complete_service(self, req):
        missing = [
            lbl
            for k, lbl in (
                ("diagnosis", "Diagnosis"),
                ("technician_id", "Technician"),
                ("expected_date", "Expected Date"),
            )
            if not req.get(k)
        ]
        if req.get("approval") == "Rejected" or missing:
            _err(
                "Request rejected."
                if req.get("approval") == "Rejected"
                else f"Missing: {', '.join(missing)}."
            )
            return False
        curr, def_d = (
            f"{_num(req.get('labour_charge')):.2f}",
            req.get("completed_date") or date.today().isoformat(),
        )
        labour = _num(input(f"Labour Charge [{curr}]: ").strip() or curr, float, -1.0)
        comp = input(f"Completion Date (YYYY-MM-DD) [{def_d}]: ").strip() or def_d
        comp_d, rep_d = _parse_date(comp), _parse_date(req.get("reported_date"))
        if labour < 0 or not comp_d or (rep_d and comp_d < rep_d):
            _err("Invalid labour charge or completion date.")
            return False
        req["labour_charge"], req["completed_date"] = round(labour, 2), comp
        return True

    def _service_status(self):
        req = self.status_file.get(input("Service ID: ").strip())
        if not req or req.get("status") == "Cancelled":
            return _err("Request not found or already cancelled.")
        print(" | ".join(f"{i}.{s}" for i, s in enumerate(self.STATUS_FMT, 1)))
        idx = _num(input("New Status Choice: ").strip(), int, 0) - 1
        if idx not in range(len(self.STATUS_FMT)):
            return _err("Invalid Choice.")
        new_status = self.STATUS_FMT[idx]
        if new_status in self.COMPLETED and not self._complete_service(req):
            return
        if new_status == "Cancelled":
            self._restore_parts(req)
        req["status"] = new_status
        self._log(req, new_status, f"Status -> {new_status}.")
        self._save()
        print(f"Status updated to {new_status}.")

    def _service_receipt(self):
        sid = input("Service ID: ").strip()
        req = self.status_file.get(sid)
        if not req:
            return _err("Not found.")
        dev = self._dev(req)
        cust = self.customers_file.get(dev.get("Customer ID", ""), {})
        tech = self.technicians_file.get(req.get("technician_id", ""), {})
        b = self._bill(req)
        print(
            f"Service ID: {sid} | Priority: {req.get('priority')} | Status: {req.get('status')} | Approval: {req.get('approval')}\n"
            f"Customer: {cust.get('Name', 'N/A')} ({cust.get('Contact Number', 'N/A')})\n"
            f"Device: {dev.get('Brand', '')} {dev.get('Model', '')} [{dev.get('Device Type', '')}] S/N:{dev.get('Serial Number', 'N/A')}\n"
            f"Reported: {req.get('reported_date')} | Expected: {req.get('expected_date') or 'N/A'} | Completed: {req.get('completed_date') or 'N/A'}\n"
            f"Fault: {req.get('fault')} | Diagnosis: {req.get('diagnosis') or 'N/A'} | Technician: {tech.get('Name', 'Unassigned')}"
        )
        if req.get("parts_used"):
            self._print_table(
                [
                    {
                        "Part ID": p.get("part_id", ""),
                        "Part Name": p.get("part_name", ""),
                        "Qty": _num(p.get("qty"), int),
                        "Price": f"{_num(p.get('unit_price')):.2f}",
                        "Total": f"{_num(p.get('qty'), int) * _num(p.get('unit_price')):.2f}",
                    }
                    for p in req["parts_used"]
                ]
            )
        print(
            f"Labour: {b['labour']:.2f} | Parts: {b['parts']:.2f} | Tax({int(self.TAX_RATE * 100)}%): {b['tax']:.2f} | Total: {b['total']:.2f}"
        )

    def _service_list(self):
        self._print_table(
            [
                {
                    "Service ID": r.get("service_id", ""),
                    "Device ID": r.get("device_id", ""),
                    "Customer ID": self._dev(r).get("Customer ID", "N/A"),
                    "Priority": r.get("priority", ""),
                    "Status": r.get("status", ""),
                    "Approval": r.get("approval", ""),
                    "Tech": r.get("technician_id") or "None",
                    "Expected": r.get("expected_date") or "N/A",
                }
                for r in self.status_file.values()
            ]
        )

    def service(self):
        items = (
            "New Request",
            "Diagnose & Assign",
            "Estimate Approval",
            "Add Parts Used",
            "Update Status",
            "Receipt",
            "List Requests",
        )
        actions = {
            1: self._service_new,
            2: self._service_diagnose,
            3: self._service_approval,
            4: self._service_add_parts,
            5: self._service_status,
            6: self._service_receipt,
            7: self._service_list,
        }
        self._run_menu(items, actions)

    def compute_analytics(self, today=None):
        today_d = today or date.today()
        reqs = list(self.status_file.values())
        completed = list(filter(lambda r: r.get("status") in self.COMPLETED, reqs))
        cancelled = [r for r in reqs if r.get("status") == "Cancelled"]
        pending = [r for r in reqs if r.get("status") not in self.CLOSED]
        faults = Counter(r["fault"].strip().lower() for r in reqs if r.get("fault"))
        cats = Counter(self._dev(r).get("Device Type", "Unknown") for r in reqs)
        techs = Counter(r["technician_id"] for r in completed if r.get("technician_id"))
        parts_u = Counter()
        for r in reqs:
            if r.get("status") != "Cancelled":
                for p in r.get("parts_used", []):
                    parts_u[p.get("part_id", "")] += _num(p.get("qty"), int)
        tat, cost_cb = defaultdict(list), defaultdict(list)
        rev = {"labour": 0.0, "parts": 0.0, "tax": 0.0, "total": 0.0}
        for r in completed:
            dev = self._dev(r)
            dtype, brand = dev.get("Device Type", "Unknown"), dev.get(
                "Brand", "Unknown"
            )
            rep_d, comp_d = _parse_date(r.get("reported_date")), _parse_date(
                r.get("completed_date")
            )
            if rep_d and comp_d:
                tat[dtype].append(max((comp_d - rep_d).days, 0))
            b = self._bill(r)
            for k in rev:
                rev[k] = round(rev[k] + b[k], 2)
            cost_cb[f"{dtype} ({brand})"].append(b["total"])
        low = [
            (p["Part ID"], p["Part Name"], _num(p.get("Available Quantity"), int))
            for p in self.parts_file.values()
            if _num(p.get("Available Quantity"), int)
            <= _num(p.get("Reorder Level"), int)
        ]
        overdue = []
        for r in reqs:
            exp_d, ref_d = (
                _parse_date(r.get("expected_date")),
                _parse_date(r.get("completed_date")) or today_d,
            )
            if r.get("status") != "Cancelled" and exp_d and ref_d > exp_d:
                overdue.append(
                    (r.get("service_id", ""), r.get("status", ""), (ref_d - exp_d).days)
                )
        return {
            "counts": {
                "total": len(reqs),
                "completed": len(completed),
                "pending": len(pending),
                "cancelled": len(cancelled),
            },
            "top_faults": faults.most_common(5),
            "top_cats": cats.most_common(5),
            "avg_tat": {k: round(sum(v) / len(v), 2) for k, v in tat.items()},
            "top_techs": [
                (t, self.technicians_file.get(t, {}).get("Name", t), c)
                for t, c in techs.most_common(5)
            ],
            "revenue": rev,
            "low_stock": low,
            "parts_units": sum(parts_u.values()),
            "most_used": [
                (p, self.parts_file.get(p, {}).get("Part Name", p), q)
                for p, q in parts_u.most_common(5)
            ],
            "avg_cost": {k: round(sum(v) / len(v), 2) for k, v in cost_cb.items()},
            "overdue": overdue,
        }

    def analytics(self):
        d = self.compute_analytics()
        c, rev = d["counts"], d["revenue"]
        print(
            f"Requests -> Total: {c['total']} | Completed: {c['completed']} | Pending: {c['pending']} | Cancelled: {c['cancelled']}\n"
            f"Top Faults: {', '.join(f'{k} ({v})' for k, v in d['top_faults']) or 'None'}\n"
            f"Top Device Types: {', '.join(f'{k} ({v})' for k, v in d['top_cats']) or 'None'}\n"
            f"Avg Turnaround (days): {', '.join(f'{k}: {v:.2f}' for k, v in d['avg_tat'].items()) or 'N/A'}\n"
            f"Top Technicians: {', '.join(f'{n} ({cnt})' for _, n, cnt in d['top_techs']) or 'None'}\n"
            f"Revenue -> Labour: {rev['labour']:.2f} | Parts: {rev['parts']:.2f} | Tax: {rev['tax']:.2f} | Total: {rev['total']:.2f}\n"
            f"Low Stock Parts: {', '.join(f'{n} ({q})' for _, n, q in d['low_stock']) or 'None'}\n"
            f"Most Used Parts: {', '.join(f'{n} ({q})' for _, n, q in d['most_used']) or 'None'}\n"
            f"Avg Cost by Type/Brand: {', '.join(f'{k}: {v:.2f}' for k, v in d['avg_cost'].items()) or 'N/A'}\n"
            f"Overdue Requests: {', '.join(f'{sid} ({st}, +{days}d)' for sid, st, days in d['overdue']) or 'None'}"
        )

    def _rep_history(self, by_device=False):
        q = input(f"{'Device' if by_device else 'Customer'} ID (blank=all): ").strip()
        key = "Device ID" if by_device else "Customer ID"
        rows = []
        for r in self.status_file.values():
            did, dev = r.get("device_id", ""), self._dev(r)
            cid = dev.get("Customer ID", "N/A")
            if q and q != (did if by_device else cid):
                continue
            rows.append(
                {
                    key: did if by_device else cid,
                    "Type" if by_device else "Customer": (
                        dev.get("Device Type", "N/A")
                        if by_device
                        else self.customers_file.get(cid, {}).get("Name", "N/A")
                    ),
                    "Service ID": r.get("service_id", ""),
                    "Device": f"{dev.get('Brand', '')} {dev.get('Model', '')}".strip(),
                    "Fault": r.get("fault", ""),
                    "Diagnosis": r.get("diagnosis") or "N/A",
                    "Status": r.get("status", ""),
                    "Bill": (
                        f"{self._bill(r)['total']:.2f}"
                        if r.get("status") in self.COMPLETED
                        else "-"
                    ),
                }
            )
        self._print_table(sorted(rows, key=lambda x: (x[key], x["Service ID"])))

    def _rep_tech(self):
        rows = []
        for tid, t in self.technicians_file.items():
            jobs = [
                r for r in self.status_file.values() if r.get("technician_id") == tid
            ]
            rows.append(
                {
                    "Technician ID": tid,
                    "Name": t.get("Name", ""),
                    "Specialization": t.get("Specialization", ""),
                    "Availability": t.get("Availability", ""),
                    "Active": sum(r.get("status") not in self.CLOSED for r in jobs),
                    "Completed": sum(r.get("status") in self.COMPLETED for r in jobs),
                    "Total": len(jobs),
                }
            )
        self._print_table(sorted(rows, key=lambda x: (-x["Active"], -x["Completed"])))

    def _rep_pending(self):
        today = date.today()
        self._print_table(
            [
                {
                    "Service ID": r.get("service_id", ""),
                    "Device ID": r.get("device_id", ""),
                    "Priority": r.get("priority", ""),
                    "Status": r.get("status", ""),
                    "Tech": r.get("technician_id") or "Unassigned",
                    "Expected": r.get("expected_date") or "N/A",
                    "Overdue": (
                        "YES"
                        if _parse_date(r.get("expected_date"))
                        and today > _parse_date(r.get("expected_date"))
                        else "No"
                    ),
                }
                for r in self.status_file.values()
                if r.get("status") not in self.CLOSED
            ]
        )

    def _rep_parts(self):
        qty, val = defaultdict(int), defaultdict(float)
        for r in filter(
            lambda x: x.get("status") != "Cancelled", self.status_file.values()
        ):
            for p in r.get("parts_used", []):
                pid, q = p.get("part_id", ""), _num(p.get("qty"), int)
                qty[pid], val[pid] = qty[pid] + q, val[pid] + q * _num(
                    p.get("unit_price")
                )
        rows = [
            {
                "Part ID": pid,
                "Part Name": p.get("Part Name", ""),
                "Used": qty[pid],
                "Value": f"{val[pid]:.2f}",
                "Stock": _num(p.get("Available Quantity"), int),
                "Reorder": _num(p.get("Reorder Level"), int),
                "Status": (
                    "LOW"
                    if _num(p.get("Available Quantity"), int)
                    <= _num(p.get("Reorder Level"), int)
                    else "OK"
                ),
            }
            for pid, p in self.parts_file.items()
        ]
        self._print_table(sorted(rows, key=lambda x: -x["Used"]))

    def _rep_revenue(self):
        rows = []
        for r in filter(
            lambda x: x.get("status") in self.COMPLETED, self.status_file.values()
        ):
            b = self._bill(r)
            rows.append(
                {
                    "Service ID": r.get("service_id", ""),
                    "Type": self._dev(r).get("Device Type", "Unknown"),
                    "Completed": r.get("completed_date", ""),
                    "Labour": f"{b['labour']:.2f}",
                    "Parts": f"{b['parts']:.2f}",
                    "Tax": f"{b['tax']:.2f}",
                    "Total": f"{b['total']:.2f}",
                }
            )
        self._print_table(rows)
        rev = self.compute_analytics()["revenue"]
        print(
            f"Totals -> Labour: {rev['labour']:.2f} | Parts: {rev['parts']:.2f} | Tax: {rev['tax']:.2f} | Total: {rev['total']:.2f}"
        )

    def _rep_summary(self):
        d = self.compute_analytics()
        c, rev = d["counts"], d["revenue"]
        self._print_table(
            [
                {
                    "Metric": "Customers / Devices / Technicians",
                    "Value": f"{len(self.customers_file)} / {len(self.device_file)} / {len(self.technicians_file)}",
                },
                {
                    "Metric": "Requests (Total / Completed / Pending / Cancelled)",
                    "Value": f"{c['total']} / {c['completed']} / {c['pending']} / {c['cancelled']}",
                },
                {
                    "Metric": "Spare-Part Units Used / Low-Stock Parts",
                    "Value": f"{d['parts_units']} / {len(d['low_stock'])}",
                },
                {"Metric": "Overdue Requests", "Value": len(d["overdue"])},
                {
                    "Metric": "Revenue (Labour / Parts / Tax / Total)",
                    "Value": f"{rev['labour']:.2f} / {rev['parts']:.2f} / {rev['tax']:.2f} / {rev['total']:.2f}",
                },
            ]
        )

    def reports(self):
        items = (
            "Customer Service History",
            "Device Repair Report",
            "Technician Workload",
            "Pending Services",
            "Spare-Part Consumption",
            "Revenue Report",
            "Service-Centre Summary",
        )
        actions = {
            1: lambda: self._rep_history(False),
            2: lambda: self._rep_history(True),
            3: self._rep_tech,
            4: self._rep_pending,
            5: self._rep_parts,
            6: self._rep_revenue,
            7: self._rep_summary,
        }
        self._run_menu(items, actions)
