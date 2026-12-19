
from main import extract

# Each sample contains prescription text and the expected extracted fields.
# Only the fields listed in the expected result are checked.

SAMPLES = [
    # 1. Medicine, allergy, date and complete doctor name
    (
        "Dr. Ravi Kumar\nDate: 10/01/2026\nAllergy: Penicillin\n"
        "Tab Amlong 5 mg\nTab Warf 5 mg",
        {
            "meds": {"amlong", "warf"},
            "allergies": {"penicillin"},
            "symptoms": set(),
            "date": "2026-01-10",
            "doctor": "Dr. Ravi Kumar"
        }
    ),

    # 2. Symptoms and medicines
    (
        "Dr. B\n05-03-2026\nComplaint: ankle swelling\n"
        "Tab Lasix 40 mg\nTab Dolo 650 mg",
        {
            "meds": {"lasix", "dolo"},
            "symptoms": {"swelling"},
            "date": "2026-03-05",
            "doctor": "Dr. B"
        }
    ),

    # 3. ISO date and multiple medicines
    (
        "Dr. C\n2026-03-08\nTab Combiflam 400 mg\nCap Mox 500 mg",
        {
            "meds": {"combiflam", "mox"},
            "date": "2026-03-08",
            "doctor": "Dr. C"
        }
    ),

    # 4. OCR spelling mistake in medicine name
    (
        "Dr. Meena\nTab Combiflarn 400 mg",
        {
            "meds": {"combiflam"}
        }
    ),

    # 5. Generic medicine names
    (
        "Dr. Rao\nTab Atorvastatin 10 mg\nTab Paracetamol 500 mg",
        {
            "meds": {"atorvastatin", "paracetamol"}
        }
    ),

    # 6. Unknown medicine detection
    (
        "Dr. Rao\nTab Xyzzol 10 mg\nTab Dolo 650 mg",
        {
            "meds": {"dolo"},
            "unknown": {"xyzzol"}
        }
    ),

    # 7. Multiple allergies
    (
        "Allergy: Penicillin, Sulfa",
        {
            "meds": set(),
            "allergies": {"penicillin", "sulfa"}
        }
    ),

    # 8. Symptoms and numbered medicine list
    (
        "Patient has fever and headache\n1) Tab Dolo 650 mg",
        {
            "meds": {"dolo"},
            "symptoms": {"fever", "headache"}
        }
    ),

    # 9. Doctor name on the next line, ISO date and no allergies
    (
        "PRESCRIPTION\n"
        "Doctor:\n"
        "Dr. Anil Kumar\n"
        "Date: 2026-12-19\n"
        "Medicines:\n"
        "Tab Dolo 650 mg\n"
        "Allergies: None",
        {
            "meds": {"dolo"},
            "allergies": set(),
            "symptoms": set(),
            "date": "2026-12-19",
            "doctor": "Dr. Anil Kumar"
        }
    ),
]


# Run all extraction tests
passed = 0

for index, (text, want) in enumerate(SAMPLES, start=1):
    got = extract(text)

    found = {
        "meds": {m["brand"] for m in got["medicines"]},
        "unknown": set(got["unknown_medicines"]),
        "allergies": set(got["allergies"]),
        "symptoms": set(got["symptoms"]),
        "date": got["date"],
        "doctor": got["doctor"],
    }

    wrong = {
        key: (want[key], found[key])
        for key in want
        if want[key] != found[key]
    }

    if wrong:
        print(f"FAIL Test {index}: {text.splitlines()[0]}")
        print("Expected vs Found:", wrong)
    else:
        passed += 1
        print(f"PASS Test {index}")


print("\n================================")
print(f"{len(SAMPLES)} extraction samples | passed: {passed}")
print("================================")
