from sys import stderr
from repair_system import RepairSystem


def main():
    repair_system = RepairSystem()
    actions = {
        1: repair_system.customers,
        2: repair_system.devices,
        3: repair_system.technicians,
        4: repair_system.spare_parts,
        5: repair_system.service,
        6: repair_system.analytics,
        7: repair_system.reports,
    }
    while True:
        try:
            choice = int(input("""1. Customers
2. Devices
3. Technicians
4. Spare Parts
5. Service Requests & Billing
6. Analytics
7. Reports
8. Exit
Choice: """).strip())
            if choice == 8:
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


if __name__ == "__main__":
    main()
