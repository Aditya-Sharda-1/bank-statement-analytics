"""Fictional month with running balances for the interactive tour."""

from datetime import date


def sample():
    # Positive = credit, negative = debit. The labels are demo-only edits.
    items = [
        (1, "Payroll", 42000, "Salary"),
        (1, "Apartment rent", -12500, "Rent"),
        (2, "Fresh Market", -1820, "Groceries"),
        (3, "Metro card", -800, "Transport"),
        (4, "Electricity bill", -2340, "Utilities"),
        (5, "Corner Café", -380, "Food"),
        (6, "Design project", 7250, "Freelance"),
        (7, "Weekend train", -1640, "Transport"),
        (7, "Dinner", -864, "Food"),
        (8, "New headphones", -4190, "Shopping"),
        (9, "Coffee", -145, "Food"),
        (10, "Grocery store", -1340, "Groceries"),
        (11, "Loan to friend", -3500, "Transfer"),
        (12, "Lunch", -245, "Food"),
        (13, "Repayment", 3500, "Transfer"),
        (14, "Phone recharge", -649, "Utilities"),
        (15, "Studio invoice", 11600, "Freelance"),
        (16, "Taxi", -390, "Transport"),
        (17, "Pantry supplies", -2100, "Groceries"),
        (18, "Shoes", -3290, "Shopping"),
        (18, "Café", -185, "Food"),
        (19, "Rail pass", -2050, "Transport"),
        (20, "Books", -960, "Shopping"),
        (21, "Lunch", -360, "Food"),
        (22, "Workshop fee received", 5280, "Freelance"),
        (23, "Supermarket", -1150, "Groceries"),
        (24, "Water bill", -680, "Utilities"),
        (25, "Furniture", -4750, "Shopping"),
        (26, "Restaurant", -1420, "Food"),
        (27, "Coffee", -175, "Food"),
        (28, "Consulting", 9900, "Freelance"),
        (29, "Internet bill", -999, "Utilities"),
        (30, "Cab ride", -440, "Transport"),
        (31, "Local market", -1280, "Groceries"),
    ]
    lines = ["Date,Description,Reference Number,Debit(INR),Credit(INR),Balance(INR)"]
    labels = {}
    running = 8750
    for n, (day, name, amount, label) in enumerate(items, 2):
        running += amount
        labels[n] = label
        ref = "LOAN" if day in (11, 13) else f"S{n}"
        lines.append(
            f'{date(2026,5,day)},{name},{ref},{-amount if amount<0 else ""},{amount if amount>0 else ""},{running}'
        )
    return "\n".join(lines).encode(), labels
