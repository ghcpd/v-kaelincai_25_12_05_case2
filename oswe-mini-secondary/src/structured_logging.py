"""Simple structured logging helpers for v2.

Logs are JSON-like dictionaries written to streams (stdout/file). This small helper enforces a schema
and masks sensitive fields.
"""
import json
import time
from typing import Dict, Any


def mask_sensitive(data: Dict[str, Any]) -> Dict[str, Any]:
    masked = {}
    for k, v in data.items():
        if any(s in k.lower() for s in ('token', 'password', 'secret')):
            masked[k] = '*****'
        else:
            masked[k] = v
    return masked


def make_record(level: str, request_id: str, msg: str, **kwargs) -> str:
    rec = {
        'ts': time.time(),
        'level': level,
        'request_id': request_id,
        'message': msg,
        'payload': mask_sensitive(kwargs)
    }
    return json.dumps(rec)


def info(request_id: str, msg: str, **kwargs):
    print(make_record('INFO', request_id, msg, **kwargs))


def warn(request_id: str, msg: str, **kwargs):
    print(make_record('WARN', request_id, msg, **kwargs))


def error(request_id: str, msg: str, **kwargs):
    print(make_record('ERROR', request_id, msg, **kwargs))
