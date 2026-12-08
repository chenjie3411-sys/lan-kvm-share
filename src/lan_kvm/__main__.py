"""Allow ``python -m lan_kvm server`` / ``python -m lan_kvm client``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
