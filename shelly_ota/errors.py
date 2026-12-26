"""The tool's error type. A module of its own, so that every module can raise it without importing another one."""


class OtaError(Exception):
    pass
