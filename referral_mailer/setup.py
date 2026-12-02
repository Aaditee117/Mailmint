"""First-run setup wizard for Mailmint.

Collects the new user's profile data interactively (CLI) or via the web API
and writes resume/profile.yaml, resume/projects.yaml, config.yaml (sender
name), and template.txt so any user can personalise Mailmint without touching
Aaditee's data files directly.

Aaditee's originals are preserved as *.example.* files in the same locations.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Optional

import yaml

# Sentinel: if profile.yaml still has this name, setup has not been run.
_PLACEHOLDER_NAME = "Your Name Here"

# Fields added during setup that must survive a re-run
_PRESERVE_ON_RERUN = {"achievements"}


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------

def is_configured(root: Path) -> tuple[bool, str]:
    """Return (configured, current_name).

    configured=False when profile.yaml is missing or still has the placeholder
    name, meaning setup has not been completed for a real user.
    """
    path = root / "resume" / "profile.yaml"
    if not path.exists():
        return False, ""
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        name = str(data.get("name", "")).strip()
        return bool(name) and name != _PLACEHOLDER_NAME, name
    except Exception:
        return False, ""


# ---------------------------------------------------------------------------
# Interactive input helpers
# ---------------------------------------------------------------------------

def _ask(prompt: str, default: str = "", required: bool = False) -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        value = raw or default
        if value or not required:
            return value
        print("  (required - please enter a value)")


def _ask_multiline(prompt: str, hint: str = "") -> list[str]:
    print(f"  {prompt}{' (' + hint + ')' if hint else ''}")
    print("  Enter each point on its own line. Blank line when done:")
    lines: list[str] = []
    while True:
        try:
            raw = input("    > ").strip()
        except EOFError:
            break
        if not raw:
            break
        lines.append(raw)
    return lines


def _divider(title: str) -> None:
    print()
    print(f"── {title} {'─' * max(0, 54 - len(title))}")


# ---------------------------------------------------------------------------
# Data-collection steps
# ---------------------------------------------------------------------------

def _collect_personal() -> dict:
    _divider("Personal Information")
    name = _ask("Full name (as it appears on your resume)", required=True)
    email = _ask("Personal email address", required=True)
    phone = _ask("Phone number  (e.g. +91-9876543210)", required=True)
    location = _ask("City, Country  (e.g. Bengaluru, India)")
    linkedin = _ask("LinkedIn URL  (e.g. linkedin.com/in/yourname)")
    github = _ask("GitHub URL     (optional, press Enter to skip)")
    extra_link = _ask("Any other profile link (portfolio, LeetCode …) – optional")
    return {
        "name": name,
        "email": email,
        "phone": phone,
        "location": location,
        "linkedin": linkedin,
        "github": github,
        "extra_link": extra_link,
    }


def _collect_education() -> list[dict]:
    _divider("Education")
    entries: list[dict] = []
    while True:
        print(f"  Education #{len(entries) + 1}")
        school = _ask("  School / University", required=True)
        degree = _ask("  Degree and Major  (e.g. B.E. in Computer Science | CGPA: 8.5)")
        location = _ask("  Location  (e.g. Mohali, Punjab)")
        dates = _ask("  Dates  (e.g. Aug. 2021 -- May 2025)")
        entries.append({"school": school, "degree": degree,
                        "location": location, "dates": dates})
        more = input("\n  Add another education entry? [y/N]: ").strip().lower()
        if more != "y":
            break
    return entries


def _collect_experience() -> list[dict]:
    _divider("Work Experience")
    print("  Add each internship / full-time role you want on the resume.")
    entries: list[dict] = []
    while True:
        print(f"\n  Experience #{len(entries) + 1}")
        title = _ask("  Job title and company  (e.g. Software Engineer Intern -- Acme Inc.)",
                     required=True)
        dates = _ask("  Dates  (e.g. Jun 2024 -- Dec 2024)")
        bullets = _ask_multiline(
            "Bullet points for this role",
            "describe what you built / achieved; strongest first"
        )
        if not bullets:
            bullets = ["[Describe your responsibilities and achievements here]"]
        entries.append({"title": title, "dates": dates, "bullets": bullets})
        if entries:
            more = input("\n  Add another experience entry? [y/N]: ").strip().lower()
            if more != "y":
                break
    return entries


def _collect_skills() -> dict:
    _divider("Technical Skills")
    print("  Enter each category as a comma-separated list (blank to skip).")
    skill_map: dict[str, str] = {}
    defaults = [
        ("Languages",           "Python, SQL, Java"),
        ("Frameworks",          "Django, React, Flask"),
        ("Tools & DevOps",      "Git, Docker, VS Code"),
        ("Cloud & Storage",     "AWS, Azure, GCP"),
        ("Databases",           "PostgreSQL, MySQL, MongoDB"),
        ("Data & Analytics",    "Power BI, Pandas, NumPy"),
        ("Core Concepts",       "Data Pipelines, REST APIs, CI/CD"),
    ]
    for cat, example in defaults:
        val = _ask(f"  {cat}  (e.g. {example})")
        if val:
            skill_map[cat] = val
    while True:
        custom = input("\n  Add a custom skill category? [y/N]: ").strip().lower()
        if custom != "y":
            break
        cat = _ask("  Category name")
        val = _ask(f"  Skills in '{cat}' (comma-separated)")
        if cat and val:
            skill_map[cat] = val
    return skill_map


def _collect_certifications() -> list:
    _divider("Certifications  (optional)")
    has = input("  Do you have certifications to add? [y/N]: ").strip().lower()
    if has != "y":
        return []
    certs: list[dict] = []
    while True:
        name = _ask("  Certification name", required=True)
        tags_raw = _ask("  Tags / keywords (comma-separated, lowercase, e.g. python,data,azure)")
        tags = [t.strip().lower() for t in tags_raw.split(",") if t.strip()]
        pin = input("  Always include on every resume? [y/N]: ").strip().lower() == "y"
        entry: dict = {"name": name, "tags": tags}
        if pin:
            entry["pin"] = True
        certs.append(entry)
        more = input("  Add another certification? [y/N]: ").strip().lower()
        if more != "y":
            break
    return certs


def _collect_projects() -> list[dict]:
    _divider("Projects")
    print("  Add at least 2 projects from your experience or portfolio.")
    projects: list[dict] = []
    while True:
        idx = len(projects) + 1
        print(f"\n  Project #{idx}")
        proj_id = _ask("  ID / slug  (e.g. ecommerce-pipeline, no spaces)",
                       required=True).replace(" ", "-").lower()
        title = _ask("  Display title  (e.g. E-Commerce Data Pipeline)")
        tech = _ask("  Tech stack  (e.g. Python, Airflow, PostgreSQL)  – shown on resume")
        tags_raw = _ask("  Tags / keywords  (comma-separated, lowercase, e.g. python,airflow,etl)")
        tags = [t.strip().lower() for t in tags_raw.split(",") if t.strip()]
        bullets = _ask_multiline(
            "Bullet points  (3-4 achievements/features, strongest first)",
        )
        if not bullets:
            bullets = ["[Describe what you built and its impact]"]
        projects.append({
            "id": proj_id,
            "title": title,
            "tech": tech,
            "tags": tags,
            "bullets": bullets,
        })
        if len(projects) < 2:
            remaining = 2 - len(projects)
            print(f"\n  Please add {remaining} more project(s) (minimum 2 required).")
        else:
            more = input("\n  Add another project? [y/N]: ").strip().lower()
            if more != "y":
                break
    return projects


def _collect_achievements() -> list[str]:
    _divider("Achievements  (optional)")
    has = input("  Add any awards, rankings, or achievements? [y/N]: ").strip().lower()
    if has != "y":
        return []
    return _ask_multiline(
        "Achievements",
        "use **bold text** for labels, e.g. **Award:** Description"
    )


def _collect_objective_focus(personal: dict, experience: list) -> str:
    _divider("Career Objective Focus")
    print("  This phrase finishes: '<Role> with hands-on experience ___.'")
    print("  Example: 'designing and building scalable ETL/ELT pipelines'")
    focus = _ask("  Your focus phrase")
    if not focus:
        # auto-generate from latest job title
        if experience:
            focus = "building reliable software solutions"
        else:
            focus = "building reliable software solutions"
    return focus


# ---------------------------------------------------------------------------
# YAML / file builders
# ---------------------------------------------------------------------------

def _normalise_url(url: str) -> str:
    if url and not url.startswith("http"):
        return "https://" + url
    return url


def build_profile_dict(
    personal: dict,
    education: list[dict],
    experience: list[dict],
    skills: dict,
    certifications: list,
    achievements: list[str],
    objective_focus: str,
) -> dict:
    links = []
    for field, label in [("linkedin", "LinkedIn"), ("github", "GitHub"), ("extra_link", "Portfolio")]:
        url = personal.get(field, "").strip()
        if url:
            links.append({"label": label, "url": _normalise_url(url)})

    return {
        "name": personal["name"],
        "contact": {
            "phone": personal.get("phone", ""),
            "location": personal.get("location", ""),
            "email": personal.get("email", ""),
        },
        "links": links,
        "objective_focus": objective_focus,
        "objective": "",   # auto-generated per job; leave blank
        "education": education,
        "skills": skills,
        "experience": experience,
        "certifications": certifications,
        "achievements": achievements,
    }


def build_template_txt(personal: dict, education: list[dict], experience: list[dict]) -> str:
    """Generate a personalised email template from the collected profile data."""
    phone = personal.get("phone", "[Your Phone]")
    email_addr = personal.get("email", "[Your Email]")

    # LinkedIn display (strip https://)
    linkedin_raw = personal.get("linkedin", "").strip()
    linkedin_display = re.sub(r"^https?://", "", linkedin_raw) or "[Your LinkedIn URL]"

    # School and degree
    if education:
        school = education[0].get("school", "[Your University]")
        deg_raw = education[0].get("degree", "[Your Degree]")
        degree = deg_raw.split("|")[0].strip() if "|" in deg_raw else deg_raw
    else:
        school = "[Your University]"
        degree = "[Your Degree]"

    # Latest experience
    if experience:
        latest = experience[0]
        exp_title = latest.get("title", "[Your Role]")
        raw_bullets = latest.get("bullets", [])
        bullet_lines = "\n".join(
            f"- {b}" for b in raw_bullets[:3]
            if not b.startswith("[Describe")
        ) or "- [Add a key bullet point about what you built or achieved]"
    else:
        exp_title = "[Your Internship / Job Title]"
        bullet_lines = "- [Add a key bullet point about what you built or achieved]"

    return (
        "# Placeholders: {first_name}, {last_name}, {full_name}, {company}, {role},\n"
        "#               {job_id}, {notes}, {sender_name}\n"
        "# {first_name}/{last_name}/{full_name} = the RECIPIENT; {sender_name} = you.\n"
        "#\n"
        "# Customise the body below to describe YOUR background and skills.\n"
        "# Keep the Subject: line as the very first non-comment line.\n\n"
        "Subject: Referral Request - {role} ({job_id})\n\n"
        "Hi {first_name},\n\n"
        f"I'm reaching out about the {{role}} opening ({{job_id}}) at {{company}}. "
        f"I'm a {degree} graduate from {school} and recently completed a {exp_title}, "
        f"where my work maps to the role:\n\n"
        f"{bullet_lines}\n\n"
        "Resume attached. Could you refer me or forward it to the hiring team, "
        "or point me to the right person? Happy to connect on LinkedIn, "
        "or reach me directly.\n\n"
        "Thanks,\n"
        "{sender_name}\n"
        f"{phone} (call/WhatsApp)\n"
        f"{linkedin_display}\n"
        f"{email_addr}"
    )


# ---------------------------------------------------------------------------
# File writers
# ---------------------------------------------------------------------------

def _backup_if_exists(path: Path) -> None:
    """Copy path to path.backup (overwriting any previous backup)."""
    if path.exists():
        dst = path.with_suffix(path.suffix + ".backup")
        shutil.copy2(path, dst)


def write_profile_yaml(root: Path, profile: dict) -> None:
    path = root / "resume" / "profile.yaml"
    _backup_if_exists(path)
    with path.open("w", encoding="utf-8") as fh:
        fh.write(
            "# Fixed details, identical on every resume.\n"
            "# Plain text: LaTeX characters (& % $ # _) are escaped for you;\n"
            "# **double stars** make bold text.\n\n"
        )
        yaml.dump(profile, fh, default_flow_style=False, allow_unicode=True,
                  sort_keys=False, width=100)


def write_projects_yaml(root: Path, projects: list[dict]) -> None:
    path = root / "resume" / "projects.yaml"
    _backup_if_exists(path)
    with path.open("w", encoding="utf-8") as fh:
        fh.write(
            "# Your project pool. Each resume picks the best few for the job.\n"
            "#   id      short unique name (use with --projects id1,id2)\n"
            "#   title   shown on the resume\n"
            "#   tech    optional; shown as \"Title | tech\"\n"
            "#   tags    lowercase keywords matched against --keywords and the role\n"
            "#   bullets strongest first; trimmed when space runs out\n\n"
        )
        yaml.dump(projects, fh, default_flow_style=False, allow_unicode=True,
                  sort_keys=False, width=100)


def write_template_txt(root: Path, content: str) -> None:
    path = root / "template.txt"
    _backup_if_exists(path)
    path.write_text(content, encoding="utf-8")


def update_config_sender_name(root: Path, name: str) -> None:
    """Update sender.name in config.yaml, preserving all comments and structure."""
    update_config_settings(root, name=name)


def update_config_settings(
    root: Path,
    name: Optional[str] = None,
    resume: Optional[str] = None,
    drive_dir: Optional[str] = None,
) -> None:
    """Update sender.name, sender.resume, and/or resume.drive_dir in config.yaml."""
    path = root / "config.yaml"
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    new_text = text
    if name is not None:
        new_text = re.sub(
            r'(^\s*name:\s*)(".*?")',
            lambda m: m.group(1) + f'"{name}"',
            new_text,
            flags=re.MULTILINE,
        )
    if resume is not None:
        new_text = re.sub(
            r'(^\s*resume:\s*)(".*?")',
            lambda m: m.group(1) + f'"{resume}"',
            new_text,
            flags=re.MULTILINE,
        )
    if drive_dir is not None:
        new_text = re.sub(
            r'(^\s*drive_dir:\s*)(".*?")',
            lambda m: m.group(1) + f'"{drive_dir}"',
            new_text,
            flags=re.MULTILINE,
        )
    if new_text != text:
        _backup_if_exists(path)
        path.write_text(new_text, encoding="utf-8")


# ---------------------------------------------------------------------------
# Main CLI entry point
# ---------------------------------------------------------------------------

def run_cli_setup(root: Path, force: bool = False) -> int:
    """Walk through the setup wizard.  Returns 0 on success, 1 on abort."""
    configured, existing_name = is_configured(root)

    if configured and not force:
        print(f"\nMailmint is already configured for: {existing_name}")
        print("Run  python run.py setup --force  to reconfigure.")
        return 0

    print()
    print("=" * 62)
    print("  MAILMINT SETUP WIZARD")
    print("=" * 62)
    if configured:
        print(f"  Reconfiguring from: {existing_name}")
    else:
        print("  Welcome! Let's personalise Mailmint for you.")
    print()
    print("  Existing files will be backed up as *.backup before")
    print("  being overwritten. Press Ctrl-C at any time to abort.")

    try:
        personal      = _collect_personal()
        education     = _collect_education()
        experience    = _collect_experience()
        skills        = _collect_skills()
        certifications = _collect_certifications()
        projects      = _collect_projects()
        achievements  = _collect_achievements()
        obj_focus     = _collect_objective_focus(personal, experience)

    except (KeyboardInterrupt, EOFError):
        print("\n\nSetup cancelled. No files were changed.")
        return 1

    # ── summary & confirmation ────────────────────────────────────────────
    print()
    print("─" * 62)
    print(f"  Setting up Mailmint for: {personal['name']}")
    print(f"  Education : {len(education)} entry/entries")
    print(f"  Experience: {len(experience)} entry/entries")
    print(f"  Skills    : {len(skills)} categories")
    print(f"  Projects  : {len(projects)}")
    print(f"  Certs     : {len(certifications)}")
    print("─" * 62)

    try:
        answer = input("\n  Save and write all files? [y/N]: ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print("\nSetup cancelled.")
        return 1

    if answer != "y":
        print("Setup cancelled. No files were changed.")
        return 1

    # ── write files ──────────────────────────────────────────────────────
    profile = build_profile_dict(
        personal, education, experience, skills,
        certifications, achievements, obj_focus,
    )
    write_profile_yaml(root, profile)
    print("  ✓ resume/profile.yaml")

    write_projects_yaml(root, projects)
    print("  ✓ resume/projects.yaml")

    template_content = build_template_txt(personal, education, experience)
    write_template_txt(root, template_content)
    print("  ✓ template.txt")

    update_config_sender_name(root, personal["name"])
    print("  ✓ config.yaml  (sender.name updated)")

    print()
    print(f"  Mailmint is now set up for {personal['name']}!")
    print()
    print("  Next steps:")
    print("  1. Open template.txt and personalise the email body")
    print("     – describe your actual tech stack and experience.")
    print("  2. Add more projects to resume/projects.yaml")
    print("     (copy an existing block and add your own tags & bullets).")
    print("  3. Put your .env file: set GMAIL_USER and GMAIL_APP_PASSWORD.")
    print("  4. Run:  python run.py ui")
    print()
    print("  Originals backed up as *.backup in the same folders.")
    return 0


# ---------------------------------------------------------------------------
# Web-API helpers (called from ui.py)
# ---------------------------------------------------------------------------

def api_status(root: Path) -> dict:
    configured, name = is_configured(root)
    return {"configured": configured, "name": name}


def get_current_setup(root: Path) -> dict:
    """Read current profile.yaml, projects.yaml, template.txt, and config.yaml for the UI."""
    profile_path = root / "resume" / "profile.yaml"
    projects_path = root / "resume" / "projects.yaml"
    template_path = root / "template.txt"
    config_path = root / "config.yaml"

    profile: dict = {}
    if profile_path.exists():
        profile = yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}

    projects: list = []
    if projects_path.exists():
        projects = yaml.safe_load(projects_path.read_text(encoding="utf-8")) or []

    template_text = template_path.read_text(encoding="utf-8") if template_path.exists() else ""

    cfg_raw: dict = {}
    if config_path.exists():
        cfg_raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    contact = profile.get("contact") or {}
    links = {str(l.get("label", "")).lower(): l.get("url", "") for l in (profile.get("links") or [])}
    extra_link = next(
        (l.get("url", "") for l in (profile.get("links") or [])
         if str(l.get("label", "")).lower() not in ("linkedin", "github")),
        "",
    )

    return {
        "name": profile.get("name", ""),
        "email": contact.get("email", ""),
        "phone": contact.get("phone", ""),
        "location": contact.get("location", ""),
        "linkedin": links.get("linkedin", ""),
        "github": links.get("github", ""),
        "extra_link": extra_link,
        "objective_focus": profile.get("objective_focus", ""),
        "education": profile.get("education") or [],
        "experience": profile.get("experience") or [],
        "skills": profile.get("skills") or {},
        "certifications": profile.get("certifications") or [],
        "achievements": profile.get("achievements") or [],
        "projects": projects,
        "template": template_text,
        "default_resume": (cfg_raw.get("sender") or {}).get("resume", ""),
        "drive_dir": (cfg_raw.get("resume") or {}).get("drive_dir", ""),
    }


def api_run_setup(root: Path, data: dict) -> dict:
    """
    Build and write all profile files from a dict that mirrors the
    /api/setup POST body. Returns {"ok": True} or raises ValueError.
    """
    personal = {
        "name":       (data.get("name") or "").strip(),
        "email":      (data.get("email") or "").strip(),
        "phone":      (data.get("phone") or "").strip(),
        "location":   (data.get("location") or "").strip(),
        "linkedin":   (data.get("linkedin") or "").strip(),
        "github":     (data.get("github") or "").strip(),
        "extra_link": (data.get("extra_link") or "").strip(),
    }
    if not personal["name"]:
        raise ValueError("name is required")
    if not personal["email"]:
        raise ValueError("email is required")

    education     = data.get("education") or []
    experience    = data.get("experience") or []
    skills        = data.get("skills") or {}
    certifications = data.get("certifications") or []
    projects      = data.get("projects") or []
    achievements  = data.get("achievements") or []
    obj_focus     = (data.get("objective_focus") or "building reliable software solutions").strip()

    if not projects:
        raise ValueError("at least one project is required")

    profile = build_profile_dict(
        personal, education, experience, skills,
        certifications, achievements, obj_focus,
    )
    write_profile_yaml(root, profile)
    write_projects_yaml(root, projects)

    custom_template = (data.get("template") or "").strip()
    template_content = custom_template if custom_template else build_template_txt(personal, education, experience)
    write_template_txt(root, template_content)

    default_resume = data.get("default_resume")
    drive_dir = data.get("drive_dir")
    update_config_settings(
        root,
        name=personal["name"],
        resume=default_resume.strip() if isinstance(default_resume, str) else None,
        drive_dir=drive_dir.strip() if isinstance(drive_dir, str) else None,
    )

    return {"ok": True, "name": personal["name"]}
