import threading

_thread_locals = threading.local()

def set_current_tenant_db(db_alias):
    """Sets the active tenant database alias for the current thread."""
    _thread_locals.tenant_db = db_alias

def get_current_tenant_db():
    """Returns the active tenant database alias, or None if in central/default context."""
    return getattr(_thread_locals, 'tenant_db', None)

def clear_current_tenant_db():
    """Clears tenant context after request finishes."""
    if hasattr(_thread_locals, 'tenant_db'):
        del _thread_locals.tenant_db
