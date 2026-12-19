from main import find_alerts


def r(date, doc, meds, allergies=(), symptoms=()):
    return {"date": date, "doctor": doc, "medicines": list(meds),
            "allergies": list(allergies), "symptoms": list(symptoms)}


def kinds(alerts):
    return {a["kind"] for a in alerts}


D, I, A, C, U = "duplicate", "interaction", "allergy", "cascade", "unchecked"

# (name, records, alert kinds a doctor would expect)
cases = [
    ("Full demo patient",
     [r("2026-01-10", "A", ["amlong", "warf"], ["penicillin"]),
      r("2026-03-05", "B", ["lasix", "dolo"], [], ["swelling"]),
      r("2026-03-08", "C", ["combiflam", "mox"])], {D, I, A, C}),
    ("Single medicine, no risk", [r("2026-03-01", "A", ["dolo"])], set()),
    ("Dolo + Combiflam (paracetamol twice)",
     [r("2026-03-01", "A", ["dolo"]), r("2026-03-05", "B", ["combiflam"])], {D}),
    ("Swelling but no diuretic",
     [r("2026-01-10", "A", ["amlong"]), r("2026-03-05", "B", [], [], ["swelling"])], set()),
    ("Warfarin and NSAID 7 months apart",
     [r("2026-01-01", "A", ["warf"]), r("2026-08-01", "B", ["combiflam"])], set()),
    ("Penicillin allergy + amoxicillin",
     [r("2026-01-01", "A", [], ["penicillin"]), r("2026-02-01", "B", ["mox"])], {A}),
    ("Cascade amlodipine, swelling, furosemide",
     [r("2026-01-10", "A", ["amlong"]), r("2026-03-05", "B", ["lasix"], [], ["swelling"])], {C}),
    ("Warfarin + aspirin",
     [r("2026-02-01", "A", ["warf"]), r("2026-02-10", "B", ["disprin"])], {I}),
    ("Dolo + Crocin (same ingredient, two doctors)",
     [r("2026-02-01", "A", ["dolo"]), r("2026-02-03", "B", ["crocin"])], {D}),
    ("Same doctor refill is not a duplicate",
     [r("2026-01-01", "A", ["dolo"]), r("2026-02-01", "A", ["dolo"])], set()),
    ("Aspirin allergy + ibuprofen",
     [r("2026-01-01", "A", [], ["aspirin"]), r("2026-01-20", "B", ["brufen"])], {A}),
    ("Sulfa allergy + paracetamol (unrelated)",
     [r("2026-01-01", "A", ["dolo"], ["sulfa"])], set()),
    ("Clopidogrel + aspirin",
     [r("2026-02-01", "A", ["clopitab"]), r("2026-02-05", "B", ["ecosprin"])], {I}),
    ("Swelling BEFORE amlodipine (wrong order)",
     [r("2026-01-01", "A", ["lasix"], [], ["swelling"]), r("2026-02-01", "B", ["amlong"])], set()),
    ("Cascade steps too far apart",
     [r("2026-01-01", "A", ["amlong"]), r("2026-06-01", "B", ["lasix"], [], ["swelling"])], set()),
    ("Simvastatin + azithromycin (not in list)",
     [r("2026-02-01", "A", ["simvotin"]), r("2026-02-05", "B", ["azithral"])], set()),
    ("Simvastatin + clarithromycin",
     [r("2026-02-01", "A", ["simvotin"]), r("2026-02-05", "B", ["clarithro"])], {I}),
    ("Tramadol + sertraline",
     [r("2026-02-01", "A", ["ultracet"]), r("2026-02-05", "B", ["sertima"])], {I}),
    ("Sildenafil + isosorbide",
     [r("2026-02-01", "A", ["viagra"]), r("2026-02-05", "B", ["isordil"])], {I}),
    ("Three doctors: duplicate and bleeding",
     [r("2026-02-01", "A", ["dolo"]), r("2026-02-03", "B", ["combiflam"]),
      r("2026-02-05", "C", ["warf"])], {D, I}),
    ("Amlodipine from two doctors",
     [r("2026-02-01", "A", ["amlong"]), r("2026-02-10", "B", ["amlip"])], {D}),
    ("Two unrelated antihistamines",
     [r("2026-02-01", "A", ["cetzine"]), r("2026-02-02", "B", ["allegra"])], set()),
    ("Ramipril + spironolactone",
     [r("2026-02-01", "A", ["cardace"]), r("2026-02-02", "B", ["aldactone"])], {I}),
    ("Unknown medicine is flagged, not ignored",
     [r("2026-02-01", "A", ["xyzzol"])], {U}),
    ("Unknown medicine does not hide a real alert",
     [r("2026-02-01", "A", ["xyzzol", "dolo"]), r("2026-02-02", "B", ["crocin"])], {D, U}),
    ("Generic name matches a brand with the same ingredient",
     [r("2026-02-01", "A", ["paracetamol"]), r("2026-02-02", "B", ["dolo"])], {D}),
    ("Generic warfarin + generic ibuprofen",
     [r("2026-02-01", "A", ["warfarin"]), r("2026-02-02", "B", ["ibuprofen"])], {I}),
]

missed = false_alarms = correct = 0
for name, rows, expected in cases:
    got = kinds(find_alerts(rows))
    if got == expected:
        correct += 1
    else:
        print(f"MISMATCH: {name}\n   expected {sorted(expected)}  got {sorted(got)}")
    missed += len(expected - got)
    false_alarms += len(got - expected)

print(f"\n{len(cases)} cases | fully correct: {correct} | "
      f"missed alerts: {missed} | false alarms: {false_alarms}")