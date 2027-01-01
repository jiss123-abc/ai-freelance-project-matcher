from functools import wraps

from flask import abort, flash, redirect, request, url_for
from flask_login import current_user


def role_required(*roles):
    """Restrict a view to authenticated users whose role is in roles."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                flash("Please log in to access this page.", "warning")
                next_url = (
                    request.full_path.rstrip("?")
                    if request.query_string
                    else request.path
                )
                return redirect(url_for("auth.login", next=next_url))
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator
