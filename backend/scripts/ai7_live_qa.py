"""Run authenticated application trials only against a new disposable database.
No production connection, officer account, or customer evidence is accepted.
"""

import argparse
import asyncio
import json
import math
import os
import statistics
import tempfile
import time
import uuid
from pathlib import Path


def identifier():
    return str(uuid.uuid4())


def percentile(samples, level):
    return round(sorted(samples)[math.ceil(len(samples) * level) - 1], 3)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--profile",
        choices=(
            "smoke",
            "repeat",
            "load",
            "comparison",
            "legal",
            "charts",
            "edges",
            "public",
            "direct",
            "research",
            "broad",
            "history",
            "decision",
        ),
        default="smoke",
    )
    parser.add_argument("--repeat", action="store_true")
    args = parser.parse_args()
    if not os.getenv("OPENAI_API_KEY", "").strip():
        raise SystemExit(
            "BLOCKED: OPENAI_API_KEY unavailable. No live trials executed."
        )
    if (
        os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        != "https://api.openai.com/v1"
    ):
        raise SystemExit("AI-7 live test requires the approved public provider")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(
            DATABASE_URL="sqlite:///" + tmp + "/qa.db",
            BAWASLU_AI7_ENABLED="true",
            BAWASLU_STARTUP_READ_ONLY="1",
            BAWASLU_DUAL_LAYER="0",
        )
        import httpx
        from app.ai5.persistence import AI5SavedChat
        from app.ai7 import storage
        from app.db import Base, SessionLocal, engine
        from app.main import app
        from app.models import AccessGrant, SessionToken, User
        from scripts.ai7_trial_cases import run_frozen, verify_exports

        casebook = json.loads(
            (
                Path(__file__).resolve().parents[2] / "docs/ai7/AI-7-Acceptance.json"
            ).read_text()
        )
        questions = {c["id"]: c["turns"] for c in casebook["cases"]}
        Base.metadata.create_all(
            engine,
            tables=[
                model.__table__
                for model in (User, AccessGrant, SessionToken, AI5SavedChat)
            ],
        )
        storage.Base.metadata.create_all(engine)
        # Diagnostic record for the isolated, synthetic QA process only.
        from app.ai7.research import Provider
        from contextvars import ContextVar

        events = ContextVar("qa_events", default=None)
        original = Provider.call

        async def instrumented(provider, stage, instructions, packet, **options):
            out = await original(provider, stage, instructions, packet, **options)
            log = events.get()
            if log is not None and stage.startswith("review"):
                log.append(
                    {
                        "stage": stage,
                        "accepted": out.get("accepted"),
                        "complete": out.get("complete"),
                        "issues": out.get("issues"),
                        "blocks": packet["blocks"],
                    }
                )
            return out

        Provider.call = instrumented
        tokens = [identifier() for _ in range(4)]
        owners = []
        with SessionLocal() as db:
            for i, token in enumerate(tokens):
                u = User(
                    full_name="QA",
                    email=f"qa{i}@example.invalid",
                    password_hash="unusable",
                )
                db.add(u)
                db.flush()
                owners.append(u.id)
                db.add(
                    AccessGrant(
                        user_id=u.id,
                        access_role="National Analyst",
                        geographic_scope="Nationwide",
                        status="Active",
                        permissions_json=json.dumps({"view_intelligence": True}),
                    )
                )
                db.add(SessionToken(user_id=u.id, token=token))
            db.commit()
        report = dict(
            profile=args.profile,
            revision=os.getenv("GITHUB_SHA")
            or os.getenv("BAWASLU_BUILD_COMMIT", "local"),
            results=[],
            latency={},
        )

        def save():
            args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False))

        async def ask(case, q, chat_id, i, legacy=False, group=None, export=False):
            req = (
                dict(conversationId=chat_id, question=q, sourceMode="WEB_ONLY")
                if legacy
                else dict(chat_id=chat_id, id=identifier(), question=q)
            )
            name = "ai-5" if legacy else "ai-7"
            rec = dict(
                case=case,
                question=q,
                assistant=name,
                sequence=i,
                group=group,
                eligible=False,
            )
            diagnostics = []
            context_token = events.set(diagnostics)
            start = time.monotonic()
            try:
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://test"
                ) as client:
                    res = await client.post(
                        "/api/" + name + "/chat",
                        json=req,
                        headers={"Authorization": "Bearer " + tokens[i % 4]},
                    )
                    rec.update(
                        status=res.status_code,
                        seconds=round(time.monotonic() - start, 3),
                    )
                    if res.status_code != 200:
                        rec["detail"] = str(res.json().get("detail", ""))[:250]
                    if res.status_code == 200:
                        body = res.json()
                        if legacy:
                            rec.update(
                                answer=body["answer"]["body"],
                                state=body.get("synthesis_status"),
                                eligible=body.get("synthesis_status") == "COMPLETE",
                            )
                        else:
                            t = body["turn"]
                            rec.update(
                                saved=body["saved"],
                                answer=t["blocks"],
                                coverage=t["coverage"],
                                language=t["language"],
                                verification=t["verification"],
                                trace=t["trace"],
                                series=t["series"],
                                show_visual=t["show_visual"],
                                trail=t["trail"],
                                sources=[
                                    {
                                        k: s.get(k)
                                        for k in (
                                            "id",
                                            "url",
                                            "title",
                                            "published_at",
                                            "excerpt",
                                        )
                                    }
                                    for s in t["sources"]
                                ],
                                eligible=bool(t["blocks"])
                                and body["saved"]
                                and t["coverage"] == "complete"
                                and (
                                    t["trace"]["task"] != "research"
                                    or t["verification"] == "reviewed"
                                ),
                            )
                            if export:
                                rec["exports"] = await verify_exports(
                                    client,
                                    {"Authorization": "Bearer " + tokens[i % 4]},
                                    t,
                                )
                            if group == "archive" and case in {"VIS-09", "RESEARCH-03"}:
                                rec["expected_gap"] = True
            except Exception as err:
                rec["eligible"] = False
                rec["error"] = type(err).__name__
            events.reset(context_token)
            if not rec["eligible"] or len(diagnostics) > 1:
                rec["reviews"] = diagnostics
            print(
                case,
                group,
                rec.get("status"),
                rec.get("seconds"),
                rec.get("coverage"),
                rec.get("error"),
                flush=True,
            )
            report["results"].append(rec)
            save()
            return rec.get("eligible", False)

        preflight = await ask("LANG-01", questions["LANG-01"][0], identifier(), 0)
        if not preflight:
            raise SystemExit("Live preflight failed. Remaining requests withheld.")
        if args.profile in {"comparison", "charts", "edges", "legal"}:
            await run_frozen(casebook, ask, report, save, args.repeat, args.profile)
            if args.profile == "edges":
                from scripts.ai7_trial_cases import ai71_trials

                await ai71_trials(ask, report, save)
        elif args.profile == "decision":
            from scripts.ai7_trial_cases import decision_trials

            await decision_trials(ask, report, save, SessionLocal, owners)
        elif args.profile == "history":
            from scripts.ai7_trial_cases import history_samples

            await history_samples(casebook, ask, report, save, SessionLocal, owners)
        elif args.profile == "public":
            for case in ("RESEARCH-01", "RESEARCH-02", "LEGAL-01", "LANG-02"):
                cid = identifier()
                for j, q in enumerate(questions[case]):
                    from scripts.ai7_trial_cases import public_findings

                    await ask(case, q, cid, 0, group="public", export=True)
                    rec = report["results"][-1]
                    rec["issues"] = public_findings(rec, case, j)
                    if rec["issues"]:
                        rec["eligible"] = False
                    save()
        elif args.profile in {"load", "direct", "research", "broad"}:
            for group, q, threshold in [
                ("direct", "Translate 'Selamat pagi' into English.", 8),
                (
                    "research",
                    "What is the function of the Indonesian election supervisory body?",
                    25,
                ),
                ("broad", questions["RESEARCH-01"][0], 50),
            ]:
                if args.profile not in ("load", group):
                    continue
                samples = []
                by_load = {}
                for concurrency in [1, 3]:
                    start_index = len(samples)
                    for batch in range(15 // concurrency):
                        await asyncio.gather(
                            *(
                                ask(
                                    group,
                                    q,
                                    identifier(),
                                    i,
                                    group=f"{group}-{concurrency}",
                                )
                                for i in range(concurrency)
                            )
                        )
                        for row in report["results"][-concurrency:]:
                            row["batch"] = batch
                            row["first_batch"] = batch == 0
                            row["concurrency"] = concurrency
                            if row["status"] == 200 and group == "broad":
                                from scripts.ai7_trial_cases import public_findings

                                row["issues"] = public_findings(row, "RESEARCH-01", 0)
                                if row["issues"]:
                                    row["eligible"] = False
                        save()
                        if any(
                            x.get("status") in (401, 403, 429)
                            for x in report["results"][-concurrency:]
                        ):
                            raise SystemExit("Authentication or quota error")
                        samples.extend(
                            x["seconds"] for x in report["results"][-concurrency:]
                        )
                    local = samples[start_index:]
                    by_load[str(concurrency)] = dict(
                        n=len(local),
                        first_batch=local[:concurrency],
                        warm_p95=percentile(local[concurrency:], 0.95),
                        p95=percentile(local, 0.95),
                    )
                report["latency"][group] = {
                    "by_concurrency": by_load,
                    "eligible": sum(
                        bool(x.get("eligible"))
                        for x in report["results"]
                        if x["case"] == group
                    ),
                    "p50": statistics.median(samples),
                    "p95": percentile(samples, 0.95),
                    "target": threshold,
                    "n": len(samples),
                }
                save()
        else:
            for case in ("RESEARCH-01", "RESEARCH-02", "LEGAL-01", "LANG-02"):
                for i in range(5 if args.profile == "repeat" else 1):
                    cid = identifier()
                    for q in questions[case]:
                        if not await ask(case, q, cid, i):
                            break
                    if i == 0 and case.startswith("RESEARCH"):
                        await ask(
                            case, questions[case][0], identifier(), i, legacy=True
                        )
        report["needs_review"] = True
        save()
        if not all(
            r.get("eligible") or r.get("safe_partial") for r in report["results"]
        ) or any(r["p95"] > r["target"] for r in report["latency"].values()):
            raise SystemExit(
                "Review required. A response was incomplete or exceeded its target."
            )
        print(
            "Trials collected. Review source support, language, coverage and baseline quality before release."
        )


if __name__ == "__main__":
    asyncio.run(main())
