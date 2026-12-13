"""Temporary UV interaction diagnostics. Logging must never block editing."""
from functools import wraps
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import tempfile
import time

PATH = os.path.join(tempfile.gettempdir(), 'INU_uv_snap.log')
_logger = None
_states = {}
_times = {}


def log(label, **fields):
    global _logger
    try:
        if _logger is None:
            _logger = logging.getLogger('INU.uv_snap.diagnostics')
            _logger.setLevel(logging.INFO)
            _logger.propagate = False
            if not _logger.handlers:
                handler = RotatingFileHandler(PATH, maxBytes=1024 * 1024,
                                              backupCount=1, encoding='utf-8')
                handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
                _logger.addHandler(handler)
        message = '[INU UV] ' + label + ' ' + json.dumps(fields, ensure_ascii=True, default=str)
        _logger.info(message)
        print(message, flush=True)
    except Exception:
        pass


def state(key, **fields):
    signature = repr(fields)
    if _states.get(key) != signature:
        _states[key] = signature
        log(key, **fields)


def rate(key, **fields):
    now = time.monotonic()
    if now - _times.get(key, -1) >= .25:
        _times[key] = now
        log(key, **fields)


def trace_errors(function):
    def call(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except Exception:
            import traceback
            log('ERROR', function=function.__qualname__, traceback=traceback.format_exc())
            raise
    # RNA checks the actual code argument count, ignoring __wrapped__/signature.
    count = function.__code__.co_argcount
    if count == 3:
        def wrapped(self, context, event):
            return call(self, context, event)
    elif count == 2:
        def wrapped(self, context):
            return call(self, context)
    elif count == 0:
        def wrapped():
            return call()
    else:
        def wrapped(*args, **kwargs):
            return call(*args, **kwargs)
    return wraps(function)(wrapped)
