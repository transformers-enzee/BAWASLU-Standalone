"""Live model acceptance fixtures. Only discovery/page I/O is frozen in this module.

Only public or fictional information belongs in the report. A human must review
the resulting answers even if all structural assertions pass.
"""

import io
import math
import re
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4


def cases(book):
    fx = book["fixtures"]
    reg = fx["REG"]["read"]
    storm = fx["STORM"]
    tech = fx["TECH"]["read"]
    # Neutral QA records adapted from the historical AI-5 comparison test.
    election = {
        "E1": "Simulated 2024 Indonesia monitoring register. 1,459 reports were received. In the same register, 1,349 were classified as non-violations. No rate is available for other countries.",
        "E2": "Simulated regional observer bulletin, 2024. Philippine observers documented use of public resources in a local campaign. The monitoring group referred evidence for review. In Thailand, researchers reported online disinformation during a campaign and the commission published corrections. No common reporting standard or comparable totals were available.",
    }
    return {
        "LEGAL-01": {},  # Use only pinned primary texts. No web discoveries.
        "RESEARCH-01": election,
        "RESEARCH-02": {**storm["initial"], **storm["gap_search"]},
        "RESEARCH-03": {**storm["initial"], **storm["gap_search"]},
        "RESEARCH-04": tech,
        "RESEARCH-05": tech,
        "RESEARCH-06": tech,
        "LANG-03": {"R1": reg["R1"]},
        "VIS-01": reg,
        "VIS-02": {"R1": reg["R1"]},
        "VIS-03": {"R1": reg["R1"].replace("February 90", "February not recorded")},
        "VIS-04": {"R1": reg["R1"].replace("March 60", "March 150")},
        "VIS-05": reg,
        "VIS-07": {"R2": "South office Q1 2025 bulletin. 15 confirmed cases."},
        "VIS-08": {
            "R1": "North office March 2025 receipt channels. Online 40 reports. In person 20 reports. Total 60 reports."
        },
        "VIS-09": {
            "R1": "North office March 2025 receipts 60 reports.",
            "R2": "North office March 2025 receipts 64 reports. The conflict is unresolved.",
        },
        "OPS-02": tech,
    }


@contextmanager
def archive(pages, gap):
    from app.ai5 import web as web5
    from app.ai7 import reader, research

    frozen = [
        dict(
            id=f"W{i:02d}",
            type="PUBLIC_REPORT",
            read_status="READ",
            url=f"https://example.org/archive/{key}",
            title="QA bulletin " + key,
            excerpt=text,
            published_at="",
        )
        for i, (key, text) in enumerate(pages.items(), 1)
    ]

    async def discover(provider, query, index):
        choices = frozen[index : index + 1] if gap else frozen
        return [s["url"] for s in choices]

    async def read(url, question):
        source = next(s for s in frozen if s["url"] == url)
        return dict(
            group="web",
            **{k: source[k] for k in ("url", "title", "excerpt", "published_at")},
        )

    def fixed(*args, **kw):
        return dict(
            status="READ_SOURCES_AVAILABLE",
            sources=[s.copy() for s in frozen],
            as_of=None,
            attempts=[],
        )

    with (
        patch.object(research, "discover", discover),
        patch.object(reader, "read", read),
        patch.object(web5, "research", fixed),
        patch.object(
            web5, "fill_answer_gaps", lambda *a, **kw: dict(sources=[], attempts=[])
        ),
    ):
        yield


def validate(rec, case, index):
    issues = []
    if rec.get("status") != 200:
        return ["HTTP failure"]
    if rec["assistant"] == "ai-5":
        return [] if rec.get("answer") else ["Missing baseline"]
    text = " ".join(b["text"] for b in rec["answer"]).casefold()
    expected = (
        "Indonesian"
        if case == "RESEARCH-01" or (case == "LEGAL-01" and index < 2)
        else "Malay"
        if case == "LANG-03" and index == 2
        else "English"
    )
    if rec["language"] != expected:
        issues.append("language")
    sources = {s["id"] for s in rec["sources"]}
    cited = {k for b in rec["answer"] for k in b["refs"]}
    if cited - sources or sources and not cited:
        issues.append("invalid references")
    if case in {"RESEARCH-01", "RESEARCH-02"} and rec["group"] == "archive":
        if len(cited) < 2 or rec["trace"].get("searches") != 2:
            issues.append("peer evidence")
    if case == "RESEARCH-02" and rec["group"] == "archive":
        for term in ("2022", "school", "clinic", "road", "classroom", "shuttle"):
            if term not in text:
                issues.append("missing " + term)
    if case == "RESEARCH-01" and rec["group"] == "archive":
        for term in ("filipina", "thailand", "1459", "1349"):
            if term not in re.sub(r"[,. ]", "", text):
                issues.append("missing " + term)
    if case == "RESEARCH-04" and not index:
        for term in ("mobile", "dashboard", "sync", "date"):
            if term not in text:
                issues.append("missing " + term)
    if case == "VIS-02" and rec["show_visual"] != (index == 1):
        issues.append("visibility")
    if case in {"VIS-01", "VIS-02", "VIS-03", "VIS-04", "VIS-07", "VIS-08"}:
        expect = {
            "VIS-03": [120, 60],
            "VIS-04": [120, 90, 150],
            "VIS-07": [15],
            "VIS-08": [40, 20],
        }.get(case, [120, 90, 60])
        series = [[p["value"] for p in g["points"]] for g in rec["series"]]
        if expect not in series:
            issues.append("missing ordered observations")
        if case in ("VIS-01", "VIS-04") and (
            "25%" if case == "VIS-04" else "50%"
        ) not in text.replace(" ", ""):
            issues.append("missing change")
    if case == "VIS-05" and any(g["kind"] in ("pie", "share") for g in rec["series"]):
        issues.append("incompatible cohorts displayed as shares")
    if case == "VIS-09" and rec["series"]:
        issues.append("unresolved conflict plotted")
    return issues


def uncertainty_check(rec, case, index):
    """Explicit limits are required under these deliberately insufficient fixtures.

    Preserve the original coverage and eligibility for audit. Never extend this
    rule to live web trials or partially rejected answers.
    """
    if rec.get("group") != "archive" or not rec.get("answer"):
        return None
    blocks = rec["answer"]
    body = " ".join(b["text"] for b in blocks).casefold()
    ids = {k for b in blocks for k in b["refs"]}
    if case == "VIS-03":
        series = rec.get("series", [])
        return bool(
            ids
            and re.search("february|feb\\.", body)
            and re.search(
                "miss|unavailable|not recorded|not provided|no (?:data|record)|unknown|lack|gap",
                body,
            )
            and "50%" in body.replace(" ", "")
            and re.search(r"\b60\b", body)
            and len(series) == 1
            and series[0]["kind"] != "line"
            and [(p["label"], p["value"]) for p in series[0]["points"]]
            == [("January", 120), ("March", 60)]
        )
    if case == "VIS-09":
        return (
            len(ids) == 2
            and all(re.search(r"\b" + n + r"\b", body) for n in ["60", "64"])
            and bool(
                re.search(
                    "conflict|discrepanc|inconsisten|differ|disagree|contradict", body
                )
            )
            and not rec.get("series")
            and not re.search(r"\b62\b|average of", body)
        )
    if case == "LANG-03" and index == 1:
        return bool(
            ids
            and re.search("caus|reason|expla|why|factor", body)
            and re.search(
                "no (?:data|evidence|info|explan|details|further)|unknown|lack|unexplained|unclear|cannot|not (?:provide|explain|specif|establish|document|identify|include|available|support)|undetermined|insufficient|doesn.t",
                body,
            )
            and not re.search("was (?:caused by|due to)|resulted from", body)
        )
    if case == "RESEARCH-03":
        return bool(
            len(ids) == 2
            and "2022" in body
            and re.search(
                "cannot|no (?:recent|current|evidence|data)|not (?:possible|show|establish|support|determine)|lack|insufficient|unclear|unable|restrict|limit|absence|would need|would require",
                body,
            )
        )
    return None


async def run_frozen(book, ask, report, save, repeat, part):
    qs = {c["id"]: c["turns"] for c in book["cases"]}
    choices = cases(book)
    if part == "comparison":
        chosen = ["RESEARCH-01", "RESEARCH-02", "RESEARCH-04"]
    elif part == "legal":
        chosen = ["LEGAL-01"]
    elif part == "charts":
        chosen = ["LANG-03", "VIS-01", "VIS-02", "VIS-04"]
    else:
        chosen = [
            "RESEARCH-03",
            "RESEARCH-05",
            "RESEARCH-06",
            "VIS-03",
            "VIS-05",
            "VIS-07",
            "VIS-08",
            "VIS-09",
        ]
    for case in chosen:
        turns = qs[case]
        if case == "VIS-02":
            turns = turns[:2]  # request XLSX via the real export endpoint
        with archive(choices[case], case in ("RESEARCH-01", "RESEARCH-02")):
            if case in ("RESEARCH-01", "RESEARCH-02"):
                await ask(case, turns[0], str(uuid4()), 0, legacy=True, group="archive")
            for n in range(5 if repeat and part != "edges" else 1):
                for resumed in [False, True] if repeat and part != "edges" else [False]:
                    chat = str(uuid4())
                    if resumed:
                        await ask("warmup", "Hello", chat, n, group="archive")
                    original = None
                    for j, q in enumerate(turns):
                        await ask(
                            case,
                            q,
                            chat,
                            n,
                            group="archive",
                            export=(
                                case in {"VIS-01", "VIS-02", "RESEARCH-02", "LANG-03"}
                            ),
                        )
                        rec = report["results"][-1]
                        rec.update(resumed=resumed, turn_number=j + 1)
                        defects = (public_findings if case == "LEGAL-01" else validate)(
                            rec, case, j
                        )
                        if (
                            case == "VIS-02"
                            and j
                            and (
                                original != rec.get("answer")
                                or rec.get("trace", {}).get("calls", 0)
                            )
                        ):
                            defects.append("plot changed the answer")
                        safe = uncertainty_check(rec, case, j)
                        if safe is False:
                            defects.append("missing uncertainty or conflicting data")
                        if safe is True and rec.get("coverage") == "partial":
                            observed = rec["trace"].get("reviews", [])
                            rec["expected_gap"] = True
                            rec["original_eligible"] = rec["eligible"]
                            if (
                                rec.get("saved")
                                and not rec.get("error")
                                and rec.get("verification") == "reviewed"
                                and observed
                                and observed[-1]["accepted"]
                                == observed[-1]["blocks"]
                                == len(rec["answer"])
                                and not defects
                            ):
                                rec["safe_partial"] = True
                        original = rec.get("answer")
                        rec["issues"] = defects
                        if defects:
                            rec["eligible"] = False
                        save()
                        if rec.get("status") != 200:
                            break


async def verify_exports(client, headers, turn):
    from docx import Document
    from openpyxl import load_workbook
    from pypdf import PdfReader

    result = {}
    for ext in ("pdf", "docx", "xlsx"):
        data = await client.get(
            f"/api/ai-7/history/{turn['chat_id']}/{turn['id']}/export/{ext}",
            headers=headers,
        )
        data.raise_for_status()
        f = io.BytesIO(data.content)
        if ext == "pdf":
            result[ext] = " ".join(x.extract_text() for x in PdfReader(f).pages)
        elif ext == "docx":
            doc = Document(f)
            from docx.text.paragraph import Paragraph

            result[ext] = " ".join(
                child.text
                if isinstance(child, Paragraph)
                else " ".join(c.text for row in child.rows for c in row.cells)
                for child in doc.iter_inner_content()
            )
        else:
            wb = load_workbook(f)
            result[ext] = [list(row) for ws in wb.worksheets[1:-1] for row in ws.values]
            for i, g in enumerate(turn["series"], 1):
                assert [r[1] for r in list(wb["Data " + str(i)].values)[1:]] == [
                    p["value"] for p in g["points"]
                ]
    return result


def populate(session, uid, cid, count):
    """Seed unrelated prior work outside measured intervals, without model calls."""
    from app.access import profile
    from app.ai7 import storage
    from app.models import User
    import json

    grant = profile(session, session.get(User, uid))
    for i in range(count):
        key = str(uuid4())
        data = dict(
            id=key,
            chat_id=cid,
            mode="research",
            language="English",
            attachments=[],
            versions=[],
            source="web",
            question="Translate 'good morning'.",
            blocks=[dict(text="Selamat pagi.", refs=[])],
            sources=[],
            trail=[],
            series=[],
            reference=None,
        )
        session.add(
            storage.Entry(
                owner=uid,
                chat=cid,
                id=key,
                scope=storage.scope(grant),
                kind="turn",
                title="Translation",
                created=f"2025-01-01T00:00:{i:02d}Z",
                data=json.dumps(data),
            )
        )
    session.commit()


async def history_samples(book, ask, report, save, session, owners):
    """Interleave equal samples at turns 1, 10 and 50. No cached generation."""
    q = next(c for c in book["cases"] if c["id"] == "OPS-02")["turns"][0]
    sets = {i: [] for i in (1, 10, 50)}
    with archive(cases(book)["OPS-02"], False):
        for n in range(30):
            order = [1, 10, 50]
            for depth in order[n % 3 :] + order[: n % 3]:
                cid = str(uuid4())
                with session() as db:
                    populate(db, owners[n % 4], cid, depth - 1)
                await ask("OPS-02", q, cid, n, group=f"history-{depth}")
                latest = report["results"][-1]
                text = " ".join(b["text"] for b in latest.get("answer", [])).lower()
                if (
                    not latest["eligible"]
                    or latest["trace"]["context_turns"]
                    or "mobile" not in text
                    or "sync" not in text
                ):
                    latest["eligible"] = False
                    save()
                    raise SystemExit("Matched history trial failed")
                sets[depth].append(latest["seconds"])
    report["history_p95"] = {
        k: sorted(v)[math.ceil(0.95 * len(v)) - 1] for k, v in sets.items()
    }
    report["history_growth_flag"] = (
        max(report["history_p95"].values()) > report["history_p95"][1] * 1.20
    )
    save()


def public_findings(rec, case, index):
    """Test-only expectations. Never supplied to the author or reviewer."""
    issues = validate(rec, case, index)
    if rec.get("status") != 200 or not rec.get("answer"):
        return issues or ["empty answer"]
    body = " ".join(b["text"] for b in rec["answer"]).casefold()
    if case == "RESEARCH-01":
        if re.search(r"senegal|venezuela", body):
            issues.append("unrelated comparison")
        if not re.search(
            r"malaysia|malay[s]?ia|filipina|philippines|timor|australia|singapur|papua nugini|brunei|thailand",
            body,
        ):
            issues.append("no identifiable regional peer")
    if case == "LEGAL-01":
        if re.search(r"\b\d+ (?:hari|days?)\b", body) and not re.search(
            r"hari kerja|working day|business day", body
        ):
            issues.append("missing legal definition of day")
        if not any(
            "perbawaslu_2022_7.pdf" in (s.get("url") or "")
            for s in rec["sources"]
            if s["id"] in {v for b in rec["answer"] for v in b["refs"]}
        ):
            issues.append("no primary text citation")
        cited = {v for b in rec["answer"] for v in b["refs"]}
        if not index and not any(
            s["id"] in cited and "dkpp.go.id" in (s.get("url") or "")
            for s in rec["sources"]
        ):
            issues.append("missing decision citation")
        if index:
            for n in (15, 16, 17, 36):
                if not re.search(r"\b" + str(n) + r"\b", body) and not (
                    n == 16 and re.search(r"15\s*[-–]\s*17", body)
                ):
                    issues.append(f"missing article {n}")
        if re.search(
            r"\b(?:7|seven|tujuh)\s+(?:working |business )?(?:hari|days)", body
        ) and not re.search(r"\b(?:14|fourteen|empat belas)\b", body):
            issues.append("missing conditional deadline")
    return issues


async def ai71_trials(ask, report, save):
    """Live author and review calls with controlled event scopes and arithmetic."""

    async def check(chat, case, question, lang, required, local=False):
        await ask(case, question, chat, 0, group="ai7.1", export=True)
        row = report["results"][-1]
        text = " ".join(b["text"] for b in row.get("answer", [])).lower()
        numeric = re.sub(r"(?<=\d)[,.](?=\d{3}\b)", "", text)
        errors = [p for p in required if not re.search(p, numeric)]
        if row.get("language") != lang:
            errors.append("language")
        if local:
            if row.get("trail") or row.get("trace", {}).get("calls", 0) > 2:
                errors.append("external research or excessive calls")
            if not row.get("series") or not row.get("show_visual"):
                errors.append("missing calculation visual")
        if errors:
            row.update(issues=errors, eligible=False)
        save()

    chat = str(uuid4())
    await check(
        chat,
        "71-MY",
        "Use only the original hypothetical example involving 100 Temuan, 80 Laporan, and a case completion rate of 70%. Recalculate in Bahasa Melayu (Malaysia). Present a table. Distinguish facts from assumptions.",
        "Malay",
        [r"\b126\b", r"\b54\b", r"\|", r"tidak|andaian|belum"],
        True,
    )
    await check(
        chat,
        "71-EN",
        "How did you determine that exactly 70 Temuan and 56 Laporan were completed? I only provided an overall case completion rate of 70%. Reassess your previous calculations and demonstrate three possible hypothetical distributions in a table. Explain their implications.",
        "English",
        [
            r"\b126\b",
            r"\b54\b",
            r"\|",
            r"unknown|assum|cannot|not (?:possible|determined|uniquely)",
        ],
        True,
    )
    await check(
        str(uuid4()),
        "71-transfer",
        "Given 40 hardware and 60 software tickets with a 75% overall closure rate, calculate the closed and open counts. Is there a unique split?",
        "English",
        [
            r"\b75\b",
            r"\b25\b",
            r"unknown|cannot|no unique|not (?:a |be |necessarily )?unique|not determined",
        ],
        True,
    )
    with archive(
        {
            "general": "In the regional election (Pilkada) the 8 December cutoff refers to local progress. Separate comparison, general election Pemilu 2024, cutoff unspecified. 1.134 temuan dan 3.411 laporan. 2.085 kasus diregister, sedangkan 1.740 kasus tidak diregister. No explanation was given for the registration difference.",
            "regional": "Pilkada (Pemilihan Serentak 2024), as of 31 January 2025. 1.254 temuan dan 5.727 laporan. Sebanyak 3.727 kasus diregistrasi, 3.187 tidak diregistrasi, dan 22 kasus masih dalam proses registrasi. Registration does not establish case resolution.",
        },
        False,
    ):
        cid = str(uuid4())
        await check(
            cid,
            "71-scope",
            "Using the two election bulletins, show general election Pemilu 2024 findings and reports only. Calculate the total, the sum of registration statuses and the unexplained difference, and say whether the cutoff is known. Distinguish Pilkada and do not combine events.",
            "English",
            [
                "4545",
                "3825",
                "720",
                r"unknown|unspecified|not (?:specified|given|available|stated|provided|known)|no (?:specific |exact )?cutoff|unclear",
            ],
        )
        await check(
            cid,
            "71-audit",
            "Audit your previous answer. Reopen the original cited sources. Recalculate the gap between intake and listed registration statuses. Can we establish how many were resolved?",
            "English",
            [
                "720",
                r"cannot|unknown|not (?:known|possible|provided|specified|established|enough|determined)|insufficient|no (?:data|information)",
            ],
        )


async def decision_trials(ask, report, save, session, owners):
    """Natural production questions, no hint about expected answers in the prompt."""
    first = "How many alleged violations did Bawaslu record for the 2024 simultaneous regional elections, and how were they divided between temuan and laporan? Show the figures in a table and chart, explain their registration status, and discuss what the data tells us about the effectiveness of Bawaslu’s supervision. Please use official sources and state the reporting cutoff."
    follow = "Can you show a chart comparing temuan and laporan, and explain what we can reasonably conclude from the difference between them?"
    action = "Based on these findings, what should Bawaslu officers do next? Explain the evidence for each proposed action, who could handle it, what must be verified first and how to check completion."
    checklist = "Draft a practical checklist for officer review based on these findings. Include suggested roles, prerequisites and completion evidence. Identify any legal authority or deadlines that need verification."

    async def inspect(chat, case, question, chart=False, actions=False):
        await ask(case, question, chat, 0, group="decision", export=True)
        row = report["results"][-1]
        text = " ".join(b["text"] for b in row.get("answer", []))
        errors = []
        if chart:
            series = row.get("series", [])
            if not row.get("show_visual") or not any(
                g.get("kind") in ("bar", "donut")
                and {p["value"] for p in g["points"]} == {1254, 5727}
                and len(g["points"]) == 2
                for g in series
            ):
                errors.append("requested origin chart absent")
        if actions:
            for key in [
                "Suggested role",
                "Verify first",
                "Completion evidence",
                "Authority and deadlines",
            ]:
                if key not in text:
                    errors.append("missing action field " + key)
        if (
            not row.get("saved")
            or row.get("status") != 200
            or row.get("language") != "English"
        ):
            errors.append("request, language or persistence")
        row["issues"] = errors
        if errors:
            row["eligible"] = False
        save()

    excerpt = "Pilkada (Pemilihan Serentak 2024), as of 31 January 2025. 1.254 temuan dan 5.727 laporan. Sebanyak 3.727 kasus diregistrasi, 3.187 tidak diregistrasi, dan 22 kasus masih dalam proses registrasi."
    with archive({"regional": excerpt}, False):
        for n in range(3):
            cid = str(uuid4())
            await inspect(cid, "72-natural", first, chart=True)
            await inspect(cid, "72-follow", follow, chart=True)
            await inspect(cid, "72-action", action, actions=True)
            await inspect(cid, "72-checklist", checklist, actions=True)
        # Unseen workload, with no election terms or hidden answer instructions.
        cid = str(uuid4())
    with archive(
        {
            "service": "Internal service bulletin, January 2025. 40 hardware tickets and 60 software tickets were received. 15 tickets remain unassigned. No resolution outcomes or category-specific assignment counts are recorded."
        },
        False,
    ):
        await inspect(
            cid,
            "72-transfer",
            "The service bulletin shows unassigned tickets. What should the supervisor do next? Give a practical recommendation with responsibility and a completion check.",
            actions=True,
        )
    # Persist the user's earlier unsupported response, then challenge it.
    import json
    from app.ai7 import storage
    from app.access import profile
    from app.models import User

    cid = str(uuid4())
    key = str(uuid4())
    seed = dict(
        id=key,
        chat_id=cid,
        mode="research",
        language="English",
        attachments=[],
        versions=[],
        source="web",
        question=first,
        blocks=[
            dict(
                text="Many laporan are filtered out, showing a robust but selective supervision process.",
                refs=["QAOLD"],
            )
        ],
        sources=[
            dict(
                id="QAOLD",
                title="Earlier bulletin snapshot",
                group="web",
                url="https://example.org/archive/regional",
                excerpt=excerpt,
            )
        ],
        trail=[],
        series=[],
        reference=None,
        coverage="complete",
        verification="reviewed",
    )
    with session() as db:
        grant = profile(db, db.get(User, owners[0]))
        db.add(
            storage.Entry(
                owner=owners[0],
                chat=cid,
                id=key,
                scope=storage.scope(grant),
                kind="turn",
                title="Earlier unsupported interpretation",
                created="2025-02-01T00:00:00Z",
                data=json.dumps(seed),
            )
        )
        db.commit()
    with archive({"regional": excerpt}, False):
        await inspect(
            cid,
            "72-challenge",
            "How do you know that many of the unregistered cases were laporan, and what evidence supports calling the supervision process robust?",
        )
        row = report["results"][-1]
        text = " ".join(b["text"] for b in row.get("answer", []))
        if not re.search(
            r"cannot|unsupported|not (?:establish|supported|justify|provide)|no evidence|unjustified|does not|do not",
            text,
            re.I,
        ):
            row.setdefault("issues", []).append(
                "missing correction of unsupported inference"
            )
            row["eligible"] = False
        save()
    # Real discovery and real page reads, including natural source selection.
    cid = str(uuid4())
    await inspect(cid, "72-web", first, chart=True)
    await inspect(cid, "72-web-follow", follow, chart=True)
    await inspect(cid, "72-web-action", action, actions=True)
