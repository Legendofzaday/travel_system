from pathlib import Path

MENU = "1.Customers\n2.Devices\n3.Technicians\n4.Spare Parts\n5.Service\n6.Analytics\n7.Exit\nChoice: "
BASE_PATH = Path("~/.local/share/repair_system").expanduser()
CUSTOMERS_PATH = BASE_PATH / "customers.csv"
DEVICES_PATH = BASE_PATH / "devices.csv"
TECHNICIANS_PATH = BASE_PATH / "technicians.csv"
PARTS_PATH = BASE_PATH / "parts.csv"
STATUS_PATH = BASE_PATH / "status.json"
TAX_RATE = 0.18
CLOSED_STATUSES = ("Completed", "Delivered", "Cancelled")
CUSTOMER_FMT = (
    "Customer ID",
    "Name",
    "Contact Number",
    "Email ID",
    "Address",
)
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
