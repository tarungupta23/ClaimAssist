"""Private development operator console. Never import this from a router."""
import sys
import warnings
from getpass import GetPassWarning, getpass

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.migration_target import DEVELOPMENT, TargetError, verified_connection
from app.schemas.auth import RegistrationRequest
from app.services.admin_service import Refused, provision
from app.services.auth_service import DEVELOPMENT_SCOPE


def main() -> int:
    args = sys.argv[1:]
    if args not in (["bootstrap", "--development"], ["recover", "--development"]):
        print("Specify bootstrap or recover followed by --development.")
        return 2
    if not all(stream and stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        print("An interactive local terminal is required.")
        return 2
    action = args[0]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            email = getpass("Synthetic administrator email (hidden): ")
            password = getpass("New administrator password: ")
            if password != getpass("Confirm password: "):
                print("Passwords do not match.")
                return 1
            data = RegistrationRequest(email=email, password=password)
        phrase = action.upper() + " DEVELOPMENT"
        if input(f"Type {phrase} to confirm: ") != phrase:
            print("Cancelled.")
            return 1
        with verified_connection(list(DEVELOPMENT), Settings()) as connection:
            with Session(connection, join_transaction_mode="create_savepoint") as db:
                provision(db, DEVELOPMENT_SCOPE, data, recover=action == "recover")
            connection.commit()
        print("Administrator operation committed and audited.")
        return 0
    except TargetError:
        print("Development target verification failed. Check private branch settings.")
    except Refused:
        print("Refused. Bootstrap requires no administrator and an unused email. "
              "Recovery requires an existing administrator.")
    except ValueError:
        print("Check synthetic email, password policy and private configuration.")
    except (Exception, KeyboardInterrupt):
        print("Operation interrupted or unavailable. Verify account state before retrying.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
