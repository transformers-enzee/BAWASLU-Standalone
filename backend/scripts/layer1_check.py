#!/usr/bin/env python3
"""Manual QA helper: run Layer 1 on sample posts and print the decision inputs.

Usage (inside the api container):
    python /workspace/backend/scripts/layer1_check.py
    python /workspace/backend/scripts/layer1_check.py --limit 1
    python /workspace/backend/scripts/layer1_check.py --posts my_posts.json

A posts file is a JSON list of {"id": "...", "text": "..."}. This script makes
real provider calls and writes nothing to the database.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.assessment_layer1_20261209 import layer_sender, run_layer1  # noqa: E402

SAMPLES = [
    {"id": "hoax-ballots",
     "text": ("Beredar video di grup WhatsApp yang menyebut bahwa KPU Provinsi sudah mencetak 2 juta "
              "surat suara tambahan untuk salah satu paslon di Pilkada Jakarta. Warga diminta waspada.")},
    {"id": "money-politics",
     "text": ("Tim relawan paslon nomor 2 di Kecamatan Cibinong membagikan amplop berisi uang Rp50 ribu "
              "kepada warga dengan syarat menunjukkan KTP dan memilih paslon tersebut pada hari pemungutan suara.")},
    {"id": "irrelevant-food",
     "text": ("Resep rendang padang asli: gunakan santan kental, serai, dan daun jeruk. Masak dengan api "
              "kecil selama tiga jam sampai bumbu meresap.")},
    {"id": "bawaslu-complaint",
     "text": ("Bawaslu kabupaten lambat menindaklanjuti laporan dugaan pelanggaran kampanye di lapangan. "
              "Laporan sudah masuk dua minggu tetapi belum ada pemeriksaan.")},
    {"id": "no-location",
     "text": ("Ada serangan fajar di beberapa titik menjelang hari pemungutan suara. Warga mengaku menerima "
              "uang dari orang tak dikenal.")},
]


def summary(result):
    assessment = result["result"]["assessment"]
    screening = assessment["screening"]
    active = {k: v for k, v in screening.items() if v not in ("NOT_APPLICABLE", "NO_INDICATION")}
    plan = result["result"]["phase2_plan"]
    return {"relevance": assessment["relevance"]["relevance"],
            "categories": assessment["relevance"]["categories"],
            "possible": assessment["possible_types"],
            "context_review": assessment["context_review_types"],
            "screening_flagged": active,
            "phase2": plan["status"],
            "phase2_triggers": plan["triggers"],
            "tokens": result["usage"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--posts", help="JSON file with a list of {id, text}")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    posts = SAMPLES
    if args.posts:
        with open(args.posts, encoding="utf-8") as handle:
            posts = json.load(handle)
    if args.limit:
        posts = posts[:args.limit]
    send = layer_sender()
    for post in posts:
        out = run_layer1(post["text"], send)
        if not out["ok"]:
            print(json.dumps({"id": post["id"], "ok": False,
                              "error": out["error"], "detail": out["detail"]}))
            continue
        row = {"id": post["id"], "ok": True}
        row.update(summary(out))
        print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
