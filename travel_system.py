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
    return root / "travel_system"


class TravelSystem:
    BASE_PATH = _get_base_path()
    CUSTOMERS_PATH = BASE_PATH / "customers.csv"
    PACKAGES_PATH = BASE_PATH / "packages.csv"
    PAYMENTS_PATH = BASE_PATH / "payments.csv"
    BOOKINGS_PATH = BASE_PATH / "bookings.json"
    TOP_N = 3
    LIMITED_SEATS = 5
    BOOKING_STATUSES = ("Confirmed", "Cancelled")
    PAYMENT_METHODS = ("Cash", "Card", "UPI", "Bank Transfer")
    PAYMENT_STATUSES = ("Paid", "Pending", "Refunded")
    CUSTOMER_FMT = ("Customer ID", "Name", "Contact Number")
    PACKAGE_FMT = (
        "Package ID",
        "Destination",
        "Duration",
        "Price",
        "Available Seats",
    )
    PAYMENT_FMT = (
        "Payment ID",
        "Booking ID",
        "Customer ID",
        "Amount",
        "Payment Method",
        "Payment Date",
        "Status",
    )

    def __init__(self):
        self.BASE_PATH.mkdir(parents=True, exist_ok=True)
        self._load_data()

    def _load_data(self):
        self.customers_file = self._load_csv(self.CUSTOMERS_PATH)
        self.packages_file = self._load_csv(self.PACKAGES_PATH)
        self.payments_file = self._load_csv(self.PAYMENTS_PATH)
        self.bookings_file = self._load_json(self.BOOKINGS_PATH)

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
            (self.PACKAGES_PATH, self.packages_file, self.PACKAGE_FMT),
            (self.PAYMENTS_PATH, self.payments_file, self.PAYMENT_FMT),
        ):
            with path.open("w", newline="", encoding="utf-8") as f:
                writer = DictWriter(f, fields)
                writer.writeheader()
                writer.writerows(store.values())  # pyright: ignore[reportArgumentType]
        with self.BOOKINGS_PATH.open("w", encoding="utf-8") as f:
            json.dump(self.bookings_file, f, indent=2)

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

    def _validate_field(self, field, val):
        if field in ("Price", "Available Seats"):
            try:
                if (float(val) if field == "Price" else int(val)) < 0:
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
            if not self._validate_field(field, val):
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
        has_cust_bk = any(
            b["customer_id"] == target for b in self.bookings_file.values()
        )
        if id_key == "Customer ID" and has_cust_bk:
            print("Customer has existing bookings.", file=stderr)
            return
        has_pkg_bk = any(
            b["package_id"] == target for b in self.bookings_file.values()
        )
        if id_key == "Package ID" and has_pkg_bk:
            print("Package has existing bookings.", file=stderr)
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
        fields = ("Customer ID", "Name", "Contact Number", None)
        self._crud(self.customers_file, self.CUSTOMER_FMT, fields)

    def _packages_by_budget(self):
        try:
            budget = float(input("Maximum Budget: ").strip())
            if budget < 0:
                raise ValueError
        except ValueError:
            print("Invalid budget.", file=stderr)
            return
        matches = [
            p for p in self.packages_file.values() if float(p["Price"]) <= budget
        ]
        self._print_rows(matches)

    def _packages_limited(self):
        raw = input(f"Seat Threshold [{self.LIMITED_SEATS}]: ").strip()
        try:
            limit = int(raw) if raw else self.LIMITED_SEATS
            if limit < 0:
                raise ValueError
        except ValueError:
            print("Invalid threshold.", file=stderr)
            return
        matches = [
            p
            for p in self.packages_file.values()
            if int(p["Available Seats"]) <= limit
        ]
        self._print_rows(matches)

    def packages(self):
        fields = ("Package ID", "Destination", None)
        menu = """1. Add Package
2. Display All Packages
3. Search Packages
4. Update Package
5. Delete Package
6. Packages Within Budget
7. Limited Availability Packages
8. Exit
Choice: """
        actions = {
            1: lambda: self._crud_edit(self.packages_file, self.PACKAGE_FMT, False),
            2: lambda: self._print_rows(list(self.packages_file.values())),
            3: lambda: self._crud_search(self.packages_file, fields),
            4: lambda: self._crud_edit(self.packages_file, self.PACKAGE_FMT, True),
            5: lambda: self._crud_delete(self.packages_file, self.PACKAGE_FMT[0]),
            6: self._packages_by_budget,
            7: self._packages_limited,
        }
        self._run_menu(menu, actions)

    def _match_method(self, raw):
        methods = {m.lower(): m for m in self.PAYMENT_METHODS}
        return methods.get((raw or "Cash").lower())

    def _create_payment(self, booking, method, pay_date):
        base = f"PAY-{booking['booking_id']}"
        pay_id, idx = base, 1
        while pay_id in self.payments_file:
            pay_id = f"{base}-{idx}"
            idx += 1
        self.payments_file[pay_id] = {
            "Payment ID": pay_id,
            "Booking ID": booking["booking_id"],
            "Customer ID": booking["customer_id"],
            "Amount": f"{booking['total_cost']:.2f}",
            "Payment Method": method,
            "Payment Date": pay_date,
            "Status": "Paid",
        }
        booking["payment_status"] = "Paid"
        return pay_id

    def _booking_new(self):
        bid = input("Booking ID: ").strip()
        if not bid or bid in self.bookings_file:
            print("Invalid or duplicate Booking ID.", file=stderr)
            return
        cid = input("Customer ID: ").strip()
        if cid not in self.customers_file:
            print("Registered customer required.", file=stderr)
            return
        pid = input("Package ID: ").strip()
        pkg = self.packages_file.get(pid)
        if not pkg:
            print("Package not found.", file=stderr)
            return
        try:
            travellers = int(input("Number of Travellers: ").strip())
            if travellers <= 0:
                raise ValueError
        except ValueError:
            print("Invalid number of travellers.", file=stderr)
            return
        avail = int(pkg["Available Seats"])
        if travellers > avail:
            print(f"Insufficient seats available ({avail} left).", file=stderr)
            return
        today = date.today().isoformat()
        b_date = input(f"Booking Date (YYYY-MM-DD) [{today}]: ").strip() or today
        try:
            date.fromisoformat(b_date)
        except ValueError:
            print("Invalid Booking Date (YYYY-MM-DD).", file=stderr)
            return
        unit_price = round(float(pkg["Price"]), 2)
        total_cost = round(unit_price * travellers, 2)
        print(f"Total Booking Cost: {total_cost:.2f}")
        pay_now = input("Record payment now? (y/n) [y]: ").strip().lower() or "y"
        if pay_now not in ("y", "n"):
            print("Enter y or n.", file=stderr)
            return
        method = None
        if pay_now == "y":
            opts = "/".join(self.PAYMENT_METHODS)
            method = self._match_method(
                input(f"Payment Method ({opts}) [Cash]: ").strip()
            )
            if not method:
                print("Invalid payment method.", file=stderr)
                return
        pkg["Available Seats"] = str(avail - travellers)
        booking = {
            "booking_id": bid,
            "customer_id": cid,
            "package_id": pid,
            "destination": pkg["Destination"],
            "travellers": travellers,
            "unit_price": unit_price,
            "total_cost": total_cost,
            "booking_date": b_date,
            "status": "Confirmed",
            "payment_status": "Pending",
        }
        if pay_now == "y":
            self._create_payment(booking, method, b_date)
        self.bookings_file[bid] = booking
        self._save()
        print(
            f"Booking confirmed. Total: {total_cost:.2f} | "
            f"Remaining Seats: {pkg['Available Seats']}"
        )

    def _booking_cancel(self):
        bid = input("Booking ID to cancel: ").strip()
        booking = self.bookings_file.get(bid)
        if not booking or booking["status"] == "Cancelled":
            print("Active booking not found.", file=stderr)
            return
        pkg = self.packages_file.get(booking["package_id"])
        if pkg:
            restored = int(pkg["Available Seats"]) + int(booking["travellers"])
            pkg["Available Seats"] = str(restored)
        booking["status"] = "Cancelled"
        refunded = False
        for pay in self.payments_file.values():
            if pay["Booking ID"] == bid and pay["Status"] == "Paid":
                pay["Status"] = "Refunded"
                refunded = True
        booking["payment_status"] = "Refunded" if refunded else "Cancelled"
        self._save()
        print("Booking cancelled and seats restored.")

    def _booking_record_payment(self):
        bid = input("Booking ID: ").strip()
        booking = self.bookings_file.get(bid)
        if not booking or booking["status"] == "Cancelled":
            print("Active booking not found.", file=stderr)
            return
        if booking["payment_status"] == "Paid":
            print("Booking is already paid.", file=stderr)
            return
        opts = "/".join(self.PAYMENT_METHODS)
        method = self._match_method(input(f"Payment Method ({opts}) [Cash]: ").strip())
        if not method:
            print("Invalid payment method.", file=stderr)
            return
        today = date.today().isoformat()
        p_date = input(f"Payment Date (YYYY-MM-DD) [{today}]: ").strip() or today
        try:
            date.fromisoformat(p_date)
        except ValueError:
            print("Invalid Payment Date (YYYY-MM-DD).", file=stderr)
            return
        pay_id = self._create_payment(booking, method, p_date)
        self._save()
        print(f"Payment {pay_id} recorded ({booking['total_cost']:.2f}).")

    def _booking_receipt(self):
        bid = input("Booking ID: ").strip()
        b = self.bookings_file.get(bid)
        if not b:
            print("Not found.", file=stderr)
            return
        cust = self.customers_file.get(b["customer_id"], {})
        pkg = self.packages_file.get(b["package_id"], {})
        dest = pkg.get("Destination", b.get("destination", "N/A"))
        print(
            f"Booking ID: {bid} | Date: {b['booking_date']} | "
            f"Status: {b['status']} | Payment: {b['payment_status']}\n"
            f"Customer: {cust.get('Name', 'N/A')} "
            f"({cust.get('Contact Number', 'N/A')})\n"
            f"Package: {b['package_id']} - {dest} "
            f"[{pkg.get('Duration', 'N/A')}]\n"
            f"Travellers: {b['travellers']} @ {b['unit_price']:.2f} | "
            f"Total Cost: {b['total_cost']:.2f}"
        )
        for pay in self.payments_file.values():
            if pay["Booking ID"] == bid:
                print(
                    f"Payment: {pay['Payment ID']} | {pay['Payment Method']} | "
                    f"{pay['Payment Date']} | {pay['Amount']} ({pay['Status']})"
                )

    def bookings(self):
        menu = """1. New Booking
2. Display All Bookings
3. Cancel Booking
4. Record Payment
5. Display Payments
6. Booking Receipt
7. Exit
Choice: """
        actions = {
            1: self._booking_new,
            2: lambda: self._print_rows(list(self.bookings_file.values())),
            3: self._booking_cancel,
            4: self._booking_record_payment,
            5: lambda: self._print_rows(list(self.payments_file.values())),
            6: self._booking_receipt,
        }
        self._run_menu(menu, actions)

    def _analytics_data(self):
        all_bookings = list(self.bookings_file.values())
        confirmed = [b for b in all_bookings if b["status"] == "Confirmed"]
        cancelled = [b for b in all_bookings if b["status"] == "Cancelled"]
        dest_counts = Counter()
        cust_counts = Counter()
        pkg_rev = defaultdict(float)
        dest_stats = defaultdict(
            lambda: {"bookings": 0, "travellers": 0, "revenue": 0.0}
        )
        total_rev = 0.0
        for b in confirmed:
            pkg = self.packages_file.get(b["package_id"], {})
            dest = pkg.get("Destination", b.get("destination", "Unknown"))
            cost = float(b["total_cost"])
            travellers = int(b["travellers"])
            dest_counts[dest] += 1
            cust_counts[b["customer_id"]] += 1
            pkg_rev[b["package_id"]] += cost
            dest_stats[dest]["bookings"] += 1
            dest_stats[dest]["travellers"] += travellers
            dest_stats[dest]["revenue"] += cost
            total_rev += cost
        paid_rev = sum(
            float(p["Amount"])
            for p in self.payments_file.values()
            if p["Status"] == "Paid"
        )
        top_pkg = max(pkg_rev.items(), key=lambda x: x[1]) if pkg_rev else None
        avg_val = round(total_rev / len(confirmed), 2) if confirmed else 0.0
        frequent = [(cid, cnt) for cid, cnt in cust_counts.most_common() if cnt > 1]
        limited = [
            f"{p['Package ID']}:{p['Destination']} ({p['Available Seats']})"
            for p in self.packages_file.values()
            if int(p["Available Seats"]) <= self.LIMITED_SEATS
        ]
        return {
            "total": len(all_bookings),
            "confirmed": len(confirmed),
            "cancelled": len(cancelled),
            "top_destinations": dest_counts.most_common(self.TOP_N),
            "total_rev": round(total_rev, 2),
            "paid_rev": round(paid_rev, 2),
            "top_pkg": top_pkg,
            "avg_val": avg_val,
            "dest_stats": dest_stats,
            "frequent_customers": frequent,
            "limited_packages": limited,
        }

    def analytics(self):
        d = self._analytics_data()
        top_dests = (
            ", ".join(f"{k} ({v})" for k, v in d["top_destinations"]) or "None"
        )
        if d["top_pkg"]:
            pid, rev = d["top_pkg"]
            dest = self.packages_file.get(pid, {}).get("Destination", "N/A")
            top_pkg_str = f"{pid} - {dest} ({rev:.2f})"
        else:
            top_pkg_str = "None"
        freq_str = (
            ", ".join(
                f"{self.customers_file.get(cid, {}).get('Name', cid)} ({cnt})"
                for cid, cnt in d["frequent_customers"]
            )
            or "None"
        )
        print(
            f"Bookings -> Total: {d['total']} | Confirmed: {d['confirmed']} | "
            f"Cancelled: {d['cancelled']}\n"
            f"Top {self.TOP_N} Popular Destinations: {top_dests}\n"
            f"Total Booking Revenue: {d['total_rev']:.2f} | "
            f"Collected Payments: {d['paid_rev']:.2f}\n"
            f"Highest-Revenue Package: {top_pkg_str}\n"
            f"Average Booking Value: {d['avg_val']:.2f}\n"
            f"Frequently Travelling Customers: {freq_str}\n"
            f"Limited Availability Packages: "
            f"{', '.join(d['limited_packages']) or 'None'}"
        )
        print("Destination-wise Booking Statistics:")
        rows = [
            {
                "Destination": dest,
                "Bookings": s["bookings"],
                "Travellers": s["travellers"],
                "Revenue": f"{s['revenue']:.2f}",
            }
            for dest, s in sorted(d["dest_stats"].items())
        ]
        self._print_rows(rows)

    def _report_customer_history(self):
        q = input("Customer ID (blank=all): ").strip()
        rows = []
        for b in self.bookings_file.values():
            if q and q != b["customer_id"]:
                continue
            cust = self.customers_file.get(b["customer_id"], {})
            rows.append(
                {
                    "Booking ID": b["booking_id"],
                    "Customer": cust.get("Name", b["customer_id"]),
                    "Package ID": b["package_id"],
                    "Destination": b.get("destination", "N/A"),
                    "Date": b["booking_date"],
                    "Travellers": b["travellers"],
                    "Cost": f"{b['total_cost']:.2f}",
                    "Status": b["status"],
                    "Payment": b["payment_status"],
                }
            )
        self._print_rows(rows)

    def _report_destination_stats(self):
        stats = self._analytics_data()["dest_stats"]
        rows = [
            {
                "Destination": dest,
                "Bookings": s["bookings"],
                "Travellers": s["travellers"],
                "Revenue": f"{s['revenue']:.2f}",
            }
            for dest, s in sorted(stats.items())
        ]
        self._print_rows(rows)

    def _report_monthly(self):
        q = input("Month (YYYY-MM, blank=all): ").strip()
        if q:
            try:
                if len(q) != 7:
                    raise ValueError
                date.fromisoformat(f"{q}-01")
            except ValueError:
                print("Invalid Month (YYYY-MM).", file=stderr)
                return
        monthly = defaultdict(
            lambda: {
                "confirmed": 0,
                "cancelled": 0,
                "travellers": 0,
                "revenue": 0.0,
                "paid": 0.0,
            }
        )
        for b in self.bookings_file.values():
            month = b["booking_date"][:7]
            if q and month != q:
                continue
            m = monthly[month]
            if b["status"] == "Confirmed":
                m["confirmed"] += 1
                m["travellers"] += int(b["travellers"])
                m["revenue"] += float(b["total_cost"])
                if b["payment_status"] == "Paid":
                    m["paid"] += float(b["total_cost"])
            else:
                m["cancelled"] += 1
        rows = [
            {
                "Month": month,
                "Confirmed": s["confirmed"],
                "Cancelled": s["cancelled"],
                "Travellers": s["travellers"],
                "Revenue": f"{s['revenue']:.2f}",
                "Paid": f"{s['paid']:.2f}",
            }
            for month, s in sorted(monthly.items())
        ]
        self._print_rows(rows)
        if rows:
            tot_rev = sum(s["revenue"] for s in monthly.values())
            tot_paid = sum(s["paid"] for s in monthly.values())
            print(f"Totals -> Revenue: {tot_rev:.2f} | Paid: {tot_paid:.2f}")

    def _report_reload(self):
        self._load_data()
        print(
            f"Loaded -> Customers: {len(self.customers_file)} | "
            f"Packages: {len(self.packages_file)} | "
            f"Bookings: {len(self.bookings_file)} | "
            f"Payments: {len(self.payments_file)}"
        )

    def _report_summary(self):
        d = self._analytics_data()
        print(
            f"Packages: {len(self.packages_file)} | "
            f"Customers: {len(self.customers_file)} | "
            f"Bookings -> Total: {d['total']} | Confirmed: {d['confirmed']} | "
            f"Cancelled: {d['cancelled']}\n"
            f"Revenue -> Total: {d['total_rev']:.2f} | "
            f"Paid: {d['paid_rev']:.2f} | Avg Booking: {d['avg_val']:.2f}"
        )

    def reports(self):
        menu = """1. Customer Booking History
2. Destination Statistics
3. Payment Records
4. Monthly Booking & Revenue Report
5. Reload Saved Records
6. Overall Summary
7. Exit
Choice: """
        actions = {
            1: self._report_customer_history,
            2: self._report_destination_stats,
            3: lambda: self._print_rows(list(self.payments_file.values())),
            4: self._report_monthly,
            5: self._report_reload,
            6: self._report_summary,
        }
        self._run_menu(menu, actions)