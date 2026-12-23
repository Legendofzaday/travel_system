import json
from collections import Counter, defaultdict
from csv import DictReader, DictWriter
from datetime import date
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


class RepairSystem:
    BASE_PATH = _get_base_path()
    CUSTOMERS_PATH = BASE_PATH / "customers.csv"
    DEVICES_PATH = BASE_PATH / "devices.csv"
    TECHNICIANS_PATH = BASE_PATH / "technicians.csv"
    PARTS_PATH = BASE_PATH / "parts.csv"
    STATUS_PATH = BASE_PATH / "status.json"
    TAX_RATE = 0.18
    TOP_N = 3
    COMPLETED_STATUSES = ("Completed", "Delivered")
    CLOSED_STATUSES = ("Completed", "Delivered", "Cancelled")
    PRIORITIES = ("Low", "Medium", "High")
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

    def __init__(self):
        self.BASE_PATH.mkdir(parents=True, exist_ok=True)
        self.customers_file = self._load_csv(self.CUSTOMERS_PATH)
        self.device_file = self._load_csv(self.DEVICES_PATH)
        self.technicians_file = self._load_csv(self.TECHNICIANS_PATH)
        self.parts_file = self._load_csv(self.PARTS_PATH)
        self.status_file = self._load_json(self.STATUS_PATH)

    def _load_csv(self, path):
        if not path.exists():
            return {}
        with path.open("r", newline="", encoding="utf-8") as f:
            reader = DictReader(f)
            key = reader.fieldnames[0] if reader.fieldnames else None
            return {row[key]: row for row in reader if row.get(key)} if key else {}

    def _load_json(self, path):
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _save(self):
        for path, store, fields in (
            (self.CUSTOMERS_PATH, self.customers_file, self.CUSTOMER_FMT),
            (self.DEVICES_PATH, self.device_file, self.DEVICE_FMT),
            (self.TECHNICIANS_PATH, self.technicians_file, self.TECHNICIAN_FMT),
            (self.PARTS_PATH, self.parts_file, self.PARTS_FMT),
        ):
            with path.open("w", newline="", encoding="utf-8") as f:
                writer = DictWriter(f, fields)
                writer.writeheader()
                writer.writerows(store.values()) # pyright: ignore[reportArgumentType]
        with self.STATUS_PATH.open("w", encoding="utf-8") as f:
            json.dump(self.status_file, f, indent=2)

    def _run_menu(self, menu, actions):
        exit_choice = len(actions) + 1
        while True:
            try:
                choice = int(input(menu).strip())
                if choice == exit_choice:
                    break
                action = actions.get(choice)
                if action:
                    action()
                else:
                    print("Invalid Choice.", file=stderr)
            except ValueError:
                print("Invalid Choice.", file=stderr)
            except (KeyboardInterrupt, EOFError):
                break

    def _print_rows(self, rows):
        if not rows:
            print("No records found.")
            return
        for row in rows:
            print(" | ".join(f"{k}: {v}" for k, v in row.items()))

    def _validate_field(self, field, val, current_id=None):
        if field == "Customer ID" and val not in self.customers_file:
            print("Customer ID not found.", file=stderr)
            return False
        if field == "Serial Number" and any(
            did != current_id and d["Serial Number"].lower() == val.lower()
            for did, d in self.device_file.items()
        ):
            print("Duplicate Serial Number.", file=stderr)
            return False
        if field == "Purchase Date":
            try:
                date.fromisoformat(val)
            except ValueError:
                print("Invalid Purchase Date (YYYY-MM-DD).", file=stderr)
                return False
        if field in ("Unit Price", "Available Quantity", "Reorder Level"):
            try:
                if (float(val) if field == "Unit Price" else int(val)) < 0:
                    raise ValueError
            except ValueError:
                print(f"Invalid {field}.", file=stderr)
                return False
        return True

    def _crud_edit(self, file, fmt, update=False):
        item_id = input(f"{fmt[0]}{' to update' if update else ''}: ").strip()
        if (item_id not in file) if update else (not item_id or item_id in file):
            msg = "Not found." if update else "Invalid or duplicate ID."
            print(msg, file=stderr)
            return
        rec = file[item_id].copy() if update else {fmt[0]: item_id}
        for field in fmt[1:]:
            prompt = f"{field} [{rec[field]}]: " if update else f"{field}: "
            val = input(prompt).strip()
            if not val:
                if update:
                    continue
                print(f"{field} required.", file=stderr)
                return
            if not self._validate_field(field, val, item_id if update else None):
                return
            rec[field] = val
        file[item_id] = rec
        self._save()
        print("Updated." if update else "Added.")

    def _crud_search(self, file, fields=None):
        col = None
        if fields:
            opts = "\n".join(f"{i}. {f or 'All'}" for i, f in enumerate(fields, 1))
            try:
                idx = int(input(f"{opts}\nChoice: ").strip()) - 1
                if idx not in range(len(fields)):
                    raise ValueError
                col = fields[idx]
            except ValueError:
                print("Invalid Choice.", file=stderr)
                return
        q = input("Search: ").strip().lower()
        matches = [
            row
            for row in file.values()
            if (
                q in row[col].lower()
                if col
                else any(q in v.lower() for v in row.values())
            )
        ]
        self._print_rows(matches)

    def _crud_delete(self, file, id_key):
        target = input(f"{id_key} to delete: ").strip()
        if target not in file:
            print("Not found.", file=stderr)
            return
        has_dev = any(d["Customer ID"] == target for d in self.device_file.values())
        if id_key == "Customer ID" and has_dev:
            print("Customer has registered devices.", file=stderr)
            return
        has_req = any(r["device_id"] == target for r in self.status_file.values())
        if id_key == "Device ID" and has_req:
            print("Device has service requests.", file=stderr)
            return
        file.pop(target)
        self._save()
        print("Deleted.")

    def _crud(self, file, fmt, search_fields=None):
        menu = """1. Add
2. Display
3. Search
4. Update
5. Delete
6. Exit
Choice: """
        actions = {
            1: lambda: self._crud_edit(file, fmt, False),
            2: lambda: self._print_rows(list(file.values())),
            3: lambda: self._crud_search(file, search_fields),
            4: lambda: self._crud_edit(file, fmt, True),
            5: lambda: self._crud_delete(file, fmt[0]),
        }
        self._run_menu(menu, actions)

    def customers(self):
        self._crud(self.customers_file, self.CUSTOMER_FMT)

    def devices(self):
        fields = ("Device ID", "Serial Number", "Customer ID", "Device Type", None)
        self._crud(self.device_file, self.DEVICE_FMT, fields)

    def technicians(self):
        self._crud(self.technicians_file, self.TECHNICIAN_FMT)

    def spare_parts(self):
        self._crud(self.parts_file, self.PARTS_FMT)

    def _bill(self, req):
        used = req.get("parts_used", [])
        parts = round(sum(p["qty"] * p["unit_price"] for p in used), 2)
        labour = round(float(req.get("labour_charge", 0.0)), 2)
        tax = round((labour + parts) * self.TAX_RATE, 2)
        return labour, parts, tax, round(labour + parts + tax, 2)

    def _log(self, req, status, note):
        entry = {"date": date.today().isoformat(), "status": status, "note": note}
        req.setdefault("repair_updates", []).append(entry)

    def _restore_parts(self, req):
        for p in req.get("parts_used", []):
            part = self.parts_file.get(p["part_id"])
            if part:
                qty = int(part["Available Quantity"]) + int(p["qty"])
                part["Available Quantity"] = str(qty)
        req["parts_used"] = []

    def _service_new_request(self):
        sid = input("Service ID: ").strip()
        if not sid or sid in self.status_file:
            print("Invalid or duplicate Service ID.", file=stderr)
            return
        did = input("Device ID: ").strip()
        dev = self.device_file.get(did)
        if not dev or dev["Customer ID"] not in self.customers_file:
            print("Registered customer device required.", file=stderr)
            return
        today = date.today().isoformat()
        rep_date = input(f"Reported Date (YYYY-MM-DD) [{today}]: ").strip() or today
        fault = input("Fault Description: ").strip()
        p_in = input("Priority (Low/Medium/High) [Medium]: ").strip().title()
        priority = p_in or "Medium"
        try:
            date.fromisoformat(rep_date)
            if not fault or priority not in self.PRIORITIES:
                raise ValueError
        except ValueError:
            print("Invalid date, fault, or priority.", file=stderr)
            return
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
            "repair_updates": [],
        }
        self._log(req, self.STATUS_FMT[0], "Request created.")
        self.status_file[sid] = req
        self._save()
        print("Service request created.")

    def _service_diagnose(self):
        req = self.status_file.get(input("Service ID: ").strip())
        if not req or req["status"] in self.CLOSED_STATUSES:
            print("Active request not found.", file=stderr)
            return
        dev = self.device_file.get(req["device_id"], {})
        dtype = dev.get("Device Type", "").lower()
        techs = list(self.technicians_file.values())
        matching = [t for t in techs if dtype and dtype in t["Specialization"].lower()]
        self._print_rows(matching or techs)
        tid = input("Technician ID: ").strip()
        if tid not in self.technicians_file:
            print("Technician not found.", file=stderr)
            return
        diag = input("Diagnosis: ").strip()
        exp_date = input("Expected Completion Date (YYYY-MM-DD): ").strip()
        try:
            est = float(input("Estimated Repair Cost: ").strip())
            exp_d = date.fromisoformat(exp_date)
            rep_d = date.fromisoformat(req["reported_date"])
            if not diag or est < 0 or exp_d < rep_d:
                raise ValueError
        except ValueError:
            print("Invalid diagnosis, cost, or date.", file=stderr)
            return
        req.update(
            {
                "technician_id": tid,
                "diagnosis": diag,
                "estimated_cost": round(est, 2),
                "expected_date": exp_date,
            }
        )
        if req["status"] == "Received":
            req["status"] = "Diagnosed"
        self._log(req, req["status"], f"Diagnosed by {tid}; estimate {est:.2f}.")
        self._save()
        print("Diagnosis & technician recorded.")

    def _service_approval(self):
        req = self.status_file.get(input("Service ID: ").strip())
        if not req or req["status"] in self.CLOSED_STATUSES or not req["diagnosis"]:
            print("Active diagnosed request not found.", file=stderr)
            return
        print(f"Diagnosis: {req['diagnosis']} | Estimate: {req['estimated_cost']:.2f}")
        decision = input("Approve estimate? (y/n): ").strip().lower()
        if decision not in ("y", "n"):
            print("Enter y or n.", file=stderr)
            return
        req["approval"] = "Approved" if decision == "y" else "Rejected"
        if decision == "n":
            req["status"] = "Cancelled"
            self._restore_parts(req)
        self._log(req, req["status"], f"Estimate {req['approval']}.")
        self._save()
        print(f"Estimate {req['approval']}.")

    def _service_add_parts(self):
        req = self.status_file.get(input("Service ID: ").strip())
        if (
            not req
            or req["status"] in self.CLOSED_STATUSES
            or req["approval"] == "Rejected"
        ):
            print("Active non-rejected request not found.", file=stderr)
            return
        pid = input("Part ID: ").strip()
        part = self.parts_file.get(pid)
        if not part:
            print("Part not found.", file=stderr)
            return
        try:
            qty = int(input("Quantity: ").strip())
        except ValueError:
            print("Invalid quantity.", file=stderr)
            return
        avail = int(part["Available Quantity"])
        if qty <= 0 or qty > avail:
            print("Invalid or insufficient stock.", file=stderr)
            return
        remaining = avail - qty
        part["Available Quantity"] = str(remaining)
        req.setdefault("parts_used", []).append(
            {
                "part_id": pid,
                "part_name": part["Part Name"],
                "qty": qty,
                "unit_price": float(part["Unit Price"]),
                "date": date.today().isoformat(),
            }
        )
        self._log(req, req["status"], f"Used {part['Part Name']} x{qty}.")
        self._save()
        print("Part recorded.")
        if remaining <= int(part["Reorder Level"]):
            print(f"Low stock alert: {part['Part Name']} ({remaining} left)")

    def _complete_service(self, req):
        ready = req["diagnosis"] and req["technician_id"] and req["expected_date"]
        if req["approval"] == "Rejected" or not ready:
            print("Record diagnosis, technician, and expected date first.", file=stderr)
            return False
        curr = str(req["labour_charge"])
        def_d = req["completed_date"] or date.today().isoformat()
        try:
            labour = float(input(f"Labour Charge [{curr}]: ").strip() or curr)
            comp = input(f"Completion Date (YYYY-MM-DD) [{def_d}]: ").strip() or def_d
            comp_d = date.fromisoformat(comp)
            rep_d = date.fromisoformat(req["reported_date"])
            if labour < 0 or comp_d < rep_d:
                raise ValueError
        except ValueError:
            print("Invalid labour charge or completion date.", file=stderr)
            return False
        req["labour_charge"], req["completed_date"] = round(labour, 2), comp
        return True

    def _service_update_status(self):
        req = self.status_file.get(input("Service ID: ").strip())
        if not req or req["status"] == "Cancelled":
            print("Request not found or cancelled.", file=stderr)
            return
        print(" | ".join(f"{i}.{s}" for i, s in enumerate(self.STATUS_FMT, 1)))
        try:
            idx = int(input("New Status Choice: ").strip()) - 1
            if idx not in range(len(self.STATUS_FMT)):
                raise ValueError
        except ValueError:
            print("Invalid Choice.", file=stderr)
            return
        new_status = self.STATUS_FMT[idx]
        if new_status in self.COMPLETED_STATUSES and not self._complete_service(req):
            return
        if new_status == "Cancelled":
            self._restore_parts(req)
        req["status"] = new_status
        self._log(req, new_status, f"Status updated to {new_status}.")
        self._save()
        print(f"Status updated to {new_status}.")

    def _service_receipt(self):
        sid = input("Service ID: ").strip()
        req = self.status_file.get(sid)
        if not req:
            print("Not found.", file=stderr)
            return
        dev = self.device_file.get(req["device_id"], {})
        cust = self.customers_file.get(dev.get("Customer ID", ""), {})
        tech = self.technicians_file.get(req["technician_id"], {})
        lab, parts_cost, tax, total = self._bill(req)
        print(
            f"Service ID: {sid} | Priority: {req['priority']} | "
            f"Status: {req['status']} | Approval: {req['approval']}\n"
            f"Customer: {cust.get('Name', 'N/A')} "
            f"({cust.get('Contact Number', 'N/A')})\n"
            f"Device: {dev.get('Brand', '')} {dev.get('Model', '')} "
            f"[{dev.get('Device Type', '')}] S/N:{dev.get('Serial Number', '')}\n"
            f"Reported: {req['reported_date']} | "
            f"Expected: {req['expected_date'] or 'N/A'} | "
            f"Completed: {req['completed_date'] or 'N/A'}\n"
            f"Fault: {req['fault']} | Diagnosis: {req['diagnosis'] or 'N/A'} | "
            f"Technician: {tech.get('Name', 'Unassigned')}",
        )
        for p in req.get("parts_used", []):
            print(f"Part: {p['part_name']} x{p['qty']} @ {p['unit_price']:.2f}")
        print(
            f"Labour: {lab:.2f} | Parts: {parts_cost:.2f} | "
            f"Tax(18%): {tax:.2f} | Total: {total:.2f}",
        )

    def service(self):
        menu = """1. New Request
2. Diagnose & Assign
3. Estimate Approval
4. Add Parts Used
5. Update Status
6. Receipt
7. Exit
Choice: """
        actions = {
            1: self._service_new_request,
            2: self._service_diagnose,
            3: self._service_approval,
            4: self._service_add_parts,
            5: self._service_update_status,
            6: self._service_receipt,
        }
        self._run_menu(menu, actions)

    def _analytics_data(self):
        reqs = list(self.status_file.values())
        completed = [r for r in reqs if r["status"] in self.COMPLETED_STATUSES]
        cancelled = [r for r in reqs if r["status"] == "Cancelled"]
        pending = [r for r in reqs if r["status"] not in self.CLOSED_STATUSES]
        today = date.today().isoformat()
        faults = Counter(r["fault"].strip().lower() for r in reqs if r["fault"])
        cats = Counter(
            self.device_file.get(r["device_id"], {}).get("Device Type", "Unknown")
            for r in reqs
        )
        techs = Counter(r["technician_id"] for r in completed if r["technician_id"])
        part_usage = Counter()
        for r in reqs:
            if r["status"] != "Cancelled":
                for p in r.get("parts_used", []):
                    part_usage[p["part_id"]] += int(p["qty"])
        tat, cost_cb = defaultdict(list), defaultdict(list)
        lab_rev = parts_rev = tax_rev = total_rev = 0.0
        for r in completed:
            dev = self.device_file.get(r["device_id"], {})
            dtype = dev.get("Device Type", "Unknown")
            brand = dev.get("Brand", "Unknown")
            if r["reported_date"] and r["completed_date"]:
                c_d = date.fromisoformat(r["completed_date"])
                r_d = date.fromisoformat(r["reported_date"])
                tat[dtype].append(max((c_d - r_d).days, 0))
            lab, p_cost, tax, tot = self._bill(r)
            lab_rev += lab
            parts_rev += p_cost
            tax_rev += tax
            total_rev += tot
            cost_cb[f"{dtype} ({brand})"].append(tot)
        low_stock = [
            f"{p['Part Name']} ({p['Available Quantity']})"
            for p in self.parts_file.values()
            if int(p["Available Quantity"]) <= int(p["Reorder Level"])
        ]
        overdue = [
            r["service_id"]
            for r in reqs
            if r["status"] != "Cancelled"
            and r["expected_date"]
            and (r["completed_date"] or today) > r["expected_date"]
        ]
        n = self.TOP_N
        rev = (
            round(lab_rev, 2),
            round(parts_rev, 2),
            round(tax_rev, 2),
            round(total_rev, 2),
        )
        return {
            "total": len(reqs),
            "completed": len(completed),
            "pending": len(pending),
            "cancelled": len(cancelled),
            "faults": faults.most_common(n),
            "cats": cats.most_common(n),
            "techs": techs.most_common(n),
            "tat": {k: sum(v) / len(v) for k, v in tat.items()},
            "cost_cb": {k: sum(v) / len(v) for k, v in cost_cb.items()},
            "rev": rev,
            "low_stock": low_stock,
            "most_used": part_usage.most_common(n),
            "parts_units": sum(part_usage.values()),
            "overdue": overdue,
        }

    def analytics(self):
        d = self._analytics_data()
        lab, p_rev, tax, tot = d["rev"]
        top_faults = ", ".join(f"{k} ({v})" for k, v in d["faults"]) or "None"
        top_cats = ", ".join(f"{k} ({v})" for k, v in d["cats"]) or "None"
        avg_tat = ", ".join(f"{k}: {v:.1f}" for k, v in d["tat"].items()) or "N/A"
        top_techs = (
            ", ".join(
                f"{self.technicians_file.get(k, {}).get('Name', k)} ({v})"
                for k, v in d["techs"]
            )
            or "None"
        )
        most_used = (
            ", ".join(
                f"{self.parts_file.get(k, {}).get('Part Name', k)} ({v})"
                for k, v in d["most_used"]
            )
            or "None"
        )
        avg_cost = ", ".join(f"{k}: {v:.2f}" for k, v in d["cost_cb"].items()) or "N/A"
        print(
            f"Requests -> Total: {d['total']} | Completed: {d['completed']} | "
            f"Pending: {d['pending']} | Cancelled: {d['cancelled']}\n"
            f"Top Faults: {top_faults}\n"
            f"Top Device Types: {top_cats}\n"
            f"Avg Turnaround (days): {avg_tat}\n"
            f"Top Technicians: {top_techs}\n"
            f"Revenue -> Labour: {lab:.2f} | Parts: {p_rev:.2f} | "
            f"Tax: {tax:.2f} | Total: {tot:.2f}\n"
            f"Low Stock Parts: {', '.join(d['low_stock']) or 'None'}\n"
            f"Most Used Parts: {most_used}\n"
            f"Avg Cost by Type/Brand: {avg_cost}\n"
            f"Overdue Requests: {', '.join(d['overdue']) or 'None'}",
        )

    def _report_history(self, by_device=False):
        label = "Device" if by_device else "Customer"
        q = input(f"{label} ID (blank=all): ").strip()
        rows = []
        for r in self.status_file.values():
            dev = self.device_file.get(r["device_id"], {})
            cid = dev.get("Customer ID", "N/A")
            if q and q != (r["device_id"] if by_device else cid):
                continue
            done = r["status"] in self.COMPLETED_STATUSES
            rows.append(
                {
                    "Service ID": r["service_id"],
                    "Customer ID": cid,
                    "Device ID": r["device_id"],
                    "Device": f"{dev.get('Brand', '')} {dev.get('Model', '')}".strip(),
                    "Fault": r["fault"],
                    "Status": r["status"],
                    "Bill": f"{self._bill(r)[3]:.2f}" if done else "-",
                }
            )
        self._print_rows(rows)

    def _report_technicians(self):
        rows = []
        for tid, tech in self.technicians_file.items():
            jobs = [r for r in self.status_file.values() if r["technician_id"] == tid]
            rows.append(
                {
                    "Technician ID": tid,
                    "Name": tech["Name"],
                    "Availability": tech["Availability"],
                    "Active": sum(
                        r["status"] not in self.CLOSED_STATUSES for r in jobs
                    ),
                    "Completed": sum(
                        r["status"] in self.COMPLETED_STATUSES for r in jobs
                    ),
                }
            )
        self._print_rows(rows)

    def _report_pending(self):
        rows = [
            {
                "Service ID": r["service_id"],
                "Device ID": r["device_id"],
                "Priority": r["priority"],
                "Status": r["status"],
                "Tech": r["technician_id"] or "None",
                "Expected": r["expected_date"] or "N/A",
            }
            for r in self.status_file.values()
            if r["status"] not in self.CLOSED_STATUSES
        ]
        self._print_rows(rows)

    def _report_parts(self):
        qty, val = defaultdict(int), defaultdict(float)
        for r in self.status_file.values():
            if r["status"] != "Cancelled":
                for p in r.get("parts_used", []):
                    qty[p["part_id"]] += int(p["qty"])
                    val[p["part_id"]] += int(p["qty"]) * float(p["unit_price"])
        rows = [
            {
                "Part ID": pid,
                "Part Name": p["Part Name"],
                "Used": qty[pid],
                "Value": f"{val[pid]:.2f}",
                "Stock": p["Available Quantity"],
                "Reorder": p["Reorder Level"],
            }
            for pid, p in self.parts_file.items()
        ]
        self._print_rows(rows)

    def _report_revenue(self):
        rows = []
        for r in self.status_file.values():
            if r["status"] in self.COMPLETED_STATUSES:
                lab, p_cost, tax, tot = self._bill(r)
                rows.append(
                    {
                        "Service ID": r["service_id"],
                        "Completed": r["completed_date"],
                        "Labour": f"{lab:.2f}",
                        "Parts": f"{p_cost:.2f}",
                        "Tax": f"{tax:.2f}",
                        "Total": f"{tot:.2f}",
                    }
                )
        self._print_rows(rows)
        lab, p_rev, tax, tot = self._analytics_data()["rev"]
        print(
            f"Totals -> Labour: {lab:.2f} | Parts: {p_rev:.2f} | "
            f"Tax: {tax:.2f} | Total: {tot:.2f}",
        )

    def _report_summary(self):
        d = self._analytics_data()
        lab, p_rev, tax, tot = d["rev"]
        print(
            f"Requests Received: {d['total']} | Completed: {d['completed']} | "
            f"Pending: {d['pending']} | Cancelled: {d['cancelled']}\n"
            f"Parts Used (units): {d['parts_units']} | Revenue -> "
            f"Labour: {lab:.2f} | Parts: {p_rev:.2f} | Tax: {tax:.2f} | "
            f"Total: {tot:.2f}",
        )

    def reports(self):
        menu = """1. Customer History
2. Device Repairs
3. Technician Workload
4. Pending Services
5. Part Consumption
6. Revenue
7. Overall Summary
8. Exit
Choice: """
        actions = {
            1: lambda: self._report_history(False),
            2: lambda: self._report_history(True),
            3: self._report_technicians,
            4: self._report_pending,
            5: self._report_parts,
            6: self._report_revenue,
            7: self._report_summary,
        }
        self._run_menu(menu, actions)
