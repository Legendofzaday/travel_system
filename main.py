from sys import stderr
from travel_system import TravelSystem


def main():
    travel_system = TravelSystem()
    actions = {
        1: travel_system.customers,
        2: travel_system.packages,
        3: travel_system.bookings,
        4: travel_system.analytics,
        5: travel_system.reports,
    }
    while True:
        try:
            choice = int(input("""1. Customers
2. Travel Packages
3. Bookings & Payments
4. Tourism Analytics
5. Reports
6. Exit
Choice: """).strip())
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


if __name__ == "__main__":
    main()