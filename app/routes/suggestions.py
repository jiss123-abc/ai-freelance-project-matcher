from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user

from ..institutions import (
    DEFAULT_INSTITUTIONS_PATH,
    load_institution_index,
    search_institutions,
)
from ..places import (
    DEFAULT_PLACES_PATH,
    load_places_index,
    search_places,
)
from ..suggestions import STARTER_CATEGORIES, search_starter

suggestions_bp = Blueprint(
    "suggestions", __name__, url_prefix="/api"
)


@suggestions_bp.route("/suggestions")
def suggestions():
    if not current_user.is_authenticated:
        return (
            jsonify(
                {
                    "error": "Authentication required.",
                    "results": [],
                }
            ),
            401,
        )

    category = (request.args.get("category") or "").strip().lower()
    query = (request.args.get("q") or "").strip()
    show_all = request.args.get("show_all") == "1"
    degree = (request.args.get("degree") or "").strip()

    if category == "places":
        path = current_app.config.get("PLACES_INDEX_PATH")
        results = search_places(
            load_places_index(path or DEFAULT_PLACES_PATH), query
        )
    elif category == "institution":
        path = current_app.config.get("INSTITUTIONS_INDEX_PATH")
        results = search_institutions(
            load_institution_index(
                path or DEFAULT_INSTITUTIONS_PATH
            ),
            query,
        )
    elif category in STARTER_CATEGORIES:
        results = search_starter(
            category,
            query,
            data_dir=current_app.config.get("STARTER_DATA_DIR"),
            degree=degree or None,
            allow_empty=show_all,
        )
    else:
        return (
            jsonify(
                {
                    "error": "Unknown suggestion category.",
                    "results": [],
                }
            ),
            400,
        )

    return jsonify({"results": results})
