from sys import stderr
from repair_system import RepairSystem
from constants import MENU

def main() -> None:
    repair_system = RepairSystem()
    actions = {
        1: repair_system.customers,
        2: repair_system.devices,
        3: repair_system.technicians,
        4: repair_system.spare_parts,
        5: repair_system.service,
        6: repair_system.analytics,
    }
    while True:
        try:
            choice = int(input(MENU).strip())
            if choice == 7:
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
