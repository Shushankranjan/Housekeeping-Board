"""Run from backend: python -m app.import_bookings /path/to/events.jsonl."""
import argparse
import json
import sys

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from .booking import apply_event
from .booking_input import BookingInput
from .database import application_engine


class ImportDatabaseError(RuntimeError):
    """Safe line-number diagnostic, without driver details."""


def import_lines(engine, lines):
    """Stream deliveries without sorting; commit each valid event independently.

    Invalid lines yield a diagnostic and processing continues. Database failures
    stop the import: the current event rolls back and the file can be replayed.
    """
    for number, line in enumerate(lines, start=1):
        try:
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON at column {exc.colno}: {exc.msg}") from None
            event = BookingInput.model_validate(payload)
            outcome = apply_event(engine, event)
        except ValidationError as exc:
            reason = "; ".join(
                f"{'.'.join(str(part) for part in error['loc']) or 'event'}: {error['msg']}"
                for error in exc.errors(include_input=False, include_url=False)
            )
            yield {"line": number, "outcome": "invalid", "reason": reason}
        except ValueError as exc:
            yield {"line": number, "outcome": "invalid", "reason": str(exc)}
        except SQLAlchemyError:
            # Never expose connection credentials, SQL or bound event data.
            raise ImportDatabaseError(f"line {number}: database operation failed; event rolled back") from None
        else:
            yield {"line": number, "event_id": event.event_id, "outcome": outcome}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Import booking JSONL in delivery order")
    parser.add_argument("path", help="UTF-8 JSONL file path")
    args = parser.parse_args(argv)
    engine = None
    invalid = False
    try:
        # Schema changes remain in the existing application startup mechanism.
        # Initialize/upgrade once before starting overlapping imports.
        with open(args.path, encoding="utf-8") as source:
            engine = application_engine()
            for result in import_lines(engine, source):
                print(json.dumps(result), flush=True)
                invalid |= result["outcome"] == "invalid"
    except (OSError, UnicodeError):
        print("Input file could not be read as UTF-8; earlier events may be committed.", file=sys.stderr)
        return 1
    except ImportDatabaseError as exc:
        print(f"Import stopped at {exc}. Earlier events may be committed; replay after fixing the failure.",
              file=sys.stderr)
        return 1
    except (RuntimeError, SQLAlchemyError):
        print("Import stopped: database/configuration failure. Earlier events may be committed; "
              "fix configuration or database availability and replay the file.", file=sys.stderr)
        return 1
    except ValueError:
        print("Import stopped: invalid PostgreSQL configuration.", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()
    return 1 if invalid else 0


if __name__ == "__main__":
    sys.exit(main())
