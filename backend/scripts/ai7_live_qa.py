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
        "--profile", choices=("smoke", "repeat", "load"), default="smoke"
    )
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
        from app.db import Base, engine, SessionLocal
        from app.main import app
        from app.models import User, SessionToken, AccessGrant
        from app.ai5.persistence import AI5SavedChat
        from app.ai7 import storage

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
        tokens = [identifier() for _ in range(4)]
        with SessionLocal() as db:
            for i, token in enumerate(tokens):
                u = User(
                    full_name="QA",
                    email=f"qa{i}@example.invalid",
                    password_hash="unusable",
                )
                db.add(u)
                db.flush()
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

        async def ask(case, q, chat_id, i, legacy=False, group=None):
            req = (
                dict(conversationId=chat_id, question=q, sourceMode="WEB_ONLY")
                if legacy
                else dict(chat_id=chat_id, id=identifier(), question=q)
            )
            name = "ai-5" if legacy else "ai-7"
            rec = dict(case=case, assistant=name, sequence=i, group=group)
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
                                answer=t["blocks"],
                                coverage=t["coverage"],
                                language=t["language"],
                                verification=t["verification"],
                                trace=t["trace"],
                                series=t["series"],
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
            except Exception as err:
                rec["error"] = type(err).__name__
            report["results"].append(rec)
            save()
            return rec.get("eligible", False)

        preflight = await ask("LANG-01", questions["LANG-01"][0], identifier(), 0)
        if not preflight:
            raise SystemExit("Live preflight failed. Remaining requests withheld.")
        if args.profile == "load":
            for group, q, threshold in [
                ("direct", "Translate 'Selamat pagi' into English.", 8),
                (
                    "research",
                    "What is the function of the Indonesian election supervisory body?",
                    25,
                ),
                ("broad", questions["RESEARCH-01"][0], 50),
            ]:
                samples = []
                for concurrency in [1, 3]:
                    for batch in range(15 // concurrency):
                        results = await asyncio.gather(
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
                        if not all(results):
                            raise SystemExit(
                                "Live response incomplete. Inspect first attempt."
                            )
                        samples.extend(
                            x["seconds"] for x in report["results"][-concurrency:]
                        )
                report["latency"][group] = {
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
        if not all(r.get("eligible") for r in report["results"]) or any(
            r["p95"] > r["target"] for r in report["latency"].values()
        ):
            raise SystemExit(
                "Review required. A response was incomplete or exceeded its target."
            )
        print(
            "Trials collected. Review source support, language, coverage and baseline quality before release."
        )


if __name__ == "__main__":
    asyncio.run(main())
