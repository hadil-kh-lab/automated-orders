from extraction import ExtractionError, extract_order


EMAIL_TEXT = """Subject: Purchase order PO-001

We confirm the following purchase order.

Customer: Example Company
Customer address: 12 Example Street, Berlin
Order number: PO-001
Order date: 2026-12-02

Items:
- Product code KB-001, Keyboard, quantity 10, unit pieces.
- Product code MS-002, Mouse, quantity 20, unit pieces.
"""


def main() -> int:
    try:
        result = extract_order(EMAIL_TEXT)
    except ExtractionError as error:
        print(str(error))
        return 1

    print(result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
