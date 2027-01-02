import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.extensions import db
from app.models import (
    ClientProfile,
    Education,
    Experience,
    FreelancerProfile,
)
from app.places import (
    PlacesIndex,
    build_place_index,
    count_place_groups,
    index_cache_path,
    load_places_index,
    save_places_index,
    search_places,
)
from app.suggestions import DEFAULT_DATA_DIR, STARTER_CATEGORIES


def city_row(
    name,
    ascii_name,
    country_code,
    admin1_code,
    population,
    admin2_code="",
    feature_class="P",
):
    columns = [
        "1",
        name,
        ascii_name,
        "",
        "0",
        "0",
        feature_class,
        "PPL",
        country_code,
        "",
        admin1_code,
        admin2_code,
        "",
        "",
        str(population),
        "",
        "",
        "",
        "2026-01-01",
    ]
    return "\t".join(columns)


def write_places_index(tmp_path, labels):
    path = tmp_path / "places.json"
    path.write_text(json.dumps(labels), encoding="utf-8")
    return path


def test_build_place_index_formats_readable_labels_and_deduplicates():
    admin1 = (
        "IN.13\tKerala\tKerala\t1\n"
        "US.CA\tCalifornia\tCalifornia\t2\n"
    )
    admin2 = "IN.13.01\tErnakulam\tErnakulam\t3\n"
    countries = (
        "# comment line\n"
        "IN\tIND\t356\tIN\tIndia\n"
        "US\tUSA\t840\tUS\tUnited States\n"
    )
    india = "\n".join(
        [
            city_row(
                "Kochi",
                "Kochi",
                "IN",
                "13",
                1000000,
                admin2_code="01",
            ),
            city_row(
                "Kochi",
                "Kochi",
                "IN",
                "13",
                500,
                admin2_code="01",
            ),
        ]
    )
    cities = "\n".join(
        [
            city_row("Kochi", "Kochi", "IN", "13", 2000000),
            city_row(
                "San Francisco", "San Francisco", "US", "CA", 900000
            ),
        ]
    )

    labels = build_place_index(
        cities,
        admin1,
        countries,
        india_text=india,
        admin2_text=admin2,
    )

    assert labels == [
        "Kochi, Ernakulam, Kerala, India",
        "San Francisco, California, United States",
    ]


def test_build_place_index_prioritizes_kerala_then_india_then_outside():
    admin1 = (
        "IN.13\tKerala\tKerala\t1\n"
        "IN.29\tKarnataka\tKarnataka\t2\n"
        "US.CA\tCalifornia\tCalifornia\t3\n"
    )
    admin2 = (
        "IN.13.01\tErnakulam\tErnakulam\t1\n"
        "IN.29.01\tBengaluru Urban\tBengaluru Urban\t2\n"
    )
    countries = (
        "IN\tIND\t356\tIN\tIndia\n"
        "US\tUSA\t840\tUS\tUnited States\n"
    )
    india = "\n".join(
        [
            city_row(
                "Kochi",
                "Kochi",
                "IN",
                "13",
                10,
                admin2_code="01",
            ),
            city_row(
                "Kochi",
                "Kochi",
                "IN",
                "29",
                1000000,
                admin2_code="01",
            ),
            city_row(
                "Kochi",
                "Kochi",
                "IN",
                "13",
                9999999,
                admin2_code="01",
                feature_class="A",
            ),
        ]
    )
    cities = "\n".join(
        [
            city_row(
                "Kochi", "Kochi", "US", "CA", 99999999
            ),
            city_row(
                "Kochi", "Kochi", "IN", "13", 99999999
            ),
        ]
    )

    labels = build_place_index(
        cities,
        admin1,
        countries,
        india_text=india,
        admin2_text=admin2,
    )

    assert labels == [
        "Kochi, Ernakulam, Kerala, India",
        "Kochi, Bengaluru Urban, Karnataka, India",
        "Kochi, California, United States",
    ]
    assert count_place_groups(labels) == {
        "total": 3,
        "kerala": 1,
        "india": 2,
        "outside_india": 1,
    }


def test_place_search_normalizes_accents():
    index = PlacesIndex(
        ["Kochi, Ernākulam, Kerala, India"]
    )
    assert search_places(index, "ernakulam") == [
        "Kochi, Ernākulam, Kerala, India"
    ]


def test_place_search_matches_token_prefixes_not_substrings():
    labels = [
        "Kochi, Kerala, India",
        "Cochin, Kerala, India",
    ]
    index = PlacesIndex(labels)
    assert search_places(index, "och") == []
    assert search_places(index, "koc") == [
        "Kochi, Kerala, India"
    ]
    assert search_places(index, "kerala koc") == [
        "Kochi, Kerala, India"
    ]


def test_place_index_uses_prebuilt_cache_without_reading_json(
    tmp_path, monkeypatch
):
    labels = ["Kochi, Kerala, India"]
    labels_path = write_places_index(tmp_path, labels)
    save_places_index(
        PlacesIndex(labels), index_cache_path(labels_path)
    )

    import app.places as places_module

    def fail_if_json_is_read(*args, **kwargs):
        raise AssertionError("places.json should not be read")

    monkeypatch.setattr(
        places_module, "_load_places_json", fail_if_json_is_read
    )
    index = load_places_index(labels_path)
    assert search_places(index, "koch") == labels
    assert load_places_index(labels_path) is index


def test_starter_file_is_read_once_per_data_dir(
    tmp_path, monkeypatch
):
    import app.suggestions as suggestions_module

    data_dir = tmp_path / "starter-data"
    data_dir.mkdir()
    (data_dir / "starter_degrees.json").write_text(
        json.dumps({"values": ["BCA", "B.Tech"]}),
        encoding="utf-8",
    )
    original_load_json = suggestions_module._load_json
    calls = []

    def counting_load_json(path):
        calls.append(Path(path).name)
        return original_load_json(path)

    monkeypatch.setattr(
        suggestions_module, "_load_json", counting_load_json
    )
    first = suggestions_module.search_starter(
        "degree", "BC", data_dir=data_dir
    )
    second = suggestions_module.search_starter(
        "degree", "BC", data_dir=data_dir
    )
    assert first == second == ["BCA"]
    assert calls == ["starter_degrees.json"]


def test_suggestions_endpoint_requires_login(app, client):
    response = client.get(
        "/api/suggestions",
        query_string={"category": "places", "q": "Ko"},
    )
    assert response.status_code == 401
    assert response.get_json()["results"] == []


def test_suggestions_return_empty_below_two_characters(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    for query in ("", "K", " "):
        response = client.get(
            "/api/suggestions",
            query_string={
                "category": "institution",
                "q": query,
            },
        )
        assert response.status_code == 200
        assert response.get_json()["results"] == []


def test_place_suggestions_use_configured_index_and_cap_results(
    app, client, user_factory, login, tmp_path
):
    labels = ["Kochi, Kerala, India"] + [
        f"Kochi Town {index}, Kerala, India"
        for index in range(1, 15)
    ]
    index_path = write_places_index(tmp_path, labels)
    app.config["PLACES_INDEX_PATH"] = str(index_path)

    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    response = client.get(
        "/api/suggestions",
        query_string={"category": "places", "q": "koch"},
    )
    assert response.status_code == 200
    results = response.get_json()["results"]
    assert len(results) == 10
    assert results[0] == "Kochi, Kerala, India"
    assert all("Kochi" in label for label in results)

    profile_html = client.get("/profile").get_data(as_text=True)
    assert "Kochi Town 14" not in profile_html


@pytest.mark.parametrize(
    "category,query,expected,degree",
    [
        ("degree", "B.Tech", "B.Tech", None),
        (
            "field_of_study",
            "computer",
            "Computer Science",
            "B.Tech",
        ),
        ("job_title", "soft", "Software Developer", None),
        ("company", "infosys", "Infosys", None),
    ],
)
def test_starter_category_suggestions(
    app,
    client,
    user_factory,
    login,
    category,
    query,
    expected,
    degree,
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    query_string = {"category": category, "q": query}
    if degree:
        query_string["degree"] = degree
    response = client.get(
        "/api/suggestions",
        query_string=query_string,
    )
    assert response.status_code == 200
    results = response.get_json()["results"]
    assert expected in results
    assert len(results) <= 10


def test_degree_options_show_before_typing(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "degree",
            "q": "",
            "show_all": "1",
        },
    )
    assert response.status_code == 200
    results = response.get_json()["results"]
    assert results
    assert len(results) <= 10
    assert "B.Tech" in results
    assert "BCA" in results


def test_degree_fitting_fields_filter_and_single_option(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "field_of_study",
            "q": "",
            "show_all": "1",
            "degree": "BCA",
        },
    )
    assert response.status_code == 200
    assert response.get_json()["results"] == [
        "Computer Applications"
    ]

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "field_of_study",
            "q": "",
            "show_all": "1",
            "degree": "B.Tech",
        },
    )
    assert response.status_code == 200
    btech_fields = response.get_json()["results"]
    assert len(btech_fields) == 10

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "field_of_study",
            "q": "nurs",
            "degree": "B.Tech",
        },
    )
    assert response.status_code == 200
    assert response.get_json()["results"] == []

    response = client.get(
        "/api/suggestions",
        query_string={
            "category": "field_of_study",
            "q": "comp",
            "degree": "B.Tech",
        },
    )
    assert response.status_code == 200
    results = response.get_json()["results"]
    assert "Computer Science" in results
    assert "Computer Science and Engineering" in results
    assert len(results) <= 10


def test_suggestions_reject_unknown_category(
    app, client, user_factory, login
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    response = client.get(
        "/api/suggestions",
        query_string={"category": "profiles", "q": "ab"},
    )
    assert response.status_code == 400
    assert response.get_json()["results"] == []


def test_suggestions_never_leak_other_profile_values(
    app, client, user_factory, login
):
    other_freelancer_id = user_factory(
        "private-freelancer@example.com", role="freelancer"
    )
    other_client_id = user_factory(
        "private-client@example.com", role="client"
    )

    with app.app_context():
        profile = FreelancerProfile(
            user_id=other_freelancer_id,
            location="Zzqprivateville",
            preferred_work_areas="Zzqprivateplace",
            bio="Zzqprivatebio",
            interests="Zzqprivateinterest",
        )
        db.session.add(profile)
        db.session.flush()
        db.session.add_all(
            [
                Education(
                    profile_id=profile.profile_id,
                    institution="Zzqprivate Institute",
                    degree="Zzqprivate Degree",
                    field_of_study="Zzqprivate Field",
                ),
                Experience(
                    profile_id=profile.profile_id,
                    job_title="Zzqprivate Job",
                    company_name="Zzqprivate Company",
                ),
                ClientProfile(
                    user_id=other_client_id,
                    company_name="Zzqprivate Client Company",
                ),
            ]
        )
        db.session.commit()

    user_factory("viewer@example.com", role="freelancer")
    login("viewer@example.com")

    for category in [
        "places",
        "institution",
        "degree",
        "field_of_study",
        "job_title",
        "company",
    ]:
        response = client.get(
            "/api/suggestions",
            query_string={"category": category, "q": "Zzqprivate"},
        )
        assert response.status_code == 200
        assert response.get_json()["results"] == []


def test_typeahead_markup_on_profile_and_history_forms(
    app, client, user_factory, login, csrf_token
):
    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    profile_html = client.get("/profile").get_data(as_text=True)
    assert 'data-autocomplete="places"' in profile_html
    assert 'data-multi="true"' in profile_html
    assert "typeahead.js" in profile_html
    assert "GeoNames" in profile_html

    education_html = client.get(
        "/profile/education/new"
    ).get_data(as_text=True)
    for category in ("institution", "degree", "field_of_study"):
        assert f'data-autocomplete="{category}"' in education_html
    assert "starter data" in education_html.lower()
    assert "typeahead.js" in education_html

    experience_html = client.get(
        "/profile/experience/new"
    ).get_data(as_text=True)
    for category in ("job_title", "company"):
        assert f'data-autocomplete="{category}"' in experience_html
    assert "starter data" in experience_html.lower()
    assert "typeahead.js" in experience_html

    client.post(
        "/logout",
        data={"csrf_token": csrf_token(client, "/")},
    )

    user_factory("client@example.com", role="client")
    login("client@example.com")
    company_html = client.get("/company").get_data(as_text=True)
    assert 'data-autocomplete="places"' in company_html
    assert "typeahead.js" in company_html
    assert "GeoNames" in company_html


def test_free_typed_values_still_save_on_profile_and_history(
    app, client, user_factory, login, csrf_token
):
    user_id = user_factory(
        "freelancer@example.com", role="freelancer"
    )
    login("freelancer@example.com")
    token = csrf_token(client, "/profile")

    response = client.post(
        "/profile",
        data={
            "csrf_token": token,
            "location": "Custom Town",
            "preferred_work_areas": "Remote Area, Another Place",
            "bio": "Freelance bio",
        },
    )
    assert response.status_code == 302

    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": token,
            "institution": "Custom Institute",
            "degree": "Custom Degree",
            "field_of_study": "Custom Field",
        },
    )
    assert response.status_code == 302

    response = client.post(
        "/profile/experience/new",
        data={
            "csrf_token": token,
            "job_title": "Custom Job",
            "company_name": "Custom Co",
            "start_date": "2022-01-01",
            "currently_working": "y",
        },
    )
    assert response.status_code == 302

    with app.app_context():
        profile = db.session.scalar(
            select(FreelancerProfile).where(
                FreelancerProfile.user_id == user_id
            )
        )
        education = db.session.scalar(select(Education))
        experience = db.session.scalar(select(Experience))
        assert profile.location == "Custom Town"
        assert (
            profile.preferred_work_areas
            == "Remote Area, Another Place"
        )
        assert education.institution == "Custom Institute"
        assert education.degree == "Custom Degree"
        assert education.field_of_study == "Custom Field"
        assert experience.job_title == "Custom Job"
        assert experience.company_name == "Custom Co"


def test_custom_college_saves_and_is_not_shared_with_other_users(
    app, client, user_factory, login, csrf_token
):
    user_factory("first@example.com", role="freelancer")
    login("first@example.com")
    starter_path = DEFAULT_DATA_DIR / "starter_institutions.json"
    starters_before = starter_path.read_bytes()
    custom_college = "Zzq Custom Evening College"

    response = client.post(
        "/profile/education/new",
        data={
            "csrf_token": csrf_token(
                client, "/profile/education/new"
            ),
            "institution": custom_college,
            "degree": "BCA",
            "field_of_study": "Computer Applications",
            "start_year": "2021",
            "end_year": "",
        },
    )
    assert response.status_code == 302
    with app.app_context():
        education = db.session.scalar(select(Education))
        assert education is not None
        assert education.institution == custom_college

    client.post(
        "/logout",
        data={"csrf_token": csrf_token(client, "/")},
    )
    user_factory("second@example.com", role="freelancer")
    login("second@example.com")

    for query in ("Zzq", "Custom Evening", "Evening"):
        response = client.get(
            "/api/suggestions",
            query_string={
                "category": "institution",
                "q": query,
            },
        )
        assert response.status_code == 200
        assert response.get_json()["results"] == []

    assert starter_path.read_bytes() == starters_before


def test_typeahead_uses_debounce_abort_and_custom_college_option():
    root_dir = Path(__file__).resolve().parents[1]
    script = (
        root_dir / "app" / "static" / "js" / "typeahead.js"
    ).read_text(encoding="utf-8")
    assert "DEBOUNCE_MS = 250" in script
    assert "AbortController" in script
    assert "controller.abort()" in script
    assert "Add '" in script
    assert "custom: true" in script


def test_starter_data_is_labelled_and_geonames_is_credited():
    for filename in STARTER_CATEGORIES.values():
        payload = json.loads(
            (DEFAULT_DATA_DIR / filename).read_text(encoding="utf-8")
        )
        assert "starter data" in payload["description"].lower()
        assert payload["values"]

    degree_fields = json.loads(
        (DEFAULT_DATA_DIR / "degree_fields.json").read_text(
            encoding="utf-8"
        )
    )
    assert "starter data" in degree_fields["description"].lower()
    assert degree_fields["mappings"]["BCA"] == [
        "Computer Applications"
    ]

    root_dir = Path(__file__).resolve().parents[1]
    readme = (root_dir / "README.md").read_text(encoding="utf-8")
    assert "GeoNames" in readme
    assert "CC BY 4.0" in readme
    assert "scripts\\setup_geonames.py" in readme

    gitignore = (root_dir / ".gitignore").read_text(encoding="utf-8")
    assert "data/geonames/" in gitignore
