import csv
import json
from collections import Counter, defaultdict
from datetime import date

PACKAGES_FILE = "packages.csv"
BOOKINGS_FILE = "bookings.json"
LIMITED_SEATS = 5
PAYMENT_METHODS = ("Cash", "Card", "UPI", "Bank Transfer")

packages, customers, bookings, payments = {}, {}, {}, []


def load_data(verbose=False):
    packages.clear()
    customers.clear()
    bookings.clear()
    payments.clear()
    try:
        with open(PACKAGES_FILE, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                packages[r["id"]] = {
                    "destination": r["destination"],
                    "duration": int(r["duration"]),
                    "price": float(r["price"]),
                    "seats": int(r["seats"]),
                }
    except (FileNotFoundError, KeyError, ValueError):
        pass
    try:
        with open(BOOKINGS_FILE, encoding="utf-8-sig") as f:
            data = json.load(f)
            customers.update(data.get("customers", {}))
            bookings.update(data.get("bookings", {}))
            payments.extend(data.get("payments", []))
    except (FileNotFoundError, json.JSONDecodeError, AttributeError):
        pass
    if verbose:
        print(f"Loaded {len(packages)} packages, {len(customers)} customers, {len(bookings)} bookings, {len(payments)} payments.")


def save_data():
    with open(PACKAGES_FILE, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["id", "destination", "duration", "price", "seats"])
        w.writeheader()
        for pid, p in packages.items():
            w.writerow({"id": pid, **p})
    with open(BOOKINGS_FILE, "w", encoding="utf-8-sig") as f:
        json.dump({"customers": customers, "bookings": bookings, "payments": payments}, f, indent=2)


def get_num(prompt, cast=int, min_val=1, blank=False):
    while True:
        raw = input(prompt).strip()
        if blank and raw == "":
            return None
        try:
            val = cast(raw)
            if val >= min_val:
                return round(val, 2) if cast is float else val
        except ValueError:
            pass
        print(f"Enter a valid number (>= {min_val}).")


def get_date(prompt, default=None):
    while True:
        raw = input(prompt).strip() or (default or "")
        try:
            date.fromisoformat(raw)
            return raw
        except ValueError:
            print("Invalid date. Use YYYY-MM-DD.")


def get_method():
    lookup = {m.lower(): m for m in PAYMENT_METHODS}
    while True:
        raw = input(f"Payment method ({'/'.join(PAYMENT_METHODS)}) [UPI]: ").strip() or "UPI"
        if raw.lower() in lookup:
            return lookup[raw.lower()]
        print("Invalid payment method.")


def add_payment(bid, cid, amount, method, pdate, status):
    payments.append({
        "payment_id": f"PAY-{len(payments) + 1:03d}", "booking": bid, "customer": cid,
        "amount": amount, "method": method, "date": pdate, "status": status,
    })


def show_packages(items):
    if not items:
        return print("No packages found.")
    for pid, p in items:
        print(f"{pid} | {p['destination']} | {p['duration']} days | Rs.{p['price']:.2f} | Seats: {p['seats']}")


def package_menu():
    ch = input("\n1.Add  2.Display  3.Search  4.Update  5.Budget  6.Limited Seats\nChoice: ").strip()
    if ch == "1":
        pid = input("Package ID: ").strip().upper()
        if not pid or pid in packages:
            return print("Empty or duplicate Package ID.")
        dest = input("Destination: ").strip().title()
        if not dest:
            return print("Destination is required.")
        packages[pid] = {
            "destination": dest, "duration": get_num("Duration (days): "),
            "price": get_num("Price per person: ", float), "seats": get_num("Available seats: ", int, 0),
        }
        save_data()
        print("Package added.")
    elif ch == "2":
        show_packages(list(packages.items()))
    elif ch == "3":
        q = input("Search Destination or Package ID: ").strip().lower()
        show_packages([(k, p) for k, p in packages.items() if q in k.lower() or q in p["destination"].lower()])
    elif ch == "4":
        pid = input("Package ID: ").strip().upper()
        if pid not in packages:
            return print("Package not found.")
        p = packages[pid]
        print("Press Enter to keep current value.")
        dest = input(f"Destination [{p['destination']}]: ").strip().title()
        if dest:
            p["destination"] = dest
        for k, cast, mv in (("duration", int, 1), ("price", float, 1), ("seats", int, 0)):
            val = get_num(f"{k.title()} [{p[k]}]: ", cast, mv, blank=True)
            if val is not None:
                p[k] = val
        save_data()
        print("Package updated.")
    elif ch == "5":
        budget = get_num("Max budget per person: ", float, 0)
        show_packages([(k, p) for k, p in packages.items() if p["price"] <= budget])
    elif ch == "6":
        limit = get_num(f"Seat threshold [{LIMITED_SEATS}]: ", int, 0, blank=True)
        limit = LIMITED_SEATS if limit is None else limit
        show_packages([(k, p) for k, p in packages.items() if p["seats"] <= limit])
    else:
        print("Invalid choice.")


def booking_menu():
    ch = input("\n1.Register Customer  2.View Customers  3.Create Booking  4.View Bookings  5.Cancel  6.Payments\nChoice: ").strip()
    if ch == "1":
        cid = input("Customer ID: ").strip().upper()
        if not cid or cid in customers:
            return print("Empty or duplicate Customer ID.")
        name = input("Name: ").strip().title()
        contact = input("Contact (10 digits): ").strip()
        if not name or len(contact) != 10 or not contact.isdigit():
            return print("Valid name and 10-digit contact required.")
        customers[cid] = {"name": name, "contact": contact}
        save_data()
        print("Customer registered.")
    elif ch == "2":
        if not customers:
            return print("No customers found.")
        for cid, c in customers.items():
            print(f"{cid} | {c['name']} | {c['contact']}")
    elif ch == "3":
        bid = input("Booking ID: ").strip().upper()
        if not bid or bid in bookings:
            return print("Empty or duplicate Booking ID.")
        cid, pid = input("Customer ID: ").strip().upper(), input("Package ID: ").strip().upper()
        if cid not in customers or pid not in packages:
            return print("Customer or Package not found.")
        today = date.today().isoformat()
        bdate = get_date(f"Booking Date (YYYY-MM-DD) [{today}]: ", today)
        if any(b["customer"] == cid and b["package"] == pid and b["date"] == bdate and b["status"] == "Confirmed" for b in bookings.values()):
            return print("Duplicate reservation.")
        trav, pkg = get_num("Number of travellers: "), packages[pid]
        if trav > pkg["seats"]:
            return print(f"Insufficient seats. Available: {pkg['seats']}")
        cost = round(trav * pkg["price"], 2)
        print(f"Total Cost: Rs.{cost:.2f}")
        pay_now = input("Pay now? (y/n) [y]: ").strip().lower() or "y"
        if pay_now not in ("y", "n"):
            return print("Enter y or n.")
        pstat = "Pending"
        if pay_now == "y":
            add_payment(bid, cid, cost, get_method(), bdate, "Paid")
            pstat = "Paid"
        pkg["seats"] -= trav
        bookings[bid] = {
            "customer": cid, "package": pid, "destination": pkg["destination"],
            "travellers": trav, "cost": cost, "date": bdate, "status": "Confirmed", "payment_status": pstat,
        }
        save_data()
        print(f"Booking confirmed. Remaining seats: {pkg['seats']}")
    elif ch == "4":
        q = input("Customer ID (blank=all): ").strip().upper()
        rows = [(k, b) for k, b in bookings.items() if not q or b["customer"] == q]
        if not rows:
            return print("No bookings found.")
        for bid, b in rows:
            name = customers.get(b["customer"], {}).get("name", b["customer"])
            print(f"{bid} | {name} ({b['customer']}) | {b['package']}-{b['destination']} | {b['date']} | Travellers: {b['travellers']} | Rs.{b['cost']:.2f} | {b['status']} ({b['payment_status']})")
    elif ch == "5":
        bid = input("Booking ID to cancel: ").strip().upper()
        b = bookings.get(bid)
        if not b or b["status"] == "Cancelled":
            return print("Active booking not found.")
        b["status"] = "Cancelled"
        if b["package"] in packages:
            packages[b["package"]]["seats"] += b["travellers"]
        if b["payment_status"] == "Paid":
            b["payment_status"] = "Refunded"
            add_payment(bid, b["customer"], b["cost"], "Refund", date.today().isoformat(), "Refunded")
        else:
            b["payment_status"] = "Cancelled"
        save_data()
        print("Booking cancelled and seats restored.")
    elif ch == "6":
        sub = input("1.View Payments  2.Record Pending Payment\nChoice: ").strip()
        if sub == "1":
            if not payments:
                return print("No payment records.")
            for p in payments:
                print(f"{p['payment_id']} | {p['booking']} | {p['customer']} | Rs.{p['amount']:.2f} | {p['method']} | {p['date']} | {p['status']}")
        elif sub == "2":
            bid = input("Booking ID: ").strip().upper()
            b = bookings.get(bid)
            if not b or b["status"] != "Confirmed" or b["payment_status"] == "Paid":
                return print("Active unpaid booking not found.")
            today = date.today().isoformat()
            method = get_method()
            pdate = get_date(f"Payment Date (YYYY-MM-DD) [{today}]: ", today)
            add_payment(bid, b["customer"], b["cost"], method, pdate, "Paid")
            b["payment_status"] = "Paid"
            save_data()
            print(f"Payment recorded for {bid}.")
        else:
            print("Invalid choice.")
    else:
        print("Invalid choice.")


def analytics_menu():
    ch = input("\n1.Top 3 Destinations  2.Total Revenue  3.Top Package  4.Avg Value\n5.Destination Stats  6.Frequent Customers  7.Monthly Report  8.Reload Data\nChoice: ").strip()
    if ch == "8":
        return load_data(verbose=True)
    if ch == "7":
        month = input("Month (YYYY-MM, blank=all): ").strip()
        if month:
            try:
                if len(month) != 7:
                    raise ValueError
                date.fromisoformat(f"{month}-01")
            except ValueError:
                return print("Invalid month. Use YYYY-MM.")
        rep = defaultdict(lambda: [0, 0, 0, 0.0, 0.0])  
        for b in bookings.values():
            m = b["date"][:7]
            if month and m != month:
                continue
            if b["status"] == "Confirmed":
                rep[m][0] += 1
                rep[m][2] += b["travellers"]
                rep[m][3] += b["cost"]
                if b["payment_status"] == "Paid":
                    rep[m][4] += b["cost"]
            else:
                rep[m][1] += 1
        if not rep:
            return print("No bookings found.")
        for m, (conf, canc, trav, rev, paid) in sorted(rep.items()):
            print(f"{m} | Confirmed: {conf} | Cancelled: {canc} | Travellers: {trav} | Revenue: Rs.{rev:.2f} | Paid: Rs.{paid:.2f}")
        return
    if ch not in {"1", "2", "3", "4", "5", "6"}:
        return print("Invalid choice.")

    confirmed = [b for b in bookings.values() if b["status"] == "Confirmed"]
    if not confirmed:
        return print("No confirmed bookings found.")
    dest_cnt, cust_cnt = Counter(), Counter()
    pkg_rev, dest_stats = defaultdict(float), defaultdict(lambda: [0, 0, 0.0])
    for b in confirmed:
        d = b["destination"]
        dest_cnt[d] += 1
        cust_cnt[b["customer"]] += 1
        pkg_rev[b["package"]] += b["cost"]
        dest_stats[d][0] += 1
        dest_stats[d][1] += b["travellers"]
        dest_stats[d][2] += b["cost"]
    total_rev = sum(pkg_rev.values())

    if ch == "1":
        for d, c in dest_cnt.most_common(3):
            print(f"{d} - {c} booking(s)")
    elif ch == "2":
        paid = sum(b["cost"] for b in confirmed if b["payment_status"] == "Paid")
        print(f"Total Booking Revenue: Rs.{total_rev:.2f} | Collected: Rs.{paid:.2f}")
    elif ch == "3":
        pid, rev = max(pkg_rev.items(), key=lambda x: x[1])
        print(f"{pid} ({packages.get(pid, {}).get('destination', 'N/A')}) - Rs.{rev:.2f}")
    elif ch == "4":
        print(f"Average Booking Value: Rs.{total_rev / len(confirmed):.2f}")
    elif ch == "5":
        for d, (cnt, trav, rev) in sorted(dest_stats.items()):
            print(f"{d} | Bookings: {cnt} | Travellers: {trav} | Revenue: Rs.{rev:.2f}")
    elif ch == "6":
        freq = [(cid, c) for cid, c in cust_cnt.most_common() if c >= 2]
        if not freq:
            return print("No frequent customers (2+ bookings).")
        for cid, c in freq:
            print(f"{cid} | {customers.get(cid, {}).get('name', cid)} - {c} bookings")


def main():
    load_data(verbose=True)
    actions = {"1": package_menu, "2": booking_menu, "3": analytics_menu}
    while True:
        try:
            ch = input("\n===== TravelEase =====\n1.Packages  2.Bookings & Payments  3.Analytics & Reports  4.Exit\nChoice: ").strip()
            if ch == "4":
                save_data()
                print("Goodbye!")
                break
            actions.get(ch, lambda: print("Invalid choice."))()
        except (KeyboardInterrupt, EOFError):
            save_data()
            break


if __name__ == "__main__":
    main()
