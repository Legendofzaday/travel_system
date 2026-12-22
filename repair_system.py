import json
from collections import Counter, defaultdict
from csv import DictReader, DictWriter
from datetime import date, datetime, timezone
from pathlib import Path
from sys import stderr
from constants import (
    BASE_PATH,
    CLOSED_STATUSES,
    CUSTOMER_FMT,
    CUSTOMERS_PATH,
    DEVICE_FMT,
    DEVICES_PATH,
    PARTS_FMT,
    PARTS_PATH,
    STATUS_FMT,
    STATUS_PATH,
    TAX_RATE,
    TECHNICIAN_FMT,
    TECHNICIANS_PATH,
)


class RepairSystem:
    def __init__(self) -> None:
        BASE_PATH.mkdir(parents=True, exist_ok=True)
        self.customers_file = self._load_csv(CUSTOMERS_PATH)
        self.device_file = self._load_csv(DEVICES_PATH)
        self.technicians_file = self._load_csv(TECHNICIANS_PATH)
        self.parts_file = self._load_csv(PARTS_PATH)
        self.status_file = self._load_json(STATUS_PATH)

    def _today_iso(self) -> str:
        return datetime.now(tz=timezone.utc).astimezone().date().isoformat()

    def _load_csv(self, path: Path) -> dict:
        if not path.exists():
            return {}
        with path.open("r", newline="", encoding="utf-8") as f:
            reader = DictReader(f)
            if not reader.fieldnames:
                return {}
            key = reader.fieldnames[0]
            return {row[key]: row for row in reader if row.get(key)}

    def _load_json(self, path: Path) -> dict:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _save(self) -> None:
        tables = (
            (CUSTOMERS_PATH, self.customers_file, CUSTOMER_FMT),
            (DEVICES_PATH, self.device_file, DEVICE_FMT),
            (TECHNICIANS_PATH, self.technicians_file, TECHNICIAN_FMT),
            (PARTS_PATH, self.parts_file, PARTS_FMT),
        )
        for path, store, fields in tables:
            with path.open("w", newline="", encoding="utf-8") as f:
                writer = DictWriter(f, fields)
                writer.writeheader()
                writer.writerows(store.values())
        with STATUS_PATH.open("w", encoding="utf-8") as f:
            json.dump(self.status_file, f)

    def _validate_field(self, field: str, val: str) -> bool:
        num_fields = ("Unit Price", "Available Quantity", "Reorder Level")
        if field == "Customer ID" and val not in self.customers_file:
            print("Customer ID not found.", file=stderr)
            return False
        if field in num_fields:
            try:
                num = float(val) if field == "Unit Price" else int(val)
            except ValueError:
                print(f"Invalid {field}.", file=stderr)
                return False
            if num < 0:
                print(f"Invalid {field}.", file=stderr)
                return False
        return True

    def _crud_add(self, file: dict, fmt: tuple[str, ...]) -> None:
        id_key = fmt[0]
        item_id = input(f"{id_key}: ").strip()
        if not item_id or item_id in file:
            print("Invalid or duplicate ID.", file=stderr)
            return
        record = {id_key: item_id}
        for field in fmt[1:]:
            val = input(f"{field}: ").strip()
            if not val:
                print(f"{field} required.", file=stderr)
                return
            if not self._validate_field(field, val):
                return
            record[field] = val
        file[item_id] = record
        print("Added.")

    def _crud_display(self, file: dict) -> None:
        if not file:
            print("No records found.")
            return
        for row in file.values():
            print(" | ".join(f"{k}: {v}" for k, v in row.items()))

    def _crud_search(self, file: dict) -> None:
        query = input("Search: ").strip().lower()
        matches = [
            row
            for row in file.values()
            if any(query in v.lower() for v in row.values())
        ]
        if not matches:
            print("Not found.")
            return
        for row in matches:
            print(" | ".join(f"{k}: {v}" for k, v in row.items()))

    def _crud_update(self, file: dict, fmt: tuple[str, ...]) -> None:
        id_key = fmt[0]
        item_id = input(f"{id_key} to update: ").strip()
        if item_id not in file:
            print("Not found.", file=stderr)
            return
        updated = file[item_id].copy()
        for field in fmt[1:]:
            val = input(f"{field} [{updated[field]}]: ").strip()
            if not val:
                continue
            if not self._validate_field(field, val):
                return
            updated[field] = val
        file[item_id] = updated
        print("Updated.")

    def _crud_delete(self, file: dict, id_key: str) -> None:
        target = input(f"{id_key} to delete: ").strip()
        print("Deleted." if file.pop(target, None) else "Not found.")

    def _crud(self, file: dict, fmt: tuple[str, ...]) -> None:
        menu = "1.Add\n2.Display\n3.Search\n4.Update\n5.Delete\n6.Exit\nChoice: "
        actions = {
            1: lambda: self._crud_add(file, fmt),
            2: lambda: self._crud_display(file),
            3: lambda: self._crud_search(file),
            4: lambda: self._crud_update(file, fmt),
            5: lambda: self._crud_delete(file, fmt[0]),
        }
        while True:
            try:
                choice = int(input(menu).strip())
                if choice == 6:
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
        self._save()

    def customers(self) -> None:
        self._crud(self.customers_file, CUSTOMER_FMT)

    def devices(self) -> None:
        self._crud(self.device_file, DEVICE_FMT)

    def technicians(self) -> None:
        self._crud(self.technicians_file, TECHNICIAN_FMT)

    def spare_parts(self) -> None:
        self._crud(self.parts_file, PARTS_FMT)

    def _service_new_request(self) -> None:
        sid = input("Service ID: ").strip()
        if not sid or sid in self.status_file:
            print("Invalid or duplicate Service ID.", file=stderr)
            return
        did = input("Device ID: ").strip()
        if did not in self.device_file:
            print("Registered Device ID required.", file=stderr)
            return
        rep_date = (
            input("Reported Date (YYYY-MM-DD) [today]: ").strip() or self._today_iso()
        )
        _ = date.fromisoformat(rep_date)
        fault = input("Fault Description: ").strip()
        if not fault:
            print("Fault description required.", file=stderr)
            return
        raw_prio = input("Priority (Low/Medium/High) [Medium]: ").strip()
        priority = raw_prio.title() or "Medium"
        self.status_file[sid] = {
            "service_id": sid,
            "device_id": did,
            "reported_date": rep_date,
            "fault": fault,
            "priority": priority,
            "status": STATUS_FMT[0],
            "diagnosis": "",
            "estimated_cost": 0.0,
            "technician_id": "",
            "expected_date": "",
            "completed_date": "",
            "approval": "Pending",
            "parts_used": [],
            "labour_charge": 0.0,
        }
        print("Service request created.")

    def _service_diagnose(self) -> None:
        sid = input("Service ID: ").strip()
        req = self.status_file.get(sid)
        if not req or req.get("status") in CLOSED_STATUSES:
            print("Active request not found.", file=stderr)
            return
        dev = self.device_file.get(str(req["device_id"]), {})
        dtype = dev.get("Device Type", "").lower()
        matching = [
            tech
            for tech in self.technicians_file.values()
            if dtype and dtype in tech.get("Specialization", "").lower()
        ]
        for tech in matching or list(self.technicians_file.values()):
            print(
                f"{tech['Technician ID']} | {tech['Name']} | "
                f"{tech['Specialization']} | {tech['Availability']}",
            )
        tid = input("Technician ID: ").strip()
        if tid not in self.technicians_file:
            print("Technician not found.", file=stderr)
            return
        diag = input("Diagnosis: ").strip()
        est = float(input("Estimated Repair Cost: ").strip())
        exp_date = input("Expected Completion Date (YYYY-MM-DD): ").strip()
        invalid_date = date.fromisoformat(exp_date) < date.fromisoformat(
            str(req["reported_date"]),
        )
        if not diag or est < 0 or invalid_date:
            print("Invalid diagnosis, cost, or date.", file=stderr)
            return
        req["technician_id"] = tid
        req["diagnosis"] = diag
        req["estimated_cost"] = est
        req["expected_date"] = exp_date
        if req.get("status") == "Received":
            req["status"] = "Diagnosed"
        print("Diagnosis & technician recorded.")

    def _service_approval(self) -> None:
        sid = input("Service ID: ").strip()
        req = self.status_file.get(sid)
        if not req:
            print("Not found.", file=stderr)
            return
        print(
            f"Diagnosis: {req['diagnosis']} | Estimate: {req['estimated_cost']}",
        )
        decision = input("Approve estimate? (y/n): ").strip().lower()
        if decision not in ("y", "n"):
            print("Enter y or n.", file=stderr)
            return
        req["approval"] = "Approved" if decision == "y" else "Rejected"
        if decision == "n":
            req["status"] = "Cancelled"
        print(f"Estimate {req['approval']}.")

    def _service_add_parts(self) -> None:
        sid = input("Service ID: ").strip()
        req = self.status_file.get(sid)
        if not req or req.get("status") in CLOSED_STATUSES:
            print("Active request not found.", file=stderr)
            return
        pid = input("Part ID: ").strip()
        part = self.parts_file.get(pid)
        if not part:
            print("Part not found.", file=stderr)
            return
        qty = int(input("Quantity: ").strip())
        avail = int(part["Available Quantity"])
        if qty <= 0 or qty > avail:
            print("Invalid or insufficient stock.", file=stderr)
            return
        part["Available Quantity"] = str(avail - qty)
        parts_used = req.setdefault("parts_used", [])
        parts_used.append(
            {
                "part_id": pid,
                "part_name": part["Part Name"],
                "qty": qty,
                "unit_price": float(part["Unit Price"]),
            },
        )
        print("Part recorded.")
        if avail - qty <= int(part["Reorder Level"]):
            print(
                f"Low stock alert: {part['Part Name']} ({avail - qty} left)",
            )

    def _complete_service(self, req: dict) -> bool:
        if not req.get("diagnosis") or not req.get("technician_id"):
            print("Record diagnosis and technician first.", file=stderr)
            return False
        curr_labour = str(req.get("labour_charge", 0.0))
        labour = float(
            input(f"Labour Charge [{curr_labour}]: ").strip() or curr_labour,
        )
        if labour < 0:
            print("Invalid input.", file=stderr)
            return False
        comp_date = (
            input("Completion Date (YYYY-MM-DD) [today]: ").strip() or self._today_iso()
        )
        if date.fromisoformat(comp_date) < date.fromisoformat(
            str(req["reported_date"]),
        ):
            print("Completion date before reported date.", file=stderr)
            return False
        req["labour_charge"] = labour
        req["completed_date"] = comp_date
        return True

    def _service_update_status(self) -> None:
        sid = input("Service ID: ").strip()
        req = self.status_file.get(sid)
        if not req:
            print("Not found.", file=stderr)
            return
        print(" | ".join(f"{i}.{s}" for i, s in enumerate(STATUS_FMT, 1)))
        idx = int(input("New Status Choice: ").strip()) - 1
        if idx not in range(len(STATUS_FMT)):
            print("Invalid input.", file=stderr)
            return
        new_status = STATUS_FMT[idx]
        if new_status in ("Completed", "Delivered") and not self._complete_service(
            req,
        ):
            return
        req["status"] = new_status
        print(f"Status updated to {new_status}.")

    def _service_receipt(self) -> None:
        sid = input("Service ID: ").strip()
        req = self.status_file.get(sid)
        if not req:
            print("Not found.", file=stderr)
            return
        dev = self.device_file.get(str(req["device_id"]), {})
        cust = self.customers_file.get(dev.get("Customer ID", ""), {})
        tech = self.technicians_file.get(str(req.get("technician_id", "")), {})
        used = req.get("parts_used", [])
        parts_cost = sum(
            (int(str(p["qty"])) * float(str(p["unit_price"])) for p in used),
            0.0,
        )
        labour = float(str(req.get("labour_charge", 0.0)))
        tax = round((labour + parts_cost) * TAX_RATE, 2)
        total = round(labour + parts_cost + tax, 2)
        print(
            f"Service ID: {sid} | Status: {req['status']} | "
            f"Approval: {req['approval']}\n"
            f"Customer: {cust.get('Name', 'N/A')} "
            f"({cust.get('Contact Number', 'N/A')})\n"
            f"Device: {dev.get('Brand', '')} {dev.get('Model', '')} "
            f"[{dev.get('Device Type', '')}] "
            f"S/N:{dev.get('Serial Number', '')}\n"
            f"Reported: {req['reported_date']} | "
            f"Expected: {req.get('expected_date') or 'N/A'} | "
            f"Completed: {req.get('completed_date') or 'N/A'}\n"
            f"Fault: {req['fault']} | "
            f"Diagnosis: {req.get('diagnosis') or 'N/A'}\n"
            f"Technician: {tech.get('Name', 'Unassigned')}",
        )
        for p in used:
            print(f"Part: {p['part_name']} x{p['qty']} @ {p['unit_price']}")
        print(
            f"Labour: {labour:.2f} | Parts: {parts_cost:.2f} | "
            f"Tax(18%): {tax:.2f} | Total: {total:.2f}",
        )

    def _service_history(self) -> None:
        query = input("Filter (Customer ID / Device ID / blank=all): ").strip()
        for req in self.status_file.values():
            dev = self.device_file.get(str(req["device_id"]), {})
            if not query or query in (
                str(req["device_id"]),
                dev.get("Customer ID", ""),
            ):
                print(
                    f"{req['service_id']} | Dev:{req['device_id']} | "
                    f"Cust:{dev.get('Customer ID', 'N/A')} | "
                    f"{req['fault']} | {req['status']} | "
                    f"Tech:{req.get('technician_id') or 'None'}",
                )

    def service(self) -> None:
        menu = (
            "1.New Request\n2.Diagnose & Assign\n3.Estimate Approval\n"
            "4.Add Parts Used\n5.Update Status\n6.Receipt\n7.History\n"
            "8.Exit\nChoice: "
        )
        actions = {
            1: self._service_new_request,
            2: self._service_diagnose,
            3: self._service_approval,
            4: self._service_add_parts,
            5: self._service_update_status,
            6: self._service_receipt,
            7: self._service_history,
        }
        while True:
            try:
                choice = int(input(menu).strip())
                if choice == 8:
                    break
                action = actions.get(choice)
                if action:
                    action()
                else:
                    print("Invalid input.", file=stderr)
            except ValueError:
                print("Invalid input.", file=stderr)
            except (KeyboardInterrupt, EOFError):
                break
        self._save()

    def analytics(self) -> None:
        reqs = list(self.status_file.values())
        active_states = (
            "Received",
            "Diagnosed",
            "Awaiting Parts",
            "In Progress",
        )
        completed = [r for r in reqs if r.get("status") in ("Completed", "Delivered")]
        cancelled = [r for r in reqs if r.get("status") == "Cancelled"]
        pending = [r for r in reqs if r.get("status") in active_states]
        today_iso = self._today_iso()
        fault_counts = Counter(
            str(r.get("fault", "")).strip().lower() for r in reqs if r.get("fault")
        )
        cat_counts = Counter(
            self.device_file.get(str(r.get("device_id", "")), {}).get(
                "Device Type",
                "Unknown",
            )
            for r in reqs
        )
        tech_counts = Counter(
            str(r["technician_id"]) for r in completed if r.get("technician_id")
        )
        tat_by_cat = defaultdict(list)
        cost_by_cat_brand = defaultdict(list)
        part_usage = Counter()
        labour_rev = 0.0
        parts_rev = 0.0
        for r in reqs:
            if r.get("status") == "Cancelled":
                continue
            for p in r.get("parts_used", []):
                part_usage[str(p["part_id"])] += int(str(p["qty"]))
        for r in completed:
            dev = self.device_file.get(str(r.get("device_id", "")), {})
            dtype = dev.get("Device Type", "Unknown")
            brand = dev.get("Brand", "Unknown")
            if r.get("reported_date") and r.get("completed_date"):
                days = (
                    date.fromisoformat(str(r["completed_date"]))
                    - date.fromisoformat(str(r["reported_date"]))
                ).days
                tat_by_cat[dtype].append(max(days, 0))
            used = r.get("parts_used", [])
            p_cost = sum(
                (int(str(p["qty"])) * float(str(p["unit_price"])) for p in used),
                0.0,
            )
            l_cost = float(str(r.get("labour_charge", 0.0)))
            labour_rev += l_cost
            parts_rev += p_cost
            cost_by_cat_brand[f"{dtype} ({brand})"].append(
                round((l_cost + p_cost) * (1 + TAX_RATE), 2),
            )
        tax_rev = round((labour_rev + parts_rev) * TAX_RATE, 2)
        total_rev = round(labour_rev + parts_rev + tax_rev, 2)
        low_stock = [
            p
            for p in self.parts_file.values()
            if int(p["Available Quantity"]) <= int(p["Reorder Level"])
        ]
        overdue = [
            str(r["service_id"])
            for r in reqs
            if r.get("status") != "Cancelled"
            and r.get("expected_date")
            and (str(r.get("completed_date") or today_iso) > str(r["expected_date"]))
        ]
        top_faults = ", ".join(f"{k} ({v})" for k, v in fault_counts.most_common(3))
        top_cats = ", ".join(f"{k} ({v})" for k, v in cat_counts.most_common(3))
        avg_tat = ", ".join(
            f"{k}: {sum(v) / len(v):.1f}" for k, v in tat_by_cat.items()
        )
        top_techs = ", ".join(
            f"{self.technicians_file[k]['Name'] if k in self.technicians_file else k}"
            f" ({v})"
            for k, v in tech_counts.most_common(3)
        )
        low_stock_str = ", ".join(
            f"{p['Part Name']} ({p['Available Quantity']})" for p in low_stock
        )
        most_used_str = ", ".join(
            f"{self.parts_file[k]['Part Name'] if k in self.parts_file else k} ({v})"
            for k, v in part_usage.most_common(3)
        )
        avg_cost = ", ".join(
            f"{k}: {sum(v) / len(v):.2f}" for k, v in cost_by_cat_brand.items()
        )
        print(
            f"Requests -> Total: {len(reqs)} | Completed: {len(completed)} | "
            f"Pending: {len(pending)} | Cancelled: {len(cancelled)}\n"
            f"Top Faults: {top_faults or 'None'}\n"
            f"Top Device Types: {top_cats or 'None'}\n"
            f"Avg Turnaround (days): {avg_tat or 'N/A'}\n"
            f"Top Technicians: {top_techs or 'None'}\n"
            f"Revenue -> Labour: {labour_rev:.2f} | Parts: {parts_rev:.2f} | "
            f"Tax: {tax_rev:.2f} | Total: {total_rev:.2f}\n"
            f"Low Stock Parts: {low_stock_str or 'None'}\n"
            f"Most Used Parts: {most_used_str or 'None'}\n"
            f"Avg Cost by Type/Brand: {avg_cost or 'N/A'}\n"
            f"Overdue Requests: {', '.join(overdue) or 'None'}",
        )
