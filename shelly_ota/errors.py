"""The tool's error type. A module of its own, so that every module can raise it without importing another one."""


class OtaError(Exception):
    """`cause`: a fixed word for errors the page of `ota.py web` acts on, so that it does not have to read the message:
    "slot", "layout", "reach", "port", "device", "package", "exists" or "build_layout". Empty otherwise."""

    cause = ""

    def __init__(self, *args, cause: str = ""):
        super().__init__(*args)
        if cause:
            self.cause = cause
