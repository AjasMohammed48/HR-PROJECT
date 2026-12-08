"""How well a candidate's profile fits a role (0-100), for the "Your matches" deck.

Skills count most (60), then location (20) and experience (20). Kept simple and
explainable: each card shows which skills matched.
"""
import re

WEIGHT_SKILLS, WEIGHT_LOCATION, WEIGHT_EXPERIENCE = 60, 20, 20


def _norm(s):
    return re.sub(r"[^a-z0-9+#]+", " ", (s or "").lower()).strip()


def _skill_set(text):
    return [s.strip() for s in (text or "").split(",") if s.strip()]


def _has(candidate_skills, skill):
    """'GST' matches 'GST Filing' and vice versa; 'Java' doesn't match 'JavaScript'."""
    k = _norm(skill)
    if not k:
        return False
    for c in candidate_skills:
        c = _norm(c)
        if c == k or re.search(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", c) \
                or re.search(rf"(?<![a-z0-9]){re.escape(c)}(?![a-z0-9])", k):
            return True
    return False


def _years(text):
    nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", text or "")]
    return nums


def match(job, profile):
    """Returns {"score", "matched", "missing", "reasons"}; score is None without profile data."""
    if profile is None:
        return {"score": None, "matched": [], "missing": job.skill_list()[:5], "reasons": []}
    mine = _skill_set(profile.skills)
    if profile.current_role:
        mine.append(profile.current_role)
    needed = job.skill_list()
    if not mine and not profile.location and not profile.experience:
        return {"score": None, "matched": [], "missing": needed[:5], "reasons": []}

    reasons = []
    # Skills: share of the role's skills the candidate has. Without listed skills, compare the title.
    if needed:
        matched = [s for s in needed if _has(mine, s)]
        skills_pts = WEIGHT_SKILLS * len(matched) / len(needed)
    else:
        title_words = [w for w in _norm(job.title).split() if len(w) > 2]
        hits = [w for w in title_words if any(w in _norm(m).split() for m in mine)]
        matched = []
        skills_pts = WEIGHT_SKILLS * (len(hits) / len(title_words)) if title_words else WEIGHT_SKILLS / 2
    missing = [s for s in needed if s not in matched]
    if matched:
        reasons.append(f"{len(matched)} of {len(needed)} skills" if needed else "Similar role")

    # Location: same city, or the role is remote.
    loc_pts = 0
    job_loc, my_loc = _norm(job.location), _norm(profile.location)
    if job.work_mode == job.WorkMode.REMOTE:
        loc_pts = WEIGHT_LOCATION
        reasons.append("Remote")
    elif job_loc and my_loc:
        job_city = job_loc.split()[0]
        if job_city in my_loc.split() or my_loc.split()[0] in job_loc.split():
            loc_pts = WEIGHT_LOCATION
            reasons.append("Your city")
        elif job.work_mode == job.WorkMode.HYBRID:
            loc_pts = WEIGHT_LOCATION / 3
    elif not job_loc:
        loc_pts = WEIGHT_LOCATION / 2

    # Experience: meets the role's minimum (full), close to it (part), or unknown (half).
    exp_pts = WEIGHT_EXPERIENCE / 2
    need, have = _years(job.experience), _years(profile.experience)
    if need and have:
        minimum = min(need)
        if have[0] >= minimum:
            exp_pts = WEIGHT_EXPERIENCE
            reasons.append("Experience fits")
        elif have[0] >= minimum - 1:
            exp_pts = WEIGHT_EXPERIENCE * 0.6
        else:
            exp_pts = WEIGHT_EXPERIENCE * 0.2

    score = round(skills_pts + loc_pts + exp_pts)
    return {"score": max(0, min(100, score)), "matched": matched[:5], "missing": missing[:4], "reasons": reasons}


def deck(jobs, profile, limit=6):
    """Cards for the hero deck: best matches first when we can score, newest otherwise."""
    cards = [{"job": j, **match(j, profile)} for j in jobs]
    if any(c["score"] is not None for c in cards):
        cards.sort(key=lambda c: (c["score"] or 0), reverse=True)
    return cards[:limit]
