from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def describe_error(exc: BaseException) -> str:
    """Describe an error for the logs without its message.

    Database error messages contain the row that failed, which here is patient
    data. The type, database code, constraint and code location are safe.
    """
    parts = [type(exc).__name__]

    db_error = getattr(exc, "orig", None)
    if db_error is not None:
        # asyncpg's own error, which carries the details, is the cause of the wrapper
        source = db_error.__cause__ or db_error
        parts.append(type(source).__name__)
        for label, attribute in (
            ("code", "sqlstate"),
            ("table", "table_name"),
            ("column", "column_name"),
            ("constraint", "constraint_name"),
        ):
            value = getattr(source, attribute, None)
            if value:
                parts.append(f"{label}={value}")

    location = None
    frame = exc.__traceback__
    while frame is not None:
        try:
            path = Path(frame.tb_frame.f_code.co_filename).resolve().relative_to(_ROOT)
            if path.parts[0] in {"app", "diacare_ml"}:
                location = f"{path.as_posix()}:{frame.tb_lineno}"
        except (ValueError, OSError):
            pass
        frame = frame.tb_next
    if location:
        parts.append(f"at {location}")
    return " ".join(parts)
