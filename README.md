# AI-Powered Freelance Project Matcher

Flask application connecting clients and freelancers through skill-based project matching, with marketplace analytics.

## Type-ahead suggestions

### Place suggestions and GeoNames attribution

Place suggestions use data from [GeoNames](https://www.geonames.org/).
GeoNames data is licensed under the
[Creative Commons Attribution 4.0 International License (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).

The setup script downloads GeoNames `IN.zip` (all populated places with
feature class `P` in India), `cities1000.zip` (places outside India), and the
GeoNames `admin1CodesASCII.txt`, `admin2Codes.txt`, and `countryInfo.txt`
reference files, then builds a local `data/geonames/places.json` index and a
precomputed prefix-search cache used to load suggestions quickly. Indian
places are labelled `Place, District, State, Country`, and Kerala and other
India matches are listed first. The downloaded files and generated index are
ignored by Git so they are not committed. The app only serves small per-query
results from a Flask endpoint; it does not embed the whole place list in
pages. Suggestions load and index their data once per process, search by
prefix, wait about 250 ms after typing stops, and cancel older requests.

To download the data again and rebuild the local index:

```powershell
.\env\Scripts\python.exe scripts\setup_geonames.py
```

### Institution suggestions (AISHE and worldwide universities)

Institution suggestions combine two sources:

- **AISHE (India):** Place the AISHE source files for universities, colleges,
  and standalone institutes for all Indian states and union territories under
  `data/aishe/`. Supported formats are `.csv`, `.xlsx`, and `.xls`. Every row
  from every supported file is imported, and labels show district and state.
  If the directory or any of those three file groups is absent, the setup
  script reports exactly which AISHE files are missing; no AISHE rows or
  counts are invented.
- **Worldwide universities:** `scripts\setup_institutions.py` downloads
  `world_universities_and_domains.json` from the
  [Hipo university-domains-list](https://github.com/Hipo/university-domains-list),
  stores it under `data/institutions/`, and shows the country for institutions
  outside India. Indian duplicates already covered by AISHE are removed.
  Institutions outside India are labelled with their country (and state or
  province when available).

Results are ranked Kerala first, then the rest of India, then other countries,
capped at 10 per query, and served from a locally cached prefix index.
Downloaded and generated files under `data/institutions/` are ignored by Git.
To download the world list and rebuild the local index:

```powershell
.\env\Scripts\python.exe scripts\setup_institutions.py
```

### Starter data lists

Degree, field-of-study, and experience suggestions use small JSON starter
lists in `data/`:

- `data/starter_degrees.json`
- `data/starter_fields.json` (fields across engineering, computer/IT,
  science, commerce, management, arts/humanities, medicine and allied health,
  law, education, design, media, agriculture, architecture, hospitality, and
  ITI/diploma trades)
- `data/starter_job_titles.json`
- `data/starter_companies.json`
- `data/degree_fields.json` (degree-to-fitting-field-of-study mappings; every
  listed degree has a non-empty field list, enforced on the server as well)
- `data/starter_institutions.json` (small sample list of well-known
  institutions, including Kerala; reference sample data)
- `data/degree_durations.json` (typical, minimum, and maximum course years by
  degree; unknown degrees allow 0-10 years)

These files are starter/sample data, not complete or authoritative
directories. They include common Indian degrees and well-known institutions,
including institutions in Kerala. Field-of-study suggestions are limited to
the selected listed degree, with an "Other (type it)" option for missing
specialisations; an unlisted degree allows free typing. Users can still type
any free-form value where allowed. Custom values typed by one user are saved
only to that user's profile and are never added to shared suggestion lists.

## Matching engine

`app/matching/` is a pure-Python matching package with no Flask or route
imports. It uses `spacy.blank("en")` with a case-insensitive `PhraseMatcher`
for skill extraction, so no model download is needed, and preserves distinct
names such as `C`, `C++`, `C#`, and `Node.js`.

The score is calculated from plain Python data:

```text
score = 70% skill coverage + 30% TF-IDF cosine similarity
skill coverage = matched project skills / all project skills
```

Project text is `title + description`. Freelancer text is `bio + interests +
experience`. If a project has no listed skills, only text similarity is used:
`score = 100 * text similarity`. Empty text has similarity `0` and never
raises an error. Recommending projects considers only projects with status
`open`, and missing skills are the project skills the freelancer does not have.

Worked example: a project lists `Python` and `SQL`; the freelancer has
`Python`; their text is identical (`cosine similarity = 1.0`).

```text
skill coverage = 1 / 2 = 0.5
score = 70 * 0.5 + 30 * 1.0 = 65.0
missing skills = ["SQL"]
```

`data/sample_matching_data.json` contains clearly labelled sample data across
software/IT, commerce, healthcare, civil engineering, education, and
hospitality for tests and examples.
