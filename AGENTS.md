# AI-Powered Freelance Project Matcher with Marketplace Analytics

Clients post projects. Freelancers get ranked recommendations with match scores and missing skills. The app also shows marketplace analytics.

## How to work
- Do ONE build step at a time, only the step you are asked for. Then stop.
- After each step, run the app and the tests, and report the real output. If something could not be run, say so. Never claim a check passed without running it.
- Do not change the stack, table names or column names without asking.
- Never read, print or commit `.env`. Document settings in `.env.example`.

## Stack
- Frontend: HTML, CSS, JavaScript, Bootstrap 5 (Jinja templates)
- Backend: Python 3.12, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF (CSRF protection)
- Database: MySQL through PyMySQL (also install `cryptography`)
- Matching: spaCy, scikit-learn (TF-IDF, cosine similarity)
- Analysis: Pandas, NumPy. Power BI is optional.
- Config: python-dotenv. Tests: pytest.

## Folders
    app/            models, routes, matching, analytics
    app/templates/  HTML pages
    app/static/     CSS and JavaScript
    data/           sample data, clearly labelled as sample data
    tests/
    config.py  run.py  requirements.txt  .env.example  .gitignore

## Roles
- Freelancer: profile, recommendations, applications
- Client: projects, applicant review, accept or reject
- Admin: users, projects, skill list, analytics. No public registration; create with a `flask create-admin` command.

## Modules
1. Registration and authentication
2. Freelancer profile management
3. Client and project management
4. Text processing and skill extraction
5. Matching and recommendation engine
6. Recommendation dashboard with search and filters
7. Application tracking (Pending, Accepted, Rejected)
8. Client application management
9. Analytics: skill demand, common missing skills, applications per project, acceptance rate, match score compared with acceptance

## Database tables
- users: user_id, full_name, email (unique), password_hash, role, created_at, updated_at
- freelancer_profiles: profile_id, user_id, phone, location, bio, interests, preferred_work_areas, created_at, updated_at
- client_profiles: client_id, user_id, company_name, company_description, phone, location, created_at, updated_at
- education: education_id, profile_id, institution, degree, field_of_study, start_year, end_year
- experience: experience_id, profile_id, job_title, company_name, description, start_date, end_date
- skills: skill_id, skill_name (unique), skill_type
- freelancer_skills: profile_id, skill_id
- projects: project_id, client_id (references client_profiles), title, description, status, created_at, updated_at
- project_skills: project_id, skill_id
- applications: application_id, project_id, profile_id, status, match_score, applied_at, updated_at (unique on project_id + profile_id)

`match_score` is saved when the freelancer applies, so analytics can compare scores with outcomes.

## Matching rules
- Skill extraction: spaCy `spacy.blank("en")` with a case-insensitive PhraseMatcher built from the skills table. No model download.
- Score (0-100) = 70% skill coverage (matched project skills / all project skills) + 30% TF-IDF cosine similarity between project title + description and freelancer bio + interests + experience.
- If a project has no skills listed, use text similarity only. Empty text must give 0, not an error.
- Missing skills = project skills the freelancer does not have.
- Only open projects are recommended.
- The engine lives in `app/matching/`, takes plain Python data, and imports nothing from Flask or the routes.

## Security rules
- Store passwords only as hashes (werkzeug).
- Database password and secret key come from `.env`, which is in `.gitignore`.
- Check role AND ownership on the server for every protected action. A client can only manage their own projects and applicants.
- CSRF protection on every form.

## Analytics definitions
- Acceptance rate = accepted / (accepted + rejected). Pending is excluded. Show "no data" when the total is 0.
