import csv
import json
from pathlib import Path

from app.institutions import (
    InstitutionIndex,
    build_institution_record,
    combine_institutions,
    count_institution_groups,
    institution_cache_path,
    load_aishe_institutions,
    load_institution_index,
    save_institution_index,
    search_institutions,
)
from app.suggestions import DEFAULT_DATA_DIR, STARTER_CATEGORIES


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerows(rows)
    return path


def write_aishe_files(directory):
    write_csv(
        directory / "AISHE Universities 2022-23.csv",
        [
            ["AISHE Code", "Name of the Institution", "District", "State/UT", "Institution Type"],
            ["U-001", "University of Kerala", "Thiruvananthapuram", "Kerala", "State University"],
            ["U-002", "Anna University", "Chennai", "Tamil Nadu", "State University"],
        ],
    )
    write_csv(
        directory / "AISHE Colleges 2022-23.csv",
        [
            ["Institution Name", "State", "District", "College Type"],
            ["St. Xavier's College", "Kerala", "Ernakulam", "Affiliated College"],
        ],
    )
    write_csv(
        directory / "AISHE Standalone Institutes 2022-23.csv",
        [
            ["Institute Name", "State Name", "District Name", "Type of Institution"],
            ["National Institute of Design", "Gujarat", "Ahmedabad", "Standalone Institute"],
        ],
    )


def test_aishe_import_reads_all_rows_and_preserves_district_and_state(
    tmp_path,
):
    aishe_dir = tmp_path / "aishe"
    write_aishe_files(aishe_dir)

    records, messages = load_aishe_institutions(aishe_dir)

    assert len(records) == 4
    assert not [message for message in messages if "missing" in message.lower()]
    by_name = {record["name"]: record for record in records}
    assert by_name["University of Kerala"] == {
        "name": "University of Kerala",
        "district": "Thiruvananthapuram",
        "state": "Kerala",
        "country": "India",
        "institution_type": "State University",
    }
    assert by_name["St. Xavier's College"]["district"] == "Ernakulam"
    assert by_name["St. Xavier's College"]["state"] == "Kerala"
    assert by_name["National Institute of Design"]["district"] == "Ahmedabad"
    assert by_name["National Institute of Design"]["state"] == "Gujarat"


def test_aishe_import_supports_xlsx_sheets_and_metadata_rows(tmp_path):
    openpyxl = __import__("openpyxl")
    aishe_dir = tmp_path / "aishe"
    aishe_dir.mkdir()
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Universities"
    sheet.append(["AISHE Final Directory 2022-23"])
    sheet.append([])
    sheet.append(
        ["AISHE Code", "Name of the University", "District", "State/UT"]
    )
    sheet.append(["U-10", "Kerala University", "Thiruvananthapuram", "Kerala"])
    workbook.save(aishe_dir / "universities.xlsx")
    workbook.close()

    records, messages = load_aishe_institutions(aishe_dir)

    assert records == [
        {
            "name": "Kerala University",
            "district": "Thiruvananthapuram",
            "state": "Kerala",
            "country": "India",
            "institution_type": "",
        }
    ]
    assert "universities.xlsx [Universities] columns:" in " ".join(messages)
    assert "AISHE colleges file missing" in " ".join(messages)
    assert "AISHE standalone institutes file missing" in " ".join(messages)


def test_aishe_reports_exact_missing_files_when_absent(tmp_path):
    missing_dir = tmp_path / "does-not-exist"
    records, messages = load_aishe_institutions(missing_dir)
    assert records == []
    message = " ".join(messages)
    assert "AISHE directory missing" in message
    assert "universities" in message
    assert "colleges" in message
    assert "standalone institutes" in message

    empty_dir = tmp_path / "empty-aishe"
    empty_dir.mkdir()
    records, messages = load_aishe_institutions(empty_dir)
    assert records == []
    joined = " ".join(messages)
    assert "AISHE universities file missing" in joined
    assert "AISHE colleges file missing" in joined
    assert "AISHE standalone institutes file missing" in joined


def test_aishe_reports_unrecognised_headers_with_columns(tmp_path):
    aishe_dir = tmp_path / "aishe"
    write_csv(
        aishe_dir / "aishe-universities.csv",
        [["Code", "Something Else"], ["1", "Value"]],
    )
    records, messages = load_aishe_institutions(aishe_dir)
    assert records == []
    joined = " ".join(messages)
    assert "No recognised AISHE header in aishe-universities.csv" in joined
    assert "columns seen:" in joined
    assert "Code" in joined


def test_combine_institutions_ranks_kerala_india_world_and_dedupes_india():
    aishe_records = [
        {
            "name": "University of Kerala",
            "district": "Thiruvananthapuram",
            "state": "Kerala",
            "institution_type": "State University",
        },
        {
            "name": "Anna University",
            "district": "Chennai",
            "state": "Tamil Nadu",
            "institution_type": "State University",
        },
    ]
    world_records = [
        {
            "name": "University of Kerala",
            "country": "India",
            "alpha_two_code": "IN",
            "state-province": "Kerala",
        },
        {
            "name": "Hipo Kerala College",
            "country": "India",
            "alpha_two_code": "IN",
            "state-province": "Kerala",
        },
        {
            "name": "Hipo Tamil Nadu Institute",
            "country": "India",
            "alpha_two_code": "IN",
            "state-province": "Tamil Nadu",
        },
        {
            "name": "University of Tokyo",
            "country": "Japan",
            "alpha_two_code": "JP",
            "state-province": "",
        },
        {
            "name": "Stanford University",
            "country": "United States",
            "alpha_two_code": "US",
            "state-province": "California",
        },
    ]

    records, counts = combine_institutions(aishe_records, world_records)

    assert [record["name"] for record in records[:2]] == [
        "Hipo Kerala College",
        "University of Kerala",
    ]
    assert records[0]["label"] == "Hipo Kerala College - Kerala"
    assert (
        records[1]["label"]
        == "University of Kerala - Thiruvananthapuram, Kerala "
        "(State University)"
    )
    assert records[2]["label"] == (
        "Anna University - Chennai, Tamil Nadu (State University)"
    )
    assert records[2]["priority"] == 1
    assert records[3]["label"] == (
        "Hipo Tamil Nadu Institute - Tamil Nadu"
    )
    assert {record["name"] for record in records[4:]} == {
        "Stanford University",
        "University of Tokyo",
    }
    assert all(record["priority"] == 2 for record in records[4:])
    assert (
        "Stanford University - California, United States"
        in {record["label"] for record in records}
    )
    assert counts["aishe_india"] == 2
    assert counts["aishe_kerala"] == 1
    assert counts["world_india_added"] == 2
    assert counts["world_india_duplicates_removed"] == 1
    assert counts["world_outside_india"] == 2
    assert counts["total"] == 6
    assert counts["india"] == 4
    assert counts["kerala"] == 2
    assert counts["outside_india"] == 2
    assert count_institution_groups(records) == {
        "total": 6,
        "india": 4,
        "kerala": 2,
        "outside_india": 2,
    }


def test_outside_label_includes_country_and_state_when_present():
    record = build_institution_record(
        "University of Tokyo", state="Tokyo", country="Japan"
    )
    assert record["label"] == "University of Tokyo - Tokyo, Japan"
    no_state = build_institution_record("Sorbonne", country="France")
    assert no_state["label"] == "Sorbonne - France"


def test_institution_search_prioritizes_then_caps_results():
    small_index = InstitutionIndex(
        [
            {
                "name": "Kerala University",
                "district": "Thiruvananthapuram",
                "state": "Kerala",
                "country": "India",
            },
            {
                "name": "Kerala India Institute",
                "district": "Mumbai",
                "state": "Maharashtra",
                "country": "India",
            },
            {
                "name": "Kerala Japan School",
                "district": "",
                "state": "Tokyo",
                "country": "Japan",
            },
        ]
    )
    small_results = search_institutions(small_index, "kera")
    assert [result["name"] for result in small_results] == [
        "Kerala University",
        "Kerala India Institute",
        "Kerala Japan School",
    ]
    assert [result["priority"] for result in small_results] == [0, 1, 2]
    assert small_results[0]["district"] == "Thiruvananthapuram"
    assert small_results[0]["state"] == "Kerala"
    assert (
        small_results[0]["label"]
        == "Kerala University - Thiruvananthapuram, Kerala"
    )
    assert small_results[2]["country"] == "Japan"
    assert search_institutions(small_index, "kera", limit=2) == [
        small_results[0],
        small_results[1],
    ]
    assert search_institutions(small_index, "thiruvana")[0][
        "value"
    ] == "Kerala University"

    records = [
        {
            "name": "Kerala University",
            "district": "Thiruvananthapuram",
            "state": "Kerala",
            "country": "India",
        },
        {
            "name": "Kerala Arts College",
            "district": "Ernakulam",
            "state": "Kerala",
            "country": "India",
        },
    ]
    records.extend(
        {
            "name": f"Kerala India Institute {index}",
            "district": "Mumbai",
            "state": "Maharashtra",
            "country": "India",
        }
        for index in range(1, 12)
    )
    records.append(
        {
            "name": "Kerala Japan School",
            "district": "",
            "state": "Tokyo",
            "country": "Japan",
        }
    )
    index = InstitutionIndex(records)

    results = search_institutions(index, "kera", limit=10)
    assert len(results) == 10
    assert [result["priority"] for result in results] == [0] * 2 + [1] * 8
    assert results[0]["name"] == "Kerala Arts College"
    assert results[1]["name"] == "Kerala University"
    assert search_institutions(index, "ernakulam", limit=5)[0][
        "district"
    ] == "Ernakulam"
    assert search_institutions(index, "kera")[0]["priority"] == 0
    assert search_institutions(index, "era") == []
    assert search_institutions(index, "k") == []


def test_institution_index_uses_prebuilt_cache_without_reading_json(
    tmp_path, monkeypatch
):
    path = tmp_path / "institutions.json"
    records = [
        {
            "name": "University of Kerala",
            "district": "Thiruvananthapuram",
            "state": "Kerala",
            "country": "India",
        }
    ]
    path.write_text(json.dumps(records), encoding="utf-8")
    save_institution_index(
        InstitutionIndex(records), institution_cache_path(path)
    )

    import app.institutions as institutions_module

    def fail_if_json_is_read(*args, **kwargs):
        raise AssertionError("institutions.json should not be read")

    monkeypatch.setattr(
        institutions_module,
        "_load_institution_records",
        fail_if_json_is_read,
    )
    index = load_institution_index(path)
    assert search_institutions(index, "kera")[0]["name"] == (
        "University of Kerala"
    )
    assert load_institution_index(path) is index


def test_institution_endpoint_uses_configured_index_and_caps_results(
    app, client, user_factory, login, tmp_path
):
    records = [
        {
            "name": f"Kerala Institute {index}",
            "district": "Ernakulam",
            "state": "Kerala",
            "country": "India",
        }
        for index in range(1, 13)
    ]
    records.append(
        {
            "name": "Kerala Japan School",
            "district": "",
            "state": "Tokyo",
            "country": "Japan",
        }
    )
    path = tmp_path / "institutions.json"
    path.write_text(json.dumps(records), encoding="utf-8")
    app.config["INSTITUTIONS_INDEX_PATH"] = str(path)

    user_factory("freelancer@example.com", role="freelancer")
    login("freelancer@example.com")

    response = client.get(
        "/api/suggestions",
        query_string={"category": "institution", "q": "kera"},
    )
    assert response.status_code == 200
    results = response.get_json()["results"]
    assert len(results) == 10
    assert results[0]["value"] == "Kerala Institute 1"
    assert results[0]["label"] == (
        "Kerala Institute 1 - Ernakulam, Kerala"
    )
    assert results[0]["district"] == "Ernakulam"
    assert results[0]["state"] == "Kerala"
    assert results[0]["country"] == "India"


def test_setup_institutions_writes_index_and_cache_without_network(
    tmp_path,
):
    from scripts import setup_institutions

    aishe_dir = tmp_path / "aishe"
    write_aishe_files(aishe_dir)
    world_path = tmp_path / "world.json"
    world_path.write_text(
        json.dumps(
            [
                {
                    "name": "University of Kerala",
                    "country": "India",
                    "alpha_two_code": "IN",
                    "state-province": "Kerala",
                },
                {
                    "name": "Kerala Blossom College",
                    "country": "India",
                    "alpha_two_code": "IN",
                    "state-province": "Kerala",
                },
                {
                    "name": "Stanford University",
                    "country": "United States",
                    "alpha_two_code": "US",
                    "state-province": "California",
                },
            ]
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "institutions" / "institutions.json"

    written, counts, messages = setup_institutions.write_institution_index(
        aishe_dir=aishe_dir,
        world_path=world_path,
        output_path=output_path,
    )

    assert written == output_path
    assert output_path.exists()
    assert institution_cache_path(output_path).exists()
    assert not [message for message in messages if "missing" in message.lower()]
    assert counts["aishe_india"] == 4
    assert counts["aishe_kerala"] == 2
    assert counts["world_india_duplicates_removed"] == 1
    assert counts["world_india_added"] == 1
    assert counts["world_outside_india"] == 1
    assert counts["total"] == 6
    assert "Hipo" in setup_institutions.WORLD_URL or (
        "university-domains-list" in setup_institutions.WORLD_URL
    )


def test_starter_fields_and_degree_mappings_cover_requested_categories():
    fields_payload = json.loads(
        (DEFAULT_DATA_DIR / "starter_fields.json").read_text(
            encoding="utf-8"
        )
    )
    degrees_payload = json.loads(
        (DEFAULT_DATA_DIR / "starter_degrees.json").read_text(
            encoding="utf-8"
        )
    )
    mappings_payload = json.loads(
        (DEFAULT_DATA_DIR / "degree_fields.json").read_text(
            encoding="utf-8"
        )
    )

    fields = fields_payload["values"]
    degrees = degrees_payload["values"]
    mappings = mappings_payload["mappings"]
    assert len(fields) >= 250
    assert len(set(field.casefold() for field in fields)) == len(fields)
    assert "starter data" in fields_payload["description"].lower()
    assert "starter data" in degrees_payload["description"].lower()
    assert "starter data" in mappings_payload["description"].lower()
    assert set(mappings) == set(degrees)

    field_set = set(fields)
    for degree in degrees:
        assert mappings[degree]
        assert set(mappings[degree]) <= field_set
        assert len(set(mappings[degree])) == len(mappings[degree])

    category_samples = {
        "engineering": "Mechanical Engineering",
        "computer": "Computer Applications",
        "science": "Physics",
        "commerce": "Accounting",
        "management": "Business Administration",
        "arts": "History",
        "humanities": "Philosophy",
        "medicine": "Nursing",
        "allied health": "Medical Laboratory Technology",
        "law": "Corporate Law",
        "education": "Teacher Education",
        "design": "Fashion Design",
        "media": "Journalism",
        "agriculture": "Agriculture",
        "architecture": "Architecture",
        "hospitality": "Hotel Management",
        "iti": "Electrician",
        "diploma trade": "Fitter",
        "welding trade": "Welder",
    }
    for category, field in category_samples.items():
        assert field in field_set, category
    assert "Computer Science" in mappings["B.Tech"]
    assert "Nursing" in mappings["B.Sc Nursing"]
    assert "Accounting" in mappings["B.Com"]
    assert "Hotel Management" in mappings["BHM"]
    assert "Electrician" in mappings["ITI"]
    assert "Architecture" in mappings["B.Arch"]
    assert "Medicine" in mappings["MBBS"]
    assert "Law" in mappings["LL.B."]
    assert "Teacher Education" in mappings["B.Ed"]


def test_institution_and_field_docs_are_updated():
    root_dir = Path(__file__).resolve().parents[1]
    readme = (root_dir / "README.md").read_text(encoding="utf-8")
    assert "AISHE" in readme
    assert "data/aishe/" in readme
    assert "Hipo" in readme
    assert "scripts\\setup_institutions.py" in readme
    assert "data/institutions/" in readme

    gitignore = (root_dir / ".gitignore").read_text(encoding="utf-8")
    assert "data/institutions/" in gitignore

    requirements = (root_dir / "requirements.txt").read_text(
        encoding="utf-8"
    )
    assert "openpyxl==" in requirements
    assert "xlrd==" in requirements
