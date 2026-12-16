"""Send one SMS. Even a test key can text a real phone: use your own number.

GHALA_API_KEY=... python examples/send_sms.py ACME 0712345678
"""

import sys

from ghala import Ghala, GhalaError


def main() -> int:
    sender, phone = sys.argv[1:3]
    with Ghala() as client:
        try:
            result = client.messages.send_sms(sender=sender, to=phone, text="Habari from Python")
        except GhalaError as error:
            print(f"Not sent: {error}", file=sys.stderr)
            return 1
    for message in result.messages:
        print(message.id, message.status)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
